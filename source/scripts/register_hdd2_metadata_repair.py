"""Explicit one-off forward +1 engineering start, original clock/cost retained."""
import sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.shared_server_safety import validate_shared_server_job


def main():
    root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);policy=read_json(root/'research/autonomy/policy.json')
    if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect existing job first')
    validate_activation(root,policy,s);validate_no_unreconciled_remote(root,s)
    identity='HDD2_ACTUAL_FULL_RECOVERY_ACCEPTANCE';row=s['research_stage']['engineering_tasks'][identity]
    expected=['20261026T173643Z_hdd2-full-restore_21404e','20261026T173947Z_hdd2-full-restore-repair1_a6a45e','20261026T174414Z_hdd2-CPU-restore-and-throughput_a330b2']
    if row['run_ids']!=expected:raise ValueError('Exact3 engineering attempts and no hidden extra attempt required')
    spent=sum(a['seconds'] for rid in expected for a in read_json(root/'runs'/rid/'attempts.json'))
    last=root/'runs'/expected[-1]
    if 'metadata.json' not in (last/'stderr.log').read_text() or read_json(last/'metrics.json')['training_updates']!=0:
        raise ValueError('Exact missing public metadata failure and zeroPPO proof required')
    config=read_json(root/'configs/hdd2-CPU-recovery-acceptance.json');remaining=min(config['original_deadline_unix']-time.time(),1200-spent)
    if remaining<600:raise ValueError('Original bounded engineering time insufficient; do not extend')
    config.update(previous_engineering_run_ids=expected,engineering_retry_index=3,engineering_retry_of=expected[-1],
        zero_update_engineering_starts_max=4,engineering_one_off_forward_start_addition=1,
        primary_change='One-offforward4th engineering start only: include exacthash original publicmetadata previously omitted from acceptanceclosure. Preserve originaldeadline,1200saggregate,all3failures/fees andscientificattempts; CPU-only, no switch/CUDAclaim/PPO.')
    cp=root/'configs/hdd2-CPU-metadata-repair.json';atomic_json(cp,config)
    previous=root/row['preregistration_path'];plan=read_json(previous);pp=root/f'research/autonomy/preregistrations/{identity}-one-off-forward-metadata-repair.json'
    if pp.exists():raise RuntimeError('One-off repair cannot be repeated')
    amendment={**plan,'at':utcnow(),'max_raw_runs':4,'engineering_starts_total_max':4,'maximum_additional_starts':1,
        'prior_engineering_start_cap':3,'forward_added_starts':1,'original_deadline_unix':config['original_deadline_unix'],
        'engineering_retry_total_seconds_max':1200,'all_prior_engineering_seconds_preserved':spent,
        'config_hashes':[*plan['config_hashes'],canonical_hash(config)],
        'prior_plan':{'path':previous.relative_to(root).as_posix(),'sha256':sha256(previous)},
        'authority':'Latest explicit human authorization for routine project repairs and explicitly recorded bounded engineering count adjustments within originalcompute/resource/scientific budgets.',
        'not_applicable_to_any_closed_scientific_experiment':True,'no_further_engineering_start_extension_under_this_amendment':True}
    atomic_json(pp,amendment);row.update(preregistration_path=pp.relative_to(root).as_posix(),preregistration_sha256=sha256(pp))
    validate_stage_job(root,config,policy,s,False,False);validate_shared_server_job(root,config,s)
    s['storage_migration'].update(engineering_start_limit=4,forward_one_off_added_engineering_start=1,
        metadata_repair_config=cp.relative_to(root).as_posix(),original_deadline_unix=config['original_deadline_unix'],
        prior_engineering_seconds_preserved=spent)
    atomic_json(sp,s);print({'config':str(cp),'wall_seconds':int(remaining),'engineering_starts_cap_forward':[3,4],
        'cumulative_seconds_cap_unchanged':1200,'prior_failed_seconds':spent,'scientific_attempts_added':0})


if __name__=='__main__':main()
