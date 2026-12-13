"""Build the ENERGY-only entry from the previously accepted PB2-D distribution."""
import ast
import hashlib
import io
import json
import tarfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STUDY = ROOT / "research/autonomy/activations/PB2-D-two-public-rules-5600-20261207"
BASE = HERE.parent / "pb2-four-model-ladder-20261114/D"
MARKER = "PB2-D-ENERGY-only-5600-20261208"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def definitions(path, names):
    source = (ROOT / path).read_text(encoding="utf-8")
    lines = source.splitlines(keepends=True)
    found = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign):
            name = node.targets[0].id
        elif isinstance(node, ast.FunctionDef):
            name = node.name
        else:
            continue
        if name in names:
            start = min([node.lineno] + [x.lineno for x in getattr(node, "decorator_list", [])])
            found[name] = "".join(lines[start - 1:node.end_lineno])
    return "\n\n".join(found[n] for n in names)


def build():
    plan = json.loads((STUDY / "PREREGISTRATION.json").read_bytes())
    assert plan["arms"]["ENERGY"] == [False, True]
    bound = {r["path"]: r["sha256"] for r in plan["runtime"]}
    for name in ("scripts/pb2_d_rule_overlay.py", "ptcg_lab/phantom_active_energy.py", "ptcg_lab/tr17_memory_agent.py"):
        assert digest((ROOT / name).read_bytes()) == bound[name]
    original = BASE / "submission.tar.gz"
    assert digest(original.read_bytes()) == json.loads((BASE / "release.json").read_bytes())["archive_sha256"]
    with tarfile.open(original) as archive:
        files = {m.name.removeprefix("./"): archive.extractfile(m).read() for m in archive if m.isfile()}
    manifest = json.loads(files["package-manifest.json"])
    for name, expected in manifest["files"].items():
        assert digest(files[name]) == expected
    assert digest(files["bundle/model.pt"]) == plan["D"]["model_sha256"]
    assert digest(files["deck.csv"]) == plan["D"]["files"]["deck.csv"]
    parts = [
        ("ptcg_lab/hs4_attack_continuity.py", ["matches", "energy_shortfall", "energy"]),
        ("ptcg_lab/phantom_reserve_energy.py", ["PHANTOM_COST", "ATTACH", "DRAGAPULT", "card_target"]),
        ("ptcg_lab/phantom_active_energy.py", ["BASIC_ENERGIES", "at_payment_root", "choose_active_energy"]),
        ("scripts/pb2_d_rule_overlay.py", ["basic_manual"]),
    ]
    rule = "from functools import lru_cache\n\n\n" + "\n\n".join(definitions(path, names) for path, names in parts)
    files["energy_rule.py"] = rule.encode()
    files["ptcg_lab/tr17_memory_agent.py"] = (ROOT / "ptcg_lab/tr17_memory_agent.py").read_bytes()
    entry = files["main.py"].decode().replace("\r\n", "\n")
    old = "    return _POLICY.choose(observation)"
    assert entry.count(old) == 1
    entry = entry.replace("import torch\n", "from energy_rule import basic_manual, choose_active_energy\nimport torch\n")
    files["main.py"] = entry.replace(old, """    base = _POLICY.choose(observation)
    if observation.get('select') and basic_manual(observation, base):
        offer = choose_active_energy(observation, base)
        if offer:
            return offer['action']
    return base""").encode()
    manifest.update(role="ENERGY", label="PB2-D + active energy only", marker=MARKER,
                    files={p: digest(v) for p, v in files.items() if p != "package-manifest.json"})
    files["package-manifest.json"] = json.dumps(manifest, indent=2).encode()
    with tarfile.open(HERE / "submission.tar.gz", "x:gz") as tar:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


if __name__ == "__main__":
    build()
