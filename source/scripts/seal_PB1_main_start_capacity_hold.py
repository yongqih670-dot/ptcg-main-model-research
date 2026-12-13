"""Seal a measured zero-start capacity denial without rewriting its raw/fees."""
from pathlib import Path
import sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';state=read_json(sp);ph=state['forward_phases']['PB1']
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('The original failed wrapper must be closed')
    run=ROOT/'runs/20261110T072338Z_pb1-main-bc-science-001_128771';rp=run/'READONLY_START_FAILURE_002.json';observed=read_json(rp)
    if (not observed['complete'] or not observed['GPU_service_never_started'] or not observed['zero_samples_and_optimizer_steps']
            or observed['admission_with_original_full_forecast_possible_now'] or ph['arms']['BC'].get('positive_optimizer_state_exists')):
        raise ValueError('Actual failed zero startup and physical-capacity hold only')
    target=run/'ZERO_START_CAPACITY_FAILURE_SEALED.json'
    if target.exists():raise FileExistsError('Immutable failure evidence')
    config=read_json(run/'config.json');attempt=read_json(run/'attempts.json')
    cost=time.monotonic()-began+4+sum(read_json(p)['CPU_seconds'] for p in run.glob('READONLY_START_FAILURE_*.json'))
    fee=run/'READONLY_FAILURE_SEAL_CPU.json';atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'new_raw':0,
        'basis':'Actual two read-only probes, measured sealing,2s sealing allowance and2s original finite executor CPU overhead',
        'all_prior_failed_read_and_original_attempt_fees_retained':True})
    atomic_json(target,{'at':utcnow(),'complete_evidence':True,'scientific_training_started':False,'scientific_decision_credit':0,
        'original_failed_attempts':attempt,'original_preparation_CPU':ref(run/'controller-preparation-CPU.json'),
        'exact_failed_initialization_source_and_capacity_evidence':ref(rp),'same_unchanged_original_BC_CPU_fork':config['PB1_fork_input'],
        'zero_uploaded_blobs_samples_optimizer_updates':True,'no_engineering_state_adopted':True,
        'minimum_future_training_raw_total_for_full_route':len(ph['training_run_ids'])+4,
        'training_raw_cap_unchanged':ph['raw_limits']['training'],'no_automatic_budget_increase':True,
        'same_current_model_seed_dataset_and_fixed480_960_endpoints_preserved':True,
        'not_a_GPU_acceptance_or_scientific_result':True})
    ph['CPU_seconds_charged']+=cost;ph['support_CPU_receipts'].append(ref(fee));state['budget_used']['cpu_job_wall_hours']+=cost/3600
    ph['GPU_seconds_charged']=(state['budget_used']['gpu_job_wall_hours']-ph['baseline_budget_used']['gpu_job_wall_hours'])*3600
    ph['latest_failed_main_BC_zero_start']=ref(target)
    ph['resource_wait']={'at':utcnow(),'no_active_job_or_service':True,'reason':'Physical filesystem reserve gate',
        'actual_capacity_evidence':ref(rp),'required_free_bytes_for_same_initial_forecast':observed['required_full_initial_admission_growth_bytes']+20*2**30,
        'latest_observed_free_bytes':observed['physical_free_bytes'],'no_new_raw_during_readonly_wait':True,
        'earlier_whole_route_capacity_forecast_not_current_admission_evidence':True}
    state.update(updated_at=utcnow(),current_phase='PB1_MAIN_BC_WAITING_PHYSICAL_CAPACITY',
        last_completed_action='Zero main startup failure sealed; no GPU service/samples/updates; original raw and costs retained; physical capacity hold')
    atomic_json(sp,state);lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    latest.update(at=utcnow(),PB1=ph,current_phase=state['current_phase'],budget_snapshot=state['budget_used'],active_run_id=None,
        active_job_identity=None,active_cost_not_finalized=False,
        next_action='Read-only real capacity preflight before any new BC raw. Resume original unchanged zero BC fork only when full forecast preserves20GiB. Engineering12 question pending; full route minimum training7 now known, no automatic amendment.')
    atomic_json(lp,latest)
    print({'sealed':ref(target),'CPU_seconds':cost,'current_free_GiB':observed['physical_free_bytes']/2**30,
        'required_free_GiB':(observed['required_full_initial_admission_growth_bytes']+20*2**30)/2**30,
        'all_capacities_and_raw_caps_unchanged':True})
if __name__=='__main__':main()
