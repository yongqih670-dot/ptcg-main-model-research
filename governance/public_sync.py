"""Compare published package paths only. Copy one reviewed file only on explicit request."""
import argparse
import os
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "manifests/curated-files.json"
PIN = "3b215f62bd5435d75506d3850185b0dbc6b04e05b02fcdde03a33d460ec70d22"
SRC = ROOT / "src/ptcg_lab"
MODULE = re.compile(r"[a-zA-Z][a-zA-Z0-9_]*\.py")
UNSAFE = re.compile(
    r"(?i)(?:[a-z]:[\\/](?!/)|/(?:home|users|mnt|root|srv|private|var/tmp)/"
    r"|-----BEGIN [^\n]*PRIVATE[ ]KEY|gh[pousr]_[a-z0-9]{20,}|github[_]pat_|AKIA[A-Z0-9]{16}"
    r"|sk-[a-z0-9_-]{20,}|(?:password|passwd|secret|token|api[_-]?key|authorization)"
    r"""['"]?\s*[:=]\s*['"]?[^\s'"]{4,}|https?://[^/\s]+:[^/\s]+@"""
    r"|[a-z0-9_.+-]+@[a-z0-9.-]+\.[a-z]{2,}|(?:\d{1,3}\.){3}\d{1,3}"
    r"|[A-Za-z0-9+/]{128,}|\x00)"
)


ADDITIONAL = re.compile(
    r"(?i)(?:\b(?:bearer|basic)\s+[a-z0-9+/_=.-]{16,}"
    r"|(?:ssh-(?:rsa|ed25519)|ecdsa-sha2-\w+)\s+[a-z0-9+/=]{20,}"
    r"|(?:file|ssh|sftp)://|\\\\[^\\\s]+\\(?:users|share)\\"
    r"|(?:^|[\s'\"+])(?:~|%userprofile%)[/\\]|\\[u]sers\\"
    r"|\b(?:gho|ghr|ghu|ghs|ghp)_[a-z0-9]{16,}|xox[baprs]-[a-z0-9-]{16,}"
    r"|(?:client[_-]?secret|access[_-]?key|private[_-]?key|cookie)"
    r"""['"]?\s*[:=]\s*['"]?[^\s'"]{4,}"""
    r"|[\x01-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069])"
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def scan(data):
    text = data.decode("utf-8")
    if len(data) > 131072 or UNSAFE.search(text) or ADDITIONAL.search(text):
        raise ValueError("Sensitive marker, binary or oversized file")


def archive():
    data = (ROOT / MANIFEST).read_bytes()
    if digest(data) != PIN:
        raise ValueError("Original manifest changed")
    rows = json.loads(data)
    index = {r["path"]: r["sha256"] for r in rows}
    if len(index) != 6778 or len(rows) != len(index):
        raise ValueError("Wrong archive coverage")
    return index


def regular(base, name):
    path = base / name
    if not path.is_relative_to(base) or ".." in path.parts:
        raise ValueError("Invalid path")
    for part in (path, *path.parents):
        if part.is_symlink() or part.is_junction():
            raise ValueError("Linked paths are not supported")
    return path


def allowed():
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate copy approval")
        return dict(pairs)

    policy = json.loads(regular(ROOT, "governance/sync.json").read_bytes(), object_pairs_hook=unique)
    if not isinstance(policy, dict):
        raise ValueError("Expected copy allowlist")
    for name, sha in policy.items():
        if not MODULE.fullmatch(name) or not re.fullmatch("[0-9a-f]{64}", sha):
            raise ValueError("Expected exact Python filename and SHA-256")
    return policy


def compare(local=None):
    index = archive()

    def tree(prefix):
        return {p.removeprefix(prefix): sha for p, sha in index.items() if p.startswith(prefix)}

    old, new = tree("ptcg_lab/"), tree("source/ptcg_lab/")
    current = dict(new)
    for path in SRC.rglob("*.py"):
        key = path.relative_to(SRC).as_posix()
        current[key] = digest(regular(SRC, key).read_bytes())
    changed = sorted(k for k in old.keys() & new.keys() if old[k] != new[k])
    result = dict(head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                  overlap=len(old.keys() & new.keys()), divergent=changed,
                  legacy_only=sorted(old.keys() - new.keys()), december_only=len(new.keys() - old.keys()))
    if local:
        package = regular(local, "ptcg_lab")
        if not package.is_dir():
            raise ValueError("Expected a research root containing ptcg_lab")
        differences = {}
        for name, sha in sorted(current.items()):
            p = regular(package, name)
            other = digest(p.read_bytes()) if p.is_file() else None
            if other != sha:
                differences[name] = {"public": sha, "local": other}
        result.update(compared=len(current), differences=differences)
    return result


def copy_one(local, name):
    sha = allowed().get(name)
    if not sha:
        raise ValueError("Not allowlisted")
    if not MODULE.fullmatch(name):
        raise ValueError("Invalid copy path")
    local = Path(os.path.abspath(local))
    src = regular(local, "ptcg_lab/" + name)
    dest = regular(SRC, name)
    if local in ROOT.parents or ROOT in local.parents or ROOT == local:
        raise ValueError("Require separate trees")
    if not src.is_file() or src.stat().st_size > 131072:
        raise ValueError("Missing or too large")
    data = src.read_bytes()
    scan(data)
    if digest(data) != sha:
        raise ValueError("Unreviewed bytes")
    compile(data.decode("utf8"), name, "exec")
    with dest.open("xb") as out:
        out.write(data)
    return {"created": name, "sha256": sha}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", type=Path)
    parser.add_argument("--copy", metavar="APPROVED_MODULE.py")
    args = parser.parse_args()
    if args.copy and not args.local:
        parser.error("--copy needs --local")
    local = args.local.absolute() if args.local else None
    print(json.dumps(copy_one(local, args.copy) if args.copy else compare(local), indent=2))
