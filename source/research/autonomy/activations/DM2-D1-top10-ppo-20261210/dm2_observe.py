"""Read one exact DM2 service invocation and print only bounded status evidence."""
import argparse
import json
import subprocess

from dm2_common import AUTONOMY, KEY, ROOT, load
from scripts.ptcg_ssh_transfer import approved_ssh_command
from ptcg_lab.pb2_server_agent import DM2_AUTH


def main(run_id):
    s=load(AUTONOMY/"state.json")
    phase=s["forward_phases"][KEY]
    if run_id not in phase["engineering_run_ids"]+phase["training_run_ids"]:
        raise ValueError("The read-only scope is limited to this chat's registered DM2 runs")
    run=ROOT/"runs"/run_id
    config=load(run/"config.json")
    lease=load(run/"remote-job.json")
    if config["PB2_authorization"]!=DM2_AUTH or lease["run_id"]!=run_id or lease["identity"]["unit"]!=lease["unit"]:
        raise ValueError("DM2 exact service identity differs")
    payload="RUN, EXPECTED_UNIT, EXPECTED_IDENTITY = "+repr((run_id,lease["unit"],lease["identity"]))+"\n"+r'''
import hashlib,json,os,signal,subprocess
from pathlib import Path
signal.alarm(22)
root=Path('/srv/storage4/project_user/ptcg-hybrid-v3')
p=root/'jobs'/RUN
assert root.resolve()==root and p.resolve()==p and p.stat().st_uid==os.getuid()==1005
identity=json.loads((p/'identity.json').read_text())
assert identity==EXPECTED_IDENTITY and identity['unit']==EXPECTED_UNIT
props=subprocess.check_output(['systemctl','--user','show',EXPECTED_UNIT,'--no-pager','-p',
 'ActiveState,SubState,MainPID,ControlGroup,Result,ExecMainStatus,InvocationID'],text=True,timeout=6)
status=dict(row.split('=',1) for row in props.splitlines() if '=' in row)
assert status['InvocationID']==identity['invocation_id']
data={}
for rel in ('progress.json','failure.json','derived-inheritance.json','latest-exact-GPU-restore.json',
 'DM2-own-deck-binding.json','PB2-real-input-parity.json','active-clock-server.json'):
 f=p/rel
 if f.is_file() and f.resolve()==f and f.stat().st_size<16384:
  raw=f.read_bytes();data[rel]={'sha256':hashlib.sha256(raw).hexdigest(),'contents':json.loads(raw)}
f=p/'resources.json'
if f.is_file() and f.resolve()==f and f.stat().st_uid==1005 and f.stat().st_size<16384:
 raw=f.read_bytes();sample=json.loads(raw)
 data['resources.json']={'sha256':hashlib.sha256(raw).hexdigest(),'at':sample['at'],'capacity':sample['capacity']}
logs={}
for rel in ('stderr.log','logs/payload.log'):
 f=p/rel
 if f.is_file() and f.resolve()==f:
  with f.open('rb') as stream:
   stream.seek(max(f.stat().st_size-2600,0))
   logs[rel]=stream.read(2600).decode('utf-8','replace')
markers=[name for name in ('checkpoint.pt','payload-config.json','checkpoint-commits/index.json',
 'recovery-v2.json','framework-v2-cold-recovery.json','engine.log') if (p/name).is_file()]
print(json.dumps({'service':status,'files':data,'logs':logs,'markers':markers}))
'''
    result=subprocess.run(approved_ssh_command(config),input=payload,text=True,encoding="utf-8",
                          capture_output=True,timeout=28,check=True)
    print(json.dumps(json.loads(result.stdout),ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--run",required=True)
    main(p.parse_args().run)
