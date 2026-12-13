"""Bind the receiver-independent finite BC continuation, preserving all science."""
from pathlib import Path
import hashlib,json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2']
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Original CPU support must be terminal')
    arm=ph['arms']['OPPONENT_BC']
    if arm['latest_scientific_source']!='20261111T163329Z_pb2-opponent-bc-science-008_47b9f6' or arm['actual_positive_optimizer_steps']!=511:
        raise ValueError('Only latest511-step original scientific state')
    folder=ROOT/'research/autonomy/activations/PB2-coverage-20261111/science008-recovery-20261112';difference=folder/'FINITE_BC_CPU_DIFFERENCE.json'
    if not read_json(difference)['complete']:raise ValueError('Changed finite-job behavior not checked')
    c=read_json(ROOT/'runs'/arm['latest_scientific_source']/'config.json')
    from ptcg_lab.pb2_server import trial_source_files
    from ptcg_lab.pb2_scope import AUTH
    from ptcg_lab.pb2_framework import SWITCHES
    files=trial_source_files(ROOT,ROOT,c);runtime=folder/'PB2-runtime-candidate-008.json'
    if runtime.exists():raise FileExistsError('Immutable forward registration')
    atomic_json(runtime,{'at':utcnow(),'authority':AUTH,'optimizations':SWITCHES,
        'runtime_sources':{k:hashlib.sha256(v).hexdigest() for k,v in files.items()},
        'previous_manifest':ph['current_runtime_candidate'],'finite_BC_CPU_difference':ref(difference),
        'science_training_math_data_order_BPTT_Adam_RNG_all_batch_parity_unchanged':True,
        'scope':'The existing shared-opponent BC unit may finish its already-admitted <=6h job after receiver loss; no new jobs/leases/controller, all independent server guards remain'})
    old=ROOT/ph['supervised_difference_acceptance']['path'];proof=read_json(old)
    proof.update(at=utcnow(),framework_v3_manifest_sha256=sha256(runtime),previous_evidence=ref(old),
        finite_current_BC_difference=ref(difference),latest_original511_step_source=arm['latest_state_seal'],
        latest511_model_Adam_all_RNG_GPU_restore='REQUIRED_INLINE_BEFORE_NEXT_REAL_SCIENTIFIC_OPTIMIZER; not claimed complete by CPU archive audit')
    pp=folder/'OPPONENT_FORWARD_REUSE_008.json';atomic_json(pp,proof)
    ph.update(current_runtime_candidate=ref(runtime),supervised_difference_acceptance=ref(pp),status='science',
        next_action='Restore exact original511-step/583BO3/155505-decision state, then finish fixed993BO3. Current bounded BC service may finish after receiver loss; no new controller or GPU acceptance.')
    lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp);pending=latest.get('PB2_followup_observer_accounting_pending') or {}
    observer_path=ROOT/pending['live_observer_cache_path'] if pending else None
    old_observer=read_json(observer_path)['observer_CPU_seconds_pending'] if observer_path else 0.
    pending_seconds=old_observer
    for item in pending.get('readonly_probe_receipts',[]):
        row=read_json(ROOT/item['path'])
        pending_seconds+=row.get('read_only_CPU_seconds_pending',0.)+row.get('this_readonly_probe_CPU_seconds_pending',0.)
    cost=time.monotonic()-began+90+pending_seconds;fee=folder/'FORWARD_PREPARATION_CPU.json'
    atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'new_GPU_raw':0,'new_scientific_updates':0,
        'code_preparation_and_bounded_local_OS_diagnostics_allowance_seconds':90,
        'prior_turn_pending_observer_CPU_seconds_booked_once':pending_seconds,
        'prior_observer_source':ref(observer_path) if observer_path else None,'script_sha256':sha256(__file__)})
    s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['support_CPU_receipts'].append(ref(fee))
    ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    s.update(updated_at=utcnow(),next_action=ph['next_action'],last_completed_action='Latest511-step original state CPU archive complete; receiver-independent finite BC continuation ready')
    atomic_json(sp,s);latest.update(at=utcnow(),PB2=ph,budget_snapshot=s['budget_used'],active_run_id=None,active_job_identity=None,
        PB2_followup_observer_accounting_pending=None,PB2_prior_observer_accounting_settled=ref(fee),next_action=ph['next_action'])
    atomic_json(lp,latest)
    print({'runtime':ref(runtime),'sources':len(files),'latest_actual_BO3':583,'latest_actual_optimizer':511,'CPU_seconds':cost,'GPU_engineering_cases':0})
if __name__=='__main__':main()
