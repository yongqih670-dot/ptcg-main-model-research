"""Open the one preregistered independent attack decision and causal check."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_follow_control import FOLLOW,load,publish
from scripts.hs4_attack_follow_report import (JUDGES,conservative_limits,group_weights,paired_boot,read_rows,
                                             structural_contrasts,terminal_delta)
from scripts.hs4_register import ref,verify
from scripts.hs4_value_control import LOCK


def choice_metrics(rows,weights,cfg):
    plan=cfg['validation']; worlds=cfg['native']['terminal_worlds']; settings=cfg['analysis']; guard=plan['guard']
    all_cases=[]; selected=[]; declined=[]; support=Counter(); opp=Counter(); eligible=Counter(); change_count=Counter()
    scored=0; covered=0
    for row in rows:
        key=(row['opponent_id'],row['candidate_seat']); eligible[key]+=1
        determines=row['public_conditions']; changes=bool(determines and determines['attack_if'][guard])
        sims={w['world']:w['arms'] for w in row['traces'] if w['status']=='complete'}
        item=defaultdict(list); primary=defaultdict(list)
        for i in range(worlds):
            world=sims.get(i)
            if changes and world:
                covered+=1
            for judge in JUDGES:
                result=world.get(judge) if world else None
                delta=terminal_delta(result) if result else None
                lo,hi=conservative_limits(result) if result else (-1.,1.)
                item['guard_vs_A'].append(delta if changes else 0.)
                item['always_attack_vs_A'].append(delta)
                item['guard_vs_always_attack'].append(0. if changes else -delta if delta is not None else None)
                if changes and delta is not None:
                    scored+=1
                primary[judge].append(delta); primary['mixed'].append(delta)
                primary['pessimistic'].append(lo); primary['optimistic'].append(hi)
        all_cases.append((row,item))
        if changes:
            support[row['candidate_seat']]+=1; opp[row['opponent_id']]+=1; change_count[key]+=1
            selected.append((row,primary))
        else:
            declined.append((row,primary))
    selected_weights={cell:value*change_count[cell]/eligible[cell] for cell,value in weights.items() if eligible[cell]}
    declined_weights={cell:value*(1-change_count[cell]/eligible[cell]) for cell,value in weights.items() if eligible[cell]}
    params=['mixed','pessimistic','optimistic',*JUDGES]
    filtered=paired_boot(selected,selected_weights,params,settings)
    refused=paired_boot(declined,declined_weights,params,settings)
    overall=paired_boot(all_cases,weights,['guard_vs_A','always_attack_vs_A','guard_vs_always_attack'],settings)
    changed=len(selected); denom=worlds*changed; own=filtered['mixed']['point']
    complete_fps=all(r.get('public_conditions') is not None for r in rows)
    support_g=(changed>=plan['min_changed'] and len(opp)>=plan['min_opp'] and min(support[0],support[1])>=plan['min_seat'])
    both_judges=all(filtered[key]['point'] is not None and filtered[key]['point']>0 for key in JUDGES)
    pessim,optim=filtered['pessimistic']['CI95'],filtered['optimistic']['CI95']
    lower=pessim[0] if pessim else None; upper=optim[1] if optim else None
    better=overall['guard_vs_always_attack']['point']
    flags={'development_admitted_named_guard':plan['development_admitted_guard']==guard,'public_features_complete':complete_fps,
           'changed_source_support':support_g,
           'native_coverage':bool(denom and covered/denom>=plan['min_coverage']),
           'terminal_coverage':bool(denom and scored/(2*denom)>=plan['min_coverage']),
           'main_practical_gain':own is not None and own>=plan['min_gain'],'positive_conservative_lower':lower is not None and lower>0,
           'both_responders_positive':both_judges,'positive_point_vs_always_attack':better is not None and better>0}
    return {'guard':guard,'changed_sources':changed,'declined_sources':len(declined),'by_seat':dict(support),
        'by_opponent':dict(opp),'changed_native_coverage':covered/denom if denom else 0.,
        'changed_terminal_coverage':scored/(denom*2) if denom else 0.,
        'changed_root_estimands':filtered,'declined_root_estimands':refused,'all_trigger_estimands':overall,
        'changed_conservative_CI95':[lower,upper],'gates':flags}


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='independent_archived':
            raise ValueError('No sealed fresh validation is eligible for opening')
        contract=read_json(verify(phase['independent_protocol'])); m=read_json(verify(phase['independent_metrics']))
        for binding in contract['runtime_bindings']:
            verify(binding)
        roster=read_json(verify(contract['source_roster'])); schedule=read_json(verify(contract['fresh_schedule']))
        manifest=read_json(verify(m['source_manifest'])); panel=read_json(verify(m['panel']))
        census=read_rows(m['census']); routes=read_rows(m['route_journal']); verify(m['source_archive']); verify(m['source_score_journal'])
        count=contract['validation']['sources']; cell=contract['validation']['per_opponent_seat']
        expected={(o['opponent_id'],seat):cell for o in schedule['opponents'] for seat in (0,1)}
        if (m['protocol']!=phase['independent_protocol'] or panel['protocol']!=m['protocol']
                or manifest['schedule']!=contract['fresh_schedule'] or not manifest['normal_complete'] or panel['census']!=m['census']
                or any(m[k] for k in ('optimizer_steps','official_BO3_strength_credit'))
                or len(census)!=count or len(manifest['subjects'])!=count or len(routes)!=m['paired_BO3']
                or [r['source_SHA256'] for r in routes]!=[r['source_SHA256'] for r in panel['subjects']]
                or Counter((r['opponent_id'],r['candidate_seat']) for r in census)!=expected):
            raise ValueError('Independent journal differs from the preregistered whole-source identity')
        weights=group_weights(census,roster)
        effects=structural_contrasts(routes,weights,contract['analysis']); cases=effects.pop('examples')
        result=choice_metrics(routes,weights,contract)
        result['gates']['complete_no_duplicate_BO3']=(not m['source_duplicates'] and panel['unique_complete_BO3']==count)
        result['passed']=all(result['gates'].values())
        target=FOLLOW/'INDEPENDENT_RESULTS.json'; witnesses=FOLLOW/'INDEPENDENT_DIVERGENCES.json'
        atomic_json(witnesses,{'at':utcnow(),'protocol':phase['independent_protocol'],'examples':cases})
        atomic_json(target,{'at':utcnow(),'protocol':phase['independent_protocol'],'metrics':phase['independent_metrics'],
            'source_BO3':count,'new_duplicates':m['source_duplicates'],'paired_BO3':len(routes),'examples':ref(witnesses),
            'mechanism':effects,**result})
        phase.update(status='formal_admitted' if result['passed'] else 'independent_not_admitted',independent_result=ref(target))
        publish(state,phase['status'].upper(),'Run the one authorized official comparison' if result['passed'] else
            'Archive the independent negative result with the causes',began,[target,witnesses])
        print(json.dumps({'independent':ref(target),'sources':count,'paired':len(routes),'guard':result['guard'],
                          'gates':result['gates'],'point':result['changed_root_estimands']['mixed'],
                          'bounds':result['changed_conservative_CI95']}),flush=True)


if __name__=='__main__':
    main()
