"""Frozen weighted opponent/seat whole-BO3 PF1 comparisons, no selection."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
from ptcg_lab.io import read_json,read_series,atomic_json,sha256,utcnow
from ptcg_lab import evaluate
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118'

def main():
    s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['PF1'];assert not s['active_run_id'] and all(v['complete'] for v in h['evaluation_progress'].values());schedule=read_json(BASE/'EVAL_SCHEDULE_FROZEN.json')
    rows={arm:read_series(BASE/('eval-'+arm)/'series.jsonl') for arm in ('D','S3','S4')};assert all(len(v)==1640 and len({r['series_id'] for r in v})==1640 for v in rows.values())
    reliable=all(r['result']!='error' and r['statuses']==['DONE','DONE'] and not r['policy_invalid_count'] and not r.get('internal_random_fallback_count',0) for v in rows.values() for r in v)
    comparisons={};scores={arm:0. for arm in rows}
    for opponent,weight in schedule['weights'].items():
        for arm in rows:
            selected=[r for r in rows[arm] if r['opponent_id']==opponent];assert len(selected)==40;scores[arm]+=weight*np.mean([1. if r['result']=='win' else .5 if r['result']=='draw' else 0. for r in selected])
    for left,right,seed in [('S4','S3',2026111801),('S4','D',2026111802),('S3','D',2026111803)]:
        rng=np.random.default_rng(seed);samples=np.zeros(20000);point=0.
        for opponent,weight in schedule['weights'].items():
            for seat in (0,1):
                def values(arm):
                    subset=[r for r in rows[arm] if r['opponent_id']==opponent and r['candidate_seat']==seat];assert len(subset)==20
                    return np.asarray([1. if r['result']=='win' else .5 if r['result']=='draw' else 0. for r in subset])
                a,b=values(left),values(right);point+=.5*weight*(a.mean()-b.mean())
                for start in range(0,20000,500):samples[start:start+500]+=.5*weight*(a[rng.integers(20,size=(500,20))].mean(1)-b[rng.integers(20,size=(500,20))].mean(1))
        interval=np.quantile(samples,[.025,.975]).tolist();comparisons[left+'_minus_'+right]={'point_score_gain':float(point),'CI95':interval,'passes_frozen_gate':bool(reliable and point>=.05 and interval[0]>0),'bootstrap_replicates':20000,'seed':seed,'unit':'whole BO3, opponent/physical-seat strata, independent arms','environment_pairing_claimed':False}
    passed=all(comparisons[key]['passes_frozen_gate'] for key in ('S4_minus_S3','S4_minus_D'))
    classification='improved_on_known_panel' if passed else 'regressed' if reliable and comparisons['S4_minus_D']['CI95'][1]<0 else 'inconclusive' if reliable else 'invalid_experiment'
    result={'at':utcnow(),'complete':True,'reliable':reliable,'classification':classification,'prediction_input_strength_gate_passed':passed,'actual_complete_BO3':4920,'new_training':h['arms'],'summaries':{k:evaluate.summarize(v) for k,v in rows.items()},'fixed_weight_scores':scores,'comparisons':comparisons,'original_D410_exact_reuse_receipt':{'path':(BASE/'D410_EXACT_REUSE_ACCEPTED.json').relative_to(ROOT).as_posix(),'sha256':sha256(BASE/'D410_EXACT_REUSE_ACCEPTED.json')},'all_original_errors_failures_costs_and_negative_results_retained':True,'search_route_previously_failed_and_not_relabelled_passed':True,'known_development_panel_and_training_opponent_overlap':True,'independent_final_strength_evidence':False,'no_champion_submission_or_final_pool_access':True,'next_action':'Report fixed experiment and stop; no further science automatically authorized by these results'}
    if h.get('matched_startup_amendment'):
        result.update(accepted_forward_startup_amendment=h['matched_startup_amendment'],original_batching_deviation=h['repair_hold'],exact_original_8192_startup_protocol_conformance=False,both_arms_common_one_complete_BO3_startup_rule=True)
    path=BASE/'PF1_S3_S4_COMPARISON_RESULTS.json';atomic_json(path,result);h.update(status='complete_'+classification,comparison_result={'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)},scientific_training_admitted=False,next_action=result['next_action']);s.update(current_phase='PF1_COMPLETE',next_action=result['next_action'],updated_at=utcnow());atomic_json(ROOT/'research/autonomy/state.json',s)
    l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),current_phase=s['current_phase'],PF1=h,next_action=s['next_action'],budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',l);print(json.dumps({'classification':classification,'scores':scores,'comparisons':comparisons}),flush=True)
if __name__=='__main__':main()
