"""Schedule an independent native panel and apply the registered ranking readout."""
from collections import Counter, defaultdict
from pathlib import Path
import gzip
import json
import random
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.damage_counter_expansion import ledger
from scripts.hs2_hand_outcome_control import launch, publish
from scripts.hs2_hand_outcome_data import STAGE, STUDY
from scripts.hs2_hand_outcome_report import intervals
from scripts.hs4_register import ref, verify
from scripts.ko_guard_terminal_control import paired
from scripts.looking_prior_control import GIB, LOCK, state_for_study
from scripts.phantom_followup_control import rows


def read_lanes(receipt):
    return [r for lane in read_json(verify(receipt))['lanes']
            for r in ledger(read_json(verify(lane))['journal'])]


def freeze(state,phase):
    protocol=read_json(verify(phase['protocol']))
    panel=read_json(verify(protocol['official_sorting_panel']))['opponents']
    endpoints=read_json(verify(phase['endpoints']))
    for row in endpoints['paired_seeds']:
        verify(row['endpoint'])
    names=list(panel)
    assignments=[(name,seat,repeat) for name in names for seat in (0,1) for repeat in range(4)]
    random.Random(202612061300).shuffle(assignments)
    tasks=[{'task':{'id':1010000+i,'opponent':name,'seat':seat,'replicate':repeat,'matched_slot':1010000+i,
                   'mode':'off','policy_seed':202612061900+2*i}} for i,(name,seat,repeat) in enumerate(assignments)]
    if len(tasks)!=64:
        raise ValueError('Require the unchanged eight-opponent balanced panel')
    exclusion=set(read_json(verify(protocol['sorting_exclusion_parent']))['excluded_full_BO3'])
    old_rows=[]
    for tag in ('DH6_PHANTOM_ACTIVE_ENERGY','DH6_PHANTOM_REACTION'):
        old_rows.extend(rows(state['forward_phases'][tag],'survey'))
    exclusion.update(row['source_trace_sha256'] for row in old_rows)
    chosen={}
    for row in old_rows:
        task=row['task']
        if row['opportunities'] and task['opponent'] not in chosen:
            chosen[task['opponent']]=row
    smoke=list(chosen.values())[:8]
    path=STUDY/'ACTION_BINDING.json'
    files=('scripts/hs2_hand_outcome_sort.py','scripts/hs2_hand_outcome_sort_control.py',
           'scripts/panel_response_worker.py','scripts/split_ko_public_shadow.py',
           'ptcg_lab/hs4_repaired_prior.py','ptcg_lab/own_looking_prior.py','ptcg_lab/hs2_hand_outcome.py')
    atomic_json(path,{'at':utcnow(),'protocol':phase['protocol'],'endpoints':phase['endpoints'],
        'tasks':tasks,'excluded_panel_actor_trajectories':sorted(exclusion),'smoke_old_only':smoke,
        'prediction_blind':phase.get('prediction_report'),'runtime':[ref(ROOT/f) for f in files],
        'assurance':'Register all 64 official sources before opening fresh roots. Every eligible chosen root is scored or counted unavailable. All thresholds, worlds, fixed challenger selection and selection/terminal seeds stay as defined in the parent.'})
    phase['sorting_binding']=ref(path)
    state['budget_used']['new_workspace_artifacts_gib']+=path.stat().st_size/GIB
    publish(state,phase,'sorting_bound','Run the historical paired native smoke independent of the main result')
    print(phase['sorting_binding'],{'fresh_sources':len(tasks),'old_smoke':len(smoke)},flush=True)


def comparison(worlds,alt,base):
    if alt==base:
        return [0.,0.,0.]
    return paired(worlds,str(alt),str(base))['paired_point']


def answer(banks):
    worlds=[row for b in banks for row in b]
    both=paired(worlds,'1','0')
    each=[paired(b,'1','0')['paired_point'][0] for b in banks]
    lower,upper=both['conservative_95']
    if lower>0 and both['paired_point'][0]>=.025 and min(each)>0:
        return 1
    if upper<0 and both['paired_point'][0]<=-.025 and max(each)<0:
        return 0
    return None


def review(state,phase):
    p=read_json(verify(phase['sorting_binding']))
    final=read_lanes(phase['sorting'])
    if sorted((r['task'] for r in final),key=lambda x:x['id'])!=sorted((r['task'] for r in p['tasks']),key=lambda x:x['id']):
        raise ValueError('The independent complete BO3 roster does not match the binding')
    digests={r['source_trace_sha256'] for r in final}
    if len(digests)!=64 or digests.intersection(p['excluded_panel_actor_trajectories']):
        raise ValueError('At least one official sorting source overlaps the historical panel archive')
    main=set()
    if p['prediction_blind']:
        fresh=read_json(verify(p['prediction_blind']))
        with gzip.open(verify(fresh['raw_paired_frames']),'rt',encoding='utf-8') as handle:
            main.update(json.loads(line)['fingerprint'] for line in handle)
    matching=[r['complete_public_trajectory'] for r in final if 'complete_public_trajectory' in r]
    inventory=read_json(verify(phase['inventory']))
    disallowed=main|set(inventory['protected_public_trajectories'])
    if len(set(matching))!=len(matching) or set(matching).intersection(disallowed):
        raise ValueError('The sorting complete trajectory overlaps any prediction set')
    counters=defaultdict(Counter)
    value_sets=defaultdict(list)
    summary=[]
    for row in final:
        record={'task':row['task'],'step':row.get('step'),'status':row['status'],
                'eligible_roots':row.get('eligible_roots',0),'conditions':{}}
        off=row.get('public_score_choice')
        for name,m in row.get('conditions',{}).items():
            counts=counters[name]
            counts['conditions_available']+=1
            truth=m['model_choice']
            banks=m['terminal_banks']
            if off is None or truth is None or len(banks)!=2:
                counts['unscored_choice']+=1
                continue
            worlds=[r for b in banks for r in b]
            if [len(b) for b in banks]!=[4,4]:
                raise ValueError('Action scoring world counts differ from the bound design')
            counts.update(roots=1,off_truth_disagreements=off!=truth,off_moves_from_original=off!=0,
                          truth_moves_from_original=truth!=0,terminal_pairs_scheduled=len(worlds),
                          terminal_pairs_complete=sum(all(a['terminal'] is not None for a in w['arms'].values()) for w in worlds))
            label=answer(banks)
            choice_base=0
            values=[comparison(worlds,truth,off),comparison(worlds,truth,choice_base),comparison(worlds,off,choice_base)]
            summary_key=(row['task']['opponent'],row['task']['seat'])
            value_sets[name].append((summary_key,values))
            state_value='uncertain' if label is None else 'classified'
            counts[state_value]+=1
            for tag,action in (('off',off),('truth',truth),('original',0)):
                counts[f'{tag}_right']+=label is not None and action==label
                counts[f'{tag}_wrong']+=label is not None and action!=label
            record['conditions'][name]={'off_choice':off,'truth_choice':truth,'reference_choice':label,
                                        'truth_off_truthOriginal_offOriginal':values}
        a,b=(record['conditions'].get(name) for name in ('factual','compatible_alternate'))
        if a and b:
            counters['two_hands']['scored']+=1
            switches=a['truth_choice']!=b['truth_choice']
            counters['two_hands']['truth_ranking_flips']+=switches
            confirmed=(a['reference_choice'] is not None and b['reference_choice'] is not None
                       and a['reference_choice']!=b['reference_choice'])
            counters['two_hands']['independently_supported_flips']+=confirmed
            counters['two_hands']['independently_supported_and_model_flips']+=(
                confirmed and a['reference_choice']==a['truth_choice'] and b['reference_choice']==b['truth_choice'])
        summary.append(record)
    estimates={}
    endpoints=('truth_minus_off','truth_minus_original','off_minus_original')
    for tag,values in value_sets.items():
        stats=intervals([sum(v,[]) for _,v in values],[str(key) for key,_ in values],202612061331)
        estimates[tag]={endpoint:{'point':stats[i*3]['point'],
                                  'censoring_inclusive_95':[stats[i*3+1]['95_interval'][0],stats[i*3+2]['95_interval'][1]]}
                        for i,endpoint in enumerate(endpoints)}
    readout=STUDY/'SORTING_READOUT.json'
    atomic_json(readout,{'at':utcnow(),'binding':phase['sorting_binding'],'source_results':phase['sorting'],
        'fixed_balanced_BO3_sources':len(final),'complete_source_cells':sorted([o,s,n] for (o,s),n in
            Counter((r['task']['opponent'],r['task']['seat']) for r in final).items()),
        'status_counts':dict(Counter(r['status'] for r in final)),'candidate_root_population':sum(r.get('eligible_roots',0) for r in final),
        'comparison_counts':dict(counters),'conditional_terminal_deltas':estimates,'per_source':summary,
        'scope':'Manual Basic Energy attachment to another eligible target. Primary sorting estimand is scoreable factual current hands. Separate mixed synthetic-hand estimand, with no match-win claim.'})
    phase['sorting_report']=ref(readout)
    state['budget_used']['new_workspace_artifacts_gib']+=readout.stat().st_size/GIB
    publish(state,phase,'sorting_complete_reported','Write separate prediction and action ranking conclusions')
    print(phase['sorting_report'],dict(counters),estimates,flush=True)


def control():
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'][STAGE]
        if phase['status']=='prediction_complete':
            freeze(state,phase)
        if phase['status'] in ('sorting_bound','sorting_smoke_failed'):
            p=read_json(verify(phase['sorting_binding']))
            launch(state,phase,'sorting_smoke',p['smoke_old_only'],'scripts/hs2_hand_outcome_sort.py',4500,
                   {'sorting_binding':phase['sorting_binding']})
        if phase['status']=='sorting_smoke_complete':
            pilot=read_lanes(phase['sorting_smoke'])
            supported=sum(bool(r.get('conditions',{}).get('factual',{}).get('terminal_banks')) for r in pilot)
            if not supported:
                raise ValueError('No old native factual root has a valid leaf and terminal bank')
            print({'old_smoke_factual_roots':supported,'old_smoke_total':len(pilot)},flush=True)
            plan=read_json(verify(phase['sorting_binding']))
            launch(state,phase,'sorting',plan['tasks'],'scripts/hs2_hand_outcome_sort.py',10800,
                   {'sorting_binding':phase['sorting_binding']})
        if phase['status']=='sorting_complete':
            review(state,phase)


if __name__=='__main__':
    control()
