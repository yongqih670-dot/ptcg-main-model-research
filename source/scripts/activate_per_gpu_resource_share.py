"""Forward-only CPU/RAM amendment; preserve the complete old policy and ledger."""
import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_activation,activation_protected_hashes
from ptcg_lab.resource_profile import validate_local_authority


def main():
    root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';pp=root/'research/autonomy/policy.json'
    state=read_json(sp);old=read_json(pp)
    if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current controlled job first')
    validate_no_unreconciled_remote(root,state);validate_activation(root,old,state)
    folder=root/'research/autonomy/activations/per-GPU-resource-share-20261026'
    if folder.exists():raise RuntimeError('Existing activation must be inspected, never reset')
    proposed=read_json(root/'research/autonomy/policy.resource-share.proposed.json')
    gate_path=['execution','hybrid','shared_server_safety']
    previous_gate=old['execution']['hybrid']['shared_server_safety'];new_gate=proposed['execution']['hybrid']['shared_server_safety']
    allowed={'initial_memory_max_gib','memory_max_gib_max','cpu_quota_cores_max','per_GPU_resource_authorization','resource_quota_changes_apply_to_future_jobs_only'}
    restored=copy.deepcopy(proposed);restored['policy_version']=old['policy_version'];restored['status']=old['status'];restored['activation']=copy.deepcopy(old['activation'])
    g=restored['execution']['hybrid']['shared_server_safety']
    for name in allowed:
        if name in previous_gate:g[name]=previous_gate[name]
        else:g.pop(name,None)
    if restored!=old:raise ValueError('Proposed amendment changed fields beyond the CPU/RAM allowance')
    authority=new_gate['per_GPU_resource_authorization'];auth_path=root/authority['path']
    if sha256(auth_path)!=authority['sha256']:raise ValueError('Human resource authority changed')
    auth=read_json(auth_path);machine=auth['actual_machine_evidence']
    if sha256(root/machine['path'])!=machine['sha256']:raise ValueError('Actual machine evidence changed')
    if (new_gate['initial_memory_max_gib'],new_gate['memory_max_gib_max'],new_gate['cpu_quota_cores_max'])!=(32,62,4):
        raise ValueError('CPU/RAM amendment differs from measured direct-human allowance')
    protected=activation_protected_hashes(root,state['research_stage']['activation_receipt'])
    for relative in ['research/opponents/release_anchor.json','research/opponents/final_holdout_v2.json','research/autonomy/CYCLE_REPORT_2026-10-23.md']:
        if sha256(root/relative)!=protected[relative]:raise ValueError('Protected scientific/historical asset changed')
    folder.mkdir()
    (folder/'state.before.json').write_bytes(sp.read_bytes());(folder/'policy.before.json').write_bytes(pp.read_bytes())
    parent=state['research_stage']['activation_receipt'];before=copy.deepcopy(state)
    receipt={'at':utcnow(),'status':'preparing','cycle_id':state['research_stage']['cycle_id'],
        'parent_activation_receipt':parent,'parent_activation_receipt_sha256':sha256(root/parent),
        'previous_policy_sha256':sha256(pp),'before_state_sha256':sha256(sp),
        'authority':authority,'actual_machine_evidence':machine,
        'scope':'Future controlled server CPU/RAM caps only: default2CPU/32GiB, max4CPU/62GiB. Actual next-service kernel verification mandatory.',
        'actual_32GiB_kernel_verification_already_passed':False}
    atomic_json(folder/'receipt.json',receipt)
    proposed.update(status='active',policy_version='2026-10-26-v3-hybrid-per-GPU-share-active');proposed['activation']['executable']=True
    state['server_resource_profile_authorization']=authority
    state['research_stage']['activation_receipt']=(folder/'receipt.json').relative_to(root).as_posix()
    state['research_stage']['events'].append({'at':utcnow(),'event':'forward_per_GPU_CPU_RAM_allowance_activated','authority':authority,
        'all_old_costs_runs_attempts_stops_final_reserves_and_scientific_gates_preserved':True})
    state['updated_at']=utcnow()
    for key in ['budget_used','consecutive_valid_runs_without_promotion','champion_run_id','release_anchor_run_id','blocker']:
        if state[key]!=before[key]:raise ValueError('Resource amendment changed protected ledger field '+key)
    for key in ['hypotheses','regular_raw_runs','final_raw_runs','completed_valid_hypotheses','consecutive_valid_hypotheses_without_promotion']:
        if state['research_stage'][key]!=before['research_stage'][key]:raise ValueError('Research accounting changed')
    atomic_json(pp,proposed);atomic_json(sp,state)
    receipt.update(status='complete',completed_at=utcnow(),policy_sha256=sha256(pp),activated_state_sha256=sha256(sp),
        numeric_budgets_scientific_gates_original_attempt_and_old_counters_preserved=True)
    atomic_json(folder/'receipt.json',receipt);validate_activation(root,proposed,state)
    profile={'schema':'per_GPU_CPU_RAM_share_v1','authorization_sha256':authority['sha256'],
        'machine_evidence_sha256':machine['sha256'],'observed_machine':{'logical_CPU':32,'GPU_count':8,'RAM_total_bytes':540673888256},
        'cpu_quota_cores':2,'memory_max_bytes':32*2**30}
    validate_local_authority(root,profile,state)
    print({'activation_receipt':str(folder/'receipt.json'),'future_default_CPU':2,'future_default_RAM_GiB':32,'old_ledger_unchanged':True})


if __name__=='__main__':main()
