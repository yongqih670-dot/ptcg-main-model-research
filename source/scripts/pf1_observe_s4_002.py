"""Read only the exact PF1 S4 service after reported controller loss."""
from pathlib import Path
import json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import psutil
from ptcg_lab.io import read_json,atomic_json,utcnow
from pb2_remote_transport import bounded_rpc,render
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118';DEST=BASE/'S4-002-controller-recovery-20261119'

def main():
    DEST.mkdir(exist_ok=True);s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];rid='20261119T031552Z_pf1-train_S4_002_1a0e55';assert s['active_run_id']==rid
    actors=[s['active_job'],h['finite_executor'],read_json(ROOT/'runs'/rid/'process.json')]
    for actor in actors:
        pid=actor.get('pid',actor.get('child_pid'))
        try:
            proc=psutil.Process(pid);assert abs(proc.create_time()-actor['created'])>.01,'Original local actor still alive'
        except psutil.NoSuchProcess:pass
    handle=read_json(ROOT/'runs'/rid/'remote-job.json')
    code=render('''import pathlib,subprocess,json,os,hashlib,time
job=pathlib.Path(JOB);assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
def record(path):
 raw=path.read_bytes();return {'relative_path':path.relative_to(job).as_posix(),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'data':json.loads(raw)}
props=['InvocationID','ExecMainStartTimestampMonotonic','ExecMainExitTimestampMonotonic','ExecMainStartTimestamp','ExecMainExitTimestamp','ActiveState','SubState','Result','ExecMainStatus','ControlGroup','MainPID']
raw=subprocess.run(['systemctl','--user','show',HANDLE['unit']]+[v for k in props for v in ['-p',k]],capture_output=True,text=True,check=True,timeout=12).stdout
p=dict(line.split('=',1) for line in raw.splitlines() if '=' in line)
assert p['InvocationID']==HANDLE['invocation_id'] and p['ExecMainStartTimestampMonotonic']==HANDLE['start_monotonic']
assert p['ActiveState'] in ('failed','inactive') and p['MainPID']=='0' and not p['ControlGroup']
active=subprocess.run(['systemctl','--user','list-units','--state=running,activating','--no-legend','--plain'],capture_output=True,text=True,check=True,timeout=12).stdout
active=[x for x in active.splitlines() if 'ptcg-' in x];assert not active
points=[]
for path in sorted((job/'prediction-checkpoints').glob('*.zip'))[-4:]:
 import zipfile
 with zipfile.ZipFile(path) as z:desc=json.loads(z.read('descriptor.json'))
 points.append({'generation':desc['generation'],'relative_path':path.relative_to(job).as_posix(),'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'descriptor':desc})
output=job/'control/research/autonomy/activations/PF1-prediction-input-20261118/train-S4'
files={str(x.relative_to(job)):record(x) for x in list(job.glob('*clock*.json'))+list(job.glob('*wait*.json'))+list(output.glob('*timeline*.json'))}
files['progress']=record(job/'progress.json')
manifest=record(output/'ROLLOUT_MANIFEST.json');manifest.pop('data')
logs={name:(job/name).read_text(errors='replace')[-20000:] for name in ['stdout.log','stderr.log'] if (job/name).exists()}
acks=[]
for folder in [job/'prediction-acks',job/'checkpoint-acks']:
 if folder.exists():
  for path in sorted(folder.glob('*.json'))[-5:]:acks.append(record(path))
print(json.dumps({'server_UTC_unix':time.time(),'identity':p,'empty_cgroup':True,'no_active_project_service':True,'active_project_services':active,'recent_complete_points':points,'manifest':manifest,'files':files,'logs':logs,'last_actual_ACKs':acks,'job_file_names':[x.name for x in job.iterdir()]}))
''',JOB='/srv/storage4/project_user/ptcg-hybrid-v3/jobs/'+rid,HANDLE=handle)
    config={**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True}
    obs=bounded_rpc(config,code,DEST,time.time()+300,65,True);path=DEST/'ACTUAL_TERMINAL_SOURCE_OBSERVATION.json';assert not path.exists();atomic_json(path,{'at':utcnow(),'run_id':rid,'original_local_actors_absent':actors,**obs})
    print(json.dumps({'identity':obs['identity'],'points':[{k:v for k,v in r['descriptor'].items() if k!='binding'} for r in obs['recent_complete_points']],'files':{k:({q:v for q,v in x['data'].items() if q not in ('rollout_objects','checkpoint_bundle','source_hashes')} if isinstance(x['data'],dict) else 'list') for k,x in obs['files'].items()},'logs':obs['logs'],'job_file_names':obs['job_file_names']},ensure_ascii=False))
if __name__=='__main__':main()
