"""Unit tests for ptcg_lab.local_gpu_guard (VRAM cap, thermal guard, CABT parity)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import unittest

from ptcg_lab.local_gpu_guard import (
    LocalGPUConfig,
    LocalGPUGuard,
    LocalGPUMemoryError,
    LocalGPUSnapshot,
    LocalGPUThermalAbort,
    verify_cabt_environment,
)


def _snap(temp_c: float = 55.0, used_mib: float = 1800.0, free_mib: float = 10400.0, total_mib: float = 12227.0):
    return LocalGPUSnapshot(
        index=0,
        uuid="GPU-local-5070ti-test",
        name="NVIDIA GeForce RTX 5070 Ti Laptop GPU",
        total_mib=total_mib,
        used_mib=used_mib,
        free_mib=free_mib,
        temp_c=temp_c,
        util_pct=45.0,
        power_w=80.0,
        driver="572.00",
        observed_unix=1798350000.0,
    )


class _FakeCUDA:
    def __init__(self, total_mib=12227.0, allocated_mib=512.0, reserved_mib=1024.0, available=True):
        self.total_mib = total_mib
        self.allocated_mib = allocated_mib
        self.reserved_mib = reserved_mib
        self.available = available
        self.fraction = None
        self.device_set = None
        self.empty_cache_calls = 0

    def is_available(self):
        return self.available

    def get_device_properties(self, idx):
        return SimpleNamespace(total_memory=int(self.total_mib * 1024 * 1024))

    def set_device(self, idx):
        self.device_set = idx

    def set_per_process_memory_fraction(self, fraction, idx):
        self.fraction = (fraction, idx)

    def memory_allocated(self, idx):
        return int(self.allocated_mib * 1024 * 1024)

    def memory_reserved(self, idx):
        return int(self.reserved_mib * 1024 * 1024)

    def empty_cache(self):
        self.empty_cache_calls += 1


class TestLocalGPUGuard(unittest.TestCase):
    def test_memory_cap_fraction_on_12gib_laptop_gpu(self):
        cuda = _FakeCUDA(total_mib=12227.0)
        fake_torch = SimpleNamespace(cuda=cuda)
        guard = LocalGPUGuard(
            LocalGPUConfig(max_vram_mib=8192, min_free_vram_mib=1024),
            probe=lambda _: _snap(temp_c=45.0, used_mib=2000.0, free_mib=10227.0),
            torch_module=fake_torch,
        )
        cap = guard.install_memory_cap()
        self.assertEqual(cap["effective_cap_mib"], 8192.0)
        self.assertAlmostEqual(cuda.fraction[0], 8192.0 / 12227.0, places=5)
        self.assertEqual(cuda.device_set, 0)

    def test_vram_cap_enforcement(self):
        cuda = _FakeCUDA(allocated_mib=8500.0, reserved_mib=8600.0)
        guard = LocalGPUGuard(
            LocalGPUConfig(max_vram_mib=8192, min_sample_interval_seconds=0),
            probe=lambda _: _snap(temp_c=60.0),
            torch_module=SimpleNamespace(cuda=cuda),
        )
        with self.assertRaises(LocalGPUMemoryError):
            guard.check(force=True)

    def test_thermal_soft_throttle_and_pause_resume(self):
        cuda = _FakeCUDA(allocated_mib=4200.0, reserved_mib=4600.0)
        temps = iter([81.0, 86.0, 82.0, 77.0])
        now = [100.0]
        sleeps = []

        def fake_sleep(sec):
            sleeps.append(sec)
            now[0] += sec

        guard = LocalGPUGuard(
            LocalGPUConfig(
                soft_temp_c=80,
                soft_sleep_seconds=1.5,
                pause_temp_c=85,
                resume_temp_c=78,
                abort_temp_c=92,
                cooldown_poll_seconds=3.0,
                max_cooldown_seconds=30.0,
                min_sample_interval_seconds=0,
            ),
            probe=lambda _: _snap(temp_c=next(temps)),
            sleep=fake_sleep,
            clock=lambda: now[0],
            torch_module=SimpleNamespace(cuda=cuda),
        )
        guard.check(force=True)
        self.assertEqual(guard.soft_throttles, 1)
        self.assertEqual(sleeps, [1.5])

        snap = guard.check(force=True)
        self.assertEqual(snap.temp_c, 77.0)
        self.assertEqual(guard.thermal_pauses, 1)
        self.assertEqual(cuda.empty_cache_calls, 1)
        self.assertEqual(sleeps, [1.5, 3.0, 3.0])
        summary = guard.summary()
        self.assertEqual(summary["peak_temp_c"], 86.0)
        self.assertGreaterEqual(summary["total_cooldown_seconds"], 6.0)

    def test_thermal_abort_immediate_and_timeout(self):
        cuda = _FakeCUDA(allocated_mib=2000.0, reserved_mib=2500.0)
        guard_hot = LocalGPUGuard(
            LocalGPUConfig(abort_temp_c=92, min_sample_interval_seconds=0),
            probe=lambda _: _snap(temp_c=93.0),
            torch_module=SimpleNamespace(cuda=cuda),
        )
        with self.assertRaises(LocalGPUThermalAbort):
            guard_hot.check(force=True)

        now = [0.0]

        def fake_sleep(sec):
            now[0] += sec

        guard_timeout = LocalGPUGuard(
            LocalGPUConfig(
                pause_temp_c=85,
                resume_temp_c=78,
                cooldown_poll_seconds=5.0,
                max_cooldown_seconds=10.0,
                min_sample_interval_seconds=0,
            ),
            probe=lambda _: _snap(temp_c=86.0),
            sleep=fake_sleep,
            clock=lambda: now[0],
            torch_module=SimpleNamespace(cuda=cuda),
        )
        with self.assertRaises(LocalGPUThermalAbort):
            guard_timeout.check(force=True)
