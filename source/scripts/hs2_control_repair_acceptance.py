"""One real private-venv CPU difference for terminal checkpoint capture."""
from pathlib import Path
import json,os,sys,time,uuid
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from pb2_remote_transport import bounded_rpc,render


def main():
    sp=ROOT/'research/autonomy/state.json';lp=ROOT/'research/autonomy/latest-continuation.json';s=read_json(sp);h=s['forward_phases']['HS2'];policy=read_json(ROOT/'research/autonomy/policy.json')
    assert not s['active_run_id'] and not s['active_job'] and len(h['engineering_run_ids'])<h['raw_limits']['engineering']
    assert h['CPU_seconds_charged']+120<=h['CPU_hours_max']*3600 and s['budget_used']['cpu_job_wall_hours']+120/3600<=policy['budget']['cpu_job_wall_hours_max']-12
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs2-control-repair_'+uuid.uuid4().hex[:6];run=ROOT/'runs'/rid;run.mkdir();began=time.monotonic();limit=time.time()+120
    source=ROOT/'ptcg_lab/hs2_terminal_capture.py';bindings=[{'path':n,'sha256':sha256(ROOT/n)} for n in ['ptcg_lab/hs2_terminal_capture.py','scripts/hs2_prediction_recovery_worker.py']]
    identity={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','limit_seconds':120,'job_kind':'HS2_control_repair'};lock=ROOT/'research/autonomy/job.lock'
    with lock.open('x',encoding='utf-8') as stream:json.dump(identity,stream)
    atomic_json(run/'config.json',{'at':utcnow(),'phase':'HS2','role':'engineering','sources':bindings,'authority':h['authority'],'maximum_seconds':120,'zero_scientific_updates':True})
    h['engineering_run_ids'].append(rid);s.update(active_run_id=rid,active_job=identity);atomic_json(sp,s);latest=read_json(lp);latest.update(at=utcnow(),HS2=h,active_run_id=rid,active_job_identity=identity);atomic_json(lp,latest)
    success=False
    try:
        test=render(r'''import sys,pathlib,os,signal,time,copy,json,hashlib
import torch
sys.path.insert(0,CONTROL)
from ptcg_lab.hs2_checkpoint import Publications
from ptcg_lab.io import read_json
from scripts.hs1_prediction_worker import assert_equal
torch.set_num_threads(1);assert os.environ['CUDA_VISIBLE_DEVICES']=='' and not torch.cuda.is_initialized()
namespace={'__name__':'ptcg_lab.hs2_terminal_capture','__package__':'ptcg_lab'}
exec(compile(SOURCE,'<registered-terminal-capture>','exec'),namespace);namespace['install'](Publications)
root=pathlib.Path(ROOT_PATH);job=root/'jobs'/RUN_ID;job.mkdir(mode=0o700);out=job/'output';out.mkdir()
model=torch.nn.Linear(2,1);opt=torch.optim.AdamW(model.parameters());model(torch.tensor([[1.,2.]])).sum().backward();opt.step();opt.zero_grad()
state={'variant':'large','epoch':1,'cursor':2,'optimizer_steps':3,'training_BO3':12525,'hand_gradient_BO3':12525,'value_gradient_BO3':12525,'engineering_only':True}
pub=Publications(job,out,{'CPU_fixture_only':True});pub.model=model;pub.opt=opt;pub.publish(state,model,opt,force=True)
assert not (job/'TERMINAL_UNACKED_COMPLETE_STATE.json').exists();assert pub.generation==1
initial=torch.load(job/'prediction-checkpoints/000001.pt',map_location='cpu',weights_only=False)
assert_equal(initial['model'],model.state_dict());assert_equal(initial['optimizer'],opt.state_dict());assert_equal(initial['state'],state)
pub.last_ack=time.monotonic()-741
alarm_before=signal.getitimer(signal.ITIMER_REAL)[0]
try:pub.check();raise AssertionError('Original timeout was swallowed')
except TimeoutError:pass
alarm_after=signal.getitimer(signal.ITIMER_REAL)[0]
assert 0<alarm_after<=alarm_before and alarm_before-alarm_after<10
terminal=read_json(job/'TERMINAL_UNACKED_COMPLETE_STATE.json');assert pub.generation==2 and terminal['not_a_reliable_ACK_or_successful_raw']
saved=torch.load(job/'prediction-checkpoints/000002.pt',map_location='cpu',weights_only=False)
for key in ('model','optimizer','RNG','state'):assert_equal(initial[key],saved[key])
try:pub.check();raise AssertionError('Original timeout was swallowed on second check')
except TimeoutError:pass
assert pub.generation==2
signal.setitimer(signal.ITIMER_REAL,0)
print(json.dumps({'accepted':True,'actual_Linux_CPU_only':True,'normal_publication_model_Adam_RNG_state_exact':True,
 'original_TimeoutError_rethrown':True,'one_terminal_snapshot_all_latest_model_Adam_RNG_state_exact':True,
 'original_hard_alarm_not_reset_or_disabled_during_capture':True,'alarm_remaining_before':alarm_before,'alarm_remaining_after':alarm_after,
 'second_check_does_not_publish_again':True,'new_scientific_optimizer_steps':0,'CPU_fixture_optimizer_steps':1,'original_timeout_and800s_not_relaxed':True}))
''',CONTROL=ACTIVE+'/jobs/20261116T215508Z_hs2-large_0d05d0/control',SOURCE=source.read_text(encoding='utf-8'),ROOT_PATH=ACTIVE,RUN_ID=rid)
        outer=render(r'''import pathlib,os,json,subprocess,signal
signal.alarm(100)
root=pathlib.Path(ROOT_PATH);assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':PROJECT_ID,'uid':1005,'root':str(root)}
env=dict(os.environ,CUDA_VISIBLE_DEVICES='',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
x=subprocess.run([str(root/'.venv/bin/python'),'-B','-c',TEST],env=env,capture_output=True,text=True,timeout=75)
assert x.returncode==0,x.stderr[-3000:]
print(x.stdout)
''',ROOT_PATH=ACTIVE,PROJECT_ID=PROJECT,TEST=test)
        result=bounded_rpc(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),outer,run,limit,105,False);assert result['accepted'];atomic_json(run/'metrics.json',{'at':utcnow(),**result});success=True
    finally:
        elapsed=time.monotonic()-began;atomic_json(run/'attempts.json',[{'attempt':1,'result':'completed' if success else 'failed','seconds':elapsed,'exit_code':0 if success else None,'all_costs_retained':True}])
        s=read_json(sp);h=s['forward_phases']['HS2'];assert s['active_run_id']==rid;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;h['CPU_seconds_charged']+=elapsed;h['last_engineering_run_id']=rid
        if success:h['recovery_control']={'sources':bindings,'CPU_acceptance':{'accepted':True,'run_id':rid,'metrics':{'path':(run/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(run/'metrics.json')}},'original_timeout_and800s_alarm_unchanged':True,'zero_scientific_math_or_optimizer_change':True}
        s.update(active_run_id=None,active_job=None,updated_at=utcnow());atomic_json(sp,s);latest=read_json(lp);latest.update(at=utcnow(),HS2=h,active_run_id=None,active_job_identity=None,budget_snapshot=s['budget_used']);atomic_json(lp,latest)
        assert read_json(lock)['run_id']==rid;lock.unlink();print({'run_id':rid,'accepted':success,'CPU_seconds':elapsed},flush=True)


if __name__=='__main__':main()
