"""Identity-bound read-only snapshot of the current owned recovery job."""
from pathlib import Path
import json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
rid='20261031T111127Z_tr14-volume-segment-001_e112d1';run=ROOT/'runs'/rid
lease=read_json(run/'remote-job.json');identity=lease['identity']
code='''import json,os,subprocess
from pathlib import Path
lease=LEASE
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');job=root/'jobs'/lease['run_id']
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==lease['identity']['host_boot_id']
text=subprocess.run(['systemctl','--user','show',lease['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','MainPID','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10).stdout
unit=dict(x.split('=',1) for x in text.splitlines() if '=' in x)
assert unit['InvocationID']==lease['identity']['invocation_id'] and unit['ExecMainStartTimestampMonotonic']==lease['identity']['start_monotonic']
group=Path('/sys/fs/cgroup')/unit['ControlGroup'].lstrip('/')
members=[]
for pid in (group/'cgroup.procs').read_text().split() if group.exists() else []:
 p=Path('/proc')/pid
 try:
  args=p.joinpath('cmdline').read_bytes().decode(errors='replace').split('\\0')
  opened=[]
  for fd in (p/'fd').iterdir():
   try:
    name=os.readlink(fd)
    if name.startswith(str(root)):opened.append(name[len(str(root))+1:])
   except FileNotFoundError:pass
  members.append({'pid':int(pid),'module':args[args.index('-m')+1] if '-m' in args else args[0],'stat':p.joinpath('stat').read_text().rsplit(')',1)[1].split()[11:13],'io':p.joinpath('io').read_text().splitlines()[:2],'open_project_files':opened})
 except FileNotFoundError:pass
files={}
for name in ['payload-config.json','derived-inheritance.json','latest-exact-GPU-restore.json','complete-inherited-state-restore.json','progress.json','failure.json','resource-training-control.json','shared-capacity-CPU-changes.jsonl','recovery-v2.json']:
 f=job/name
 if f.exists():
  files[name]={'bytes':f.stat().st_size,'mtime':f.stat().st_mtime}
  if name.endswith('.json') and f.stat().st_size<65536:
   data=json.loads(f.read_text())
   if name=='payload-config.json':data={k:data.get(k) for k in ['segment_source_run_id','segment_start_actual_unique','require_exact_restored_GPU_state','sampling_device']}
   if name=='recovery-v2.json':data={k:data.get(k) for k in ['run_id','epoch','generation']}
   files[name]['data']=data
print(json.dumps({'unit':unit,'members':members,'files':files,'staged_objects':len(list((job/'objects').glob('*'))),'staged_rollouts':len(list((job/'rollouts').glob('*.pt')))}))
'''.replace('LEASE',repr(lease))
result=subprocess.run(ssh_command(read_json(run/'config.json')),input=code,text=True,capture_output=True,timeout=40)
if result.returncode:raise RuntimeError(result.stderr)
data=json.loads(result.stdout);data['at']=utcnow()
dest=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031'
atomic_json(dest/'latest-live-recovery-snapshot.json',data)
print(json.dumps(data,indent=2))
