"""Check tracked bytes and, in CI, every incoming revision. No network or writes."""
import argparse
import hashlib
import json
import re
import subprocess

from public_sync import ROOT, MANIFEST, archive, digest, regular, scan

REVIEWED = "governance/reviewed.json"
BATCHES = {"core", "evidence", "modules", "variants"}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Repeated review key")
    return dict(pairs)


def approvals(data):
    scan(data)
    groups = json.loads(data, object_pairs_hook=unique)
    if not isinstance(groups, dict) or set(groups) != BATCHES:
        raise ValueError("Unexpected review groups")
    seen = set()
    for records in groups.values():
        if not isinstance(records, dict):
            raise ValueError("Expected path map")
        for path, values in records.items():
            if (not path or path in seen or path == REVIEWED or not isinstance(values, list)
                    or not values or not all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)
                                             for v in values)):
                raise ValueError("Invalid path or SHA-256 approval")
            seen.add(path)
    return groups


def active(groups, tracked):
    result = {}
    for name, group in groups.items():
        # The independent batches may arrive in any order, but never partially.
        if name == "core" or tracked.intersection(group):
            result.update(group)
    if set(result) != tracked:
        raise ValueError("Unreviewed or missing public files")
    return result


def inspect_blob(path, data, approved):
    scan(data)
    if digest(data) not in approved.get(path, []):
        raise ValueError("Unreviewed content in " + path)
    if path.endswith(".py"):
        compile(data, path, "exec")


def check_index():
    frozen = archive()
    entries = {}
    for item in git("ls-files", "-sz").split(b"\0"):
        if not item:
            continue
        meta, raw = item.split(b"\t", 1)
        mode, oid, stage = meta.split()
        if mode != b"100644" or stage != b"0":
            raise ValueError("Unexpected mode or merge stage")
        entries[raw.decode()] = oid
    if not set(frozen).union({MANIFEST, REVIEWED}) <= set(entries):
        raise ValueError("Missing archive or review file")
    groups = approvals(regular(ROOT, REVIEWED).read_bytes())
    approved = active(groups, set(entries) - set(frozen) - {MANIFEST, REVIEWED})
    for path, oid in entries.items():
        data = regular(ROOT, path).read_bytes()
        # Do not trust index stat caching, line conversion or a clean filter.
        header = b"blob %d\0" % len(data)
        if hashlib.sha1(header + data).hexdigest().encode() != oid:
            raise ValueError("Disk/index mismatch in " + path)
        if path in frozen:
            if digest(data) != frozen[path]:
                raise ValueError("Frozen byte mismatch")
        elif path not in (MANIFEST, REVIEWED):
            inspect_blob(path, data, approved)
    return approved


def check_history(base, head):
    if not all(re.fullmatch("[0-9a-f]{40}", oid) for oid in (base, head)):
        raise ValueError("Expected two complete commit IDs")
    approved = check_index()
    frozen = set(archive()) | {MANIFEST}
    commits = git("rev-list", head, "^" + base).decode().splitlines()
    for rev in commits:
        parent = git("rev-parse", rev + "^1").decode().strip()
        changes = git("diff-tree", "--no-commit-id", "-r", "--no-renames", "--raw",
                      "--no-abbrev", "-z", parent, rev).split(b"\0")
        for meta, raw in zip(changes[0:-1:2], changes[1::2], strict=True):
            path = raw.decode()
            _, mode, _, oid, status = meta.split()
            if path in frozen:
                raise ValueError("Frozen history changed")
            if status == b"D":
                # A removal must disappear from the current review map as well.
                if path in approved or path == REVIEWED:
                    raise ValueError("Unexpected removal")
                continue
            if mode != b"100644":
                raise ValueError("Unexpected history mode")
            data = git("cat-file", "blob", oid.decode())
            if path == REVIEWED:
                approvals(data)
            else:
                inspect_blob(path, data, approved)
    print(f"Checked {len(commits)} incoming commits")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    check_history(args.base, args.head)
