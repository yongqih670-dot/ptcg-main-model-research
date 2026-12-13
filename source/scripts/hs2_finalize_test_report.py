"""Finish the original complete800 report without model inference or new rows."""
from pathlib import Path
import json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import numpy as np
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.hs2_test_metrics import summarize
from scripts.hs2_prediction_sequence import state,save,ref
from hs2_offline_return import RETURN,BASE

def main():
    started=time.monotonic();assert read_json(RETURN/'PRINCIPAL_CONTROL_RECLAIMED.json')['sole_local_dispatch_reclaimed']
    assert read_json(RETURN/'NULL_REPORT_METADATA_REPAIR_ACCEPTED.json')['accepted']
    worker=ROOT/'scripts/hs2_prediction_test_worker.py';worker.write_bytes((RETURN/'FORWARD_TEST_WORKER.py').read_bytes())
    from hs2_prediction_test_worker import public_deck_hashes
    s,h=state();assert not s['active_run_id'] and not s['active_job'] and not h.get('finite_prediction_sequence')
    folder=BASE/'blind-test-800';journal=folder/'test-results.jsonl';original=RETURN/'ORIGINAL_TEST_JOURNAL.jsonl'
    digest=sha256(original);assert sha256(journal)==digest
    rows=[json.loads(x) for x in journal.read_bytes().splitlines()];assert len(rows)==800 and len({r['episode_id'] for r in rows})==800 and not any(r.get('rejected') for r in rows)
    assert not (folder/'metrics.json').exists(),'Report finalization is one-time; retain original result'
    for key in ('prediction_selection','test_protocol','model_protocol','complete_data_index'):assert sha256(ROOT/h[key]['path'])==h[key]['sha256']
    selection=read_json(ROOT/h['prediction_selection']['path']);protocol=read_json(ROOT/h['test_protocol']['path']);selected=selection['selected_variant']
    assert selected=='large' and selection['models']=={k:h['models'][k]['model'] for k in ('small','large')}
    first=read_json(folder/'FIRST_HELDOUT_TARGET_OPENED.json');assert first['selection']==h['prediction_selection'] and first['selected_variant']==selected and first['choice_fixed_before_any_new_test_target_decode']
    index=read_json(ROOT/h['complete_data_index']['path']);assert {r['episode_id'] for r in rows}=={v['episode_id'] for v in index['sources'] if v['status']=='reserved_test_public_hash_only'}
    scores,differences=summarize(rows,selected,protocol['minimum_eligible_BO3']);expected=read_json(RETURN/'ORIGINAL_JOURNAL_SUMMARY.json')
    assert scores==expected['models'] and differences==expected['differences']
    strata={};recovered={};verified=0
    for row in rows:
        for key in ('public','targets'):
            binding=row['aligned_source'][key];path=ROOT/binding['path'];assert path.stat().st_size==binding['bytes'] and sha256(path)==binding['sha256'];verified+=1
        hashes=public_deck_hashes(row,ROOT)
        if row.get('deck_hashes') is None:recovered[row['episode_id']]=hashes
        key='|'.join(str(hashes[str(i)]) for i in (0,1));group=strata.setdefault(key,{'BO3':0,'metrics':{k:[] for k in ('large','small','historical')}});group['BO3']+=1
        for variant in group['metrics']:group['metrics'][variant].append({k:row['scores'][variant][k] for k in ('hand_nll','value_nll','value_brier')})
    for group in strata.values():
        for variant,values in group['metrics'].items():group['metrics'][variant]={k:float(np.mean([v[k] for v in values if v[k] is not None])) if any(v[k] is not None for v in values) else None for k in ('hand_nll','value_nll','value_brier')}
    assert sum(v['BO3'] for v in strata.values())==800 and len(recovered)==134 and sha256(journal)==digest
    atomic_json(folder/'DECK_STRATA.json',strata)
    atomic_json(folder/'DECK_HASH_REPORT_RECOVERY.json',{'at':utcnow(),'source':'Retained aligned actor own_deck, same sorted-list SHA convention as validation','episode_deck_hashes':recovered,'original_test_journal_unchanged':True,'new_inference_or_optimizer_steps':0})
    result={'at':utcnow(),'case':'HS2_test','complete':True,'processed_BO3':800,'test_requested_BO3':800,'test_aligned_BO3':800,'test_rejected_BO3':0,'selected_variant':selected,'new_optimizer_steps':0,'test_models_not_selected_or_changed_by_test':True,
        'models':scores,'capacity_and_historical_differences':differences,'prediction_admission_passed':scores[selected]['admission_passed'],'models_selected_before_test':h['prediction_selection'],'test_protocol':h['test_protocol'],'strength_improvement_claimed':False,
        'no_test_driven_epoch_or_model_selection':True,'champion_updated':False,'new_PPO_decisions':0,'historical_comparison_not_pure_data_causality':True,'large_vs_small_architecture_and_encoding_not_pure_parameter_causality':True,
        'original_failed_evaluation_run_id':'20261117T100325Z_hs2-offline-test_789a7c','report_only_finalization_no_repeated_inference':True,'original_journal_sha256':digest}
    atomic_json(folder/'metrics.json',result)
    proof={'at':utcnow(),'complete':True,'original_failed_raw_and_cost_retained':result['original_failed_evaluation_run_id'],'original_journal':ref(journal),'metrics':ref(folder/'metrics.json'),'aligned_files_SHA_verified':verified,'missing_deck_hash_rows_repaired':len(recovered),'full800_scores_and_bootstrap_exact':True,'inference_BO3_repeated':0,'new_optimizer_steps':0,'no_new_scientific_evaluation_rows':True,'CPU_seconds':time.monotonic()-started}
    atomic_json(RETURN/'ORIGINAL800_REPORT_FINALIZED.json',proof)
    h['CPU_seconds_charged']+=proof['CPU_seconds'];s['budget_used']['cpu_job_wall_hours']+=proof['CPU_seconds']/3600;h['support_costs'].append(ref(RETURN/'ORIGINAL800_REPORT_FINALIZED.json'));h['prediction_test_result']=ref(folder/'metrics.json')
    h.update(status='prediction_test_complete',active_stage='heldout800_quality_passed' if result['prediction_admission_passed'] else 'heldout_quality_not_supported',next_action='Original selected predictor passed frozen800 gates; continue registered common-model native timing then fixed410 S1/S2' if result['prediction_admission_passed'] else 'Report all fixed800 variants; unchanged conditional search gate failed; stop')
    s['current_phase']='HS2_PREDICTION_TEST_COMPLETE';save(s);print(json.dumps({'report':proof,'selected_variant':selected,'quality_passed':result['prediction_admission_passed']}),flush=True)

if __name__=='__main__':main()
