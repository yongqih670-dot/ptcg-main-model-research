"""Finite identity-bound stop of this known pre-PPO engineering case only."""
import datetime,json,shlex,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
case='framework-v4-20261106T172524Z-6d93ecb750'
code='''
import json,pathlib,subprocess
case="framework-v4-20261106T172524Z-6d93ecb750"
root=pathlib.Path("/srv/storage2/project_user/ptcg-hybrid-v3/engineering")/case
t=json.loads((root/"ticket.json").read_text());unit=t["unit"]
assert unit=="ptcg-framework-v4-6d93ecb750.service" and t["science_credit"]==0
def props():
 p=subprocess.run(["systemctl","--user","show",unit,"--property=MainPID,InvocationID,ControlGroup,Result,ExecMainStatus"],capture_output=True,text=True,check=True,timeout=5)
 return dict(x.split("=",1) for x in p.stdout.splitlines() if "=" in x)
before=props();assert before["MainPID"]=="3635147" and before["InvocationID"]=="df0a9e18610342f2b8ef56081ddb2c05"
work=root/"packet"/case
assert not (work/"reliable-ACK.json").exists() and not (work/"recovery-v2.json").exists()
copied=sum(p.stat().st_size for p in work.rglob("*") if p.is_file())
subprocess.run(["systemctl","--user","stop",unit],check=True,timeout=15)
after=props();assert after["MainPID"]=="0" and not after.get("ControlGroup")
report={"before":before,"after":after,"zero_optimizer_before_first_commit":True,"copied_private_bytes_preserved":copied,"reason":"pre-PPO guard subprocess per64KiB pacing call; replace with2s bounded guard, preserve original case and fees"}
(root/"precommit-stop.json").write_text(json.dumps(report,indent=2));print(json.dumps(report))
'''
cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
result=subprocess.run(cmd,capture_output=True,text=True,timeout=30)
receipt={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr}
path=ROOT/'reports'/('job-'+case)/'precommit-stop-receipt.json'
with path.open('x') as f:json.dump(receipt,f,indent=2)
print(json.dumps(receipt))
raise SystemExit(result.returncode)
