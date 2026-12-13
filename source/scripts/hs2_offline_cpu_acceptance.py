"""Tiny actual Linux CPU proof of distinct offline receipts and expiry."""
from pathlib import Path
import sys,time,uuid
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from pb2_remote_transport import render,bounded_rpc
from ptcg_lab.storage_profile import ACTIVE


def main():
    folder=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116/offline-handoff-20261117';prepared=read_json(folder/'SERVER_PREPARED.json');rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs2-offline-cpu_'+uuid.uuid4().hex[:6];run=ROOT/'runs'/rid;run.mkdir();started=time.monotonic()
    s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['HS2'];assert len(h['engineering_run_ids'])<h['raw_limits']['engineering'];h['engineering_run_ids'].append(rid);atomic_json(ROOT/'research/autonomy/state.json',s)
    atomic_json(run/'config.json',{'at':utcnow(),'phase':'HS2','role':'engineering','maximum_seconds':120,'case':'offline_server_receipt_difference','existing_heavy_training_unaffected':s['active_run_id'],'no_scientific_updates':True})
    code=render(r'''import sys,os,json,pathlib,time,types,threading,signal
import torch
sys.path.insert(0,CONTROL)
from ptcg_lab.hs2_checkpoint import Publications
from ptcg_lab.hs2_offline_receipts import durable_json,receive_server_point,install_worker,lease_value
from ptcg_lab.io import sha256
torch.set_num_threads(1);assert os.environ['CUDA_VISIBLE_DEVICES']=='' and not torch.cuda.is_initialized()
folder=pathlib.Path(WINDOW)/'cpu-difference';folder.mkdir();job=folder/'fixture';job.mkdir();out=job/'output';out.mkdir()
now=time.time();lease={'schema':'HS2_authorized_offline_window_v1','principal_thread_id':'00000000-0000-0000-0000-30dcab3ff823','window_id':'CPU_ONLY_FIXTURE','activated_unix':now-21540,'deadline_unix':now+60,'local_archive_exception_only_forward':True,'fixture_only':True}
path=folder/'FIXTURE_LEASE.json';durable_json(path,lease);binding={'path':str(path),'sha256':sha256(path)}
install_worker(types.SimpleNamespace(Publications=Publications),binding)
model=torch.nn.Linear(2,1);opt=torch.optim.AdamW(model.parameters());pub=Publications(job,out,{'CPU_fixture':True});pub.model=model;pub.opt=opt
state={'variant':'small','epoch':0,'cursor':0,'optimizer_steps':0,'training_BO3':12525,'hand_gradient_BO3':0,'value_gradient_BO3':0,'engineering_only':True}
handle={'unit':'CPU_FIXTURE','invocation_id':'CPU_FIXTURE','start_monotonic':'0'}
pub.publish(state,model,opt,force=True);a=receive_server_point(job,pub.latest,binding,handle);pub.check();assert pub.last_acked==1
again=receive_server_point(job,pub.latest,binding,handle);assert a==again
errors=[]
def manager():
 try:
  until=time.time()+10
  while pub.generation<2 and time.time()<until:time.sleep(.01)
  receive_server_point(job,pub.latest,binding,handle)
 except BaseException as exc:errors.append(str(exc))
thread=threading.Thread(target=manager);thread.start();model(torch.tensor([[1.,2.]])).sum().backward();opt.step();state.update(cursor=1,optimizer_steps=1,hand_gradient_BO3=1,value_gradient_BO3=1)
pub.publish(state,model,opt);thread.join(timeout=10);assert not thread.is_alive() and not errors and pub.last_acked==2
assert len(list((job/'prediction-server-receipts').glob('*.json')))==2 and not list((job/'prediction-acks').glob('*.json'))
clock=signal.getitimer(signal.ITIMER_REAL)[0];expired={**lease,'activated_unix':now-21601,'deadline_unix':now-1};path=folder/'EXPIRED_FIXTURE_LEASE.json';durable_json(path,expired);rejected=False
try:receive_server_point(job,pub.latest,{'path':str(path),'sha256':sha256(path)},handle)
except TimeoutError:rejected=True
assert rejected and 0<signal.getitimer(signal.ITIMER_REAL)[0]<=clock
import scripts.hs2_offline_controller
signal.setitimer(signal.ITIMER_REAL,0)
print(json.dumps({'accepted':True,'actual_Linux_CPU_only':True,'full_model_Adam_RNG_state_two_complete_server_points':True,'distinct_server_receipts_no_local_ACK_files':True,'immutable_receipt_replay_does_not_refresh_clock':True,'expired_window_refuses_receipt':True,'original800s_alarm_not_disabled_or_extended':True,'first_positive_point_forced_and_confirmed':True,'server_controller_and_frozen_post_modules_import':True,'scientific_optimizer_steps':0,'fixture_optimizer_steps':1}))
''',CONTROL=prepared['control'],WINDOW=prepared['job'])
    outer=render(r'''import subprocess,json,os,signal
signal.alarm(100)
result=subprocess.run([PYTHON,'-B','-c',CODE],env=dict(os.environ,CUDA_VISIBLE_DEVICES='',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1'),capture_output=True,text=True,timeout=75)
assert result.returncode==0,result.stderr[-4000:]
print(result.stdout)
''',PYTHON=ACTIVE+'/.venv/bin/python',CODE=code)
    passed=False
    try:
        result=bounded_rpc(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),outer,run,time.time()+120,105,False);assert result['accepted'];passed=True;atomic_json(run/'metrics.json',{'at':utcnow(),**result});atomic_json(folder/'CPU_DIFFERENCE_ACCEPTED.json',{'at':utcnow(),'run_id':rid,'metrics':{'path':(run/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(run/'metrics.json')},**result})
    finally:
        elapsed=time.monotonic()-started;atomic_json(run/'attempts.json',[{'attempt':1,'result':'completed' if passed else 'failed','seconds':elapsed,'exit_code':0 if passed else None,'cost_retained':True}]);s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['HS2'];h['CPU_seconds_charged']+=elapsed;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;atomic_json(ROOT/'research/autonomy/state.json',s);l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),HS2=h,budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',l);print({'run_id':rid,'accepted':passed,'CPU_seconds':elapsed},flush=True)


if __name__=='__main__':main()
