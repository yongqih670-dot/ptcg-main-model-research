"""Register one bounded HS2 GPU profile or same-model training continuation."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time,uuid
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob


def main():
    parser=argparse.ArgumentParser();parser.add_argument('variant',choices=['profile','large','small']);args=parser.parse_args()
    sp=ROOT/'research/autonomy/state.json';lp=ROOT/'research/autonomy/latest-continuation.json';s=read_json(sp);h=s['forward_phases']['HS2'];policy=read_json(ROOT/'research/autonomy/policy.json');cfg=h['model_job_configurations'][args.variant];seconds=cfg['ticket_seconds'];role='engineering' if args.variant=='profile' else 'training'
    assert s['controller_thread_id']==h['controller_thread_id']=='00000000-0000-0000-0000-30dcab3ff823'
    assert not s['active_run_id'] and not s['active_job'] and 60<=seconds<=(1800 if role=='engineering' else 28800)
    for binding in [h['authority'],h['protocol'],h['complete_data_index'],h['model_protocol']]:assert sha256(ROOT/binding['path'])==binding['sha256']
    assert len(h[role+'_run_ids'])<h['raw_limits'][role]
    assert h['GPU_seconds_charged']/3600+seconds/3600<=h['GPU_hours_max']
    assert s['budget_used']['gpu_job_wall_hours']+seconds/3600<=policy['budget']['gpu_job_wall_hours_max']-8
    if role=='training':
        assert h['predictive_training_admitted'] and not h['PPO_training_admitted']
        assert s['budget_used']['executed_research_experiments']<policy['budget']['executed_research_experiments_max']-6
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs2-'+args.variant+'_'+uuid.uuid4().hex[:6];run=ROOT/'runs'/rid;run.mkdir();lock=ROOT/'research/autonomy/job.lock';began=time.monotonic();identity={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'gpu','limit_seconds':seconds,'job_kind':'HS2_'+args.variant}
    with lock.open('x') as f:json.dump(identity,f)
    atomic_json(run/'config.json',{'at':utcnow(),'role':role,'variant':args.variant,'authority':h['authority'],'operation_config':cfg});(run/'GPU_RUNNER_SOURCE.py').write_bytes(Path(__file__).read_bytes());h[role+'_run_ids'].append(rid)
    if role=='training':s['budget_used']['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
    s.update(active_run_id=rid,active_job=identity,updated_at=utcnow());atomic_json(sp,s);latest=read_json(lp);latest.update(at=utcnow(),HS2=h,active_run_id=rid,active_job_identity=identity,active_cost_not_finalized=True);atomic_json(lp,latest)
    owner=KillOnCloseJob();child=None;code=None;result='failed'
    try:
        env=dict(os.environ,PTCG_HS2_MODEL_RUN=rid,PTCG_PB2_DEADLINE=str(time.time()+seconds-15),PYTHONDONTWRITEBYTECODE='1')
        with (run/'stdout.log').open('wb') as out,(run/'stderr.log').open('wb') as err:
            child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-B',str(ROOT/'scripts/hs2_model_hdd4.py'),'--run',rid],cwd=ROOT,env=env,stdout=out,stderr=err);owner.assign(child.pid);atomic_json(run/'process.json',{'child_pid':child.pid,'child_created':psutil.Process(child.pid).create_time()});print(json.dumps(identity),flush=True)
            try:code=child.wait(timeout=max(1,seconds-(time.monotonic()-began)))
            except subprocess.TimeoutExpired:result='hard_deadline'
            else:result='completed' if code==0 else 'failed'
    finally:
        owner.close()
        if child and child.poll() is None:child.wait(timeout=10)
        wall=time.monotonic()-began;progress=read_json(run/'progress.json') if (run/'progress.json').exists() else {};remote=progress.get('metrics',progress.get('progress',{}));wait=remote.get('verified_shared_wait_seconds_this_raw',0.);assert 0<=wait<=wall;net=wall-wait
        atomic_json(run/'attempts.json',[{'attempt':1,'seconds':wall,'verified_shared_wait_seconds':wait,'counted_execution_seconds':net,'exit_code':code,'result':result,'original_failures_and_fees_retained':True}])
        s=read_json(sp);h=s['forward_phases']['HS2'];assert s['active_run_id']==rid;s['budget_used']['gpu_job_wall_hours']+=net/3600;h['GPU_seconds_charged']+=net;h['last_'+role+'_run_id']=rid
        s.update(active_run_id=None,active_job=None,updated_at=utcnow(),last_completed_action=rid+': '+result);atomic_json(sp,s);latest=read_json(lp);latest.update(at=utcnow(),HS2=h,active_run_id=None,active_job_identity=None,active_cost_not_finalized=False,budget_snapshot=s['budget_used']);atomic_json(lp,latest)
        if lock.exists() and read_json(lock)['run_id']==rid:lock.unlink()
        print(json.dumps({'run_id':rid,'result':result,'GPU_net_seconds':net,'verified_shared_wait_seconds':wait,'exit_code':code}),flush=True)
    if code!=0:raise SystemExit(code or 1)


if __name__=='__main__':main()
