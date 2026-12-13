"""Apply the fixed admission criteria to full-BO3 clustered attack pairs."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import time

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_history import ATTACK,load,publish
from scripts.hs4_loss_pair_report import EVALUATORS,contribution
from scripts.hs4_register import ref,verify
from scripts.hs4_value_control import LOCK


def read_rows(binding):
    return [json.loads(line) for line in verify(binding).read_bytes().splitlines()]


def cell(row):
    return row['opponent_id'],row['candidate_seat']


def attack_estimate(pairs,weights,counts,settings,worlds,which='combined',bootstrap=False):
    group=defaultdict(list)
    for row in pairs:
        banks=EVALUATORS if which=='combined' else (which,)
        group[cell(row)].append(np.mean([contribution(row,worlds,bank) for bank in banks],axis=0))
    if not group:
        return None
    total=np.zeros(12); rng=np.random.default_rng(settings['bootstrap_seed'])
    draws=np.zeros((settings['bootstrap_replicates'],len(total))) if bootstrap else None
    for (opp,seat),g in sorted(group.items()):
        n=len(g); target=counts[opp,seat]; weight=weights[opp]*target['triggers']/(2*target['sources']*n)
        values=np.asarray(g); total+=weight*values.sum(axis=0)
        if bootstrap:
            draws+=weight*(rng.multinomial(n,[1/n]*n,size=len(draws))@values)
    prop=lambda i,j: float(total[i]/total[j]) if total[j] else None
    result={'point':prop(0,1),'terminal_paired_coverage':prop(1,2),'censoring_mean_bounds':[prop(3,2),prop(4,2)],
             'prize_gain_change':{'own_this_turn':prop(6,5),'opponent_next_turn':prop(8,5),'own_following_turn':prop(10,5)}}
    if bootstrap:
        complete=draws[:,1]>0; full=draws[:,2]>0
        result['complete_pairs_CI95']=np.quantile(draws[complete,0]/draws[complete,1],[.025,.975]).tolist() if any(complete) else None
        result['conservative_CI95']=[float(np.quantile(draws[full,k]/draws[full,2],q))
            for k,q in ((3,.025),(4,.975))] if any(full) else None
    return result


def summarize(census,panel,pairs,roster,cfg):
    settings=cfg['analysis']; worlds=cfg['native']['terminal_worlds']; spec=cfg['development']
    fixed=panel['subjects']; prior={row['source_SHA256']:row for row in census}
    selected={row['source_SHA256']:row for row in fixed}; unique={row['source_SHA256'] for row in pairs}
    if (len(census)!=spec['sources'] or len(unique)!=len(pairs) or unique!=set(selected) or len(selected)!=len(fixed)
            or any(selected[row['source_SHA256']]!={k:row[k] for k in selected[row['source_SHA256']]} for row in pairs)
            or any(prior[row['source_SHA256']]['public_trajectory_SHA256']!=row['public_trajectory_SHA256'] for row in pairs)):
        raise ValueError('Independent paired journal does not match the frozen whole-source selection')
    counts=defaultdict(Counter)
    for row in census:
        counts[cell(row)].update(sources=1,triggers=int(bool(row['opportunities'])),duplicates=int(row['duplicate']))
    if (len(counts)!=16 or any(a['sources']!=spec['opponent_seat_BO3'] for a in counts.values())
            or panel['trigger_sources']!=sum(g['triggers'] for g in counts.values())
            or panel['duplicates']!=sum(g['duplicates'] for g in counts.values())):
        raise ValueError('Preregistered opportunity or seat counts no longer match the census')
    weights=roster['opponent_weights']
    estimate={name:attack_estimate(pairs,weights,counts,settings,worlds,name,bootstrap=True) for name in ('combined',*EVALUATORS)}
    status=Counter(r['status'] for r in pairs)
    robust=[r for r in pairs if sum(p['strict_missed_KO'] for p in r['mechanics'])>=settings['robust_mechanics_min_worlds']]
    covered=set(r['opponent_id'] for r in robust); seats=Counter(r['candidate_seat'] for r in robust)
    primary=estimate['combined'] or {}
    censors=primary.get('conservative_CI95')
    bank_ok=all(estimate[name] and estimate[name]['point'] is not None and estimate[name]['point']>0 for name in EVALUATORS)
    native=status['complete']/len(pairs) if pairs else 0.0
    g={'complete_new_sources_and_zero_duplicates':not panel['duplicates'],
       'predeclared_opportunity_support':len(pairs)>=settings['min_trigger_source_BO3'],
       'robust_native_KO_frequency_and_breadth':len(robust)>=settings['min_robust_KO_source_BO3'] and
           len(covered)>=settings['min_opponents'] and min(seats[0],seats[1])>=settings['min_per_seat'],
       'native_and_terminal_coverage':native>=settings['min_native_coverage'] and
           (primary.get('terminal_paired_coverage') or 0)>=settings['min_terminal_pair_coverage'],
       'practical_paired_gain':primary.get('point') is not None and primary['point']>=settings['minimum_gain'],
       'conservative_lower_above_zero':bool(censors and censors[0]>0),
       'both_fixed_responders_positive':bank_ok}
    subgroups={}
    for label in ('opponent_id','candidate_seat','result'):
        by=defaultdict(list)
        for row in pairs:
            by[str(row[label])].append(row)
        subgroups[label]={name:{'paired_BO3':len(rs),'robust_KO_BO3':sum(r in robust for r in rs),
            'results':attack_estimate(rs,weights,counts,settings,worlds)} for name,rs in sorted(by.items())}
    subgroups['A_action_family']={}
    for name,is_end in (('end_turn',True),('other_attack',False)):
        group=[r for r in pairs if (r['selected']['original_attack'] is None)==is_end]
        subgroups['A_action_family'][name]={'paired_BO3':len(group),'robust_KO_BO3':sum(r in robust for r in group),
            'results':attack_estimate(group,weights,counts,settings,worlds)}
    observed=[(row['selected']['target_hp'],item) for row in pairs for item in row['mechanics'] if item['status']=='matched']
    mechanical={'scheduled_worlds':len(pairs)*cfg['native']['mechanics_worlds'],'matched_worlds':len(observed),
        'strict_missed_worlds':sum(p['strict_missed_KO'] for _,p in observed),'robust_KO_BO3':len(robust),
        'robust_opponents':sorted(covered),'robust_by_seat':dict(seats),
        'mean_effective_target_HP_removed':{key:float(np.mean([hp-max(0,p[key]['remaining_hp_by_logs']) for hp,p in observed])) if observed else None
                              for key in ('A','alternative')},
        'KO_rate':{key:float(np.mean([p[key]['lethal_discard'] for _,p in observed])) if observed else None
                   for key in ('A','alternative')},
        'robust_subgroup_score':attack_estimate(robust,weights,counts,settings,worlds)}
    rate=sum(weights[opp]*g['triggers']/(2*g['sources']) for (opp,_),g in counts.items())
    return {'source_BO3':len(census),'trigger_BO3':panel['trigger_sources'],'paired_BO3':len(pairs),
        'source_actual_outcomes':dict(Counter(r['result'] for r in census)),
        'weighted_BO3_trigger_rate':rate,'duplicate_BO3':panel['duplicates'],
        'census_by_opponent_seat':{opp+'/'+str(seat):dict(g) for (opp,seat),g in sorted(counts.items())},
        'source_pair_statuses':dict(status),'native_coverage':native,'mechanics':mechanical,
        'scores':estimate,'subgroups':subgroups,'gates':g,'passed':all(g.values())}


def main():
    start=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='holdout_archived':
            raise ValueError('No sealed native attack pair can be opened')
        cfg=read_json(verify(phase['protocol'])); roster=read_json(verify(cfg['source_roster']))
        admission=read_json(verify(phase['paired_admission']))
        for binding in admission['runtime_bindings']:
            verify(binding)
        metrics=read_json(verify(phase['holdout_metrics']))
        if (not metrics['complete'] or metrics['protocol']!=phase['protocol'] or metrics['schedule']!=cfg['fresh_schedule'] or
                metrics['exclusion_index']!=phase['full_exclusions'] or any(metrics[k] for k in ('optimizer_steps','formal_BO3'))):
            raise ValueError('Attack pairing proof failed identity checks')
        census=read_rows(metrics['source_census'])
        panel=read_json(verify(metrics['fixed_panel'])); pairs=read_rows(metrics['pair_journal'])
        if (panel['protocol']!=phase['protocol'] or panel['source_census']!=metrics['source_census'] or
                (metrics['source_count'],metrics['scored_count'])!=(len(census),len(pairs))):
            raise ValueError('Fixed attack screen and executed branch counts disagree')
        data=summarize(census,panel,pairs,roster,cfg)
        result=ATTACK/'FRESH_PAIRED_RESULTS.json'
        atomic_json(result,{'at':utcnow(),'protocol':phase['protocol'],'pair_metrics':phase['holdout_metrics'],**data})
        stage='candidate_admitted' if data['passed'] else 'development_not_admitted'
        phase.update(status=stage,development_result=ref(result))
        publish(state,stage.upper(),'Freeze the one attack-rule agent and fresh independent validation' if data['passed'] else
            'Archive the confirmed mechanism and the failed fresh paired selection gate',start,[result])
        print(json.dumps({'results':ref(result),'gates':data['gates'],'scores':data['scores'],'mechanics':data['mechanics']}),flush=True)


if __name__=='__main__':
    main()
