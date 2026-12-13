"""Summarize the preregistered single-action native pairs by whole source BO3."""
from collections import Counter,defaultdict
import json
import numpy as np


EVALUATORS=('old_responder','rule_responder')
TACTICAL=((0,'own_net_prizes'),(0,'own_knockouts'),(1,'opp_net_prizes'),
          (1,'opp_knockouts'),(2,'own_net_prizes'),(2,'own_knockouts'))


def contribution(record,worlds,evaluator):
    paired=record['banks'].get(evaluator)
    rows=[] if paired is None else list(zip(paired['A'],paired['alternative'],strict=True))
    if paired is not None and len(rows)!=worlds:
        raise ValueError('Native counterfactual world count changed')
    result=np.zeros(6+len(TACTICAL))
    result[2]=worlds
    result[3:5]=(-(worlds-len(rows)),worlds-len(rows))
    for old,new in rows:
        a,b=old['terminal_score'],new['terminal_score']
        if a is not None and b is not None:
            result[:2]+=(b-a,1)
        result[3]+=(b if b is not None else 0)-(a if a is not None else 1)
        result[4]+=(b if b is not None else 1)-(a if a is not None else 0)
        if a is None or b is None:
            continue
        result[5]+=1
        for i,(window,name) in enumerate(TACTICAL,6):
            result[i]+=new['windows'][window].get(name,0)-old['windows'][window].get(name,0)
    return result


def index_sources(panel,journal):
    expected={p['source_SHA256']:p for p in panel['subjects']}
    seen=set(); by_mechanism=defaultdict(list)
    for row in (json.loads(line) for line in journal.open(encoding='utf-8')):
        key=row['source_SHA256']; planned=expected[key]
        if key in seen or row['public_trajectory_SHA256']!=planned['public_trajectory_SHA256']:
            raise ValueError('Repeated or mismatched native source trajectory')
        seen.add(key)
        found={}
        for root in row['roots']:
            name=root['mechanism']
            if name in found:
                raise ValueError('Multiple roots for one mechanism in a single source BO3')
            found[name]=root
        if {r['mechanism'] for r in planned['roots']}!=set(found):
            raise ValueError('Root set differs from the native preregistration')
        for root in planned['roots']:
            result=found[root['mechanism']]
            if any(result.get(k)!=v for k,v in root.items()):
                raise ValueError('Native action differs from the preregistered action')
            by_mechanism[root['mechanism']].append((planned,result))
    if seen!=set(expected):
        raise ValueError('Native output omitted whole-source BO3')
    return by_mechanism


def paired_stat(rows,weights,worlds,name,cfg,with_bootstrap=True):
    grouped=defaultdict(list)
    for source,record in rows:
        evaluators=EVALUATORS if name=='combined' else (name,)
        values=np.mean([contribution(record,worlds,key) for key in evaluators],axis=0)
        grouped[source['opponent_id'],source['candidate_seat']].append(values)
    mass=sum(weights[opp]/2 for opp,_ in grouped)
    if not mass:
        return None
    total=np.zeros(6+len(TACTICAL)); count=cfg['bootstrap_replicates']
    draws=np.zeros((count,len(total))) if with_bootstrap else None
    rng=np.random.default_rng(cfg['bootstrap_seed'])
    for (opponent,_),g in sorted(grouped.items()):
        n=len(g); values=np.asarray(g); v=weights[opponent]/(2*n*mass)
        total+=v*values.sum(axis=0)
        if with_bootstrap:
            draws+=v*(rng.multinomial(n,[1/n]*n,size=count)@values)
    point=None if not total[1] else float(total[0]/total[1])
    limits={}
    if with_bootstrap:
        good=draws[:,1]>0
        samples=draws[good,0]/draws[good,1]
        alpha=cfg['familywise_alpha']/cfg['preregistered_comparisons']/2
        limits={'CI95':np.quantile(samples,[.025,.975]).tolist() if len(samples) else None,
            'CI_familywise_95':np.quantile(samples,[alpha,1-alpha]).tolist() if len(samples) else None,
            'bootstrap_draws_with_terminal_pairs':len(samples)}
    return {'mean_score_difference':point,**limits,'BO3':len(rows),'terminal_coverage':float(total[1]/total[2]),
        'matched_target_roster_weight':mass,'paired_terminal_worst_best_bounds':(total[3:5]/total[2]).tolist(),
        'terminal_paired_tactical_deltas':{f'turn_{w}_{code}':float(total[i]/total[5]) if total[5] else None
                                          for i,(w,code) in enumerate(TACTICAL,6)}}


def report(panel,source_journal,cfg,roster):
    source=index_sources(panel,source_journal)
    weights=roster['opponent_weights']; gates=cfg['gates']; settings=cfg['pair_analysis']; worlds=cfg['native']['worlds']
    result={}
    for name in panel['selected_mechanisms']:
        rows=source[name]
        statuses=Counter(r['status'] for _,r in rows); success=[s for s,r in rows if r['status']=='complete']
        support={s['opponent_id'] for s in success}; seats=Counter(s['candidate_seat'] for s in success)
        native_coverage=len(success)/len(rows) if rows else 0
        props={key:paired_stat(rows,weights,worlds,key,settings) for key in ('combined',*EVALUATORS)}
        strata={}
        for label in ('opponent_id','candidate_seat','result'):
            groups=defaultdict(list)
            for s,r in rows:
                groups[str(s[label])].append((s,r))
            strata[label]={key:paired_stat(g,weights,worlds,'combined',settings,False) for key,g in sorted(groups.items())}
        main=props['combined']; lower=main.get('CI_familywise_95') if main else None
        passed={'native_and_terminal_coverage':bool(main and min(main['terminal_coverage'],native_coverage)>=gates['min_search_and_paired_terminal_coverage']),
                'source_support':len(success)>=gates['min_independent_BO3'] and len(support)>=cfg['screen']['minimum_opponents'] and len(seats)==2,
                'practical_delta':bool(main and main['mean_score_difference'] is not None and main['mean_score_difference']>=gates['minimum_development_gain']),
                'multiplicity_adjusted_lower_above_zero':bool(lower and lower[0]>0),
                'direction_agrees_between_evaluators':all(props[e] and props[e]['mean_score_difference'] is not None and
                                                         props[e]['mean_score_difference']>0 for e in EVALUATORS)}
        result[name]={'native_statuses':dict(statuses),'native_coverage':native_coverage,'successful_seats':dict(seats),
            'successful_opponents':sorted(support),'evaluators':props,'strata':strata,'gates':passed,'passed':all(passed.values())}
    eligible=[name for name in result if result[name]['passed']]
    selection=max(eligible,key=lambda name:(result[name]['evaluators']['combined']['CI_familywise_95'][0],
        result[name]['evaluators']['combined']['mean_score_difference'],name),default=None)
    return {'mechanisms':result,'one_mechanism_selected':selection,'fresh_holdout_opened':0,'formal_BO3':0}
