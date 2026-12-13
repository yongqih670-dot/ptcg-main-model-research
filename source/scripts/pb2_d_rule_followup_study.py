"""Freeze, run and audit the original-D paired rule mechanism test."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np

from ptcg_lab.damage_counter_plan import effect_identity
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import read_json
from scripts.hs2_hand_outcome_data import order
from scripts.hs4_register import ref,verify
from scripts.panel_response_worker import source_context
from scripts.pb2_d_rule_followup_control import AUTONOMY, LOCK, STAGE, job, load, publish, put, rows, state_for_study
from scripts.pb2_d_rule_followup_native import public_conditions
from scripts.pb2_d_rule_worker import load_gzip

NATIVE='scripts/pb2_d_rule_followup_native.py'
CONDITIONS={'ENERGY':['energy_low_hp_active','energy_low_hp_bench'],
            'KO':['ko_keep_all_and_extra_prize','ko_keep_and_remove_critical']}
WINDOW=('own_current','opponent_next','own_next','net_exchange_through_own_next')
WDL=('same_turn_native_phantom_attack','next_own_turn_phantom')


def cell(task):
    return task['opponent'],task['seat']


def fact_stats(selected,arm):
    items=[e for r in selected for e in r['events']]; n=len(items)
    windows=[e['window'] for e in items]
    by_pattern=Counter((w['own_current'],w['opponent_next'],w['own_next']) for w in windows)
    summary={'edited_BO3':len(selected),'effects':n,'native_window_entered':[sum(w['window_entered'][i] for w in windows) for i in range(3)],
             'native_window_closed':[sum(w['window_closed'][i] for w in windows) for i in range(3)],
             'prize_window_means':{k:sum(w[k] for w in windows)/n if n else None for k in WINDOW},
             'exchange_patterns':[{'own_current':x,'opponent_next':y,'own_next':z,'count':v}
                                  for (x,y,z),v in sorted(by_pattern.items())]}
    if arm=='ENERGY':
        summary.update(before_and_after_attack_counts={k:sum(bool(w[k]) for w in windows) for k in (
            'same_turn_phantom_menu_legal','same_turn_phantom_selected','same_turn_native_phantom_attack',
            'same_turn_phantom_damage_observed','next_own_turn_phantom')},
            source_with_same_turn_attack=sum(any(e['window']['same_turn_native_phantom_attack'] for e in r['events']) for r in selected))
    else:
        actual_award_diff=[e['actual_effect']['prizes']-e['registered_event']['proof']['arms']['base']['prizes'] for e in items]
        mandatory=[e for e in items if e['required_critical_original_KOs']]
        summary.update(registered_native_effect_confirmed=sum(e['actual_matches_native_short_proof'] for e in items),
                       original_has_critical_target=len(mandatory),original_critical_targets_all_retained=sum(
                           e['critical_original_KOs_retained'] for e in mandatory),
                       native_actual_local_prizes_minus_original_D_short_proof=dict(Counter(actual_award_diff)),
                       mandate_prize_window_means={k:sum(e['window'][k] for e in mandatory)/len(mandatory) if mandatory else None for k in WINDOW},
                       original_all_targets_retained=sum(set(e['registered_event']['proof']['arms']['base']['KO']).issubset(
                           e['actual_effect']['native_KO']) for e in items))
    return summary


def bind_development(state,phase):
    factual=rows(phase,'fact'); facts=load(phase,'facts')
    if len(factual)!=498 or {r['case']['task']['id'] for r in factual}!={r['task']['id'] for r in facts['cases']}:
        raise ValueError('Require every frozen factual replay before counterfactual scoring')
    overall={a:fact_stats([r for r in factual if r['case']['task']['arm']==a],a) for a in ('KO','ENERGY')}
    strata=[]
    for x in facts['panel_and_seat_census']:
        a,o,s=x['arm'],x['opponent'],x['seat']
        subset=[r for r in factual if r['case']['task']['arm']==a and cell(r['case']['task'])==(o,s)]
        strata.append({**x,**fact_stats(subset,a)})
    put(state,phase,'factual_review','FACTUAL_READOUT.json',{
        'source_binding':phase['facts'],'complete_native_original_alignment':phase['fact'],
        'rules':overall,'coverage_by_opponent_and_physical_seat':strata,
        'interpretation':'All windows are actual events on the modified route. An early terminal with no opponent turn is reflected separately in denominators. A baseline immediate-prize short proof is not a counterfactual game result. Native attack events are distinct from damage logs.',
    },'fact_reported','Lock the complete paired terminal development roster')
    previous=read_json(verify(facts['frozen_larger_preregistration']))
    fields=('D','official_panel','paired_mechanics_engine','public_donor_decks','public_card_metadata')
    native_only=(NATIVE,'scripts/pb2_d_rule_followup_study.py','scripts/hs2_judge_trial.py','scripts/pb2_d_rule_followup_trace.py',
                 'scripts/decision_opportunity_probe.py','scripts/panel_response_worker.py')
    runtime={r['path']:r for r in [*previous['runtime'],*(ref(ROOT/f) for f in native_only)]}
    for x in runtime.values(): verify(x)
    cases=[]
    for r in factual:
        cases.append({**r['case'],'study_arm':r['case']['task']['arm'],
            'roots':[{k:e[k] for k in ('root_step','index','registered_event')} for e in r['events']]})
    cases.sort(key=lambda r:order('pb2d-paired-development-order-v1',r['trajectory']))
    put(state,phase,'development','DEVELOPMENT_PAIRING_PREREGISTRATION.json',{
        **{k:previous[k] for k in fields},'runtime':list(runtime.values()),'source_parent':facts['frozen_larger_preregistration'],
        'same_effect_technical_acceptance_from':phase['factual_review'],'cases':cases,'worlds_per_root':8,
        'comparison':'All actual modified source roots: reconstruct the exact observation, visible histories, original D recurrent state, hand inventory, and complete frozen baseline action. Each compatible hidden world and native seed is shared by two branches. Only replace the registered attachment or complete guard effect. Both arms then use frozen D and original frozen opponent to the native small-game terminal. Score budgets, cutoffs and public information are identical.',
        'seed_rule':'Terminal development worlds use a role namespace disjoint from two short-mechanics proof draws and every heldout whole source. The archive digest identifies a scoring source, never chooses the candidate action.',
        'conditions':CONDITIONS,'mechanism_only_scopes':['energy_all','ko_all'],
        'condition_meaning':'Low HP identifies a public opportunity and never asserts a guaranteed native KO. KO subsets use the previously frozen two-world immediate public short proof. No factual later attack, prize, or terminal is an input.',
        'gate':{'per_changed_source_minimum_gain':.025,'lower_95_must_exceed_zero':True,'minimum_changed_BO3':24,
                'minimum_opponents':4,'minimum_source_per_physical_seat':6,'terminal_pair_fraction':.85,
                'max_candidates_advancing':1,'independent_worlds_per_holdout_root':16},
        'selector':'Rank preregistered eligible filters by conservative 95% lower endpoint, point and name. All absolute terminal outcomes, opposite directions, missing rows, and unchosen filters are retained. Compare to original D on exactly the nominal root. The two all-opportunity estimates are descriptive.',
        'heldout':'If a filter advances, lock all separate 5600 normal archived bare D BO3 as source census before reading any of their root windows or scoring. The previous study used only their aggregate WDL. Pick the first eligible distinct root per episode by original chronology, collect all, no property of the eventual game or heldout outcomes selects roots. Enroll once. Independent terminal scoring, no formal BO3 or training required in this request.',
    },'dev_ready','Run same-root branches over every observed intervention before proposing a retainable condition')


def bootstrap(groups, seed):
    n=20_000; rng=np.random.default_rng(seed); values=sum(len(g) for g in groups.values())
    draws=np.zeros((n,3)); totals=np.zeros(3)
    for a in groups.values():
        arr=np.asarray(a,dtype=float); m=len(arr)
        counts=rng.multinomial(m,np.full(m,1/m),size=n)
        draws+=counts@arr; totals+=arr.sum(axis=0)
    return (totals/values).tolist(), [float(np.quantile(draws[:,1]/values,.025)),float(np.quantile(draws[:,2]/values,.975))]


def root_metrics(row,n):
    pairs=row.get('pairs',[])
    if pairs and len(pairs)!=n: raise ValueError('Pair count differs from the frozen root budget')
    a=[]; diffs=defaultdict(list); count=0
    for w in pairs:
        b,k=(w['arms'][x] for x in ('D','rule')); x,y=b['terminal'],k['terminal']
        spread=.5*((x is None)+(y is None)); d=(y if y is not None else .5)-(x if x is not None else .5)
        a.append([d,d-spread,d+spread]); count+=x is not None and y is not None
        if b.get('windows') and k.get('windows'):
            for key in (*WINDOW,*WDL):
                diffs[key].append(float(k['windows'][key])-float(b['windows'][key]))
            for i,lab in enumerate(('current_turn','opponent_next_turn','next_own_turn')):
                diffs['both_enter_'+lab].append(float(b['windows']['window_entered'][i] and k['windows']['window_entered'][i]))
    point=np.mean(a,axis=0).tolist() if a else [0.,-1.,1.]
    return {'terminal':point,'full_pairs':count,'planned_pairs':n, 'any_reconstruction':bool(pairs),
            'window_differences':{k:float(np.mean(v)) for k,v in diffs.items()}}


def analyzed(raw,n):
    groups=defaultdict(list)
    for row in raw:
        t=row['case']['task']; root_summary=[]
        for item in row['roots']:
            root_summary.append((item,root_metrics(item,n)))
        for key in sorted({k for r,_ in root_summary for k in r['conditions']}):
            included=[m for r,m in root_summary if key in r['conditions']]
            groups[key].append((t,included))
    res={}
    for k,roots in sorted(groups.items()):
        strata=defaultdict(list); events=0; paired=0; planned=0; side=Counter(); horizon=defaultdict(list); root_cov=0
        for t,items in roots:
            events+=len(items); paired+=sum(x['full_pairs'] for x in items); planned+=sum(x['planned_pairs'] for x in items)
            root_cov+=sum(x['any_reconstruction'] for x in items); side[t['seat']]+=1
            strata[cell(t)].append(np.mean([x['terminal'] for x in items],axis=0))
            for h in {h for x in items for h in x['window_differences']}:
                horizon[h].append(np.mean([x['window_differences'][h] for x in items if h in x['window_differences']]))
        point,ci=bootstrap(strata,int(order('pb2d-paired-bootstrap-20k',k)[:16],16))
        res[k]={'sources':len(roots),'roots':events,'reconstructed_roots':root_cov,'both_terminal_pairs':paired,'planned_pairs':planned,
                'terminal_pair_fraction':paired/planned,'terminal_gain':point[0],'fixed_censor_extrema':point[1:],
                'whole_BO3_stratified_CI95_with_censor':ci,'physical_seats':dict(side),
                'opponents':len({z[0] for z in strata}),
                'source_cells':[{'opponent':o,'seat':s,'n':len(v),'gain_bounds':np.mean(v,axis=0).tolist()}
                                for (o,s),v in sorted(strata.items())],
                'paired_window_difference':{h:{'mean':float(np.mean(v)),'paired_sources':len(v)} for h,v in horizon.items()}}
    return res


def qualified(r,g):
    return (r['sources']>=g['minimum_changed_BO3'] and r['opponents']>=g['minimum_opponents'] and all(
        r['physical_seats'].get(s,r['physical_seats'].get(str(s),0))>=g['minimum_source_per_physical_seat'] for s in (0,1))
        and r['terminal_pair_fraction']>=g['terminal_pair_fraction'] and r['terminal_gain']>=g['per_changed_source_minimum_gain']
        and r['whole_BO3_stratified_CI95_with_censor'][0]>0)


def eligible_holdout(plan,receipt,arm,key):
    cases=[]; known=Counter(); coverage=Counter(); sources=set(); identities=set()
    with gzip.open(verify(receipt),'rt',encoding='utf8') as handle:
        for r in map(json.loads,handle):
            t=r['task']
            if r['status']!='accepted' or t['arm']!='D': continue
            if r['trajectory'] in identities or t['id'] in sources:
                raise ValueError('Duplicate complete source in the naked-D holdout')
            identities.add(r['trajectory']); sources.add(t['id']); known[cell(t)]+=1
            result=read_json(verify(r['series'])); diag,=result['policy_diagnostics'][t['seat']]
            events=[e for e in diag['rule_events'] if e['kind']==arm and
                    (arm=='ENERGY' or e['proof'].get('programs',{}).get('guarded'))]
            if not events: continue
            rr=load_gzip(verify(r['source'])); aligned,*_=source_context(rr,r['source']['sha256'])
            by_stamp={}; last=None
            for a,_ in aligned:
                if a['seat']!=t['seat']:
                    last=None; continue
                view=a['observation']; c=view['current']; ctx=view['select']['context']
                effect=effect_identity(view) if ctx==14 else None
                stamp=(c['round'],c['turn'],c['turnActionCount'])
                if (arm=='ENERGY' and ctx==0) or (arm=='KO' and effect and effect!=last):
                    by_stamp.setdefault(stamp,[]).append(a)
                last=effect
            for i,e in enumerate(events):
                possible=by_stamp.get(tuple(e['at']),[])
                if len(possible)!=1:
                    raise ValueError('The naked-D shadow offer cannot be identified at its exact original native prompt')
                a,=possible
                if key not in public_conditions(a['observation'],arm,e): continue
                cases.append({**{k:r[k] for k in ('task','series','source','trajectory','episode_id')},'study_arm':arm,
                              'roots':[{'index':i,'root_step':a['step'],'registered_event':e}]})
                coverage[cell(t)]+=1
                break
    if len(sources)!=5600 or set(known.values())!={350} or len(known)!=16:
        raise ValueError('The unopened action-census source set is not the fixed naked D arm')
    if sources.intersection(c['task']['id'] for c in plan['cases']) or identities.intersection(c['trajectory'] for c in plan['cases']):
        raise ValueError('The independent naked-D holdout overlaps development')
    return cases,[{'opponent':o,'seat':s,'sources':n,'first_eligible_roots':coverage[o,s]} for (o,s),n in sorted(known.items())]


def read_dev(state,phase,plan):
    raw=rows(phase,'dev'); expected={c['task']['id'] for c in plan['cases']}
    if len(raw)!=len(expected) or {r['case']['task']['id'] for r in raw}!=expected:
        raise ValueError('Missing fixed development whole-source outcomes')
    metrics=analyzed(raw,plan['worlds_per_root']); gate=plan['gate']
    options=[(name,arm) for arm,keys in CONDITIONS.items() for name in keys if name in metrics and qualified(metrics[name],gate)]
    candidate=min(options,key=lambda z:(-metrics[z[0]]['whole_BO3_stratified_CI95_with_censor'][0],
                                       -metrics[z[0]]['terminal_gain'],z[0]),default=None)
    unavailable=Counter(i.get('reason') for r in raw for i in r['roots'] if i['status']=='uncovered')
    put(state,phase,'dev_readout','DEVELOPMENT_PAIRING_RESULT.json',{
        'preregistered':phase['development'],'factual_review':phase['factual_review'],
        'paired_run_receipts':[a for a in phase['runs'] if a['mode']=='dev'],'reference_by_condition':metrics,
        'technical_uncovered_roots':dict(unavailable),'chosen':candidate,
    },'candidate_selected' if candidate else 'decision_ready','Choose at most one supported filter for new independent terminal labels')
    print('development', {k:(v['sources'],v['terminal_gain'],v['whole_BO3_stratified_CI95_with_censor']) for k,v in metrics.items()},
          'candidate',candidate,flush=True)


def bind_holdout(state,phase,plan):
    selected,arm=load(phase,'dev_readout')['chosen']
    facts=load(phase,'facts'); large=read_json(verify(facts['larger_terminal_receipt']))
    put(state,phase,'holdout_boundary','INDEPENDENT_BO3_BOUNDARY.json',{
        'from_previous_source_index':large['per_attempt_index'],'exclusive_source_arm':'D','source_count':5600,
        'selected_condition':selected,'selected_arm':arm,'gate':plan['gate'],'worlds_per_root':16,
        'first_root_per_eligible_whole_BO3':True,'development_selection_already_sealed':phase['dev_readout'],
        'no_terminal_results_opened':True,
    },'holdout_census_ready','Enumerate only the locked independent whole-source arm')


def enroll_holdout(state,phase,plan):
    b=load(phase,'holdout_boundary'); key=b['selected_condition']; arm=b['selected_arm']
    cases,census=eligible_holdout(plan,b['from_previous_source_index'],arm,key)
    put(state,phase,'holdout','INDEPENDENT_ROOT_ROSTER_AND_BUDGET.json',{
        **{k:plan[k] for k in ('runtime','D','official_panel','paired_mechanics_engine','public_donor_decks','public_card_metadata','gate')},
        'boundary':phase['holdout_boundary'],'selected_condition':key,'selected_arm':arm,'worlds_per_root':16,
        'cases':cases,'covered_source_cells':census,
    },'confirm_ready','Score the exact new source roots with independent terminal draws')


def tranches(state,phase,plan,mode,source_key,limit):
    done={r['case']['task']['id'] for r in rows(phase,mode)}
    pending=[c for c in plan['cases'] if c['task']['id'] not in done]
    for i in range(0,len(pending),80):
        job(state,phase,mode,pending[i:i+80],source_key,NATIVE,limit)


def main():
    with exclusive(LOCK):
        state=state_for_study(); phase=state['forward_phases'][STAGE]
        if phase['status']=='fact_complete': bind_development(state,phase)
        plan=load(phase,'development')
        if phase['status'] in ('dev_ready','dev_failed','dev_complete'):
            tranches(state,phase,plan,'dev','development',7200); read_dev(state,phase,plan)
        if phase['status']=='candidate_selected': bind_holdout(state,phase,plan)
        if phase['status']=='holdout_census_ready': enroll_holdout(state,phase,plan)
        if phase['status'] in ('confirm_ready','confirm_complete','confirm_failed'):
            holdout=load(phase,'holdout'); tranches(state,phase,holdout,'confirm','holdout',7200)
            publish(state,phase,'decision_ready','Finish the registered candidate and coverage decision')
        if phase['status']=='decision_ready':
            from scripts.pb2_d_rule_followup_report import archive
            archive(state,phase)


if __name__=='__main__':
    main()
