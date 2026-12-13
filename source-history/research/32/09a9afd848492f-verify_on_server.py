"""Read every server-side file and archive member before issuing immutable receipts."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import zipfile

root=Path("/srv/storage4/project_user/ptcg-hybrid-v3")
base=root/"backups/local-evaluations-20261207"
def check(p):
    assert p.resolve()==p and root in p.parents and p.stat().st_uid==os.getuid(),p
    return p
def stream_hash(f):
    h=hashlib.sha256()
    for b in iter(lambda:f.read(2**20),b""):h.update(b)
    return h.hexdigest()
def sha(p):
    with check(p).open("rb") as f:return stream_hash(f)
def read(p):return json.loads(check(p).read_bytes())
def publish(p,data):
    body=json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2).encode()
    if p.exists():
        assert check(p).read_bytes()==body
    else:
        tmp=p.with_suffix(".verify-tmp")
        with tmp.open("xb") as f:
            f.write(body);f.flush();os.fsync(f.fileno())
        os.link(tmp,p);tmp.unlink()
os.umask(0o077)
check(base)
assert read(root/".ptcg-owner.json")==dict(root=str(root),uid=os.getuid(),project_id="00000000-0000-0000-0000-4000ec5b6d9f")
for name,h in EXPECTED_METADATA.items():assert sha(base/name)==h,name
index=read(base/"inventory.json")
upstream=read(base/"remote_official_inputs.json")["volumes"]
all_files={}
studies={}
for name in index["studies"]:
    data=read(base/"manifests"/(name+".json"))
    assert data["study"]==name
    for p,v in data["files"].items():
        assert not Path(p).is_absolute() and ".." not in Path(p).parts
        assert p not in all_files or all_files[p]==v
        all_files[p]=v
    studies[name]=data
covered=set()
for name,(size,h) in sorted(index["volumes"].items()):
    p=check(Path(upstream[name]) if name in upstream else base/"volumes"/name)
    assert p.stat().st_size==size and sha(p)==h,name
    if name in upstream:
        for member,(volume,member_size,member_hash) in all_files.items():
            if volume==name:
                assert (member_size,member_hash)==(size,h)
                covered.add(member)
        continue
    with zipfile.ZipFile(p) as z:
        assert len(z.namelist())==len(set(z.namelist()))
        for info in z.infolist():
            v=all_files.get(info.filename)
            assert v and v[1]==info.file_size,info.filename
            with z.open(info) as f:assert stream_hash(f)==v[2],info.filename
            if name==v[0]:covered.add(info.filename)
assert covered==set(all_files)
receipts=base/"receipts";receipts.mkdir(exist_ok=True);check(receipts)
for name,data in studies.items():
    manifest="manifests/"+name+".json"
    publish(receipts/(name+".json"),dict(study=name,status="verified_remote_readback",
            verified_utc=VERIFIED_TIME,server_root=str(base),manifest=str(base/manifest),
            manifest_sha256=EXPECTED_METADATA[manifest],files_verified=len(data["files"]),
            bytes_verified=sum(v[1] for v in data["files"].values()),
            required_volumes=sorted({v[0] for v in data["files"].values()}),
            method="SHA-256 of every volume, referenced upstream file and decompressed archive member",
            restore_script=str(base/"restore_study.py"),upstream_locations=str(base/"remote_official_inputs.json")))
publish(base/"VERIFIED.json",dict(status="verified_remote_readback",verified_utc=VERIFIED_TIME,
        metadata_sha256=EXPECTED_METADATA,unique_files=len(covered),
        receipts={n:sha(receipts/(n+".json")) for n in studies},volumes=len(index["volumes"])))
print(json.dumps({"summary":read(base/"VERIFIED.json"),"receipts":{n:read(receipts/(n+".json")) for n in studies}}))
