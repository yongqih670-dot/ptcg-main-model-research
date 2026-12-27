"""Local laptop GPU VRAM/thermal protection and CABT environment parity checks.

Designed for local Windows CUDA training (e.g. RTX 5070 Ti Laptop 12 GiB):
- Caps per-process PyTorch VRAM usage (default <= 8 GiB) while keeping display headroom.
- Monitors GPU temperature and VRAM via nvidia-smi.
- Soft-paces at soft_temp_c, pauses to cool down at pause_temp_c until resume_temp_c,
  and aborts cleanly if temperature hits abort_temp_c or fails to cool within timeout.
- Verifies that the active Python environment's official CABT v2 files match .venv
  and research/environment/manifest.json byte-for-byte.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Callable, Optional


CABT_PARITY_FILES = (
    "core.py",
    "envs/cabt/cabt.py",
    "envs/cabt/cabt.json",
    "envs/cabt/cg/game.py",
    "envs/cabt/cg/sim.py",
    "envs/cabt/cg/cg.dll",
)


class LocalGPUGuardError(RuntimeError):
    """Base error raised when local GPU safety gates cannot be satisfied."""


class LocalGPUMemoryError(LocalGPUGuardError):
    """Raised when local GPU VRAM usage exceeds the authorized ceiling."""


class LocalGPUThermalAbort(LocalGPUGuardError):
    """Raised when local GPU temperature exceeds abort limit or fails to cool."""


@dataclass(frozen=True)
class LocalGPUConfig:
    device_index: int = 0
    max_vram_mib: int = 8192
    min_free_vram_mib: int = 1024
    soft_temp_c: int = 80
    soft_sleep_seconds: float = 2.0
    pause_temp_c: int = 85
    resume_temp_c: int = 78
    abort_temp_c: int = 92
    cooldown_poll_seconds: float = 3.0
    max_cooldown_seconds: float = 300.0
    min_sample_interval_seconds: float = 2.0

    def validate(self) -> None:
        if self.device_index < 0:
            raise ValueError("device_index must be >= 0")
        if self.max_vram_mib < 512:
            raise ValueError("max_vram_mib must be >= 512")
        if self.min_free_vram_mib < 256:
            raise ValueError("min_free_vram_mib must be >= 256")
        if not (40 <= self.resume_temp_c < self.pause_temp_c < self.abort_temp_c <= 100):
            raise ValueError("Require 40 <= resume_temp_c < pause_temp_c < abort_temp_c <= 100")
        if not (self.resume_temp_c <= self.soft_temp_c <= self.pause_temp_c):
            raise ValueError("Require resume_temp_c <= soft_temp_c <= pause_temp_c")
        if self.cooldown_poll_seconds <= 0 or self.max_cooldown_seconds <= 0:
            raise ValueError("Cooldown intervals must be positive")
        if self.min_sample_interval_seconds < 0 or self.soft_sleep_seconds < 0:
            raise ValueError("Sleep and sampling intervals must be >= 0")


@dataclass(frozen=True)
class LocalGPUSnapshot:
    index: int
    uuid: str
    name: str
    total_mib: float
    used_mib: float
    free_mib: float
    temp_c: float
    util_pct: float
    power_w: Optional[float]
    driver: str
    observed_unix: float


def _parse_float(raw: str, *, allow_na: bool = False) -> Optional[float]:
    text = raw.strip()
    if allow_na and text in ("", "N/A", "[N/A]", "[Not Supported]"):
        return None
    return float(text)


def query_local_gpu(device_index: int = 0, timeout: float = 10.0) -> LocalGPUSnapshot:
    cmd = [
        "nvidia-smi",
        f"--id={device_index}",
        "--query-gpu=index,uuid,name,memory.total,memory.used,memory.free,temperature.gpu,utilization.gpu,power.draw,driver_version",
        "--format=csv,noheader,nounits",
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LocalGPUGuardError(f"nvidia-smi probe failed: {exc}") from exc
    if proc.returncode != 0:
        raise LocalGPUGuardError(f"nvidia-smi exited {proc.returncode}: {proc.stderr.strip()}")
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if len(lines) != 1:
        raise LocalGPUGuardError(f"Unexpected nvidia-smi output rows ({len(lines)}): {proc.stdout!r}")
    parts = [part.strip() for part in lines[0].split(",")]
    if len(parts) != 10:
        raise LocalGPUGuardError(f"Unexpected nvidia-smi column count ({len(parts)}): {lines[0]!r}")
    try:
        return LocalGPUSnapshot(
            index=int(parts[0]),
            uuid=parts[1],
            name=parts[2],
            total_mib=float(parts[3]),
            used_mib=float(parts[4]),
            free_mib=float(parts[5]),
            temp_c=float(parts[6]),
            util_pct=float(parts[7]),
            power_w=_parse_float(parts[8], allow_na=True),
            driver=parts[9],
            observed_unix=time.time(),
        )
    except ValueError as exc:
        raise LocalGPUGuardError(f"Failed to parse nvidia-smi output {lines[0]!r}: {exc}") from exc


class LocalGPUGuard:
    """Enforces local GPU VRAM cap and thermal pause/cooldown/abort policy."""

    def __init__(
        self,
        config: Optional[LocalGPUConfig] = None,
        *,
        probe: Callable[[int], LocalGPUSnapshot] = query_local_gpu,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        torch_module=None,
    ) -> None:
        self.config = config or LocalGPUConfig()
        self.config.validate()
        self._probe = probe
        self._sleep = sleep
        self._clock = clock
        self._torch = torch_module
        self._last_sample_mono: Optional[float] = None
        self.cap_info: Optional[dict] = None
        self.last_snapshot: Optional[LocalGPUSnapshot] = None
        self.samples: int = 0
        self.peak_temp_c: float = 0.0
        self.peak_vram_used_mib: float = 0.0
        self.peak_torch_allocated_mib: float = 0.0
        self.peak_torch_reserved_mib: float = 0.0
        self.soft_throttles: int = 0
        self.thermal_pauses: int = 0
        self.total_cooldown_seconds: float = 0.0
        self.events: list[dict] = []

    def _get_torch(self):
        if self._torch is not None:
            return self._torch
        import torch

        self._torch = torch
        return torch

    def install_memory_cap(self) -> dict:
        torch = self._get_torch()
        if not torch.cuda.is_available():
            raise LocalGPUGuardError("PyTorch CUDA is not available in this Python environment")
        idx = self.config.device_index
        snap = self._probe(idx)
        self._record_snapshot(snap)
        props = torch.cuda.get_device_properties(idx)
        total_mib = min(snap.total_mib, props.total_memory / (1024.0 * 1024.0))
        effective_cap_mib = min(float(self.config.max_vram_mib), total_mib - float(self.config.min_free_vram_mib))
        if effective_cap_mib < 512.0:
            raise LocalGPUMemoryError(
                f"Insufficient local GPU VRAM after reserve: total={total_mib:.1f} MiB, cap={effective_cap_mib:.1f} MiB"
            )
        if snap.free_mib < min(2048.0, effective_cap_mib * 0.5):
            raise LocalGPUMemoryError(
                f"Local GPU free VRAM too low at startup: free={snap.free_mib:.1f} MiB (used={snap.used_mib:.1f} MiB)"
            )
        fraction = max(0.05, min(0.95, effective_cap_mib / (props.total_memory / (1024.0 * 1024.0))))
        torch.cuda.set_device(idx)
        torch.cuda.set_per_process_memory_fraction(fraction, idx)
        self.cap_info = {
            "device_index": idx,
            "uuid": snap.uuid,
            "name": snap.name,
            "driver": snap.driver,
            "total_mib": round(total_mib, 2),
            "configured_max_vram_mib": self.config.max_vram_mib,
            "effective_cap_mib": round(effective_cap_mib, 2),
            "torch_memory_fraction": round(fraction, 6),
            "startup_free_mib": round(snap.free_mib, 2),
            "startup_temp_c": snap.temp_c,
        }
        return dict(self.cap_info)

    def _torch_memory_mib(self) -> tuple[float, float]:
        torch = self._get_torch()
        if not torch.cuda.is_available():
            return 0.0, 0.0
        idx = self.config.device_index
        allocated = torch.cuda.memory_allocated(idx) / (1024.0 * 1024.0)
        reserved = torch.cuda.memory_reserved(idx) / (1024.0 * 1024.0)
        self.peak_torch_allocated_mib = max(self.peak_torch_allocated_mib, allocated)
        self.peak_torch_reserved_mib = max(self.peak_torch_reserved_mib, reserved)
        return allocated, reserved

    def _record_snapshot(self, snap: LocalGPUSnapshot) -> None:
        self.last_snapshot = snap
        self.samples += 1
        self.peak_temp_c = max(self.peak_temp_c, snap.temp_c)
        self.peak_vram_used_mib = max(self.peak_vram_used_mib, snap.used_mib)
        self._last_sample_mono = self._clock()

    def _check_vram(self, snap: LocalGPUSnapshot) -> None:
        allocated_mib, reserved_mib = self._torch_memory_mib()
        limit_mib = float(self.config.max_vram_mib)
        if allocated_mib > limit_mib:
            raise LocalGPUMemoryError(
                f"PyTorch allocated VRAM {allocated_mib:.1f} MiB exceeds cap {limit_mib:.1f} MiB"
            )
        if reserved_mib > limit_mib + 128.0:
            torch = self._get_torch()
            torch.cuda.empty_cache()
            allocated_mib, reserved_mib = self._torch_memory_mib()
            if reserved_mib > limit_mib + 128.0:
                raise LocalGPUMemoryError(
                    f"PyTorch reserved VRAM {reserved_mib:.1f} MiB exceeds cap {limit_mib:.1f} MiB after empty_cache"
                )
        if snap.free_mib < self.config.min_free_vram_mib and reserved_mib > 0.0:
            torch = self._get_torch()
            torch.cuda.empty_cache()
            snap_after = self._probe(self.config.device_index)
            self._record_snapshot(snap_after)
            if snap_after.free_mib < self.config.min_free_vram_mib:
                raise LocalGPUMemoryError(
                    f"Host free VRAM dropped to {snap_after.free_mib:.1f} MiB (< {self.config.min_free_vram_mib} MiB reserve)"
                )

    def check(
        self,
        *,
        force: bool = False,
        check_deadline: Optional[Callable[[], None]] = None,
    ) -> LocalGPUSnapshot:
        if check_deadline is not None:
            check_deadline()
        now = self._clock()
        if (
            not force
            and self._last_sample_mono is not None
            and self.last_snapshot is not None
            and (now - self._last_sample_mono) < self.config.min_sample_interval_seconds
        ):
            return self.last_snapshot

        snap = self._probe(self.config.device_index)
        self._record_snapshot(snap)
        self._check_vram(snap)

        cfg = self.config
        if snap.temp_c >= cfg.abort_temp_c:
            raise LocalGPUThermalAbort(
                f"Local GPU temperature {snap.temp_c:.1f}C reached abort limit {cfg.abort_temp_c}C"
            )

        if snap.temp_c >= cfg.pause_temp_c:
            self.thermal_pauses += 1
            pause_start = self._clock()
            self.events.append(
                {
                    "kind": "thermal_pause_start",
                    "temp_c": snap.temp_c,
                    "observed_unix": snap.observed_unix,
                }
            )
            torch = self._get_torch()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            while snap.temp_c > cfg.resume_temp_c:
                waited = self._clock() - pause_start
                if waited >= cfg.max_cooldown_seconds:
                    self.total_cooldown_seconds += waited
                    raise LocalGPUThermalAbort(
                        f"Local GPU stayed at {snap.temp_c:.1f}C (> {cfg.resume_temp_c}C) "
                        f"after {waited:.1f}s cooldown timeout"
                    )
                if check_deadline is not None:
                    check_deadline()
                self._sleep(cfg.cooldown_poll_seconds)
                snap = self._probe(cfg.device_index)
                self._record_snapshot(snap)
                if snap.temp_c >= cfg.abort_temp_c:
                    self.total_cooldown_seconds += self._clock() - pause_start
                    raise LocalGPUThermalAbort(
                        f"Local GPU temperature rose to {snap.temp_c:.1f}C during cooldown (abort >= {cfg.abort_temp_c}C)"
                    )
            waited = self._clock() - pause_start
            self.total_cooldown_seconds += waited
            self.events.append(
                {
                    "kind": "thermal_pause_resume",
                    "temp_c": snap.temp_c,
                    "waited_seconds": round(waited, 3),
                    "observed_unix": snap.observed_unix,
                }
            )
            return snap

        if snap.temp_c >= cfg.soft_temp_c and cfg.soft_sleep_seconds > 0:
            self.soft_throttles += 1
            self._sleep(cfg.soft_sleep_seconds)
        return snap

    def summary(self) -> dict:
        return {
            "config": asdict(self.config),
            "cap": self.cap_info,
            "samples": self.samples,
            "peak_temp_c": self.peak_temp_c,
            "peak_vram_used_mib": round(self.peak_vram_used_mib, 2),
            "peak_torch_allocated_mib": round(self.peak_torch_allocated_mib, 2),
            "peak_torch_reserved_mib": round(self.peak_torch_reserved_mib, 2),
            "soft_throttles": self.soft_throttles,
            "thermal_pauses": self.thermal_pauses,
            "total_cooldown_seconds": round(self.total_cooldown_seconds, 3),
            "last_snapshot": asdict(self.last_snapshot) if self.last_snapshot else None,
            "events": list(self.events[-20:]),
        }


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_cabt_environment(project_root: Path | str) -> dict:
    """Verify active Python interpreter's CABT v2 files match .venv and manifest.json."""
    root = Path(project_root).resolve()
    manifest_path = root / "research/environment/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ref_site = root / ".venv/Lib/site-packages/kaggle_environments"
    if not ref_site.exists():
        raise FileNotFoundError(f"Reference .venv kaggle_environments not found at {ref_site}")

    import kaggle_environments
    import torch

    active_site = Path(kaggle_environments.__file__).resolve().parent
    file_checks = {}
    mismatches = []
    for rel in CABT_PARITY_FILES:
        ref_file = ref_site / rel
        act_file = active_site / rel
        if not ref_file.is_file() or not act_file.is_file():
            mismatches.append({"file": rel, "error": "missing_file"})
            continue
        ref_sha = _sha256_file(ref_file)
        act_sha = _sha256_file(act_file)
        matched = ref_sha == act_sha
        file_checks[rel] = {
            "reference_sha256": ref_sha,
            "active_sha256": act_sha,
            "matched": matched,
        }
        if not matched:
            mismatches.append({"file": rel, "reference": ref_sha, "active": act_sha})

    manifest_checks = {}
    for key, rel in (
        ("official_package_wrapper", "envs/cabt/cabt.py"),
        ("official_package_spec", "envs/cabt/cabt.json"),
        ("installed_windows_engine", "envs/cabt/cg/cg.dll"),
    ):
        expected = manifest["files"][key]["sha256"]
        actual = file_checks.get(rel, {}).get("active_sha256")
        ok = actual == expected
        manifest_checks[key] = {"expected": expected, "actual": actual, "matched": ok}
        if not ok:
            mismatches.append({"manifest_key": key, "expected": expected, "actual": actual})

    if mismatches:
        raise LocalGPUGuardError(f"CABT v2 environment mismatch detected: {mismatches}")

    return {
        "python": sys.executable,
        "python_version": sys.version,
        "torch_version": torch.__version__,
        "cuda_available": bool(torch.cuda.is_available()),
        "cuda_version": getattr(torch.version, "cuda", None),
        "device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "kaggle_environments_version": getattr(kaggle_environments, "__version__", None),
        "active_site": str(active_site),
        "reference_site": str(ref_site),
        "manifest_sha256": _sha256_file(manifest_path),
        "file_checks": file_checks,
        "manifest_checks": manifest_checks,
        "all_matched": True,
    }
