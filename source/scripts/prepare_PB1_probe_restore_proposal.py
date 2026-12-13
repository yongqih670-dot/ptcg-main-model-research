"""Prepare a reviewable repair and minimal raw-only proposal; admit no job."""
from pathlib import Path
import copy
import hashlib
import json
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def main():
    began=time.monotonic()
    base=ROOT/'research/autonomy/activations/PB1-public-replay-20261109'
    run=ROOT/'runs/20261109T213406Z_pb1-joint-supervised-004_d29451'
    support=run/'CPU-terminal-failure-support-001'
    trace=read_json(support/'FULL_ARCHIVE_AND_CAUSAL_TRACE.json')
    if (not trace['complete'] or trace['actual_GPU_cold_acceptance_passed']
            or not trace['source_points'][0]['full_state_hash_matches']
            or trace['source_points'][-1]['full_state_hash_matches']
            or trace['source_points'][-1]['matching_Adam_counter_only_counterfactuals']!=[2]):
        raise ValueError('Do not infer the actual cause without exact original-byte counter-only trace')
    state_path=ROOT/'research/autonomy/state.json'
    state=read_json(state_path)
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Wait for original terminal support closure')
    phase=state['forward_phases']['PB1']
    if phase['raw_limits']['engineering']!=8 or len(phase['engineering_run_ids'])!=8:
        raise ValueError('Proposal must describe the exact current allowance and spent cases')
    folder=base/'joint-supervised-004-probe-restore-repair'
    folder.mkdir(exist_ok=False)
    for name in ('state.json','policy.json','latest-continuation.json','PB1-approved-configurations.json'):
        (folder/(name+'.before.bin')).write_bytes((ROOT/'research/autonomy'/name).read_bytes())
    old=base/'PB1-runtime-candidate-007.json'
    manifest=read_json(old)
    changed=[name for name,digest in manifest['runtime_sources'].items() if sha256(ROOT/name)!=digest]
    if set(changed)!={'ptcg_lab/pb1_bc_repeatability.py','ptcg_lab/pb1_server_agent.py'}:
        raise ValueError('Unreviewed runtime change: '+repr(changed))
    for name in changed:
        before=run/'source'/name
        if sha256(before)!=manifest['runtime_sources'][name]:raise ValueError('Executed original source differs')
        (folder/(Path(name).name+'.before.bin')).write_bytes(before.read_bytes())
        (folder/(Path(name).name+'.after.bin')).write_bytes((ROOT/name).read_bytes())
        manifest['runtime_sources'][name]=sha256(ROOT/name)
    manifest.update(at=utcnow(),prior_unlaunched_or_failed_candidate=ref(old),
        delta='Disposable BC warm probe deep-copies Adam before restore and verifies the immutable original digest. Handle a vanished live-clock producer only after exact same-invocation terminal/empty proof. Original BC/PPO/model/forward math, inputs, seeds, gates, hard limits and clock accounting unchanged.',
        CPU_regression='Six targeted tests: real Adam alias reproduction, exact original-state restore after two warm steps, terminal race identity rejection and actual preparation/two-point/outbox integration.',
        actual_failed_source_counter_only_trace=ref(support/'FULL_ARCHIVE_AND_CAUSAL_TRACE.json'),real_GPU_acceptance_still_pending=True)
    new=base/'PB1-runtime-candidate-008.json'
    if new.exists():raise FileExistsError('Immutable candidate only')
    atomic_json(new,manifest)
    config=read_json(ROOT/'configs/pb1-joint-supervised-gpu-acceptance-004.json')
    config['framework_v3_manifest']=ref(new)
    config['TR17_lineage_parent_run_id']='20261109T193641Z_pb1-cpu-original-parent-001_024997'
    catalog=read_json(support/'verified-archive-catalog.json')
    if not catalog['all_full_raw_and_encoded_SHA256_verified'] or catalog['acceptance_claimed']:
        raise ValueError('Failed bytes are a transport cache, never accepted training/recovery state')
    config['local_archive_sources']=catalog['objects']
    config['prelaunch_metadata_transport_revision']='Original zero-update CPU fork only; reuse original full-hash failed-case bytes solely when an independently produced object matches. Repeat actual both-deck optimizer/full-BPTT/two-cold/next-step proof with repaired disposable probe. No failed positive model or optimizer state adopted.'
    config['PB1_failed_archive_transport_reuse_only']={
        'source_run_id':run.name,'catalog':ref(support/'verified-archive-catalog.json'),
        'scientific_or_engineering_source_state_adopted':False,'original_CPU_fork_required':True}
    if config['PB1_fork_input']!=phase['arms']['BC']['initial_CPU_origin']:
        raise ValueError('New acceptance must use the original zero-update fork')
    path=ROOT/'configs/pb1-joint-supervised-gpu-acceptance-005.json'
    if path.exists():raise FileExistsError('New configuration only')
    atomic_json(path,config)
    registry_path=ROOT/'research/autonomy/PB1-approved-configurations.json'
    registry=read_json(registry_path)
    key=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry['configs'][key]={**ref(path),'role':'engineering','prepared_not_admitted':True,
        'requires_new_direct_engineering_raw_allowance':True,'original_zero_update_fork_only':True}
    atomic_json(registry_path,registry)
    from ptcg_lab.pb1_scope import validate_stage,validate
    from ptcg_lab.shared_server_safety import validate_shared_server_job
    policy=read_json(ROOT/'research/autonomy/policy.json')
    validate(ROOT,config,state)
    validate_shared_server_job(ROOT,config,state)
    try:validate_stage(ROOT,config,policy,state,False,False)
    except ValueError as error:
        if 'raw allowance exhausted' not in str(error):raise
    else:raise ValueError('Unapproved ninth engineering raw must remain blocked')
    proposal=base/'PROPOSED_ENGINEERING_RAW11_ONLY.json'
    if proposal.exists():raise FileExistsError('Immutable proposal only')
    atomic_json(proposal,{'at':utcnow(),'status':'PROPOSED_NOT_ACTIVATED_REQUIRES_DIRECT_USER_CONFIRMATION',
        'supersedes_unapproved_raw9_proposal':phase.get('pending_engineering_raw9_proposal'),
        'only_numeric_change':{'PB1_engineering_raw_max':{'old':8,'new':11}},
        'actual_used_engineering_raws':phase['engineering_run_ids'],
        'remaining_required_actual_cases':['repaired_joint_supervised_common_procedure','C_PPO_actual_native_positive_cold','D_PPO_actual_native_positive_cold_after_real_BC'],
        'reason':'All8 original cases consumed; original failures/fees retained. Remaining three real acceptance cases need a ceiling of11. Last failure is exact Adam-step1 serialized versus Adam-step2 hash after the disposable warm probe; counter-only trace and real CPU Adam regression identify aliasing. No tolerance relaxation or scientific-state adoption.',
        'actual_causal_trace':ref(support/'FULL_ARCHIVE_AND_CAUSAL_TRACE.json'),
        'repaired_config':ref(path),'runtime':ref(new),'new_raw_currently_rejected_by_original_cap':True,
        'unchanged':{'PB1_GPU_hours':36,'PB1_CPU_hours':16,'PB1_training_raw':6,'PB1_evaluation_raw':8,
            'project_GPU_hours':policy['budget']['gpu_job_wall_hours_max'],'project_CPU_hours':policy['budget']['cpu_job_wall_hours_max'],
            'project_research_raw':policy['budget']['executed_research_experiments_max'],
            'final_GPU_hours':8,'final_CPU_hours':12,'final_research_raw':6,'engineering_job_seconds':1800,
            'all_numerical_scientific_hardware_sharing_capacity_checkpoint_and_stop_gates':True},
        'no_NT1_automatic_expansion_reused':True})
    atomic_json(folder/'REPAIR_PREPARED_NOT_GPU_ACCEPTED.json',{'at':utcnow(),'complete':True,'candidate':ref(new),
        'config':ref(path),'proposal':ref(proposal),'only_runtime_changes':changed,
        'six_targeted_CPU_tests_passed':True,'new_GPU_execution_or_scientific_updates':0,
        'old_raw_and_fees_not_reclassified':True,'source_failure':ref(support/'FULL_ARCHIVE_AND_CAUSAL_TRACE.json')})
    elapsed=time.monotonic()-began
    charge=folder/'PREPARATION_CPU_ACCOUNTING.json'
    atomic_json(charge,{'at':utcnow(),'CPU_seconds':elapsed,'GPU_seconds':0,'new_raw':False,
        'scope':'Measured source/package/config freezing and fail-closed original quota validation'})
    state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
    phase.setdefault('support_CPU_receipts',[]).append({**ref(charge),'CPU_seconds':elapsed})
    if phase.get('pending_engineering_raw9_proposal'):
        phase['pending_engineering_raw9_proposal'].update(user_answer_pending=False,superseded_unapproved=True,
                                                         superseded_by=ref(proposal))
    phase['pending_engineering_raw11_proposal']={**ref(proposal),'user_answer_pending':True}
    phase['current_runtime_candidate']=ref(new)
    phase['last_prepared_config']=ref(path)
    phase['all_new_GPU_work_held_by_engineering_raw_allowance']=True
    phase['latest_failure_reconciliation']=ref(support/'FULL_ARCHIVE_AND_CAUSAL_TRACE.json')
    phase['supervised_training_admitted']=False
    phase['scientific_training_admitted']=False
    state.update(updated_at=utcnow(),last_completed_action='PB1 all8 engineering raws consumed; causal repair and raw11-only proposal prepared, not activated')
    atomic_json(state_path,state)
    latest_path=ROOT/'research/autonomy/latest-continuation.json'
    latest=read_json(latest_path)
    latest.update(at=utcnow(),PB1=phase,budget_snapshot=state['budget_used'],active_run_id=None,active_job_identity=None,
        next_action='Await direct raw8->11 engineering-only confirmation; prepared config005 remains rejected by unchanged cap8. No new GPU/science until permission and actual gates. NT1 and original Goal remain paused.')
    atomic_json(latest_path,latest)
    print({'prepared_config':ref(path),'runtime':ref(new),'proposal':ref(proposal),'engineering_cap_still':phase['raw_limits']['engineering']})


if __name__=='__main__':main()
