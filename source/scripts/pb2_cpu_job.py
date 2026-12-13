"""One finite PB2 CPU operation using the existing shared job lock."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time,uuid
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob

def main():
    p=argparse.ArgumentParser();p.add_argument('operation',choices=['support','compile','native','capacity','capacity_lossless','migrate_hdd4','hdd4_accept','hdd4_release','native_hdd4','main_origins','native_collect','ppo_collect','final_native','final_analysis','offline_download','offline_audit','offline_teacher','final_native_collect','package_isolation','baseline_repair','baseline_analysis']);p.add_argument('--seconds',type=int,default=1800);a=p.parse_args()
    if not 30<=a.seconds<=(21600 if a.operation in ('final_native_collect','migrate_hdd4','final_native','offline_download','offline_audit','offline_teacher') else 3600 if a.operation=='baseline_repair' else 1800):raise ValueError('Finite CPU operation required')
    if a.operation=='migrate_hdd4' and not (ROOT/'research/autonomy/authorizations/PB2-HDD4-migration-20261112.json').exists():raise ValueError('Explicit HDD4 migration authority required')
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2'];policy=read_json(ROOT/'research/autonomy/policy.json')
    if a.operation in ('baseline_repair','baseline_analysis'):
        for binding in [ph['baseline_repair']['authority'],ph['baseline_repair']['protocol']]:assert sha256(ROOT/binding['path'])==binding['sha256']
    if a.operation=='final_native_collect':
        authority=ph['final_native_archive_return_authority'];assert sha256(ROOT/authority['path'])==authority['sha256']
        grant=read_json(ROOT/authority['path']);assert a.seconds<=grant['new_data_return_job_seconds_max']==ph['final_native_collect_seconds_max']
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Collect current original job first')
    if s['controller_thread_id']!=ph['controller_thread_id']:raise ValueError('Sole controller changed')
    evaluation=a.operation in ('native','hdd4_accept','native_hdd4','final_native','offline_audit','offline_teacher','baseline_repair')
    engineering=a.operation=='package_isolation'
    if evaluation:
        if len(ph['evaluation_run_ids'])>=ph['raw_limits']['evaluation']:raise ValueError('Apply prospective evaluation quota before a new operation')
        if s['budget_used']['executed_research_experiments']>=policy['budget']['executed_research_experiments_max']-6:raise ValueError('Final six research raws remain protected')
    elif engineering:
        if len(ph['engineering_run_ids'])>=ph['raw_limits']['engineering']:raise ValueError('Apply prospective engineering quota before a new operation')
    elif len(ph['data_job_ids'])>=ph['data_jobs_max']:raise ValueError('Apply measured prospective quota before a new operation')
    used=s['budget_used']['cpu_job_wall_hours'];cost=a.seconds/3600
    if used+cost>policy['budget']['cpu_job_wall_hours_max']-12 or used-ph['baseline_budget_used']['cpu_job_wall_hours']+cost>ph['CPU_hours_max']:
        raise ValueError('Apply prospective budget while retaining final reserves')
    runid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_pb2-'+a.operation+'_'+uuid.uuid4().hex[:6]
    run=ROOT/'runs'/runid;run.mkdir();lock=ROOT/'research/autonomy/job.lock';began=time.monotonic()
    identity={'run_id':runid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','limit_seconds':a.seconds,'job_kind':'PB2_'+a.operation}
    with lock.open('x',encoding='utf-8') as stream:json.dump(identity,stream)
    script=ROOT/'scripts'/{'support':'pb2_build_support.py','compile':'pb2_compile_opponents.py','native':'pb2_native_coverage.py','capacity':'pb2_archive_capacity.py','capacity_lossless':'pb2_lossless_server_capacity.py','migrate_hdd4':'pb2_hdd4_migration.py','hdd4_accept':'pb2_hdd4_environment_acceptance.py','hdd4_release':'pb2_hdd4_release_source.py','native_hdd4':'pb2_native_hdd4.py','main_origins':'pb2_hdd4_main_origins.py','native_collect':'pb2_native_hdd4_collect.py','ppo_collect':'pb2_collect_completed_PPO.py','final_native':'pb2_final_native_hdd4.py','final_analysis':'pb2_final_analysis_hdd4.py','offline_download':'pb2_offline_download.py','offline_audit':'pb2_offline_hdd4.py','offline_teacher':'pb2_offline_hdd4.py','final_native_collect':'pb2_final_native_collect.py','package_isolation':'pb2_package_isolation_hdd4.py','baseline_repair':'pb2_baseline_repair_hdd4.py','baseline_analysis':'pb2_baseline_analysis_hdd4.py'}[a.operation]
    command=[str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-B',str(script),'--run',runid]
    atomic_json(run/'config.json',{'at':utcnow(),'forward_phase':'PB2','operation':a.operation,
        'raw_role':'evaluation' if evaluation else 'engineering' if engineering else 'data','research':evaluation,
        'script':{'path':script.relative_to(ROOT).as_posix(),'sha256':sha256(script)},'authority':ph['authority'],'wall_seconds_max':a.seconds})
    if evaluation:
        ph['evaluation_run_ids'].append(runid);ph.setdefault('role_run_ids',{}).setdefault('evaluation',[]).append(runid)
        s['budget_used']['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
    elif engineering:ph['engineering_run_ids'].append(runid)
    else:ph['data_job_ids'].append(runid)
    s.update(active_run_id=runid,active_job=identity,updated_at=utcnow());atomic_json(sp,s)
    lpath=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lpath);latest.update(at=utcnow(),PB2=ph,active_run_id=runid,active_job_identity=identity,active_cost_not_finalized=True);atomic_json(lpath,latest)
    child=None;code=None;result='failed';job=KillOnCloseJob()
    try:
        env=dict(os.environ,PTCG_PB2_DEADLINE=str(time.time()+a.seconds-15),PTCG_PB2_RUN=runid,PYTHONDONTWRITEBYTECODE='1')
        with (run/'stdout.log').open('wb') as out,(run/'stderr.log').open('wb') as err:
            child=subprocess.Popen(command,cwd=ROOT,env=env,stdout=out,stderr=err);job.assign(child.pid)
            atomic_json(run/'process.json',{'child_pid':child.pid,'child_created':psutil.Process(child.pid).create_time(),'argv':command})
            print(json.dumps({'run_id':runid,'operation':a.operation,'seconds_max':a.seconds}),flush=True)
            try:code=child.wait(timeout=max(1,a.seconds-(time.monotonic()-began)))
            except subprocess.TimeoutExpired:result='hard_deadline'
            else:result='completed' if code==0 else 'failed'
    finally:
        job.close()
        if child is not None and child.poll() is None:child.wait(timeout=10)
        elapsed=time.monotonic()-began
        atomic_json(run/'attempts.json',[{'attempt':1,'seconds':elapsed,'counted_execution_seconds':elapsed,'exit_code':code,'result':result,'failed_costs_retained':True}])
        s=read_json(sp);ph=s['forward_phases']['PB2']
        if s.get('active_run_id')!=runid:raise RuntimeError('Original job identity changed during accounting')
        if a.operation=='offline_download' and (run/'download-accounting.json').exists():
            ledger=read_json(run/'download-accounting.json');charged=ledger['raw_bytes_charged']
            s['budget_used']['raw_replay_download_gib']+=charged/2**30
            atomic_json(run/'RAW_DOWNLOAD_CHARGE_APPLIED.json',{'at':utcnow(),'raw_bytes_charged':charged,
                'source_ledger_sha256':sha256(run/'download-accounting.json'),'original_failed_and_started_attempts_retained':True})
        s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
        ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
        ph['last_evaluation_run_id' if evaluation else 'last_engineering_run_id' if engineering else 'last_data_run_id']=runid;s.update(active_run_id=None,active_job=None,updated_at=utcnow(),last_completed_action=runid+': '+result)
        atomic_json(sp,s);latest=read_json(lpath);latest.update(at=utcnow(),PB2=ph,budget_snapshot=s['budget_used'],active_run_id=None,active_job_identity=None,active_cost_not_finalized=False);atomic_json(lpath,latest)
        if lock.exists() and read_json(lock)['run_id']==runid:lock.unlink()
        print(json.dumps({'run_id':runid,'result':result,'CPU_seconds':elapsed,'exit_code':code}),flush=True)
    if code!=0:raise SystemExit(code or 1)

if __name__=='__main__':main()
