"""Run an explicitly requested CPU data operation through the existing single-job lock."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time,uuid
import psutil
ROOT=Path(__file__).resolve().parents[5];TASK=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True;sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0,str(Path(__file__).parent));sys.path.insert(0,str(ROOT))
from direct_replay_supplement import read,save,digest,now,idle
from ptcg_lab.processes import KillOnCloseJob

def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':digest(path)}

def artifact_bytes(*folders):
    return sum(p.stat().st_size for folder in folders for p in folder.rglob('*') if p.is_file())

def main():
    p=argparse.ArgumentParser();p.add_argument('kind',choices=['download','audit']);p.add_argument('--batch',type=int,required=True)
    p.add_argument('--seconds',type=int,default=1800);a=p.parse_args()
    if not 120<=a.seconds<=1800:raise ValueError('Original finite data-job ceiling')
    s=idle();ph=s['forward_phases']['PB1'];policy=read(ROOT/'research/autonomy/policy.json')
    if s['controller_thread_id']!='00000000-0000-0000-0000-30dcab3ff823':raise ValueError('Original sole controller changed')
    if len(ph['data_job_ids'])>=ph['data_jobs_max']:raise ValueError('Existing data job count exhausted')
    authority=read(TASK/'USER_REQUEST.json')
    if authority['supplement_target_sources']!=400 or not authority['direct_only_no_proxy_fallback']:raise ValueError('Direct data-only scope differs')
    prior_data=0.
    for rid in ph['data_job_ids']:
        for row in read(ROOT/'runs'/rid/'attempts.json'):prior_data+=row.get('counted_execution_seconds',row['seconds'])
    # Initial data scope is measured from data receipts, not all unrelated BC,
    # native-evaluation and archive-maintenance CPU hours in the phase.
    if prior_data+a.seconds+120>ph['initial_data_CPU_hours_max']*3600:raise ValueError('Unchanged6h data allocation')
    if s['budget_used']['cpu_job_wall_hours']+a.seconds/3600>policy['budget']['cpu_job_wall_hours_max']-12:raise ValueError('Project final CPU reserve')
    if s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours']+a.seconds/3600>ph['CPU_hours_max']:raise ValueError('Phase16CPUh limit')
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_pb2-data-'+a.kind+'_'+uuid.uuid4().hex[:6]
    run=ROOT/'runs'/rid;run.mkdir(exist_ok=False);started=time.monotonic();lock=ROOT/'research/autonomy/job.lock'
    bytes_before=artifact_bytes(TASK,run)
    identity={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'at':now(),
        'scope':'User-requested CPU data artifact preparation; original research controller unchanged'}
    with lock.open('x',encoding='utf-8') as f:json.dump(identity,f)
    code=None;result='failed';child=None
    try:
        # Re-read after taking the common lock; preserve every scientific field.
        s=read(ROOT/'research/autonomy/state.json');ph=s['forward_phases']['PB1']
        if s.get('active_job') or s.get('active_run_id'):raise RuntimeError('A main job appeared before exclusive data registration')
        prep=TASK/'LOCAL_PREPARATION_CPU_ACCOUNTING.json'
        if not prep.exists():
            seconds=read(TASK/'catalog/CPU_ACCOUNTING_PENDING.json')['CPU_seconds']+read(TASK/'coverage-baseline-CPU.json')['CPU_seconds']+30.
            save(prep,{'at':now(),'CPU_seconds':seconds,'GPU_seconds':0,'conservative_local_plan_and_script_preparation_seconds':30,
                'catalog_and_coverage_actual_seconds_included':True,'includes_failed_SDK_introspection_preparation':True,
                'new_raw_replay_bytes':0,'charged_once_before_first_data_job':rid})
            s['budget_used']['cpu_job_wall_hours']+=seconds/3600;ph['support_CPU_receipts'].append(ref(prep))
        source=Path(__file__).with_name('direct_replay_supplement.py')
        save(run/'config.json',{'job_kind':'PB2_supplemental_data_preparation','operation':a.kind,'batch':a.batch,'seconds_max':a.seconds,
            'source':ref(source),'user_request':ref(TASK/'USER_REQUEST.json'),'manifest':ref(TASK/'SUPPLEMENT_MANIFEST.json'),
            'new_scientific_training':False,'controller_thread_id_unchanged':s['controller_thread_id'],'direct_only':True})
        save(run/'experiment.json',{'at':now(),'scope':'Finite CPU public-development-data operation, zero model updates',
            'attempt':1,'maximum_attempts':1,'deadline_unix':time.time()+a.seconds,'prior_actual_data_CPU_seconds':prior_data,
            'original_data_CPU_cap_seconds':ph['initial_data_CPU_hours_max']*3600,'all_existing_numeric_caps_retained':True})
        ph['data_job_ids'].append(rid)
        s.update(active_run_id=rid,active_job={**identity,'compute_kind':'cpu','job_kind':'PB2_supplemental_data_preparation','limit_seconds':a.seconds},updated_at=now())
        ph['prepared_coverage_revision']={'path':(TASK/'NEXT_STAGE_PLAN.md').relative_to(ROOT).as_posix(),
            'status':'user_requested_plan_and_data_preparation_only_new_science_not_activated','user_request':ref(TASK/'USER_REQUEST.json')}
        save(ROOT/'research/autonomy/state.json',s)
        latest=read(ROOT/'research/autonomy/latest-continuation.json')
        latest.setdefault('main_next_action_before_PB2_data_preparation',latest.get('next_action'))
        latest.update(at=now(),active_run_id=rid,active_job_identity=s['active_job'],active_cost_not_finalized=True,
            active_exec_session_id=None,data_worker_execution_context='Explicitly requested side-conversation data worker; original research controller unchanged',
            next_action='Complete explicitly requested direct-only supplemental public data operation; then main controller reviews prepared coverage revision before future PPO. Current scientific states and owner preserved.')
        save(ROOT/'research/autonomy/latest-continuation.json',latest)
        env=dict(os.environ,PTCG_PB2_DATA_RUN_ID=rid)
        for key in list(env):
            if key.lower() in ('http_proxy','https_proxy','all_proxy'):env.pop(key,None)
        env['NO_PROXY']='*';env['no_proxy']='*'
        command=[str(ROOT/'.venv/Scripts/python.exe'),'-B',str(source),a.kind,'--batch',str(a.batch),'--seconds',str(a.seconds-20)]
        job=KillOnCloseJob()
        try:
            with (run/'stdout.log').open('wb') as out,(run/'stderr.log').open('wb') as err:
                child=subprocess.Popen(command,cwd=ROOT,env=env,stdout=out,stderr=err);job.assign(child.pid)
                save(run/'process.json',{'controller_pid':os.getpid(),'child_pid':child.pid,'child_created':psutil.Process(child.pid).create_time(),'command':command})
                print(json.dumps({'registered_data_run':rid,'operation':a.kind,'batch':a.batch,'seconds_max':a.seconds}),flush=True)
                try:code=child.wait(timeout=max(1,a.seconds-(time.monotonic()-started)))
                except subprocess.TimeoutExpired:result='hard_deadline'
                else:result='completed' if code==0 else 'failed'
        finally:job.close()
        if child.poll() is None:child.wait(timeout=10)
    finally:
        elapsed=time.monotonic()-started
        save(run/'attempts.json',[{'attempt':1,'seconds':elapsed,'counted_execution_seconds':elapsed,'verified_shared_wait_seconds':0,
            'exit_code':code,'result':result,'all_wait_and_transfer_time_counted':True}])
        s=read(ROOT/'research/autonomy/state.json');ph=s['forward_phases']['PB1']
        if s.get('active_run_id')==rid:
            s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
            growth=max(0,artifact_bytes(TASK,run)-bytes_before)+2**20
            s['budget_used']['new_workspace_artifacts_gib']+=growth/2**30
            save(run/'artifact-growth.json',{'new_logical_bytes_with1MiB_metadata_headroom':growth,'source':'task and run file-size differences','all_original_files_retained':True})
            if a.kind=='download':
                receipt=TASK/f'download-batch-{a.batch:03d}'/'DOWNLOAD_ACCOUNTING.json'
                if receipt.exists():
                    charged=read(receipt)['raw_bytes_charged'];s['budget_used']['raw_replay_download_gib']+=charged/2**30
                    s.setdefault('external_download_accounting',[]).append({'phase':'PB1','purpose':'PB2 supplementary development data','run_id':rid,
                        'raw_bytes_charged':charged,'basis':'full manifest length precharged per attempt; original failures retained','receipt':ref(receipt)})
                    save(TASK/f'download-batch-{a.batch:03d}'/'ACCOUNTING_APPLIED.json',{'at':now(),'run_id':rid,'raw_bytes_charged':charged,'CPU_job_wall_seconds_charged':elapsed,
                        'child_CPU_ACCOUNTING_PENDING_is_included_not_additional':True,'receipt':ref(receipt)})
            else:
                save(TASK/f'audit-CPU-{a.batch:03d}-APPLIED.json',{'at':now(),'run_id':rid,'CPU_job_wall_seconds_charged':elapsed,
                    'child_CPU_receipt_is_included_not_additional':True})
            ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
            ph['last_data_run_id']=rid;ph.setdefault('coverage_supplement_data_runs',[]).append(rid)
            s.update(active_run_id=None,active_job=None,updated_at=now(),last_completed_action='PB2 supplemental data '+a.kind+': '+result)
            save(ROOT/'research/autonomy/state.json',s)
            latest=read(ROOT/'research/autonomy/latest-continuation.json');latest.update(at=now(),PB1=ph,budget_snapshot=s['budget_used'],
                active_run_id=None,active_job_identity=None,active_cost_not_finalized=False,active_exec_session_id=None)
            save(ROOT/'research/autonomy/latest-continuation.json',latest)
        if lock.exists() and read(lock).get('run_id')==rid:lock.unlink()
        print(json.dumps({'data_run':rid,'result':result,'exit_code':code,'CPU_seconds':elapsed}),flush=True)
    if code!=0:raise SystemExit(code or 1)

if __name__=='__main__':main()
