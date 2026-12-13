"""One registered, budgeted PF1 engineering/training/evaluation job."""
from pathlib import Path
import json,os,subprocess,sys,time,uuid
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
from ptcg_lab.pf1_local_storage import book_and_admit

def main():
    key=sys.argv[1];sp=ROOT/'research/autonomy/state.json';lp=ROOT/'research/autonomy/latest-continuation.json';s=read_json(sp);h=s['forward_phases']['PF1'];cfg=h['jobs'][key];s,policy=book_and_admit(ROOT,cfg['expected_growth_bytes']);h=s['forward_phases']['PF1']
    seconds=cfg['ticket_seconds'];role=cfg['role'];kind='cpu' if role=='evaluation' else 'gpu';cap=1800 if role=='engineering' else 21600 if role=='evaluation' else 28800
    assert s['controller_thread_id']==h['controller_thread_id']=='00000000-0000-0000-0000-30dcab3ff823' and not s['active_run_id'] and not s['active_job'];assert 60<=seconds<=cap
    for ref in (h['authority'],h['protocol'],h['feature_schema']):assert sha256(ROOT/ref['path'])==ref['sha256']
    field='GPU' if kind=='gpu' else 'CPU';assert h[field+'_seconds_charged']+seconds<=h[field+'_hours_max']*3600 and s['budget_used'][kind+'_job_wall_hours']+seconds/3600<=policy['budget'][kind+'_job_wall_hours_max']-(8 if kind=='gpu' else 12)
    assert len(h[role+'_run_ids'])<h['raw_limits'][role]
    if role=='training':assert h['scientific_training_admitted'] and s['budget_used']['executed_research_experiments']<policy['budget']['executed_research_experiments_max']-6
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_pf1-'+key+'_'+uuid.uuid4().hex[:6];run=ROOT/'runs'/rid;run.mkdir();began=time.monotonic();lock=ROOT/'research/autonomy/job.lock';identity={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':kind,'limit_seconds':seconds,'job_kind':'PF1_'+key}
    with lock.open('x') as f:json.dump(identity,f)
    atomic_json(run/'config.json',{'at':utcnow(),'phase':'PF1','role':role,'key':key,'authority':h['authority'],'operation_config':cfg});h[role+'_run_ids'].append(rid)
    if role!='engineering':s['budget_used']['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
    s.update(active_run_id=rid,active_job=identity,updated_at=utcnow());atomic_json(sp,s);latest=read_json(lp);latest.update(at=utcnow(),PF1=h,active_run_id=rid,active_job_identity=identity,active_cost_not_finalized=True);atomic_json(lp,latest)
    owner=KillOnCloseJob();child=None;code=None
    try:
        env=dict(os.environ,PTCG_PF1_RUN=rid,PTCG_PB2_DEADLINE=str(time.time()+seconds-15),PYTHONDONTWRITEBYTECODE='1')
        with (run/'stdout.log').open('wb') as out,(run/'stderr.log').open('wb') as err:
            child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-u','-B',str(ROOT/'scripts/pf1_hdd4.py'),'--run',rid],cwd=ROOT,env=env,stdout=out,stderr=err);owner.assign(child.pid);atomic_json(run/'process.json',{'child_pid':child.pid,'created':psutil.Process(child.pid).create_time()});print(json.dumps(identity),flush=True)
            code=child.wait(timeout=max(1,seconds-(time.monotonic()-began)))
    finally:
        owner.close()
        if child and child.poll() is None:child.wait(timeout=10)
        wall=time.monotonic()-began;p=read_json(run/'progress.json') if (run/'progress.json').exists() else {};m=p.get('metrics',p.get('progress',{}));wait=m.get('verified_shared_wait_seconds_this_raw',0);assert 0<=wait<=wall;net=wall-wait
        atomic_json(run/'attempts.json',[{'attempt':1,'seconds':wall,'verified_shared_wait_seconds':wait,'counted_execution_seconds':net,'exit_code':code,'result':'completed' if code==0 else 'failed','all_original_failed_costs_retained':True}]);s=read_json(sp);h=s['forward_phases']['PF1'];assert s['active_run_id']==rid;h[field+'_seconds_charged']+=net;s['budget_used'][kind+'_job_wall_hours']+=net/3600;h['last_'+role+'_run_id']=rid;s.update(active_run_id=None,active_job=None,updated_at=utcnow());atomic_json(sp,s);latest=read_json(lp);latest.update(at=utcnow(),PF1=h,active_run_id=None,active_job_identity=None,active_cost_not_finalized=False,budget_snapshot=s['budget_used']);atomic_json(lp,latest)
        if lock.exists() and read_json(lock)['run_id']==rid:lock.unlink()
        book_and_admit(ROOT)
        print(json.dumps({'run_id':rid,'result':'completed' if code==0 else 'failed','net_seconds':net,'verified_wait_seconds':wait,'exit_code':code}),flush=True)
    if code!=0:raise SystemExit(code or 1)

if __name__=='__main__':main()
