"""Audit factual calibration and fixed whole-source continuity contrasts."""
from collections import Counter,defaultdict
import json
from math import ceil
from pathlib import Path
import sys
import time

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs4_attack_continuity import GUARDS
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_continuity_control import STUDY,load,publish
from scripts.hs4_attack_follow_report import conservative_limits,paired_boot,read_rows,terminal_delta
from scripts.hs4_register import ref,verify
from scripts.hs4_value_control import LOCK

JUDGES=('old','rule')


def key(row):
    return row['opponent_id'],row['candidate_seat']


def conditional_weights(census,chosen,roster):
    scheduled=Counter(key(r) for r in census); counts=Counter(key(r) for r in chosen)
    return {cell:roster['opponent_weights'][cell[0]]/2*counts[cell]/n for cell,n in scheduled.items()}


def calibrate(rows,census,roster,cfg,stats):
    measured=[]; labels=('opp_prize','A_prize','A_legal_at_entry','A_attack_reached','A_attack_executed','A_effective_attack','early_terminal')
    def events(r):
        return dict(zip(labels,(r['prize_windows'][1].get('opponent',0)>0,r['prize_windows'][2].get('A',0)>0,
            r['next_own_entry_legal'],r['next_own_attack_reached'],r['next_own_attack_executed'],
            r['original_effective_attack'] or r['replacement_effective_attack'],r['next_own_status']=='early_terminal'),strict=True))
    for row in rows:
        fact=row['fact_A']
        if fact['next_own_status']=='censored':
            continue
        p={}
        for judge in JUDGES:
            p[judge]=[events(w['A']) for w in row['mechanics'].get(judge,())
                      if w['status']=='complete' and w['A']['next_own_status']!='censored']
        if min(map(len,p.values())) < cfg['native']['mechanics_worlds']//2:
            continue
        observed=events(fact); sample={}
        for label in labels:
            means={judge:sum(int(w[label]) for w in values)/len(values) for judge,values in p.items()}
            means['mean']=(means['old']+means['rule'])/2
            f=int(observed[label]); sample[label+'/factual']=[f]
            for name,value in means.items():
                sample[label+'/'+name+'_prob']=[value]
                sample[label+'/'+name+'_bias']=[value-f]
                sample[label+'/'+name+'_brier']=[(value-f)**2]
        measured.append((row,sample))
    names=list(measured[0][1]) if measured else [label+'/mean_bias' for label in labels]
    report=paired_boot(measured,conditional_weights(census,[r for r,_ in measured],roster),names,stats)
    error=report['opp_prize/mean_bias']['point']
    return {'reproduced_factual_BO3':len(measured),'scope':'The factual A path is an actual complete source and the other arms are simulation. Calibration uses baseline skipped action only.',
            'series_cluster_metrics':report,'passed':len(measured)>=cfg['analysis']['minimum_good_calibration_source_BO3']
            and error is not None and abs(error)<=cfg['analysis']['max_absolute_factual_prize_probability_bias']}


def threat_labels(rows,census,roster,stats):
    output=[]; complete=Counter(); buckets=Counter()
    for row in rows:
        m=defaultdict(list)
        for judge in JUDGES:
            for pair in row['mechanics'].get(judge,()):
                if pair['status']!='complete':
                    complete['missing']+=1;continue
                a,b=(pair[x] for x in ('A','attack')); complete['native_mechanic_pairs']+=1
                buckets['A/'+a['next_own_status']]+=1; buckets['attack/'+b['next_own_status']]+=1
                for role,d in (('A',a),('attack',b)):
                    entry=d['next_own_entry']
                    m[role+'/root_target_KO'].append(float(d['root_target_KO']))
                    m[role+'/original_at_next_entry'].append(float(entry['original_still_on_board']) if entry else None)
                    for f in ('next_own_entry_legal','next_own_attack_reached','next_own_attack_executed',
                              'original_effective_attack','replacement_effective_attack','replacement_from_root_bench',
                              'replacement_set_up_later'):
                        m[role+'/'+f].append(float(d[f]) if d['next_own_status']!='censored' else None)
                    m[role+'/effective_attack'].append(float(d['original_effective_attack'] or d['replacement_effective_attack'])
                                                      if d['next_own_status']!='censored' else None)
                    for i,side in ((0,'A'),(1,'opponent'),(2,'A')):
                        m[f'{role}/prize_{i}'].append(d['prize_windows'][i].get(side,0))
                    for family in ('attach','evolve','retreat','attack'):
                        m[role+'/next_own_'+family].append(d['own_action_counts'][2].get(family,0))
        output.append((row,m))
    fields=sorted({x for _,m in output for x in m}); weighted=paired_boot(output,conditional_weights(census,rows,roster),fields,stats)
    return {'support':dict(complete),'next_own_statuses':dict(buckets),'estimated':weighted}


def group_stats(cases,weights,keys,stats):
    return paired_boot(cases,weights,keys,stats)


def fit_guard(rows,census,roster,cfg,stats,guard):
    jwidth=cfg['native']['terminal_worlds']
    records=[]; accept=[]; decline=[]; opp=Counter(); seat=Counter(); n_good=0; sampled_m=0; sampled_t=0
    score_var=[]
    for row in rows:
        chosen=row['selected']['public']; go=bool(chosen['attack_if'][guard]); old=bool(chosen['old_guard'])
        if go:
            seat[row['candidate_seat']]+=1; opp[row['opponent_id']]+=1
        a=defaultdict(list); b=defaultdict(list); local_complete=0
        for judge in JUDGES:
            runs=row['scores'].get(judge,())
            for i in range(jwidth):
                v=runs[i] if i<len(runs) and runs[i]['status']=='complete' else None
                if v:
                    sampled_m+=int(go)
                d=terminal_delta(v) if v else None; lo,hi=conservative_limits(v) if v else (-1.,1.)
                if go and d is not None:
                    local_complete+=1; sampled_t+=1
                b['mixed'].append(d);b[judge].append(d);b['lower'].append(lo);b['upper'].append(hi)
                b['effective_attack'].append(None)
                for tag,coefficient in (('vs_A',int(go)),('vs_always',int(go)-1),('vs_old',int(go)-int(old))):
                    a[tag].append(0. if not coefficient else None if d is None else coefficient*d)
                    a[tag+'_lower'].append(0. if not coefficient else lo if coefficient>0 else -hi)
                    a[tag+'_upper'].append(0. if not coefficient else hi if coefficient>0 else -lo)
                a['always_vs_A'].append(d)
                a['old_vs_A'].append(d if old else 0.)
            b['effective_attack'].extend(float(v['attack']['original_effective_attack'] or v['attack']['replacement_effective_attack'])
                for v in row['mechanics'].get(judge,()) if v['status']=='complete' and v['attack']['next_own_status']!='censored')
        records.append((row,a))
        if go:
            accept.append((row,b)); n_good+=local_complete>=.8*(2*jwidth)
            v=[x for x in b['mixed'] if x is not None]
            if v:
                score_var.append(sum(v)/len(v))
        else:
            decline.append((row,b))
    keys=['mixed','old','rule','lower','upper','effective_attack']
    report_a=group_stats(accept,conditional_weights(census,[r for r,_ in accept],roster),keys,stats)
    report_b=group_stats(decline,conditional_weights(census,[r for r,_ in decline],roster),keys,stats)
    all_vars=['vs_A','vs_always','vs_old','always_vs_A','old_vs_A',
              *[tag+suffix for tag in ('vs_A','vs_always','vs_old') for suffix in ('_lower','_upper')]]
    empirical=group_stats(records,conditional_weights(census,rows,roster),all_vars,stats)
    denom=2*jwidth*len(accept)
    pct=sampled_t/denom if denom else 0.
    return {'changed_sources':len(accept),'declined_sources':len(decline),'changed_terminal_coverage':pct,
        'changed_native_coverage':sampled_m/denom if denom else 0.,'adequately_complete_changed_sources':n_good,
        'changed_by_opponent':dict(opp),'changed_by_seat':dict(seat),'changed_root':report_a,'declined_root':report_b,
        'all_opportunities':empirical,'conservative_changed_CI95':
             [report_a['lower']['CI95'][0] if report_a['lower']['CI95'] else None,
              report_a['upper']['CI95'][1] if report_a['upper']['CI95'] else None],
        'changed_root_sample_variance':float(np.var(score_var,ddof=1)) if len(score_var)>1 else None}


def gates(value,plan,nmin):
    primary=value['changed_root']['mixed']['point']; seats=value['changed_by_seat']
    return {'source_and_seat_support':value['changed_sources']>=nmin and
            len(value['changed_by_opponent'])>=plan['minimum_opponents'] and
            min(seats.get(0,0),seats.get(1,0))>=plan['minimum_per_seat'],
        'terminal_coverage':value['changed_terminal_coverage']>=plan['min_terminal_coverage'],
        'practical_gain':primary is not None and primary>=plan['min_mean_on_changed'],
        'both_responders_positive':all((value['changed_root'][j]['point'] or 0)>0 for j in JUDGES),
        'gain_over_always_attack':(value['all_opportunities']['vs_always']['point'] or 0)>plan['minimum_all_trigger_gain_vs_always'],
        'gain_over_old_guard':(value['all_opportunities']['vs_old']['point'] or 0)>plan['minimum_all_trigger_gain_vs_old_guard']}


def exposure(census,roster,stats):
    result={}
    for guard in (*GUARDS,'always','old_guard'):
        observations=[]; scheduled=Counter(key(row) for row in census); wins=0; changes=0; calls=0; opp=Counter(); seat=Counter()
        for row in census:
            def decide(n):
                return (True if guard=='always' else n['public']['old_guard'] if guard=='old_guard' else n['public']['attack_if'][guard])
            affected=sum(decide(n) for n in row['opportunities']); a=row['official_A_decisions']; calls+=a
            wins+=bool(affected); changes+=affected; opp[row['opponent_id']]+=bool(affected);seat[row['candidate_seat']]+=bool(affected)
            paired=bool(row['selected'] and decide(row['selected']))
            observations.append((row,{'BO3_any_change':[float(bool(affected))],'selected_root_change':[float(paired)],
                                      'changed_decisions_1000':[1000*affected/a] if a else []}))
        weights={cell:roster['opponent_weights'][cell[0]]/2 for cell in scheduled}
        weighted=paired_boot(observations,weights,['BO3_any_change','selected_root_change','changed_decisions_1000'],stats)
        result[guard]={'source_BO3_changed':wins,'changed_decisions':changes,'total_A_decisions':calls,
                      'overall_decision_fraction':changes/max(calls,1),'by_opponent':dict(opp),'by_seat':dict(seat),'weighted':weighted}
    return result


def plan_blind(candidate,value,exposures):
    e=exposures[candidate]['weighted']['selected_root_change']; s=value['changed_root_sample_variance']
    if s is None or not e['CI95'] or e['CI95'][0]<=0:
        return {'candidate':candidate,'reason':'No supported variance and lower change-rate forecast'}
    raw_precision=ceil(s*1.95996398**2/.025**2)
    raw_power=ceil(s*(1.95996398+.84162123)**2/.025**2)
    required=max(64,raw_precision,raw_power)
    sources=ceil(required/e['CI95'][0]/16)*16
    ceil_bound=exposures[candidate]['weighted']['BO3_any_change']
    return {'candidate':candidate,'variance_source_cluster':s,'minimum_changed_for_precision':raw_precision,
        'minimum_changed_for_power':raw_power,'planned_changed_BO3':required,'used_change_rate_lower':e['CI95'][0],
        'proposed_complete_BO3':sources,'formal_coupling_upper_estimate':ceil_bound}


def main():
    started=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='pairs_archived':
            raise ValueError('Expected an unopened successful native source experiment')
        cfg=read_json(verify(phase['protocol'])); binding=read_json(verify(phase['measurement_binding']))
        for item in binding['runtime']:
            verify(item)
        c=read_json(verify(phase['census_metrics'])); p=read_json(verify(phase['pairs_metrics']))
        census=read_rows(c['census']); all_pairs=read_rows(p['journal'])
        wanted=[r['source_SHA256'] for r in census if r['selected']]
        if (c['duplicates'] or p['unique_sources']!=len(wanted) or len(set(wanted))!=len(wanted)
                or [r['source_SHA256'] for r in all_pairs]!=wanted):
            raise ValueError('Whole BO3 scoring scope differs from census')
        roster=read_json(verify(cfg['source_roster'])); stats={'bootstrap':cfg['analysis']['bootstrap'],'seed':cfg['analysis']['bootstrap_seed']}
        distributions=exposure(census,roster,stats); calibrated=calibrate(all_pairs,census,roster,cfg,stats)
        mechanics=threat_labels(all_pairs,census,roster,stats); compare={}; selected_guard=None
        for label,fold in (('select',{0,1}),('audit',{2,3})):
            rs=[r for r in all_pairs if r['development_fold'] in fold]; cs=[r for r in census if r['development_fold'] in fold]; group={}
            for rule in GUARDS:
                data=fit_guard(rs,cs,roster,cfg,stats,rule)
                admitted=gates(data,cfg['selection'],cfg['selection']['minimum_on_selection' if label=='select' else 'minimum_on_check'])
                group[rule]={**data,'gate_checks':admitted,'passes':all(admitted.values())}
            compare[label]=group
            if label=='select':
                eligible=[rule for rule in GUARDS if group[rule]['passes']]
                selected_guard=max(eligible,key=lambda rule:min(group[rule]['changed_root'][j]['point'] for j in JUDGES),default=None)
        audit_pass=bool(selected_guard and compare['audit'][selected_guard]['passes'])
        candidate=selected_guard if audit_pass and calibrated['passed'] and c['coverage_sufficient'] else None
        plan=plan_blind(candidate,fit_guard(all_pairs,census,roster,cfg,stats,candidate),distributions) if candidate else None
        out=STUDY/'DEVELOPMENT_RESULTS.json'
        result={'at':utcnow(),'protocol':phase['protocol'],'census_receipt':phase['census_metrics'],'pair_receipt':phase['pairs_metrics'],
            'complete_source_BO3':len(census),'public_trigger_source_BO3':len(all_pairs),'coverage_sufficient':c['coverage_sufficient'],
            'calibration':calibrated,'mechanics':mechanics,'source_level_exposure':distributions,'fold_comparisons':compare,
            'selection_fold_pick':selected_guard,'audit_pass':audit_pass,'admitted_guard':candidate,'independent_planning':plan,
            'fresh_blind_BO3_opened':0,'formal_BO3':0,'optimizer_steps':0}
        atomic_json(out,result)
        phase.update(status='candidate_admitted' if candidate else 'development_negative',development=ref(out))
        publish(state,phase['status'].upper(),'Preregister a new adequately powered blind result' if candidate else
                'Archive why no public continuation rule passed fixed cross-fold gates',started,[out])
        print(json.dumps({'progress':phase['development'],'candidate':candidate,'calibration':calibrated['passed'],
                          'sources':len(census),'triggers':len(all_pairs),'blind_plan':plan}),flush=True)


if __name__=='__main__':
    main()
