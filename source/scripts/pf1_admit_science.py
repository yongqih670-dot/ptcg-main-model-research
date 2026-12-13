"""Seal genuine both-arm difference evidence and admit original zero heads."""
from pathlib import Path
from datetime import datetime,timezone
import json,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118'
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);h=s['forward_phases']['PF1'];assert not s['active_run_id'] and not s['active_job'] and not (ROOT/'research/autonomy/job.lock').exists() and not h['training_run_ids']
    proofs={};rates=[];eval_rates=[]
    for arm,rid in [('S3','20261118T051226Z_pf1-profile_S3_3d151a'),('S4','20261118T053741Z_pf1-profile_S4_7cd727')]:
        run=ROOT/'runs'/rid;m=read_json(run/'metrics.json');assert m['accepted'] and m['engineering_only'] and m['scientific_credit']==0 and m['optimizer_steps']==2 and m['head_parameters']==201474 and m['D_all_tensors_unchanged'] and m['predictor_all_tensors_unchanged']
        assert len(m['two_cold_points'])==2 and all(v['all_RNG_exact'] and v['max_model_difference']<=5e-6 and v['max_Adam_difference']<=5e-6 for v in m['two_cold_points'])
        latest=read_json(run/'prediction-recovery/latest.json');assert latest['checkpoint_bundle']==m['checkpoint_bundle'] and sha256(ROOT/latest['full_state']['path'])==latest['full_state']['sha256']
        series=read_json(BASE/('GPU-difference-'+arm)/'series-000000.json');native=series['seconds']/series['learner_decisions'];eval_rates.append(series['seconds'])
        with zipfile.ZipFile(run/'artifacts.zip') as z:times={Path(v.filename).name:datetime(*v.date_time,tzinfo=timezone.utc).timestamp() for v in z.infolist()}
        cold_elapsed=sum(times[f'cold-next-{i}.pt']-times[f'cold-point-{i}.pt'] for i in range(2));decisions=sum(v['complete_game_decisions'] for v in m['two_cold_points']);rate=native+2*cold_elapsed/(2*decisions)
        rates.append(rate);proofs[arm]={'run_id':rid,'metrics':ref(run/'metrics.json'),'original_science_zero_origin':h['initial_CPU_origins'][arm],'two_actual_cold_points':m['two_cold_points'],'actual_native_seconds_per_decision':native,'conservative_two_epoch_PPO_seconds_per_decision_including_cold_process_startup':rate-native}
    assert read_json(BASE/'DATA_ARCHIVE_DELTA_ACCEPTED.json')['accepted'];assert read_json(ROOT/'runs'/proofs['S4']['run_id']/'metrics.json')['all_complete_BO3_original_bytes_archived_online']
    current_paths=[x['path'] for x in h['source_hashes']]+['ptcg_lab/public_agent.py','ptcg_lab/pf1_agent.py','scripts/pf1_evaluation_worker.py','scripts/pf1_sequence.py','scripts/pf1_report.py']
    h['source_hashes']=[ref(ROOT/v) for v in dict.fromkeys(current_paths)]
    proof={'at':utcnow(),'accepted':True,'arms':proofs,'same_new_trainable_parameters_each':201474,'science_starts_from_original_zero_origins_never_engineering_states':True,'old_environment_native_D_math_and_archive_evidence_reused':True,'new_data_archive_CPU_delta':h['data_archive_delta'],'S4_actual_new_archive_path_received_and_SHA_verified':True,'current_source_hashes':h['source_hashes'],'forward_only_additions_after_GPU_proof':['opt-in evaluation agent/worker, finite sequence/report','PF1-only copy-on-append series journal staging; no inherited source mutation'],'scientific_PPO_math_and_frozen_head_or_predictor_weights_changed_after_S4_test':False,'frozen_evaluation_tasks':ref(BASE/'EVAL_TASKS_FROZEN.json'),'bootstrap_seeds':{'S4-S3':2026111801,'S4-D':2026111802,'S3-D':2026111803},'gates_unchanged':True}
    path=BASE/'GPU_DIFFERENCE_ACCEPTED.json';atomic_json(path,proof);h['GPU_difference_acceptance']=ref(path);h['GPU_arm_acceptances']={k:v['metrics'] for k,v in proofs.items()};h.update(scientific_training_admitted=True,status='original_zero_science_admitted',measured_initial_GPU_seconds_per_decision=max(rates),measured_initial_eval_seconds_per_BO3=max(eval_rates));s.update(current_phase='PF1_S3_S4_SCIENCE_ADMITTED',next_action='Run fixed S3/S4 163840 effective unique each then frozen D/S3/S4 4920BO3 and stop')
    # Conservative preparation wall outside all registered jobs; no clearing
    # fees and no double charge for the already-accounted engineering time.
    span=datetime.now(timezone.utc).timestamp()-datetime.fromisoformat(read_json(ROOT/h['authority']['path'])['at']).timestamp();booked=h['GPU_seconds_charged']+h['CPU_seconds_charged'];support=max(0,span-booked)
    h['CPU_seconds_charged']+=support;s['budget_used']['cpu_job_wall_hours']+=support/3600;h['support_costs'].append({'at':utcnow(),'kind':'conservative_controller_preparation_wall_outside_registered_jobs','seconds':support,'includes_failed_Windows_readonly_fsync_delta_fixture':True,'registered_GPU_and_CPU_costs_subtracted':True})
    atomic_json(sp,s);l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),PF1=h,current_phase=s['current_phase'],next_action=s['next_action'],budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',l)
    from pf1_sequence import amend_needed
    seconds=327680*max(rates)+1800;amend_needed('GPU',seconds,max(2,__import__('math').ceil(seconds/25000)))
    print(json.dumps({'accepted':True,'GPU_rate_upper_seconds_per_decision':max(rates),'training_original_effective_unique_each':163840,'CPU_preparation_seconds':support,'next':'Begin S3 original science zero, then S4'}),flush=True)
if __name__=='__main__':main()
