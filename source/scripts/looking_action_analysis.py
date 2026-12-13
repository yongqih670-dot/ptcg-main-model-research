"""Make the frozen one-component action training decision for DH4."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.decision_opportunity_review import interval
from scripts.hs4_register import ref,verify
from scripts.hs4_value_control import LOCK
from scripts.looking_prior_control import GIB,STUDY,journals,publish,state_for_study


def review():
    start=time.monotonic()
    with exclusive(LOCK):
        state=state_for_study();h=state['forward_phases']['DH4']
        if h['status']!='action_dev_complete':raise ValueError('The action opportunity sample is not closed')
        cfg=read_json(verify(h['action_binding'])); expected=read_json(verify(cfg['schedule'])); ref_rows,rows=journals(h,'action_dev')
        for item in cfg['runtime']:verify(item)
        if [r['task'] for r in rows]!=expected['tasks'] or set(expected['excluded_trace_sha256']).intersection(r['source_trace_sha256'] for r in rows):
            raise ValueError('Action development sources differ from the disjoint frozen schedule')
        categories=Counter(); by_category=defaultdict(list); supports=Counter(); num_term=denom_term=0
        comparisons={'public_vs_off':[],'hand_vs_public':[],'hand_vs_off':[]}; outcomes=Counter(); legacy_diff=defaultdict(list)
        for row in rows:
            sample=row.get('root') or {}; task=row['task']; kinds=sample.get('classification','uncertain')
            categories[kinds]+=1; by_category[kinds].append((task['opponent'],task['seat']))
            outcomes[row['result']]+=1
            supports['source_with_a_legal_alternative']+=row['prompts_with_full_alternative']>0
            supports['candidate_opportunity_prompts']+=row['prompts_with_full_alternative']
            active=sample.get('status')=='scored';supports['scored_representative_roots']+=active
            supports['has_independent_distinct_compatible_hand']+=active and sample['compatible_hand_condition_id'] is not None
            if not active:supports[sample.get('reason','no_representative_root')]+=1
            else:
                for bank in (sample['independent_actual_bank'],sample['independent_alternative_bank']):
                    if bank is None:continue
                    num_term+=sum(t[0] is not None for w in bank['panel'] for t in w)
                    denom_term+=sum(len(w) for w in bank['panel'])
                panel=sample['independent_actual_bank']['panel'][0]; debug=sample['independent_actual_bank']
                for key in ('same_world_old','same_world_learned'):
                    if debug[key] and all(x[0] is not None for x in panel+debug[key]):
                        legacy_diff[key].extend(((panel[i][0]-panel[0][0])-(debug[key][i][0]-debug[key][0][0])) for i in range(1,len(panel)))
            if not row['eligible_prompts']:continue
            intended={'public_vs_off':active and sample['pick_public']!=0,
                      'hand_vs_public':active and sample['pick_factual_hand']!=sample['pick_public'],
                      'hand_vs_off':active and sample['pick_factual_hand']!=0}
            for k in comparisons:
                comparisons[k].append({'seat':task['seat'],'opponent':task['opponent'],'changed':intended[k],
                                       'diff':sample[k] if active else [0.,0.,0.],'weight':row['eligible_prompts']})
        schema=('gain','conservative_lower','conservative_upper')
        estimates={k:{'all_eligible':interval(v,schema,'diff','weight'),
                      'actual_changed':interval([r for r in v if r['changed']],schema,'diff'),
                      'changed_BO3':sum(r['changed'] for r in v)} for k,v in comparisons.items()}
        gate=cfg['opportunity_admission'];adequate={
            'representative_roots':supports['scored_representative_roots']/len(rows)>=gate['minimum_representative_scored_coverage'],
            'terminal_scores':bool(denom_term and num_term/denom_term>=gate['minimum_terminal_label_coverage'])}
        choose=[];track={}
        for label,metric in (('public_gain','public_vs_off'),('hand_flip','hand_vs_public')):
            examples=by_category[label];results=estimates[metric];total=results['all_eligible'];changed=results['actual_changed']
            passes={'clusters':len(examples)>=gate['minimum_robust_category_sources'],
                     'opponents':len({opponent for opponent,_ in examples})>=gate['minimum_opponents'],
                     'both_seats':all(sum(seat==s for _,seat in examples)>=gate['minimum_each_seat'] for s in (0,1)),
                     'all_eligible':bool(total and total['point']['gain']>=gate['minimum_positive_chooser_increment_all_eligible']
                                         and total['censoring_inclusive_95'][0]>0),
                     'actual_changes':bool(changed and changed['point']['gain']>=gate['minimum_gain_when_actually_changed']
                                            and changed['censoring_inclusive_95'][0]>0)}
            track[label]=passes
            if all(adequate.values()) and all(passes.values()):choose.append((total['censoring_inclusive_95'][0],label))
        winner=max(choose,default=(0,None))[1];status='training_component_selected' if winner else 'closed_action_development'
        out=STUDY/'ACTION_DEVELOPMENT_RESULT.json'
        atomic_json(out,{'at':utcnow(),'binding':h['action_binding'],'calibration':h['calibration'],'independent_chunks':ref_rows,
            'source_BO3':len(rows),'factual_full_BO3_outcomes':dict(outcomes),'counts':dict(supports),
            'categories_per_assayed_BO3':dict(categories),'per_100_tested_source_BO3':{k:100*categories[k]/len(rows) for k in ('original_empirical','public_gain','hand_flip','uncertain')},
            'tested_scope':'One representative root per full BO3. Exact candidate counts over source chronology are broader than the assayed roots. Game utility gains from simulations are not series win rates.',
            'native_terminal_branches':num_term,'planned_terminal_branches':denom_term,'gain_intervals':estimates,
            'legacy_first_score_world_mean_relative_delta':{k:{'count':len(v),'mean':sum(v)/len(v)} for k,v in legacy_diff.items() if v},
            'technical_gates':adequate,'opportunity_gates':track,'selected_correction_family':winner,'classification':status,
            'action_blind_opened':0,'formal_BO3':0})
        h['action_review']=ref(out);state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=out.stat().st_size/GIB
        publish(state,h,status,'Train a single evidence-backed component before new validation' if winner else 'Archive failed development thresholds without opening the candidate holdout')
        print(json.dumps({'artifact':h['action_review'],'status':status,'sources':len(rows),'categories':dict(categories),'gates':track}),flush=True)


if __name__=='__main__':review()
