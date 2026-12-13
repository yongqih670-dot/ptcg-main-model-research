"""Read only the current registered unit and small progress originals."""
import datetime,json,pathlib,shlex,subprocess,sys,time,uuid
R=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from round_scope import read,sha,save
CODE=r'''
import json,os,pathlib,resource,signal,subprocess,sys
signal.alarm(20);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
P=json.loads(sys.stdin.readline(65536));case=P['case'];project=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert case.startswith('framework-v16-') and '/' not in case and '..' not in case
assert project.resolve()==project and project.stat().st_uid==os.getuid()==1005
assert json.loads((project/'.ptcg-owner.json').read_text())=={'root':str(project),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
root=project/'engineering'/case
if not root.exists():print(json.dumps({'case':case,'status':'NOT_YET_CREATED','server_files_written':0}));sys.exit(0)
assert root.resolve()==root and root.stat().st_uid==os.getuid()
ticket=json.loads((root/'ticket.json').read_text());assert ticket['case']==case and ticket['manifest_sha256']==P['manifest_sha256'];assert ticket['unit']=='ptcg-framework-v16-'+case[-10:]+'.service'
q=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,InvocationID,ActiveState,Result,ExecMainStatus'],capture_output=True,text=True,timeout=5)
out={'case':case,'unit':ticket['unit'],'properties':dict(s.split('=',1) for s in q.stdout.splitlines() if '=' in s),'server_files_written':0};packet=root/'packet';work=packet/case
for name in ['recovery-v2.json','TR17-real-input-parity.json','cold-0.json','cold-1.json','full-update.json','TR17-selfplay-snapshot-audit.json','reliable-ACK.json']:
 path=work/name
 if path.exists() and not path.is_symlink() and path.stat().st_size<=2**20:
  try:
   value=json.loads(path.read_text());out[name]={k:v for k,v in value.items() if k in ['status','version','generation','model','model_state_revision','state_revision','commit_id','full_state_exact','all_RNG_exact','next_step_max_error','positive_optimizer_steps','unique_PPO_trained_decisions','real_decisions','conditional_steps','all_action_probability_max_abs','selected_logp_max_abs','value_max_abs','complete','events']}
  except (ValueError,FileNotFoundError):out[name]='IN_PROGRESS_READ_RACE_NOT_A_GPU_GATE'
cadence=work/'framework-v2-cadence.jsonl'
if cadence.exists():
 with cadence.open('rb') as stream:stream.seek(max(0,cadence.stat().st_size-65536));lines=stream.read(65536).splitlines()
 values=[]
 for line in lines:
  try:values.append(json.loads(line))
  except ValueError:pass
 out['cadence_last']=values[-1] if values else None
print(json.dumps(out))
'''
def main():
 regs=sorted((R/'reports').glob('benchmark-registration-*.json'))
 if not regs:print('No registered GPU case');return
 reg=read(regs[-1]);folder=R/'reports'/('job-'+reg['run_case']);request=folder/'REQUEST.json'
 if not request.exists():print(json.dumps({'case':reg['run_case'],'phase':'LOCAL_PREPARATION'}));return
 p=read(request);stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6];start=time.monotonic()
 try:
  cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
  result=subprocess.run(cmd,input=json.dumps({k:p[k] for k in ['case','manifest_sha256']})+'\n',capture_output=True,text=True,timeout=25);save(R/'reports'/('owned-observation-'+stamp+'.json'),{'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'case':p['case'],'read_only_code_sha256':__import__('hashlib').sha256(CODE.encode()).hexdigest(),'server_files_written':0})
  if result.returncode:raise RuntimeError('Read-only observation failed; does not change case outcome: '+result.stderr[-1000:])
  print(result.stdout)
 finally:save(R/'reports'/('preparation-owned-observation-'+stamp+'.json'),{'aggregation_id':'framework-v16-owned-observation-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-start,'method':'Actual read-only progress support wall; no GPU allocation or foreign service change','science_credit':0})
if __name__=='__main__':main()
