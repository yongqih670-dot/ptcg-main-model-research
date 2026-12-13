"""Forward-only human-authorized migration/storage amendment; no job launch."""
import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.stage_control import validate_activation,activation_protected_hashes
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

P=Path(__file__).resolve().parents[1];OLD='/srv/storage1/project_user/ptcg-hybrid-v3';NEW='/srv/storage2/project_user/ptcg-hybrid-v3'


def main():
    pp=P/'research/autonomy/policy.json';sp=P/'research/autonomy/state.json';policy=read_json(pp);state=read_json(sp)
    if state.get('active_job') or (P/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
    validate_activation(P,policy,state);validate_no_unreconciled_remote(P,state)
    pre=P/'research/environment/hdd2-migration-preflight-20261027.json';actual=read_json(pre)
    if actual['target']['path']!=NEW or actual['target']['exists'] or actual['uid']!=1005 or actual['project_units'].strip():
        raise ValueError('Exact empty target and no current project services required')
    folder=P/'research/autonomy/activations/hdd2-50GiB-preparation-20261027'
    if folder.exists():raise RuntimeError('Recover existing activation; do not repeat')
    protected=activation_protected_hashes(P,state['research_stage']['activation_receipt'])
    for name in ['research/opponents/release_anchor.json','research/opponents/final_holdout_v2.json','research/autonomy/CYCLE_REPORT_2026-10-23.md']:
        if sha256(P/name)!=protected[name]:raise ValueError('Protected scientific or historical evidence changed')
    authority=P/'research/autonomy/authorizations/hdd2-50GiB-throughput-20261027.json'
    atomic_json(authority,{'at':utcnow(),'source':'Explicit latest human request in this chat,2026-10-27 Asia/Shanghai',
        'source_root_read_only':OLD,'authorized_target_root':NEW,'create_private_target_authorized':True,
        'server_total_project_working_set_hard_GiB':50,'server_free_disk_reserve_GiB':20,
        'migration_copy_then_full_integrity_environment_full_model_optimizer_RNG_and_stop_acceptance_before_switch':True,
        'old_copy_preserved_until_verified_and_evidence_archived':True,
        'CPU_RAM':'At least half perGPU share by default, at most one full measured share. Actual32CPU/8GPU/503.54GiB gives2CPU32GiB default,4CPU62GiB max.',
        'authorized_idle_GPU_indices':[4,5,6,7],'maximum_concurrent_GPUs':1,
        'future_proportional_incremental_checks_and_bounded_engineering_retries_authorized':True,
        'trained_decisions_target':10000000,'count_only_real_selfplay_actually_committed_to_PPO_once':True,
        'all_original_compute_rawrun_stage_stagnation_final_reserves_and_scientific_gates_preserved':True,
        'no_second_goal_controller_chat_agent_or_heartbeat':True,'preflight':{'path':pre.relative_to(P).as_posix(),'sha256':sha256(pre)}})
    auth={'path':authority.relative_to(P).as_posix(),'sha256':sha256(authority)}
    folder.mkdir();(folder/'policy.before.json').write_bytes(pp.read_bytes());(folder/'state.before.json').write_bytes(sp.read_bytes())
    previous=copy.deepcopy(state);parent=state['research_stage']['activation_receipt']
    receipt={'at':utcnow(),'status':'preparing','cycle_id':state['research_stage']['cycle_id'],
        'parent_activation_receipt':parent,'parent_activation_receipt_sha256':sha256(P/parent),
        'previous_policy_sha256':sha256(pp),'before_state_sha256':sha256(sp),'authority':auth,
        'scope':'Migration preparation and50GiB forward storage ceiling only; oldroot remains source, no training until actual target acceptance.'}
    atomic_json(folder/'receipt.json',receipt)
    policy['policy_version']='2026-10-27-v3-hdd2-50GiB-migration-preparation-active'
    hybrid=policy['execution']['hybrid'];gate=hybrid['shared_server_safety']
    hybrid.update(server_workspace_target_gib=40,server_workspace_hard_max_gib=50,server_workspace_warning_gib=40,
        storage_migration_phase='preparation',active_root_until_acceptance=OLD,migration_target_root=NEW,
        migration_authorization=auth,authorized_project_roots={OLD:'immutable_migration_source',NEW:'private_migration_destination'},
        retained_old_root_counts_toward_50GiB=True)
    gate.update(migration_authorization=auth,authorized_project_roots=[OLD,NEW],target_root_requires_full_acceptance_before_training=True)
    policy['research_objective']={'text':'在服务器进行高吞吐Transformer自博弈与blind actor-critic PPO，本地进行研究控制、独立评测、完整归档、部署与Kaggle提交；通过研究—实验—分析—调整—复验的循环，争取累计完成千万次自博弈训练，并以独立对战结果证明模型能力提升。',
        'minimum_real_unique_PPO_trained_decisions_target':10000000,
        'separate_counters':['complete_games','complete_BO3','sampled_decisions','unique_committed_PPO_trained_decisions','PPO_updates'],
        'epoch_reuse_or_resumed_copies_add_no_new_decisions':True,'throughput_and_cost_measurement_before_large_milestone_admission':True,
        'scale_not_a_success_or_budget_extension':True}
    policy['execution']['future_engineering_retry_rules']={'future_only':True,'read_only_preinitialize_connection_attempts_max':3,
        'zero_update_startup_engineering_retries_max':2,'zero_update_startup_total_attempts_max':3,
        'zero_update_startup_retry_seconds_max':1200,'all_retries_inside_original_job_deadline':True,
        'all_time_and_failures_recorded':True,'positive_same_job_terminal_proof_before_restart':True,
        'sampled_data_RNG_and_state_preserved_even_before_first_update':True,
        'already_trained_hypotheses_use_original_remaining_attempts_and_full_state':True,
        'old_closed_hypotheses_and_old_attempts_unchanged':True,'no_infinite_retry_or_new_rawrun_allowance':True}
    state['storage_migration']={'status':'preparation','source_root':OLD,'target_root':NEW,'authority':auth,
        'source_preflight':{'path':pre.relative_to(P).as_posix(),'sha256':sha256(pre)},'target_accepted':False,
        'all_training_blocked_until_acceptance':True,'old_copy_cleanup_authorized_only_after_acceptance_and_archive':True,
        'platform_goal_status_observed':'blocked','platform_goal_body_and_resume_API_unavailable':True,
        'original_TR09_first_run':'20261026T131453Z_tr09-epochs4-CPU32_382e9e','original_TR09_first_status':'failed',
        'original_TR09_first_seconds':6278.281,'original_TR09_trained_decisions':16679,'original_TR09_pending_decisions':4112}
    state['execution_target'].update(status='migration_preparation',remote_training_admitted=False)
    state['research_stage']['activation_receipt']=(folder/'receipt.json').relative_to(P).as_posix()
    state['research_stage']['events'].append({'at':utcnow(),'event':'authorized_hdd2_50GiB_migration_preparation','authority':auth})
    state.update(updated_at=utcnow(),current_phase='HDD2_50GiB_CONTROLLED_MIGRATION_PREPARATION',
        next_action='Onecontrolledcopy ofownedoldroot toprivateHDD2target, fullfileSHA+hardlink/symlinkmanifest, environmentadaptation andactualCG/fullmodeloptimizerRNG/stoptests, then activate target. Preserve oldsource andall oldfees/attempts; no training beforeacceptance.')
    for name in ['budget_used','champion_run_id','release_anchor_run_id','consecutive_valid_runs_without_promotion']:
        if state[name]!=previous[name]:raise ValueError('Migration changed old ledger '+name)
    for name in ['hypotheses','regular_raw_runs','final_raw_runs','completed_valid_hypotheses','completed_invalid_hypotheses','consecutive_valid_hypotheses_without_promotion']:
        if state['research_stage'][name]!=previous['research_stage'][name]:raise ValueError('Migration changed stage accounting '+name)
    atomic_json(pp,policy);atomic_json(sp,state)
    receipt.update(status='complete',completed_at=utcnow(),policy_sha256=sha256(pp),activated_state_sha256=sha256(sp),
        old_budgets_attempts_failures_stops_final_reserves_and_scientific_gates_unchanged=True)
    atomic_json(folder/'receipt.json',receipt);validate_activation(P,policy,state)
    print({'receipt':str(folder/'receipt.json'),'authority':auth,'target_root':NEW,'storage_hard_GiB':50,'training_still_blocked':True,'old_ledger_unchanged':True})


if __name__=='__main__':main()
