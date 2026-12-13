"""Read-only exact original service and full checkpoint inventory."""
from pathlib import Path
import sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,atomic_json,utcnow
from pb2_remote_transport import bounded_rpc,render
from ptcg_lab.storage_profile import ACTIVE,PROJECT


def main():
    rid=sys.argv[1];folder=ROOT/sys.argv[2];folder.mkdir(parents=True,exist_ok=True)
    handle=read_json(ROOT/'runs'/rid/'remote-job.json');job=ACTIVE+'/jobs/'+rid
    result=bounded_rpc(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),render(r'''import pathlib,os,json,subprocess,time,hashlib,zipfile,signal
signal.alarm(50)
job=pathlib.Path(JOB);root=pathlib.Path(ROOT_PATH);h=HANDLE
assert job.resolve()==job and job.parent==root/'jobs' and job.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':PROJECT_ID,'uid':1005,'root':str(root)}
names=['InvocationID','ExecMainStartTimestampMonotonic','ActiveState','SubState','Result','MainPID','ExecMainCode','ExecMainStatus','ExecMainExitTimestampMonotonic','ControlGroup','MemoryPeak','CPUUsageNSec','NRestarts']
command=['systemctl','--user','show',h['unit']]
for name in names:command+=['-p',name]
x=subprocess.run(command,capture_output=True,text=True,check=True,timeout=10);properties=dict(v.split('=',1) for v in x.stdout.splitlines() if '=' in v)
assert properties['InvocationID']==h['invocation_id'] and properties['ExecMainStartTimestampMonotonic']==h['start_monotonic']
terminal=properties['ActiveState'] in ('inactive','failed') or properties['ActiveState']=='active' and properties['SubState']=='exited'
group=properties['ControlGroup'];pids=[]
if group:
 cg=pathlib.Path('/sys/fs/cgroup')/group.lstrip('/')
 if cg.exists():pids=sorted({int(v) for f in cg.rglob('cgroup.procs') for v in f.read_text().split()})
if terminal:assert not pids and properties['MainPID']=='0'
result={'at_unix':time.time(),'monotonic':time.monotonic(),'terminal':terminal,'properties':properties,'owned_cgroup_PIDs':pids,
 'stderr_tail':(job/'stderr.log').read_text()[-5000:],'stdout_tail':(job/'stdout.log').read_text()[-2000:]}
for name in ('progress.json','metrics.json','parameters.json'):
 path=job/name
 if path.exists():
  v=json.loads(path.read_text());result[name]=v if name!='parameters.json' else {k:v.get(k) for k in ['deadline_unix','work_deadline_unix','gpu_uuid','job_seconds_max']}
points=[]
for path in sorted((job/'prediction-checkpoints').glob('*.zip')):
 with zipfile.ZipFile(path) as archive:descriptor=json.loads(archive.read('descriptor.json'))
 full=path.with_suffix('.pt');ack=job/'prediction-acks'/(path.stem+'.json')
 points.append({'generation':int(path.stem),'zip_bytes':path.stat().st_size,'zip_sha256':hashlib.file_digest(path.open('rb'),'sha256').hexdigest(),
  'full_bytes':full.stat().st_size,'full_sha256':hashlib.file_digest(full.open('rb'),'sha256').hexdigest(),
  'descriptor':descriptor,'server_ack':json.loads(ack.read_text()) if ack.exists() else None})
result['checkpoint_inventory']=points
result['wait_components']=[json.loads(p.read_text()) for p in (job/'HS2-wait-counters').glob('*.json')]
result['gpu_processes']=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_memory','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout
print(json.dumps(result))
''',JOB=job,ROOT_PATH=ACTIVE,PROJECT_ID=PROJECT,HANDLE=handle),folder,time.time()+300,65,True)
    atomic_json(folder/'ORIGINAL_REMOTE_PROBE.json',{'at':utcnow(),**result})
    p=result.get('progress.json',{});inventory=result['checkpoint_inventory']
    print({'terminal':result['terminal'],'properties':result['properties'],'progress':{k:p.get(k) for k in ('at','epoch','optimizer_steps_live','optimizer_steps_durable','BO3_cursor')},
        'checkpoint_points':[(v['generation'],v['descriptor']['optimizer_steps'],bool(v['server_ack'])) for v in inventory],
        'stderr_tail':result['stderr_tail'],'verified_wait':sum(v['verified_shared_wait_seconds'] for v in result['wait_components'])},flush=True)


if __name__=='__main__':main()
