"""One HS2 CPU evaluation or necessary search difference, serial and bounded."""
from pathlib import Path
import json,os,subprocess,sys,time,uuid
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob


def main():
    operation=sys.argv[1];assert operation in ('test','search_profile','search_native')
    sp=ROOT/'research/autonomy/state.json';lp=ROOT/'research/autonomy/latest-continuation.json'
    s=read_json(sp);h=s['forward_phases']['HS2'];policy=read_json(ROOT/'research/autonomy/policy.json');cfg=h['evaluation_job_configurations'][operation];seconds=cfg['ticket_seconds']
    assert s['controller_thread_id']==h['controller_thread_id']=='00000000-0000-0000-0000-30dcab3ff823'
    assert not s['active_run_id'] and not s['active_job'] and 60<=seconds<=21600
    for key in ('authority','protocol','prediction_selection'):assert sha256(ROOT/h[key]['path'])==h[key]['sha256']
    role='engineering' if operation=='search_profile' else 'evaluation';collection=role+'_run_ids'
    assert len(h[collection])<h['raw_limits'][role]
    assert s['budget_used']['cpu_job_wall_hours']+seconds/3600<=policy['budget']['cpu_job_wall_hours_max']-12
    assert h['CPU_seconds_charged']/3600+seconds/3600<=h['CPU_hours_max']
    if operation!='test':
        assert read_json(ROOT/h['prediction_test_result']['path'])['prediction_admission_passed']
        if operation=='search_native':assert h['search_actual_acceptance']
    if role=='evaluation':assert s['budget_used']['executed_research_experiments']<policy['budget']['executed_research_experiments_max']-6
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs2-'+operation+'_'+uuid.uuid4().hex[:6]
    run=ROOT/'runs'/rid;run.mkdir();began=time.monotonic();lock=ROOT/'research/autonomy/job.lock'
    identity={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','limit_seconds':seconds,'job_kind':'HS2_'+operation}
    with lock.open('x',encoding='utf-8') as stream:json.dump(identity,stream)
    atomic_json(run/'config.json',{'at':utcnow(),'phase':'HS2','operation':operation,'role':role,'authority':h['authority'],'operation_config':cfg})
    (run/'CPU_RUNNER_SOURCE.py').write_bytes(Path(__file__).read_bytes());h[collection].append(rid)
    if role=='evaluation':s['budget_used']['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
    s.update(active_run_id=rid,active_job=identity,updated_at=utcnow());atomic_json(sp,s)
    latest=read_json(lp);latest.update(at=utcnow(),HS2=h,active_run_id=rid,active_job_identity=identity,active_cost_not_finalized=True);atomic_json(lp,latest)
    owner=KillOnCloseJob();child=None;code=None;result='failed'
    try:
        env=dict(os.environ,PTCG_HS2_EVALUATION_RUN=rid,PTCG_PB2_DEADLINE=str(time.time()+seconds-15),PYTHONDONTWRITEBYTECODE='1')
        with (run/'stdout.log').open('wb') as out,(run/'stderr.log').open('wb') as err:
            child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-B',str(ROOT/'scripts/hs2_evaluation_hdd4.py'),'--run',rid],cwd=ROOT,env=env,stdout=out,stderr=err);owner.assign(child.pid)
            atomic_json(run/'process.json',{'child_pid':child.pid,'child_created':psutil.Process(child.pid).create_time()});print(json.dumps(identity),flush=True)
            try:code=child.wait(timeout=max(1,seconds-(time.monotonic()-began)))
            except subprocess.TimeoutExpired:result='hard_deadline'
            else:result='completed' if code==0 else 'failed'
    finally:
        owner.close()
        if child and child.poll() is None:child.wait(timeout=10)
        elapsed=time.monotonic()-began;atomic_json(run/'attempts.json',[{'attempt':1,'seconds':elapsed,'counted_execution_seconds':elapsed,'exit_code':code,'result':result,'all_failed_costs_retained':True}])
        s=read_json(sp);h=s['forward_phases']['HS2'];assert s['active_run_id']==rid
        s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;h['CPU_seconds_charged']+=elapsed;h['last_'+role+'_run_id']=rid
        s.update(active_run_id=None,active_job=None,updated_at=utcnow(),last_completed_action=rid+': '+result);atomic_json(sp,s)
        latest=read_json(lp);latest.update(at=utcnow(),HS2=h,active_run_id=None,active_job_identity=None,active_cost_not_finalized=False,budget_snapshot=s['budget_used']);atomic_json(lp,latest)
        if lock.exists() and read_json(lock)['run_id']==rid:lock.unlink()
        print(json.dumps({'run_id':rid,'result':result,'CPU_seconds':elapsed,'exit_code':code}),flush=True)
    if code!=0:raise SystemExit(code or 1)


if __name__=='__main__':main()
