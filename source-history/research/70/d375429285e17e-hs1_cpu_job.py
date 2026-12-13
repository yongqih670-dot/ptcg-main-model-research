"""Finite HS1 CPU job with the existing project lock and append-only accounting."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time,uuid
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob


def main():
    parser=argparse.ArgumentParser();parser.add_argument('operation',choices=['label_audit']);parser.add_argument('--seconds',required=True,type=int);a=parser.parse_args()
    sp=ROOT/'research/autonomy/state.json';lp=ROOT/'research/autonomy/latest-continuation.json';state=read_json(sp);phase=state['forward_phases']['HS1'];policy=read_json(ROOT/'research/autonomy/policy.json')
    for reference in [phase['authority'],phase['protocol']]:assert sha256(ROOT/reference['path'])==reference['sha256']
    assert state['controller_thread_id']==phase['controller_thread_id']=='00000000-0000-0000-0000-30dcab3ff823'
    assert not state['active_job'] and not state['active_run_id'];assert 60<=a.seconds==phase['pilot_job_configuration']['ticket_seconds']<=3600
    assert len(phase['data_job_ids'])<phase['data_jobs_max'];used=state['budget_used']['cpu_job_wall_hours']
    assert used+a.seconds/3600<=policy['budget']['cpu_job_wall_hours_max']-12
    assert used-phase['baseline_budget_used']['cpu_job_wall_hours']+a.seconds/3600<=phase['CPU_hours_max']
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs1-'+a.operation+'_'+uuid.uuid4().hex[:6];run=ROOT/'runs'/rid;run.mkdir();began=time.monotonic();lock=ROOT/'research/autonomy/job.lock'
    identity={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','limit_seconds':a.seconds,'job_kind':'HS1_'+a.operation}
    with lock.open('x',encoding='utf-8') as stream:json.dump(identity,stream)
    script=ROOT/'scripts/hs1_label_audit_hdd4.py';atomic_json(run/'config.json',{'at':utcnow(),'phase':'HS1','operation':a.operation,'role':'data','research':False,'authority':phase['authority'],'protocol':phase['protocol'],'script_sha256':sha256(script),'wall_seconds_max':a.seconds})
    phase['data_job_ids'].append(rid);state.update(active_run_id=rid,active_job=identity,updated_at=utcnow());atomic_json(sp,state);latest=read_json(lp);latest.update(at=utcnow(),HS1=phase,active_run_id=rid,active_job_identity=identity,active_cost_not_finalized=True);atomic_json(lp,latest)
    job=KillOnCloseJob();child=None;code=None;result='failed'
    try:
        env=dict(os.environ,PTCG_HS1_RUN=rid,PTCG_PB2_DEADLINE=str(time.time()+a.seconds-15),PYTHONDONTWRITEBYTECODE='1')
        with (run/'stdout.log').open('wb') as out,(run/'stderr.log').open('wb') as err:
            child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-B',str(script),'--run',rid],cwd=ROOT,env=env,stdout=out,stderr=err);job.assign(child.pid)
            atomic_json(run/'process.json',{'child_pid':child.pid,'child_created':psutil.Process(child.pid).create_time()});print(json.dumps({'run_id':rid,'operation':a.operation,'seconds_max':a.seconds}),flush=True)
            try:code=child.wait(timeout=max(1,a.seconds-(time.monotonic()-began)))
            except subprocess.TimeoutExpired:result='hard_deadline'
            else:result='completed' if code==0 else 'failed'
    finally:
        job.close()
        if child and child.poll() is None:child.wait(timeout=10)
        elapsed=time.monotonic()-began;atomic_json(run/'attempts.json',[{'attempt':1,'seconds':elapsed,'counted_execution_seconds':elapsed,'exit_code':code,'result':result,'all_failed_costs_retained':True}])
        state=read_json(sp);phase=state['forward_phases']['HS1'];assert state['active_run_id']==rid
        state['budget_used']['cpu_job_wall_hours']+=elapsed/3600;phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600;phase['last_data_run_id']=rid
        state.update(active_run_id=None,active_job=None,updated_at=utcnow(),last_completed_action=rid+': '+result);atomic_json(sp,state);latest=read_json(lp);latest.update(at=utcnow(),HS1=phase,active_run_id=None,active_job_identity=None,active_cost_not_finalized=False,budget_snapshot=state['budget_used']);atomic_json(lp,latest)
        if lock.exists() and read_json(lock)['run_id']==rid:lock.unlink()
        print(json.dumps({'run_id':rid,'result':result,'CPU_seconds':elapsed,'exit_code':code}),flush=True)
    if code!=0:raise SystemExit(code or 1)


if __name__=='__main__':main()
