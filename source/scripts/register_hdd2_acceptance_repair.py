"""Bounded forward engineering repair; never restores a scientific attempt."""
import sys,time
from datetime import datetime
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.shared_server_safety import validate_shared_server_job


def main():
    root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);p=read_json(root/'research/autonomy/policy.json')
    if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Reconcile existing job first')
    validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
    identity='HDD2_ACTUAL_FULL_RECOVERY_ACCEPTANCE';row=s['research_stage']['engineering_tasks'][identity]
    if row['run_ids']!=['20261026T173643Z_hdd2-full-restore_21404e']:raise ValueError('Only the actual first zero-startup failure may be repaired')
    first=root/'runs'/row['run_ids'][0];a=read_json(first/'attempts.json')
    if len(a)!=1 or a[0]['status']!='failed' or not 0<a[0]['seconds']<5 or (first/'remote-job.json').exists():raise ValueError('Exact no-startup failure proof required')
    if 'ValueError: Service invocation identity not established' not in (first/'stderr-01.log').read_text(encoding='utf-8'):raise ValueError('Unreviewed failure')
    original_plan=root/row['preregistration_path'];plan=read_json(original_plan)
    deadline=datetime.fromisoformat(read_json(first/'experiment.json')['created_at']).timestamp()+1800
    remaining=min(deadline-time.time(),1200-a[0]['seconds'])
    if remaining<300:raise ValueError('Original engineering boundary exhausted; preserve evidence without extending it')
    config=read_json(first/'config.json');config.update(engineering_retry_of=first.name,original_deadline_unix=deadline,
        engineering_retry_index=1,zero_update_engineering_starts_max=3,zero_update_engineering_seconds_max=1200,
        primary_change='Forward exact engineering repair: accept collectedcopy onlywith original positiveexit0emptycgroup receipt plus authenticated exact started/stopped journal. Alloriginal costs andclock remain.')
    cp=root/'configs/hdd2-full-recovery-acceptance-repair1.json';atomic_json(cp,config)
    pp=root/f'research/autonomy/preregistrations/{identity}-forward-repair1.json'
    if pp.exists():raise RuntimeError('Forward repair cannot reset its allowance')
    amendment={**plan,'at':utcnow(),'max_raw_runs':3,'maximum_attempts_per_raw_run':1,
        'engineering_starts_total_max':3,'engineering_retry_total_seconds_max':1200,'original_deadline_unix':deadline,
        'prior_plan':{'path':original_plan.relative_to(root).as_posix(),'sha256':sha256(original_plan)},
        'config_hashes':[*plan['config_hashes'],canonical_hash(config)],'only_future_unstarted_engineering_repairs':True,
        'historical_failure_and_fee_preserved':{'run_id':first.name,'seconds':a[0]['seconds'],'status':a[0]['status']},
        'repair_reason':'Actual manager-collectedcopy plus original positive receipt, no source training failure',
        'no_new_scientific_attempt_or_budget':True}
    atomic_json(pp,amendment);row.update(preregistration_path=pp.relative_to(root).as_posix(),preregistration_sha256=sha256(pp))
    validate_stage_job(root,config,p,s,False,False);validate_shared_server_job(root,config,s)
    s['storage_migration']['engineering_repair1']={'config':cp.relative_to(root).as_posix(),'original_deadline_unix':deadline,
        'first_failed_startup_seconds':a[0]['seconds'],'maximum_remaining_request_seconds':int(remaining)}
    atomic_json(sp,s);print({'config':str(cp),'wall_seconds':int(remaining),'original_deadline_unix':deadline,'science_attempts_added':0})


if __name__=='__main__':main()
