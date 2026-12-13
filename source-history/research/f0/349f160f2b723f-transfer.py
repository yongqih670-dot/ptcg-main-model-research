"""Upload only this approved backup to the verified private HDD4 root."""
from pathlib import Path
import json
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT="/srv/storage4/project_user/ptcg-hybrid-v3"
DEST=ROOT+"/backups/local-evaluations-20261207"
HOST="project_user@192.0.2.1"
METADATA=("inventory.json","remote_official_inputs.json","restore_study.py","verify_on_server.py","README.md","LOCAL_RESTORE_DRILL.json")
OPTS=["-i",str(Path.home()/".ssh/project_key"),"-o","IdentitiesOnly=yes","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=12","-o","ServerAliveInterval=20","-o","ServerAliveCountMax=3"]
INIT="""
import json,os,shutil,stat
from pathlib import Path
os.umask(0o077)
root=Path('/srv/storage4/project_user/ptcg-hybrid-v3')
uid=os.getuid()
def owner(p):
    assert p.resolve()==p and p.stat().st_uid==uid and not p.stat().st_mode&0o077
owner(root)
assert json.loads((root/'.ptcg-owner.json').read_text())==dict(root=str(root),uid=uid,project_id='00000000-0000-0000-0000-4000ec5b6d9f')
profile=json.loads((root/'.ptcg-storage.json').read_text())
used=0
for r in [root,*map(Path,profile['retained_roots'])]:
    owner(r)
    for loc,ds,fs in os.walk(r,followlinks=False):
        for n in ds+fs:
            try:s=os.lstat(os.path.join(loc,n))
            except FileNotFoundError:continue
            if not stat.S_ISDIR(s.st_mode):used+=s.st_size
dest=root/'backups'/'local-evaluations-20261207'
existing=0
if dest.exists():
    owner(dest);existing=sum(f.stat().st_size for f in dest.rglob('*') if f.is_file() and not f.is_symlink())
growth=max(0,EXPECTED-existing)+32*2**20
assert used+growth<=496*2**30 and shutil.disk_usage(root).free-growth>=20*2**30
for d in [dest.parent,dest,dest/'volumes',dest/'manifests']:
    d.mkdir(mode=0o700,exist_ok=True);owner(d)
assert not (dest/'VERIFIED.json').exists()
print(json.dumps({f.relative_to(dest).as_posix():f.stat().st_size for f in dest.rglob('*') if f.is_file() and not f.is_symlink()}))
"""

def main():
    mode=sys.argv[1]
    inventory=json.loads((HERE/"inventory.json").read_bytes())
    if mode=="volumes":
        files=sorted((HERE/"volumes").glob("*.zip"))
    elif mode=="metadata":
        files=[HERE/n for n in METADATA]+sorted((HERE/"manifests").glob("*.json"))
    else:raise ValueError(mode)
    expected=sum(s for n,(s,h) in inventory["volumes"].items() if (HERE/"volumes"/n).is_file())+16*2**20
    for attempt in range(5):
        try:
            p=subprocess.run(["ssh","-T",*OPTS,"-p","22022",HOST,"/usr/bin/python3","-B","-"],input=INIT.replace("EXPECTED",str(expected)).encode(),stdout=subprocess.PIPE,timeout=200,check=True)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as error:
            if isinstance(error,subprocess.CalledProcessError) and error.returncode!=255:
                raise
            if attempt==4:raise
            time.sleep(min(15*(attempt+1),60))
            continue
        existing=json.loads(p.stdout)
        commands=[]
        for f in files:
            rel=f.relative_to(HERE).as_posix()
            if existing.get(rel)==f.stat().st_size:continue
            if rel in existing and existing[rel]>f.stat().st_size:raise RuntimeError(rel)
            op="reput" if existing.get(rel,0)>0 else "put"
            commands.append(f'{op} "{f.as_posix()}" "{DEST}/{rel}"')
        if not commands:return
        res=subprocess.run(["sftp",*OPTS,"-P","22022","-B","65536","-R","32","-b","-",HOST],input=("\n".join(commands)+"\n").encode())
        if res.returncode==0:return
        time.sleep(min(15*(attempt+1),60))
    raise RuntimeError("SFTP did not complete, partial files are resumable")

if __name__=="__main__":main()
