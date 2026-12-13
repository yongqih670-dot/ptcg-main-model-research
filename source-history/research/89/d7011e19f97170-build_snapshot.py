"""Create append-only per-study manifests and content-verified recovery volumes."""
from pathlib import Path
import collections
import hashlib
import json
import os
import re
import zipfile
import shutil

ROOT = Path(__file__).resolve().parents[4]
os.chdir(ROOT)
OUT = Path(__file__).resolve().parent
if (OUT / "inventory.json").exists():
    raise FileExistsError("This snapshot already has an inventory. Use a new snapshot directory.")
ACT = Path("research/autonomy/activations")
STUDIES = sorted(p for p in ACT.iterdir() if p.name.startswith(("DH", "HS2-")) and p.name[-8:].isdigit() and p.name[-8:] >= "20261202")
S = {p.name: set() for p in STUDIES}
RUN = re.compile(r"20\d{6}T\d{6}Z_[a-zA-Z0-9_-]+?_[a-f0-9]{6}(?![a-zA-Z0-9])")
EXPECT = collections.defaultdict(set)
OTHER = collections.defaultdict(set)
ALLOWED = ("runs/", "research/", "scripts/", "ptcg_lab/", "agents/", "configs/", "data/", ".venv/Lib/site-packages/kaggle_environments/")

def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)

def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def include(s, p):
    if p.is_symlink() or not p.resolve().is_relative_to(ROOT):
        raise ValueError(str(p))
    if p.is_file():
        S[s].add(p.as_posix())
    elif p.is_dir():
        for loc, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git") and not (Path(loc)/d).is_symlink()]
            for name in files:
                f = Path(loc)/name
                if f.suffix not in (".pyc",".pyo") and not f.is_symlink():
                    S[s].add(f.as_posix())

def refs(v, name):
    if isinstance(v, dict):
        for k,val in v.items():
            if k == "path" and isinstance(val,str) and val.startswith(ALLOWED) and ".." not in Path(val).parts:
                p=Path(val)
                if p.exists():
                    include(name,p)
                    if p.is_file() and re.fullmatch("[0-9a-f]{64}",str(v.get("sha256",""))):
                        EXPECT[p.as_posix()].add(v["sha256"])
            elif isinstance(val,str) and val.startswith(("scripts/","ptcg_lab/")) and val.endswith(".py") and Path(val).is_file():
                include(name,Path(val))
            refs(val,name)
    elif isinstance(v,list):
        for item in v:
            refs(item,name)

run_to_studies=collections.defaultdict(set)
for p in STUDIES:
    include(p.name,p)
    for f in p.glob("*.json"):
        data=f.read_bytes()
        refs(json.loads(data),p.name)
        for run in RUN.findall(data.decode("utf-8-sig")):
            if run[:8] >= "20261202" and not "_dh1-" in run:
                run_to_studies[run].add(p.name)

unmapped=[]
for d in sorted(Path("runs").glob("202612*")):
    if not d.is_dir() or "_dh1-" in d.name or d.name.startswith("20261201"):continue
    reg=d/"REGISTRATION.json"
    raw=reg.read_text(encoding="utf-8-sig") if reg.exists() else ""
    owners={p.name for p in STUDIES if "/activations/"+p.name+"/" in raw}
    if not owners:owners=run_to_studies[d.name]
    if "PB2-D-two-public-rules-bo3-20261207" in raw:continue
    if not owners:
        unmapped.append(d.name)
    for owner in owners:include(owner,d)

# Include shared Python modules, control scripts and the native runtime explicitly.
common=set()
for folder in ("scripts","ptcg_lab"):
    for f in Path(folder).rglob("*"):
        if f.is_file() and not f.is_symlink() and f.suffix in (".py",".cpp",".hpp",".h",".c",".dll") and "__pycache__" not in f.parts:
            common.add(f.as_posix())
for f in Path(".venv/Lib/site-packages/kaggle_environments/envs/cabt/cg").glob("*.dll"):
    common.add(f.as_posix())
for s in S:S[s].update(common)
allpaths=sorted(set.union(*S.values()))
def sensitive(p):
    name=Path(p).name.lower()
    return name in {".env","id_rsa","id_ed25519"} or name.endswith((".pem",".pfx",".key")) or "download_ticket" in name
omitted=[p for p in allpaths if sensitive(p)]
for s in S:S[s].difference_update(omitted)
allpaths=[p for p in allpaths if not sensitive(p)]
assert all(Path(p).resolve().is_relative_to(ROOT) for p in allpaths)
owners=collections.defaultdict(list)
for s,paths in S.items():
    for p in paths:owners[p].append(s)
vol=collections.defaultdict(list)
upstream={}
for p in allpaths:
    if "/official-packages/" in p and Path(p).suffix==".zip":
        upstream[p]=True
    else:
        vol[owners[p][0] if len(owners[p])==1 else "shared"].append(p)
write(OUT/"plan.json",{"study_files":{s:len(ps) for s,ps in S.items()},"unassigned_runs":unmapped,"omitted_sensitive_names_count":len(omitted),"official_inputs":{p:Path(p).stat().st_size for p in upstream},"volumes_raw_bytes":{k:sum(Path(p).stat().st_size for p in ps) for k,ps in vol.items()}})
outvol=OUT/"volumes"
outvol.mkdir(exist_ok=True)
entries={}
volumes={}
for group, paths in sorted(vol.items()):
    tmp=outvol/(group+".tmp")
    with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
        for p in paths:
            h=hashlib.sha256()
            with open(p,"rb") as inp,z.open(p,"w",force_zip64=True) as out:
                while b:=inp.read(1024*1024):
                    h.update(b);out.write(b)
            entries[p]=[group+".zip",z.getinfo(p).file_size,h.hexdigest()]
    final=outvol/(group+".zip");tmp.replace(final)
    volumes[final.name]=[final.stat().st_size,digest(final)]
    print(group,len(paths),volumes[final.name][0],flush=True)
for p in sorted(upstream):
    h=digest(p); f=Path(p)
    entries[p]=[h+".zip",f.stat().st_size,h]
    volumes[h+".zip"]=[f.stat().st_size,h]
    upstream[p]=h+".zip"
byhash={v[2]:p for p,v in entries.items()}
missing=[dict(path=p,expected=h,packed=entries[p][2]) for p,expected in EXPECT.items() for h in expected if h not in byhash]
for s,ps in S.items():
    write(OUT/"manifests"/(s+".json"),{"study":s,"files":{p:entries[p] for p in sorted(ps)},"historical_hash_differences":[dict(path=p,expected=h,alternate_path=byhash.get(h)) for p in sorted(ps) for h in sorted(EXPECT.get(p,())) if h!=entries[p][2]]})
write(OUT/"inventory.json",{"studies":sorted(S),"files":len(entries),"volumes":volumes,"upstream_zip_sources":upstream,"logical_bytes":sum(x[1] for x in entries.values()),"unmatched_historical_hashes":missing,"unassigned_runs":unmapped})
