"""Estimate BO3-cluster calibration, seal blind volume and apply acceptance."""
import argparse
from collections import Counter,defaultdict
import gzip
import json
import math
from pathlib import Path
import random
from statistics import mean,stdev
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

import numpy as np

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.panel_response_control import active_runtime
from scripts.panel_response_setup import STUDY,publish
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import LOCK,idle

ARMS=('old','learned','panel')


def rollups(row,root):
    y=root.get('factual'); data={}
    if y not in (0,1):
        return None
    for arm in ARMS:
        values=[w['outcomes'].get(arm,{}).get('risk') for w in root.get('worlds',[])]
        valid=[x for x in values if x is not None]; low=sum(valid)/8;high=(sum(valid)+8-len(valid))/8;p=(low+high)/2
        score=(p-y)**2;lo,hi=sorted([(low-y)**2,(high-y)**2]); term=(root.get('worlds') or [{}])[0].get('outcomes',{}).get(arm,{}).get('terminal')
        data[arm]={'bias':[p-y,low-y,high-y],'p':p,'brier':[score,lo,hi],'complete_worlds':len(valid),
                   'terminal_prediction':term,'terminal_completed':term is not None}
    return {'y':y,'data':data,'game_score':None if root.get('actual_game_winner') is None else (.5 if root['actual_game_winner']==2 else float(root['actual_game_winner']==row['task']['seat'])),
            'supposed_supported':root['status']=='scored','root':root}


def _triplet(value):
    return np.array(value,dtype=float)


def _bootstrap(sources,mode):
    groups=defaultdict(list)
    for i,row in enumerate(sources):
        task=row['task'];group=(task['opponent'],task['seat']) if mode=='blind' else task['seat']
        groups[group].append(i)
    rng=np.random.default_rng(202612020328)
    return np.concatenate([rng.choice(g,size=(20000,len(g)),replace=True) for g in groups.values()],axis=1)


def bounds(points,inds):
    points=np.asarray(points,dtype=float); valid=~np.isnan(points).any(axis=-1)
    if not valid.any():
        return None
    counts=valid[inds].sum(axis=1); keep=counts>0
    aggregate=np.nansum(points[inds],axis=1)[keep]/counts[keep,None]
    return {'point':float(np.nanmean(points[:,0])),'bounds_point':np.nanmean(points[:,1:],axis=0).tolist(),
            'interval_95':np.quantile(aggregate[:,0],[.025,.975]).tolist(),
            'censoring_inclusive_95':[float(np.quantile(aggregate[:,1],.025)),float(np.quantile(aggregate[:,2],.975))],
            'source_count':int(valid.sum())}


def group_difference(positive,negative,idx):
    def sample(values):
        values=np.asarray(values,dtype=float);take=values[idx];n=np.sum(~np.isnan(take),axis=1)
        return np.divide(np.nansum(take,axis=1),n,out=np.full(len(n),np.nan),where=n>0)
    diff=sample(positive)-sample(negative)
    if np.isnan(diff).all():return None
    return np.nanquantile(diff,[.025,.975]).tolist()


def choose_rows(state, mode):
    phase=state['forward_phases']['DH3']; refs=[]; sources=[]
    for run in phase['runs']:
        if run['mode']!=mode or not run.get('result'):continue
        report=read_json(verify(run['result'])); refs.append(run['result'])
        rows=[json.loads(x) for x in verify(report['journal']).read_text(encoding='utf-8').splitlines()]
        if len(rows)!=report['accepted_complete_sources']:
            raise ValueError('The frozen calibration chunk is incomplete')
        sources.extend(rows)
    if not sources or len({r['source_trace_sha256'] for r in sources})!=len(sources):
        raise ValueError('Cannot calibrate on a missing or repeated complete source')
    return refs,sources


def summarize(sources,mode):
    samples=[]; per_opponent=defaultdict(Counter); per_seat=defaultdict(Counter); failures=Counter(); fact=Counter(); factual_check=Counter()
    for source in sources:
        games=[]; task=source['task']; per_opponent[task['opponent']]['source_BO3']+=1; per_seat[task['seat']]['source_BO3']+=1
        for root in source['roots']:
            if not root.get('worlds'):failures[root.get('unavailable_reason',root['status'])]+=1
            route=root.get('factual_exact_hidden_route')
            if route:
                factual_check['roots']+=1; factual_check['whole_factual_terminal_match']+=bool(route.get('factual_terminal_exact'))
                factual_check['next_factual_transition_match']+=bool(route.get('next_transition_exact'))
            item=rollups(source,root)
            if item is not None:
                games.append(item);fact[item['y']]+=1
                for summary in (per_opponent[task['opponent']],per_seat[task['seat']]):
                    summary['valid_factual_roots']+=1;summary['factual_positive']+=item['y'];summary['panel_full_risk_bank']+=item['data']['panel']['complete_worlds']==8
                    for arm in ARMS:summary[arm+'_p_sum']+=item['data'][arm]['p']
        samples.append(games)
    inds=_bootstrap(sources,mode); empty=[np.nan]*3
    def by_source(extractor):
        vectors=[]
        for group in samples:
            if not group:vectors.append(empty); continue
            vectors.append(np.mean([extractor(r) for r in group],axis=0))
        return vectors
    observed_means=[mean(x['y'] for x in g) for g in samples if g]
    result={'source_BO3':len(sources),'roots':sum(len(r['roots']) for r in sources),'factual_labels':dict(fact),
              'full_official_opponent_replay_BO3':sum(s['official_opposing_replay']['first_difference'] is None for s in sources),
              'total_official_opponent_actions_matched':sum(s['official_opposing_replay']['matched']-s['official_opposing_replay']['deck_calls'] for s in sources),
              'unsupported_reasons':dict(failures),'observed_fact_rate':mean(observed_means) if observed_means else None,
              'factual_exact_hidden_route':dict(factual_check),'arms':{},'Brier_improvement_by_legacy':{},
              'per_opponent':{k:dict(v) for k,v in per_opponent.items()},'per_physical_seat':{k:dict(v) for k,v in per_seat.items()}}
    for arm in ARMS:
        window=[e['data'][arm] for group in samples for e in group]; positives=[r['data'][arm]['p'] for g in samples for r in g if r['y']==1]; negatives=[r['data'][arm]['p'] for g in samples for r in g if r['y']==0]
        term=[(r['data'][arm]['terminal_prediction'],r['game_score']) for group in samples for r in group if r['data'][arm]['terminal_prediction'] is not None and r['game_score'] is not None]
        av=by_source(lambda r:r['data'][arm]['bias']); bias=bounds(av,inds); valid=bounds(by_source(lambda r:r['data'][arm]['brier']),inds)
        positive_by_source=[np.mean([r['data'][arm]['p'] for r in group if r['y']==1]) if any(r['y']==1 for r in group) else np.nan for group in samples]
        negative_by_source=[np.mean([r['data'][arm]['p'] for r in group if r['y']==0]) if any(r['y']==0 for r in group) else np.nan for group in samples]
        terminal_coverage=[]
        for group in samples:
            valid_windows=[r['data'][arm] for r in group if r['data'][arm]['complete_worlds']==8]
            value=mean(r['terminal_completed'] for r in valid_windows) if valid_windows else np.nan
            terminal_coverage.append([value]*3)
        result['arms'][arm]={'bias':bias,'Brier':valid,'forecast_equal_source':result['observed_fact_rate']+bias['point'] if bias else None,
            'same_source_standard_deviation':stdev(float(x[0]) for x in av if not math.isnan(x[0])) if sum(bool(g) for g in samples)>1 else None,
            'complete_worlds':sum(p['complete_worlds'] for p in window),'complete_banks':sum(p['complete_worlds']==8 for p in window),
            'full_bank_source_count':sum(any(r['data'][arm]['complete_worlds']==8 for r in group) for group in samples),
            'expected_worlds':8*len(window),'positive_root_mean':mean(positives) if positives else None,'negative_root_mean':mean(negatives) if negatives else None,
            'positive_minus_negative':mean(positives)-mean(negatives) if positives and negatives else None,
            'positive_minus_negative_cluster_95':group_difference(positive_by_source,negative_by_source,inds),
            'window_completion_cluster_95':bounds(by_source(lambda r:[r['data'][arm]['complete_worlds']/8]*3),inds),
            'terminal_completion_cluster_95_among_complete_root_banks':bounds(terminal_coverage,inds),
            'negative_roots_over_probability_half':sum(x>=.5 for x in negatives),
            'completed_terminal_audits':len(term),'terminal_audits_supported_root_denominator':sum(p['complete_worlds']==8 for p in window),
            'observed_actual_game_score_on_terminal_audits':mean(v for _,v in term) if term else None,
            'simulated_game_score_on_terminal_audits':mean(p for p,_ in term) if term else None}
    for arm in ('old','learned'):
        def diff(r):
            a,b=r['data'][arm]['brier'],r['data']['panel']['brier']
            return [a[0]-b[0],a[1]-b[2],a[2]-b[1]]
        result['Brier_improvement_by_legacy'][arm]=bounds(by_source(diff),inds)
    return result


def audit_development(protocol,sources):
    roster=read_json(verify(protocol['roster'])); expected={(Path(r['source']['path']).name,w['step']):w for r in roster['subjects'] for w in r['roots']}
    actual={(Path(r['source']['path']).name,w['step']):(r,w) for r in sources for w in r['roots']}
    if set(actual)!=set(expected):raise ValueError('Historical 32-root roster differs')
    checks=[]; misses=[]; exact_legacy=0
    for key,(source,root) in actual.items():
        old=expected[key]
        if not old['calibratable']:
            if root.get('worlds'):raise ValueError('An old unsupported root entered the known-risk comparison')
            continue
        if root['factual']!=old['factual']:
            raise ValueError('Fact label changed')
        predictions={name:[w['outcomes'].get(name,{}).get('risk') for w in root.get('worlds',[])] for name in ARMS}
        legacy_ok=True
        for arm in ('old','learned'):
            k=[p for p in predictions[arm] if p is not None]
            legacy_ok=legacy_ok and len(k)==old[arm]['answered_worlds'] and bool(k) and mean(k)==old[arm]['risk']
        exact_legacy+=legacy_ok
        if old['double_zero_miss']:
            order=predictions['panel']; misses.append({'source':source['source'],'step':key[1],'opponent':source['task']['opponent'],
                'complete_panel_worlds':sum(x is not None for x in order),'panel_positive_worlds':sum(x==1 for x in order),
                'factual_draw_resource_uses':root.get('factual_draw_resource_uses'),'sampled_worlds_with_factual_draw_resources':sum(w['factual_draw_resources_supported'] for w in root.get('worlds',[])),
                'first_difference_causes':dict(Counter((w['outcomes'].get('panel',{}).get('first_difference') or {}).get('type','none') for w in root.get('worlds',[])))})
    for witness in roster['side_reproduction_checks_development_only']:
        key=witness['episode'],witness['step'];s,r=actual[key]
        got=[w['outcomes'].get('panel',{}).get('risk') for w in r.get('worlds',[])]
        checks.append({**witness,'observed_exact_opponent':got,'exact':got==witness['expected_exact_opponent'],
                       'opponent_gameplay_actions_matched':s['official_opposing_replay']['matched']-s['official_opposing_replay']['deck_calls']})
    return {'legacy_risk_branches_exact_roots':exact_legacy,'anchors':checks,
            'double_zero_cases':misses,'double_zero_cases_recovered_any_world':sum(r['panel_positive_worlds']>0 for r in misses),
            'double_zero_cases_remaining':sum(r['complete_panel_worlds']==8 and r['panel_positive_worlds']==0 for r in misses),
            'double_zero_cases_censored':sum(r['complete_panel_worlds']<8 for r in misses)}


def design(state,phase,contract,references,sources,audit,metrics):
    if (audit['legacy_risk_branches_exact_roots']!=29 or not all(x['exact'] for x in audit['anchors'])
            or metrics['full_official_opponent_replay_BO3']!=16):
        return None
    from scripts.hs4_action_loss_control import authorize
    cfg=contract['calibration_blind_sampling']; panel=read_json(verify(contract['official_formal_binding']))['opponents']
    var=metrics['arms']['panel']['same_source_standard_deviation']; support=metrics['arms']['panel']['full_bank_source_count']/len(sources)
    if var is None or not support:
        return None
    targets=math.ceil((1.96*var/cfg['target_95_halfwidth'])**2/support)
    ceiling=cfg['maximum_sources_ceiling'];floor=cfg['minimum_sources_floor']
    target=16*math.ceil(min(ceiling,max(floor,targets))/16)
    throughput=mean(float(row['elapsed_source_seconds']) for row in sources)
    chunk=16 if throughput>60 else 32
    seconds=max(1200,math.ceil(1.6*(throughput+20)*chunk)+240)
    seconds=min(seconds,21600)
    budget=authorize(state,math.ceil(target/chunk)+2,math.ceil(target/chunk)*seconds)
    blocked={x['source_trace_sha256'] for x in sources}
    old=state['forward_phases']['DH1']; final=read_json(verify(old['final_result']))
    with gzip.open(verify(final['raw_results']),'rt',encoding='utf-8') as stream:
        blocked.update(json.loads(line)['actor_trace_sha256'] for line in stream)
    blocked.update(r['actor_trace_sha256'] for r in read_json(verify(final['original_source_ledgers'][0]))['sources'])
    dw=read_json(verify(state['forward_phases']['DH2']['live_witness']));blocked.update(r['source_trace_sha256'] for r in map(json.loads,verify(dw['journal']).read_text(encoding='utf-8').splitlines()))
    stream=random.Random(20261202312); cells=[(op,seat,rep) for op in panel for seat in (0,1) for rep in range(target//16)];stream.shuffle(cells)
    tasks=[{'id':i,'matched_slot':700000+i,'mode':'off','opponent':op,'seat':seat,'replicate':rep,'policy_seed':202612023100+2*i}
           for i,(op,seat,rep) in enumerate(cells)]
    schedule=STUDY/'BLIND_SCHEDULE.json'; atomic_json(schedule,{'at':utcnow(),'tasks':tasks,'excluded_trace_sha256':sorted(blocked)})
    path=STUDY/'BLIND_CALIBRATION_BINDING.json'
    atomic_json(path,{'at':utcnow(),'calibration_preregistration':phase['protocol'],'schedule':ref(schedule),'slots':target,'worlds_per_root':8,
        'design':{'normal_approximation_target':targets,'target_halfwidth':cfg['target_95_halfwidth'],'dev_residual_sd':var,
                  'dev_full_bank_source_fraction':support,'mean_dev_wall_seconds_per_source_two_roots':throughput},
        'chunk_BO3':chunk,'seconds_limit_per_chunk':seconds,'budget':budget,'runtime':active_runtime(),
        'analysis':ref(Path(__file__).resolve()),'development_result':references,'analysis_seed':202612020328,'bootstrap_replicates':20000,
        'equivalence':'All factual representative roots; bound both possible outcomes for missing branches. Entire censoring-inclusive two-sided 95% source interval must lie within ±0.15.',
        'improvement':'Both two-sided censoring-inclusive 95% Brier improvement lower bounds >0; positive-minus-negative point >0. Source bootstrap within each opponent and physical seat. Unavailable source separately tracked.',
        'no_effect_adaptive_resizing':True,'all_downstream_data_closed':True})
    state['budget_used']['new_workspace_artifacts_gib']+=(path.stat().st_size+schedule.stat().st_size)/2**30
    return ref(path)


def analyze(mode):
    started=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json');idle(state);phase=state['forward_phases']['DH3']; contract=read_json(verify(phase['protocol']))
        if phase['status']!=mode+'_complete':raise ValueError('Close the registered compute before reviewing any outcomes')
        references,sources=choose_rows(state,mode); summary=summarize(sources,mode)
        if mode=='development':
            audit=audit_development(contract,sources); binding=design(state,phase,contract,references,sources,audit,summary)
            verdict='blind_ready' if binding else 'closed_reproduction_invalid'
            data={'development_reproduction':audit,'blind_binding':binding}
            phase['blind_protocol']=binding
        else:
            plan=read_json(verify(phase['blind_protocol']));verify(plan['analysis']); assert len(sources)==plan['slots']
            quotas=Counter((r['task']['opponent'],r['task']['seat']) for r in sources)
            if len(quotas)!=16 or set(quotas.values())!={len(sources)//16}:raise ValueError('Independent source strata changed')
            a=summary['arms']['panel']; criteria=contract['acceptance']; margin=criteria['tolerance_absolute_probability']
            decision={'equivalence':bool(a['bias'] and -margin<=a['bias']['censoring_inclusive_95'][0] and a['bias']['censoring_inclusive_95'][1]<=margin),
                'Brier_improvement_both':all(v and v['censoring_inclusive_95'][0]>0 for v in summary['Brier_improvement_by_legacy'].values()),
                'positive_point_separation':a['positive_minus_negative'] is not None and a['positive_minus_negative']>0,
                'full_bank_source_coverage':a['full_bank_source_count']/len(sources)>=criteria['minimum_supported_source_fraction'],
                'native_terminal_coverage':bool(a['terminal_audits_supported_root_denominator'] and a['completed_terminal_audits']/a['terminal_audits_supported_root_denominator']>=criteria['minimum_observed_terminal_fraction']),
                'opponent_replay_parity':summary['full_official_opponent_replay_BO3']==len(sources)}
            # The factual score has independent engineering certification; the
            # downstream action labelling will remain a separate source stage.
            verdict='action_development_ready' if all(decision.values()) else 'closed_calibration_gate'
            data={'blind_binding':phase['blind_protocol'],'frozen_gate':decision,
                  'total_new_action_training_steps':0,'action_holdout_opened':0,'formal_BO3':0}
        destination=STUDY/('FINAL_CALIBRATION.json' if mode=='blind' else 'DEVELOPMENT_RESULTS.json')
        delta={k:v-phase['baseline_budget_used'].get(k,0) for k,v in state['budget_used'].items() if type(v) in (int,float)}
        atomic_json(destination,{'at':utcnow(),'classification':verdict,'preregistration':phase['protocol'],'registered_runs':references,
            'results':summary,'cost_so_far':delta,**data}); phase[mode+'_review']=ref(destination)
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=destination.stat().st_size/2**30
        publish(state,phase,verdict,'Proceed only from this preregistered calibration decision')
        print(json.dumps({'phase':verdict,'review':ref(destination),'binding':phase.get('blind_protocol'),
                          'source_BO3':len(sources),'panel':summary['arms']['panel'],'Brier':summary['Brier_improvement_by_legacy']}),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('mode',choices=('development','blind')); analyze(cli.parse_args().mode)
