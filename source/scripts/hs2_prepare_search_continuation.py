"""Freeze the original gated search continuation after explicit offline return."""
from pathlib import Path
import sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.hs2_prediction_sequence import state,save,ref
from hs2_offline_return import RETURN,BASE

def main():
    s,h=state();assert not s['active_run_id'] and not s['active_job'] and not h.get('finite_prediction_sequence') and not (ROOT/'research/autonomy/job.lock').exists()
    assert read_json(RETURN/'PRINCIPAL_CONTROL_RECLAIMED.json')['sole_local_dispatch_reclaimed']
    report=read_json(RETURN/'ORIGINAL800_REPORT_FINALIZED.json');assert report['complete'] and report['inference_BO3_repeated']==0
    assert read_json(ROOT/h['prediction_test_result']['path'])['prediction_admission_passed']
    ready=read_json(BASE/'POST_PREDICTION_PROGRAM_READY.json');fixed=ref(ROOT/'scripts/hs2_prediction_test_worker.py')
    assert fixed['sha256']==read_json(RETURN/'REPORT_METADATA_REPAIR_ACCEPTED.json')['fixed_worker_sha256']
    for binding in ready['sources']:
        if binding['path']!='scripts/hs2_prediction_test_worker.py':assert sha256(ROOT/binding['path'])==binding['sha256']
    folder=BASE/'post-prediction-return-001';folder.mkdir(exist_ok=True);program=folder/'FROZEN_PROGRAM.json';assert not program.exists()
    plan=ROOT/ready['search_forward_design']['path'];assert sha256(plan)==ready['search_forward_design']['sha256'];(folder/'SEARCH_FORWARD_DESIGN.json').write_bytes(plan.read_bytes())
    # Preserve the already-authorized original finite outer boundary. Every
    # dispatched raw still receives its own fresh <=6h ticket and full reserve.
    old=[v['deadline_unix'] for v in h['closed_finite_prediction_sequences'] if v.get('controller_thread_id')==s['controller_thread_id'] and not v.get('execution_location')]
    end=max(old);assert time.time()+7200<end
    sources=[fixed,*[x for x in ready['sources'] if x['path']!=fixed['path']],ref(ROOT/'scripts/hs2_post_prediction_continue.py')]
    transfer=read_json(RETURN/'RANGE_TRANSFER_COMPLETE.json');prefix_transfer=read_json(RETURN/'TRANSFER_PROGRESS.json')
    throughput=transfer['package']['bytes']/(transfer['seconds']+prefix_transfer['elapsed_seconds'])
    assert 0<throughput<=4*2**20
    config={'at':utcnow(),'principal_thread_id':s['controller_thread_id'],'authority':h['authority'],'deadline_unix':end,'sources':sources,
        'fixed_test_worker':fixed,'report_metadata_repair':ref(RETURN/'NULL_REPORT_METADATA_REPAIR_ACCEPTED.json'),'original800_report_finalization':ref(RETURN/'ORIGINAL800_REPORT_FINALIZED.json'),
        'original_complete_test_journal':ref(BASE/'blind-test-800/test-results.jsonl'),'original_journal_summary':ref(RETURN/'ORIGINAL_JOURNAL_SUMMARY.json'),
        'failed_test_run_id':'20261117T100325Z_hs2-offline-test_789a7c','principal_reclaim':ref(RETURN/'PRINCIPAL_CONTROL_RECLAIMED.json'),
        'original_post_program':ready['program'],'route':'Already-complete original800 quality result -> original common-model native timing -> frozen S1/S2 each410; exact-input S0 reuse; no PPO/champion/submission',
        'no_repeated_predictive_training_or_test_inference':True,'fresh_bounded_job_tickets_old_failures_and_fees_retained':True,'outer_deadline_not_extended':True,
        'measured_return_bytes_per_second':throughput,'actual_full_return_transfer':ref(RETURN/'RANGE_TRANSFER_COMPLETE.json'),'native_archive_reserve_updated_from_actual_transport_only':True,'search_compute_world_candidate_rollout_policy_budget_rules_unchanged':True}
    atomic_json(program,config);h['post_offline_search_program']=ref(program);h['next_action']='Continue original common-model native timing then frozen S1/S2 each410 after actual800 quality gates passed; no PPO yet';save(s)
    print(program.relative_to(ROOT).as_posix(),flush=True)

if __name__=='__main__':main()
