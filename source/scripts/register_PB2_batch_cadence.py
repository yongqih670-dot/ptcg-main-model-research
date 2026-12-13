"""Bind the measured checkpoint scheduling repair; science stays identical."""
from pathlib import Path
import hashlib,json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2']
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Original archive support must finish first')
    arm=ph['arms']['OPPONENT_BC']
    if arm['latest_scientific_source']!='20261111T142036Z_pb2-opponent-bc-science-007_36fd84' or arm['actual_positive_optimizer_steps']!=103:
        raise ValueError('Only latest original103-step positive state')
    folder=ROOT/'research/autonomy/activations/PB2-coverage-20261111/science007-recovery-20261112'
    difference=folder/'BATCH_CADENCE_CPU_DIFFERENCE.json'
    if not read_json(difference)['complete']:raise ValueError('Changed scheduler not checked')
    c=read_json(ROOT/'runs'/arm['latest_scientific_source']/'config.json')
    from ptcg_lab.pb2_server import trial_source_files
    from ptcg_lab.pb2_scope import AUTH
    from ptcg_lab.pb2_framework import SWITCHES
    files=trial_source_files(ROOT,ROOT,c);runtime=folder/'PB2-runtime-candidate-007.json'
    if runtime.exists():raise FileExistsError('Immutable forward registration')
    atomic_json(runtime,{'at':utcnow(),'authority':AUTH,'optimizations':SWITCHES,
        'runtime_sources':{k:hashlib.sha256(v).hexdigest() for k,v in files.items()},
        'previous_manifest':ph['current_runtime_candidate'],'changed_scheduling_check':ref(difference),
        'only_change':'Reserve time for the actual next complete BC batch instead of600s for every small batch; observed slower costs enlarge the reserve',
        'scientific_math_data_order_all_per_batch_parity_and_original800s_hard_gap_unchanged':True})
    old=ROOT/ph['supervised_difference_acceptance']['path'];proof=read_json(old)
    proof.update(at=utcnow(),framework_v3_manifest_sha256=sha256(runtime),previous_evidence=ref(old),
        changed_BC_batch_scheduling=ref(difference),original_latest103_step_state=arm['latest_state_seal'])
    pp=folder/'OPPONENT_FORWARD_REUSE_007.json';atomic_json(pp,proof)
    ph.update(current_runtime_candidate=ref(runtime),supervised_difference_acceptance=ref(pp),status='science',
        next_action='Exact-restore latest original103-step/113BO3/31737-decision state and continue fixed993BO3 with batch-aware checkpoints; no added GPU acceptance.')
    # Settle the old turn's explicitly pending small observer/preparation costs once.
    lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    pending=latest.get('PB2_followup_observer_accounting_pending') or {}
    old_observer=ROOT/pending['live_observer_cache_path'] if pending else None
    observer=read_json(old_observer)['observer_CPU_seconds_pending'] if old_observer else 0.
    serverref=pending.get('additional_readonly_status_query_CPU_receipt')
    server=read_json(ROOT/serverref['path']) if serverref else {}
    pending_seconds=observer+server.get('read_only_observer_CPU_seconds_pending',0.)+server.get('earlier_small_status_queries_CPU_seconds_allowance_pending',0.)+pending.get('future_native_helper_code_preparation_CPU_seconds_allowance',0.)
    cost=time.monotonic()-began+90+pending_seconds;fee=folder/'FORWARD_PREPARATION_CPU.json'
    atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'new_GPU_raw':0,'new_scientific_updates':0,
        'code_preparation_allowance_seconds':90,'prior_turn_observer_and_native_helper_pending_seconds_booked_once':pending_seconds,
        'prior_pending_observer_source':ref(old_observer) if old_observer else None,'prior_server_read_source':serverref,
        'source_script_sha256':sha256(__file__)})
    s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['support_CPU_receipts'].append(ref(fee))
    ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    s.update(updated_at=utcnow(),next_action=ph['next_action'],last_completed_action='Latest original103-step positive state fully sealed; bounded scheduling-only performance repair ready')
    atomic_json(sp,s);latest.update(at=utcnow(),PB2=ph,budget_snapshot=s['budget_used'],active_run_id=None,active_job_identity=None,
        PB2_followup_observer_accounting_pending=None,PB2_prior_observer_accounting_settled=ref(fee),next_action=ph['next_action'])
    atomic_json(lp,latest)
    print({'runtime':ref(runtime),'sources':len(files),'same_actual_source':arm['latest_scientific_source'],'CPU_seconds':cost,'new_GPU_engineering':0})
if __name__=='__main__':main()
