"""Run from an isolated public checkout, after staging the reviewed files."""
import re
import subprocess
import sys

from registry import STAGE
from public_sync import ROOT, MANIFEST, allowed, archive, regular, scan

EXTRA = {
    "PROGRESS.md", "CHANGELOG.md", MANIFEST, ".github/README.md", ".github/pull_request_template.md",
    ".github/workflows/public.yml", "CONTRIBUTING.md", "governance/sync.json",
    "experiments/registry.json", "experiments/README.md", "src/ptcg_lab/__init__.py",
}


def inspect_tree():
    from review import check_index
    check_index()
    frozen = set(archive())
    allowed()
    entries = subprocess.check_output(["git", "ls-files", "-sz"], cwd=ROOT).split(b"\0")
    tracked = set()
    for entry in entries:
        if not entry:
            continue
        meta, raw = entry.split(b"\t", 1)
        path = raw.decode("utf8")
        mode, _, stage = meta.split()
        if mode != b"100644" or stage != b"0":
            raise ValueError("Require regular non-executable tracked files")
        tracked.add(path)
        if path in frozen or path in (MANIFEST, "governance/reviewed.json"):
            continue
        if path not in EXTRA and not re.fullmatch(
            rf"(?:governance|src/ptcg_lab)/[A-Za-z][A-Za-z0-9_]*\.py|experiments/{STAGE}\.json",
            path,
        ):
            raise ValueError("File outside public allowlist")
        scan(regular(ROOT, path).read_bytes())
    if not (frozen | EXTRA) <= tracked:
        raise ValueError("Missing tracked evidence or controls")
    print(f"Archived {len(frozen)}, additional files {len(tracked - frozen)}", flush=True)


def run(script):
    subprocess.run([sys.executable, "-B", script], cwd=ROOT, check=True)


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Statistical checks require assertions")
    inspect_tree()
    run("governance/test_review.py")
    for name in ("curated", "framework_v3", "tr15_snapshot", "tr12_results",
                 "tr13_results", "tr14_tr15_results", "tr16_results"):
        run(f"tools/verify_{name}.py")
    run("governance/registry.py")
    run("governance/test_public.py")
    run("governance/test_fp.py")
