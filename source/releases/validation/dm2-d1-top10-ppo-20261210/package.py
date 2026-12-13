"""Build the selected DM2 inference package from reviewed deployment bytes."""
import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path, PurePosixPath

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
STAGE=ROOT/"research/autonomy/activations/DM2-D1-top10-ppo-20261210"
BASE=HERE.parent/"pb2-four-model-ladder-20261114/D"
LIVE=HERE.parent/"pb2-d-energy-20261208"
CAP_BYTES=int(197.7*2**20)
DECK_SHA256="888f4a92d8942b18a7d601f4cd587caf312f3a9771eda925da575fc97ad17489"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verified_member_map(path):
    files={}
    with tarfile.open(path,"r:gz") as stream:
        for m in stream:
            name=m.name.removeprefix("./")
            rel=PurePosixPath(name)
            if (not m.isfile() or rel.is_absolute() or ".." in rel.parts or name in files
                    or chr(92) in name or ":" in name):
                raise ValueError(f"Nonregular or escaped submission member: {m.name}")
            files[name]=stream.extractfile(m).read()
    manifest=json.loads(files["package-manifest.json"])
    if set(manifest["files"])!=set(files)-{"package-manifest.json"}:
        raise ValueError("Packaged manifest must index all regular files")
    for name,expected in manifest["files"].items():
        if sha(files[name])!=expected:
            raise ValueError(f"Packaged content differs from manifest: {name}")
    return files,manifest


def package_members(variant):
    if variant not in ("DM2_D1","DM2_D1_ENERGY"):
        raise ValueError("A DM2 package requires a frozen trained arm")
    state=json.loads((ROOT/"research/autonomy/state.json").read_bytes())
    arm=state["forward_phases"]["DM2"]["arms"]["D"]
    endpoint=arm["exported_endpoint"]
    if not arm["training_finished"] or arm["actual_effective_unique"]<98346:
        raise ValueError("A packaged endpoint requires the completed fixed PPO threshold")
    energy=variant=="DM2_D1_ENERGY"
    directory=LIVE if energy else BASE
    path=directory/"submission.tar.gz"
    record=json.loads((directory/("PACKAGE_PARITY.json" if energy else "release.json")).read_bytes())
    if sha(path.read_bytes())!=record["archive_sha256"]:
        raise ValueError("Reviewed packaged ancestor bytes differ")
    files,prior=verified_member_map(path)
    if (("energy_rule.py" in files)!=energy or "main.py" not in files or "deck.csv" not in files
            or "bundle/deck.csv" not in files):
        raise ValueError("Reviewed package structure differs")
    model=(ROOT/endpoint["model"]["path"]).read_bytes()
    if sha(model)!=endpoint["model"]["sha256"]:
        raise ValueError("The exact exported model changed")
    deck=(ROOT/endpoint["deck"]["path"]).read_bytes()
    if sha(deck)!=endpoint["deck"]["sha256"]:
        raise ValueError("The exact D1 deck file changed")
    actions=list(map(int,deck.decode("utf-8-sig").split()))
    if len(actions)!=60:
        raise ValueError("A Kaggle submission needs 60 exact cards")
    d=sha(json.dumps(sorted(actions),separators=(",",":")).encode())
    if d!=DECK_SHA256:
        raise ValueError("Unexpected D1 package deck")
    spec=json.loads(files["agent-spec.json"])
    spec.update(id=variant,path="bundle",model_sha256=endpoint["model"]["sha256"],exact_deck_sha256=d)
    frozen_spec=json.dumps(spec,indent=2).encode()
    files.update({"agent-spec.json":frozen_spec,"bundle/spec.json":frozen_spec,"deck.csv":deck,
                  "bundle/deck.csv":deck,"bundle/model.pt":model})
    files["bundle/PB2-scientific-provenance.json"]=json.dumps({
        "evaluation_selected_arm":variant,"D1_exact_deck_sha256":d,"DM2_model_sha256":endpoint["model"]["sha256"],
        "actual_effective_unique_D_lineage":arm["actual_effective_unique"],"stage_new_effective_unique":arm["stage_new_effective_unique"],
        "Kaggle_upload":False},indent=2).encode()
    manifest={**prior,"role":variant,"label":"Frozen DM2 D1 trained policy","marker":"DM2-D1-top10-ppo-20261210",
              "exact_deck_sha256":d,"model_sha256":endpoint["model"]["sha256"],"energy_rule_enabled":energy,
              "reviewed_base_archive_sha256":record["archive_sha256"],
              "files":{name:sha(raw) for name,raw in sorted(files.items()) if name!="package-manifest.json"}}
    files["package-manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
    return files


def freeze():
    c=json.loads((STAGE/"PANEL_C.json").read_bytes())
    selected=c["selected"]
    if c["complete_BO3"]!=400 or any(c[k] for k in ("illegal_actions","crashes","fallbacks")):
        raise ValueError("Require the frozen selected challenger and complete direct comparison")
    files=package_members(selected)
    dest=HERE/"submission.tar.gz"
    sidecar=HERE/"package-manifest.json"
    if dest.exists():
        current,_=verified_member_map(dest)
        if current!=files:
            raise ValueError("An existing DM2 archive has different contents")
    else:
        tmp=HERE/"submission.tar.gz.partial"
        with tmp.open("xb") as raw:
            with gzip.GzipFile(fileobj=raw,mode="wb",mtime=0) as zipped:
                with tarfile.open(fileobj=zipped,mode="w") as archive:
                    for name,data in sorted(files.items()):
                        item=tarfile.TarInfo(name)
                        item.size=len(data)
                        archive.addfile(item,io.BytesIO(data))
        if not 0<tmp.stat().st_size<CAP_BYTES:
            raise ValueError("Kaggle package exceeds the specified size cap")
        tmp.replace(dest)
    if not sidecar.exists():
        sidecar.write_bytes(files["package-manifest.json"])
    if sidecar.read_bytes()!=files["package-manifest.json"]:
        raise ValueError("The sidecar and submission manifests differ")
    return dest


if __name__=="__main__":
    print(freeze())
