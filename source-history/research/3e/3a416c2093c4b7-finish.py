"""Check server readback against local hashes and attach append-only closure sidecars."""
import hashlib
import json
import subprocess
import time
from datetime import datetime,timezone
from pathlib import Path
from transfer import HERE,OPTS,HOST,DEST,METADATA

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def publish(p,body):
    if p.exists():
        if p.read_bytes()!=body:raise FileExistsError(p)
        return
    with p.open("xb") as f:f.write(body)
if __name__=="__main__":
    files=[HERE/n for n in METADATA]
    files.extend(sorted((HERE/"manifests").glob("*.json")))
    expected={p.relative_to(HERE).as_posix():sha(p) for p in files}
    timefile=HERE/"verification-time.txt"
    if not timefile.exists():publish(timefile,datetime.now(timezone.utc).isoformat().encode())
    program="EXPECTED_METADATA="+repr(expected)+"\nVERIFIED_TIME="+repr(timefile.read_text())+"\n"+(HERE/"verify_on_server.py").read_text(encoding="utf8")
    for attempt in range(5):
        result=subprocess.run(["ssh","-T",*OPTS,"-p","22022",HOST,"ionice","-c3","nice","-n","19","/usr/bin/python3","-B","-"],input=program.encode(),stdout=subprocess.PIPE,timeout=7200)
        if result.returncode==0:break
        if result.returncode!=255 or attempt==4:result.check_returncode()
        time.sleep(min(15*(attempt+1),60))
    readback=json.loads(result.stdout)
    summary=readback["summary"]
    assert summary["metadata_sha256"]==expected and summary["status"]=="verified_remote_readback"
    receipts=HERE/"receipts";receipts.mkdir(exist_ok=True)
    for name,r in readback["receipts"].items():
        raw=json.dumps(r,ensure_ascii=False,sort_keys=True,indent=2).encode()
        assert hashlib.sha256(raw).hexdigest()==summary["receipts"][name]
        assert r["study"]==name and r["manifest_sha256"]==expected["manifests/"+name+".json"] and r["server_root"]==DEST
        publish(receipts/(name+".json"),raw)
        publish(HERE.parents[1]/"activations"/name/"SERVER_BACKUP_RECEIPT_20261207.json",raw)
    publish(HERE/"VERIFIED.json",json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2).encode())
    print("remote verification passed",len(summary["receipts"]),"studies",summary["unique_files"],"files",summary["volumes"],"volumes")
