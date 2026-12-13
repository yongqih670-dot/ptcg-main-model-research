"""Evaluate incremental selection only where the frozen searches disagree."""
from collections import Counter
from statistics import variance

from scripts.hs4_attack_continuity_report import conditional_weights
from scripts.hs4_attack_follow_report import paired_boot
from scripts.hs4_prize_validation_report import diff_bounds,evaluate,gates


def incremental(rows,census,roster,statistics):
    changed=[]; affected=set(); judge_values=[]; cells=Counter(); total=0; valid=0
    for row in rows:
        result=row['native']
        if not result:
            continue
        ref=result['choice']['prior']['index']; new=result['choice']['corrected']['index']
        if ref==new:
            continue
        local={'old':[],'rule':[],'mixed':[],'lower':[],'upper':[]}
        for judge,pairs in result['terminal'].items():
            for pair in pairs:
                w,lo,hi=diff_bounds(pair[ref],pair[new])
                local[judge].append(w); local['mixed'].append(w)
                local['lower'].append(lo); local['upper'].append(hi)
                total+=1; valid+=w is not None
        scores=[x for x in local['mixed'] if x is not None]
        if scores:
            judge_values.append(sum(scores)/len(scores))
        changed.append((row,local))
        affected.add(row['source_SHA256']); cells[(row['opponent_id'],row['candidate_seat'])]+=1
    scores={}
    if changed:
        weights=conditional_weights(census,[row for row,_ in changed],roster)
        scores=paired_boot(changed,weights,list(changed[0][1]),statistics)
    full_weights={k:roster['opponent_weights'][k[0]]/2 for k in
                  {(s['opponent_id'],s['candidate_seat']) for s in census}}
    exposure=paired_boot([(r,{'disagree':[int(r['source_SHA256'] in affected)]}) for r in census],
                         full_weights,['disagree'],statistics)['disagree']
    ci=([scores['lower']['CI95'][0],scores['upper']['CI95'][1]]
        if scores and scores['lower']['CI95'] and scores['upper']['CI95'] else None)
    return {'disagreement_BO3':len(changed),'by_opponent':len({k[0] for k in cells}),
            'by_seat':{s:sum(n for (_,k),n in cells.items() if s==k) for s in (0,1)},
            'fraction_complete_source_disagreement':exposure,'paired_terminal_coverage':valid/max(1,total),
            'point_and_CI_on_disagreements':scores,'CI95_conservative':ci,
            'sample_variance':variance(judge_values) if len(judge_values)>1 else None}


def evaluate_both(rows,census,roster,cfg):
    result=evaluate(rows,census,roster,cfg)
    result['incremental_selection']=incremental(rows,census,roster,cfg['bootstrap'])
    return result


def joint_gates(result,thresholds):
    base=gates(result,thresholds); r=result['incremental_selection']; estimator=r['point_and_CI_on_disagreements']
    lower=r['CI95_conservative']
    seat=r['by_seat']; any_seat=lambda i:seat.get(i,seat.get(str(i),0))
    estimates=lambda key:estimator.get(key,{}).get('point')
    base['selection_vs_retreat']={
        'minimum_disagreements':r['disagreement_BO3']>=thresholds['minimum_changed_sources'],
        'opponent_and_seat_overlap':r['by_opponent']>=thresholds['minimum_changed_opponents']
            and min(any_seat(0),any_seat(1))>=thresholds['minimum_changed_per_seat'],
        'terminal_coverage':r['paired_terminal_coverage']>=thresholds['minimum_terminal_coverage'],
        'minimum_incremental_effect':estimates('mixed') is not None and estimates('mixed')>=thresholds['min_changed_terminal_gain'],
        'lower_95CI_positive':bool(lower and lower[0]>0),
        'both_evaluators_positive':all(estimates(j) is not None and estimates(j)>0 for j in ('old','rule'))}
    return base
