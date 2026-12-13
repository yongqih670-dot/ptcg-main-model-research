"""Bind each study to its recorded historical source revisions and native engine."""
import hashlib
import json
import zipfile
from pathlib import Path

here=Path(__file__).resolve().parent
if (here/"volumes"/"bound-historical-sources.zip").exists():
    raise FileExistsError("This snapshot already has its historical source volume.")
root=here.parents[3]
act=root/"research/autonomy/activations"
inventory=json.loads((here/"inventory.json").read_bytes())
files={}
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":")),encoding="utf8")
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def bindings(x):
    if isinstance(x,dict):
        if isinstance(x.get("path"),str) and isinstance(x.get("sha256"),str):
            yield x["path"],x["sha256"]
        for val in x.values():yield from bindings(val)
    if isinstance(x,list):
        for val in x:yield from bindings(val)
manifest_dir=here/"manifests"
for m in manifest_dir.glob("*.json"):files.update(json.loads(m.read_bytes())["files"])
byhash={v[2]:p for p,v in files.items()}
extra=[act/"HS2-scale-prediction-20261116/perspective-20261128/frozen-runtime/ptcg_lab/hand_belief.py",*sorted((here/"historical-code").rglob("*.py"))]
engine=json.loads((act/"DH1-direct-hand-20261129/LOCAL_ENGINE_MANIFEST.json").read_bytes())
engine_paths=[]
for p,h in bindings(engine):
    f=root/p
    assert sha(f)==h
    extra.append(f);engine_paths.append(p)
package="bound-historical-sources.zip"
with zipfile.ZipFile(here/"volumes"/package,"w",zipfile.ZIP_DEFLATED) as z:
    for f in extra:
        p=f.relative_to(root).as_posix();h=sha(f)
        z.write(f,p)
        byhash[h]=p
        if p not in files:files[p]=[package,f.stat().st_size,h]
no_match=[]
for m in manifest_dir.glob("*.json"):
    j=json.loads(m.read_bytes());p=act/j["study"];trace=[]
    for src in sorted(p.glob("*.json")):
        for path,h in bindings(json.loads(src.read_bytes())):
            if path in files and files[path][2]!=h:
                other=byhash.get(h)
                trace.append(dict(record=src.name,path=path,expected=h,alternate_path=other))
                if other:j["files"][other]=files[other]
                else:no_match.append([src.as_posix(),path,h])
    for e in engine_paths:j["files"][e]=files[e]
    j["historical_hash_differences"]=trace
    save(m,j)
f=here/"volumes"/package
inventory["volumes"][package]=[f.stat().st_size,sha(f)]
inventory["unmatched_historical_hashes"]=no_match
inventory["files"]=len(files)
inventory["logical_bytes"]=sum(v[1] for v in files.values())
save(here/"inventory.json",inventory)
print("historical_missing",len(no_match),"unique_files",len(files))
