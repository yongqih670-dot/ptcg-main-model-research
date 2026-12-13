"""Transfer one closed local dispatcher to a frozen six-hour server lease."""
from pathlib import Path
import copy,datetime,json,os,psutil,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_remote_transport import render,bounded_rpc


def main():
    folder=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116/offline-handoff-20261117';prepared=read_json(folder/'SERVER_PREPARED.json');accepted=read_json(folder/'CPU_DIFFERENCE_ACCEPTED.json');assert accepted['accepted']
    sp=ROOT/'research/autonomy/state.json';pp=ROOT/'research/autonomy/policy.json';lp=ROOT/'research/autonomy/latest-continuation.json';s=read_json(sp);h=s['forward_phases']['HS2'];policy=read_json(pp)
    assert not s['active_run_id'] and not s['active_job'] and not (ROOT/'research/autonomy/job.lock').exists() and not psutil.pid_exists(47572)
    rid=h['last_training_run_id'];run=ROOT/'runs'/rid;attempt=read_json(run/'attempts.json')[0];metrics=read_json(run/'metrics.json');assert attempt['result']=='completed' and attempt['exit_code']==0 and metrics['variant']=='small'
    final=read_json(run/'prediction-recovery/latest.json');point=ROOT/final['full_state']['path'];assert sha256(point)==final['full_state']['sha256'];source=torch.load(point,map_location='cpu',weights_only=False);st=source['state']
    assert not st['engineering_only'] and st['variant']=='small' and st['optimizer_steps']==metrics['optimizer_steps'] and st['optimizer_steps']==st['epoch']*12525+st['cursor']
    assert metrics['two_complete_recovery_points_preserved'] and min(st['hand_gradient_BO3'],st['value_gradient_BO3'])>=10000
    release={'at':utcnow(),'principal_thread_id':s['controller_thread_id'],'local_finite_PID':47572,'local_finite_PID_absent':True,'local_job_lock_absent':True,
        'original_run_id':rid,'original_handle':read_json(run/'remote-job.json'),'original_attempt':attempt,'original_terminal':read_json(run/'remote-terminal.json'),
        'source_final_local_recovery':final,'source_final_optimizer_steps':st['optimizer_steps'],'source_epoch':st['epoch'],'source_cursor':st['cursor'],'local_dispatch_released':True}
    if (folder/'LOCAL_DISPATCH_RELEASED.json').exists():release=read_json(folder/'LOCAL_DISPATCH_RELEASED.json')
    else:atomic_json(folder/'LOCAL_DISPATCH_RELEASED.json',release)
    h['model_progress']['small']={'run_id':rid,'optimizer_steps':metrics['optimizer_steps'],'metrics':{'path':(run/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(run/'metrics.json')}}
    old=h['finite_prediction_sequence']
    if old:h['closed_finite_prediction_sequences'].append({**old,'result':'explicit_offline_handover_after_successful_partial_small_raw','local_release':{'path':(folder/'LOCAL_DISPATCH_RELEASED.json').relative_to(ROOT).as_posix(),'sha256':sha256(folder/'LOCAL_DISPATCH_RELEASED.json')}})
    h['finite_prediction_sequence']=None
    h['status']='prediction_training';h['offline_handover']['status']='server_activation_pending';h['offline_local_archive_pending']=False
    prep_start=datetime.datetime.fromisoformat(read_json(folder/'PREPARATION_REGISTERED.json')['at']).timestamp();prep=time.time()-prep_start
    cost=folder/'PREPARATION_ACCOUNTING.json'
    if not cost.exists():
        atomic_json(cost,{'at':utcnow(),'CPU_seconds_conservative_preparation_wall':prep,'includes_preserved_failed_preparation_attempts_and_waiting':True,'CPU_engineering_difference_separately_charged':accepted['run_id'],'no_new_scientific_updates_in_preparation':True})
        h['CPU_seconds_charged']+=prep;s['budget_used']['cpu_job_wall_hours']+=prep/3600;h['support_costs'].append({'path':cost.relative_to(ROOT).as_posix(),'sha256':sha256(cost)})
    policy['budget']['executed_research_experiments_max']=max(policy['budget']['executed_research_experiments_max'],s['budget_used']['executed_research_experiments']+6+6)
    profile=read_json(ROOT/h['prediction_storage_profile']['path']);profile={**profile,'allowed_cases':['HS2_gpu_profile','HS2_train_large','HS2_train_small','HS2_test','HS2_search_profile','HS2_search_native'],
        'offline_authority':h['offline_handover']['authority'],'scope':profile['scope']+'; prospectively authorized six-hour server-only archive window'}
    profile_path=folder/'OFFLINE_STORAGE_PROFILE.json';atomic_json(profile_path,profile);h['prediction_storage_profile']={'path':profile_path.relative_to(ROOT).as_posix(),'sha256':sha256(profile_path)}
    s.update(active_run_id=None,active_job=None);atomic_json(sp,s);atomic_json(pp,policy)
    controls=['ptcg_lab/hs2_offline_receipts.py','scripts/hs2_offline_controller.py','scripts/hs2_offline_prediction_worker.py','scripts/hs2_offline_cpu_worker.py','scripts/hs2_offline_session_anchor.py']
    edits={n:(ROOT/n).read_bytes().decode('utf-8') for n in controls};bindings=[{'path':n,'sha256':sha256(ROOT/n)} for n in controls]
    originals={'metrics':metrics,'final':final,'run_id':rid,'source_ref':final['full_state'],'output_folder':read_json(run/'config.json')['operation_config']['output_folder']}
    code=render(r'''import pathlib,json,os,time,subprocess,hashlib,shutil,signal
signal.alarm(100)
job=pathlib.Path(JOB);control=job/'control';assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
assert not (job/'LEASE.json').exists(),'Formal activation already exists; do not restart its six-hour clock'
handle=RELEASE['original_handle'];q=subprocess.run(['systemctl','--user','show',handle['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','MainPID','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10);props=dict(v.split('=',1) for v in q.stdout.splitlines() if '=' in v)
assert props['InvocationID']==handle['invocation_id'] and props['ExecMainStartTimestampMonotonic']==handle['start_monotonic'] and props['SubState']=='exited' and props['MainPID']=='0'
if props['ControlGroup']:
 cg=pathlib.Path('/sys/fs/cgroup')/props['ControlGroup'].lstrip('/');assert not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
def durable(path,value):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name(path.name+'.activation-new')
 with tmp.open('x') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
 os.replace(tmp,path);fd=os.open(str(path.parent),os.O_DIRECTORY);os.fsync(fd);os.close(fd)
manifest=json.loads((job/'INPUT_MANIFEST.json').read_text());mapping={v['path']:v for v in manifest['files']}
for name,text in EDITS.items():
 target=control/name;target.parent.mkdir(parents=True,exist_ok=True);tmp=target.with_name(target.name+'.forward-activation')
 with tmp.open('x') as f:f.write(text);f.flush();os.fsync(f.fileno())
 os.replace(tmp,target);mapping[name]={'path':name,'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
manifest['files']=list(mapping.values());durable(job/'INPUT_MANIFEST.json',manifest)
source_job=pathlib.Path(ROOT_PATH)/'jobs'/ORIGINALS['run_id'];bundle=ORIGINALS['final']['checkpoint_bundle'];pt=source_job/'prediction-checkpoints'/f"{bundle['generation']:06}.pt"
assert hashlib.file_digest(pt.open('rb'),'sha256').hexdigest()==ORIGINALS['source_ref']['sha256']
target=control/ORIGINALS['source_ref']['path'];target.parent.mkdir(parents=True,exist_ok=True)
if not target.exists():os.link(pt,target)
assert hashlib.file_digest(target.open('rb'),'sha256').hexdigest()==ORIGINALS['source_ref']['sha256']
durable(control/'runs'/ORIGINALS['run_id']/'prediction-recovery/latest.json',ORIGINALS['final']);durable(control/'runs'/ORIGINALS['run_id']/'metrics.json',ORIGINALS['metrics'])
out=source_job/'control'/ORIGINALS['output_folder']
for path in out.rglob('*'):
 if path.is_file():
  dst=control/ORIGINALS['output_folder']/path.relative_to(out);dst.parent.mkdir(parents=True,exist_ok=True)
  if not dst.exists():os.link(path,dst)
state=STATE;h=state['forward_phases']['HS2'];h['finite_prediction_sequence']=None;state.update(active_run_id=None,active_job=None)
durable(control/'research/autonomy/state.json',state);durable(control/'research/autonomy/policy.json',POLICY);durable(control/'research/autonomy/latest-continuation.json',{'at':STATE['updated_at'],'HS2':h,'budget_snapshot':state['budget_used'],'active_run_id':None})
durable(control/PROFILE_PATH,PROFILE);durable(job/'LOCAL_DISPATCH_RELEASED.json',RELEASE)
for row in BINDINGS:assert hashlib.sha256((control/row['path']).read_bytes()).hexdigest()==row['sha256']
slice_name='ptcg_hs2_offline_'+job.name.rsplit('_',1)[-1]+'.slice';controller='ptcg-hs2-offline-'+job.name.rsplit('_',1)[-1]+'.service'
subprocess.run(['systemctl','--user','start',slice_name],check=True,capture_output=True,text=True,timeout=10)
subprocess.run(['systemctl','--user','set-property','--runtime',slice_name,'CPUQuota=200%','MemoryMax=8589934592','MemorySwapMax=0'],check=True,capture_output=True,text=True,timeout=10)
now=time.time();lease={'schema':'HS2_authorized_offline_window_v1','window_id':job.name,'principal_thread_id':state['controller_thread_id'],'authority':AUTHORITY,
 'activated_unix':now,'deadline_unix':now+21600,'project_root':ROOT_PATH,'project_id':PROJECT_ID,'local_archive_exception_only_forward':True,'slice':slice_name,'controller_unit':controller,
 'offline_control_sources':BINDINGS,'local_dispatch_release':{'path':str(job/'LOCAL_DISPATCH_RELEASED.json'),'sha256':hashlib.sha256((job/'LOCAL_DISPATCH_RELEASED.json').read_bytes()).hexdigest()},
 'server_durable_two_points_800s_and_original_budgets_retained':True,'old_tickets_failures_and_science_unchanged':True}
durable(job/'LEASE.json',lease);binding={'path':str(job/'LEASE.json'),'sha256':hashlib.sha256((job/'LEASE.json').read_bytes()).hexdigest()};durable(job/'controller-parameters.json',{'offline_lease':binding})
durable(job/'anchor-parameters.json',{'lease':binding,'receipt':str(job/'ANCHOR_STARTED.json'),'released':str(job/'RELEASED.json')})
with (job/'anchor.stdout.log').open('wb') as out,(job/'anchor.stderr.log').open('wb') as err:
 anchor=subprocess.Popen([str(pathlib.Path(ROOT_PATH)/'.venv/bin/python'),'-B',str(control/'scripts/hs2_offline_session_anchor.py'),str(job/'anchor-parameters.json')],stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True,close_fds=True)
for _ in range(30):
 if (job/'ANCHOR_STARTED.json').exists():break
 if anchor.poll() is not None:raise RuntimeError((job/'anchor.stderr.log').read_text())
 time.sleep(.1)
assert (job/'ANCHOR_STARTED.json').exists()
(job/'manager-home').mkdir()
command=['systemd-run','--user','--quiet','--unit='+controller,'--slice='+slice_name,'--service-type=exec','--expand-environment=no','--remain-after-exit','--working-directory='+str(control),
 '--property=RuntimeMaxSec=21540','--property=TimeoutStopSec=45s','--property=KillMode=control-group','--property=MemoryMax=2147483648','--property=CPUQuota=20%','--property=TasksMax=128','--property=UMask=0077',
 '--property=StandardOutput=append:'+str(job/'controller.stdout.log'),'--property=StandardError=append:'+str(job/'controller.stderr.log'),'--setenv=CUDA_VISIBLE_DEVICES=',
 '--setenv=PYTHONDONTWRITEBYTECODE=1','--setenv=OMP_NUM_THREADS=1','--setenv=MKL_NUM_THREADS=1','--setenv=OPENBLAS_NUM_THREADS=1','--setenv=HOME='+str(job/'manager-home'),
 str(pathlib.Path(ROOT_PATH)/'.venv/bin/python'),'-B',str(control/'scripts/hs2_offline_controller.py'),str(job/'controller-parameters.json')]
subprocess.run(command,check=True,capture_output=True,text=True,timeout=15)
q=subprocess.run(['systemctl','--user','show',controller,'-p','InvocationID','-p','MainPID','-p','ActiveState','-p','ExecMainStartTimestampMonotonic'],capture_output=True,text=True,check=True,timeout=10);identity=dict(v.split('=',1) for v in q.stdout.splitlines() if '=' in v)
durable(job/'ACTIVATED.json',{'lease':lease,'lease_binding':binding,'controller_identity':identity,'anchor':json.loads((job/'ANCHOR_STARTED.json').read_text())})
print(json.dumps({'lease':lease,'lease_binding':binding,'controller_identity':identity,'anchor':json.loads((job/'ANCHOR_STARTED.json').read_text()),'server_state':str(control/'research/autonomy/state.json'),'window_directory':str(job)}))
''',JOB=prepared['job'],ROOT_PATH=ACTIVE,PROJECT_ID=PROJECT,RELEASE=release,ORIGINALS=originals,EDITS=edits,BINDINGS=bindings,STATE=s,POLICY=policy,PROFILE_PATH=profile_path.relative_to(ROOT).as_posix(),PROFILE=profile,AUTHORITY=h['offline_handover']['authority'])
    result=bounded_rpc(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),code,folder,time.time()+150,115,False);atomic_json(folder/'SERVER_ACTIVATED.json',{'at':utcnow(),**result})
    s=read_json(sp);h=s['forward_phases']['HS2'];h['status']='delegated_offline_window';h['offline_handover'].update(status='server_active_pending_disconnect_proof',server=result,local_dispatch_closed=True)
    s.update(active_run_id=prepared['run_id'],active_job={'execution_location':'server_delegate','window_id':prepared['run_id'],'server_controller':result['controller_identity'],'offline_lease':result['lease_binding']},updated_at=utcnow());atomic_json(sp,s)
    lock=ROOT/'research/autonomy/job.lock'
    with lock.open('x',encoding='utf-8') as f:json.dump({'run_id':prepared['run_id'],'execution_location':'server_delegate','offline_lease':result['lease_binding']},f)
    latest=read_json(lp);latest.update(at=utcnow(),HS2=h,active_run_id=s['active_run_id'],active_job_identity=s['active_job'],budget_snapshot=s['budget_used'],next_action='Server owns bounded offline execution; no local dispatch until server release and complete post-offline archive reconciliation');atomic_json(lp,latest)
    print({'activated_UTC':datetime.datetime.fromtimestamp(result['lease']['activated_unix'],datetime.timezone.utc).isoformat(),'deadline_Asia_Shanghai':datetime.datetime.fromtimestamp(result['lease']['deadline_unix'],datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'identity':result['controller_identity'],'source_steps':st['optimizer_steps'],'source_epoch':st['epoch'],'source_cursor':st['cursor']},flush=True)


if __name__=='__main__':main()
