"""The one bounded CPU delivery; never authorizes SSH, GPU or another cohort."""
import datetime,hashlib,json,os,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,value):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
def paid():return sum(read(p)['charged_seconds'] for p in (ROOT/'reports').glob('preparation-*.json'))
def guard(*,repair=True,reserve=0):
 s=read(ROOT/'TASK_REGISTER.json');elapsed=time.monotonic()-s['start_monotonic'];utc=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(s['start_UTC'])).total_seconds()
 if elapsed<0 or max(elapsed,utc)>s['wall_seconds_max']:raise TimeoutError('Fixed60min delivery deadline')
 if repair and max(elapsed,utc)>=s['repair_stop_seconds']:raise TimeoutError('Fixed50min repair stop')
 if sha(PROJECT/'research/autonomy/policy.json')!=s['policy_sha256'] or sha(PROJECT/'research/autonomy/state.json')!=s['state_sha256']:raise RuntimeError('Policy/science state changed')
 cap=s['CPU_repair_and_verification_max'] if repair else s['CPU_total_seconds_max']
 if paid()+reserve>cap:raise TimeoutError('CPU delivery cap/600s sealing reserve')
 return s
def verify_freeze():
 v=read(ROOT/'SOURCE_FREEZE.json')
 for name,digest in v['files'].items():
  if sha(ROOT/name)!=digest:raise ValueError('Frozen local source changed: '+name)
 for name,digest in v['project_dependencies'].items():
  if sha(PROJECT/name)!=digest:raise ValueError('Frozen archive dependency changed: '+name)
 return v
