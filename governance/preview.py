"""Preview research Python changes against source/ without copying or uploading."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path

from public_sync import ROOT, archive, digest, regular, scan

AREAS = ("ptcg_lab", "scripts", "tests")


def python_files(root):
    for section in AREAS:
        folder = regular(root, section)
        if not folder.is_dir():
            raise ValueError("Missing Python source directory")
        for directory, names, files in folder.walk(follow_symlinks=False,
                                                   on_error=raise_error):
            names[:] = sorted(n for n in names if n != "__pycache__")
            for name in names + files:
                item = directory / name
                if item.is_symlink() or item.is_junction():
                    raise ValueError("Linked entry in research tree")
            for name in sorted(files):
                if not name.endswith(".py"):
                    continue
                item = directory / name
                if not item.is_file():
                    raise ValueError("Expected regular file")
                yield item.relative_to(root).as_posix(), item


def raise_error(error):
    raise error


def compare(root):
    root = Path(os.path.abspath(root))
    regular(root, ".")
    if ROOT == root or root in ROOT.parents or ROOT in root.parents:
        raise ValueError("Use separate research and public roots")
    frozen = {k[7:]: v for k, v in archive().items()
              if k.startswith(tuple("source/" + part + "/" for part in AREAS)) and k.endswith(".py")}
    rows = []
    counts = Counter()
    for name, path in python_files(root):
        before = frozen.pop(name, None)
        data = path.read_bytes()
        after = digest(data)
        kind = "same" if after == before else "new" if before is None else "different"
        counts[kind] += 1
        if kind == "same":
            continue
        blocked = False
        try:
            scan(data)
        except ValueError:
            blocked = True
        rows.append(dict(path=name, path_sha256=digest(name.encode()), kind=kind,
                         baseline=before, observed=after, blocked=blocked))
    counts["missing"] = len(frozen)
    for name, sha in sorted(frozen.items()):
        rows.append(dict(path=name, path_sha256=digest(name.encode()), kind="missing",
                         baseline=sha, observed=None, blocked=True))
    return dict(counts=dict(counts), changes=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("research_root", type=Path)
    print(json.dumps(compare(parser.parse_args().research_root), indent=2))
