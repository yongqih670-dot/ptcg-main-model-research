"""Orchestrate and report the new, balanced terminal-judge qualification."""
from collections import Counter, defaultdict
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import read_json
from scripts.hs2_early_experiment import cell, identifier, locator, old_exclusions, order
from scripts.hs2_early_report import paired_arrays
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs2_judge_control import AUTONOMY, LOCK, PARENT, STAGE, bind, job, load, publish, state_for_study
from scripts.hs2_judge_precision import VALUES, frequencies, log_e
from scripts.hs2_judge_trial import confidence, terminal_outcomes
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify


def audit_review(state, phase):
    rows=read_lanes(phase['judge_audit'])
    previous=state['forward_phases'][PARENT]
    from scripts.hs2_early_experiment import collect
    old=collect(previous,'confirm')
    audit=[]
    for r in rows:
        item={'case':r['case'],'status':r['status']}
        if r['status']=='scored':
            source=identifier(r['case'])
            factual=r['factual_audit']
            item['factual_audit']=factual
            item['hands']=[]
            for h,hand in enumerate(r['hands']):
                bank=[]
                for j,w in enumerate(hand['matched_worlds']):
                    prior=old[source]['banks'][h][j]
                    if (prior['seed']!=w['baseline']['seed'] or
                        terminal_outcomes(prior)!=terminal_outcomes(w['baseline']) or
                        any(prior['arms'][arm].get('steps')!=w['baseline']['arms'][arm].get('steps') for arm in ('0','1'))):
                        raise ValueError(f'Old judge did not reproduce its signed archived prospect for {source}, {h}, {j}')
                    base,draw,panel=(terminal_outcomes(w[k]) for k in ('baseline','same_allocations_changed_deck_order','same_world_full_panel'))
                    def delta(v):
                        return v[0]-v[1] if None not in v else None
                    bank.append({'seed':prior['seed'],'base':base,'draw_permutation':draw,'full_panel':panel,
                                 'deltas':[delta(z) for z in (base,draw,panel)]})
                item['hands'].append(bank)
        else:
            item['reason']=r.get('reason')
        audit.append(item)
    worlds=[w for a in audit for h in a.get('hands',()) for w in h]
    x={}
    for k,j in (('draw_order',1),('continuation',2)):
        diffs=[w['deltas'][j]-w['deltas'][0] for w in worlds if w['deltas'][j] is not None and w['deltas'][0] is not None]
        x[k]={'comparable':len(diffs),'changed_pair_difference':sum(v!=0 for v in diffs),
             'mean_absolute_delta_displacement':float(np.mean(np.abs(diffs))) if diffs else None,
             'mean_signed_displacement':float(np.mean(diffs)) if diffs else None}
    eligible=[{**x['case'],'role':'parity'} for x in audit if x['status']=='scored']
    power=[]
    for row in load(phase,'old_banks')['rows']:
        laws=row['design_power_conditional_censor_neutral_and_optimistic']
        goals={}
        for name, goal in (('true_opposite_15pp','flip_power'),('true_opposite_10pp','flip_power'),
                           ('true_small_both_zero','exclusion_power_no_interaction_test')):
            goals[name]=next((int(n) for n,v in sorted(laws[name].items(),key=lambda a:int(a[0])) if v[goal]>=.8),None)
        power.append({'source_id':row['source_id'],'first_grid_n_per_hand_reaching_80pct':goals})
    bind(state,phase,'audit_readout','DEVELOPMENT_JUDGE_ATTRIBUTION.json',{
        'native_receipt':phase['judge_audit'], 'legacy_reanalysis':phase['old_banks'], 'worlds':len(worlds),
        'only_development':True, 'paired_mechanism_comparison':x,'per_source':audit,'sizing_each_old_source':power,
        'interpretation':'Permuting unknown decks tests deck-order sensitivity under the old policy. Substituting the full officially frozen continuation on exactly the same allocation and native RNG measures sensitivity to the old rule switch. Neither is calibrated counterfactual truth. Native factual-prefix parity is a technical check. Small real effects remain possible and the old power analysis quantifies unresolved magnitudes.',
    },'diagnosis_reported','Validate accelerated exact full-panel continuation before opening new sources')
    print(x,flush=True)
    config=load(phase,'development')
    files=('scripts/hs2_judge_trial.py','scripts/hs2_judge_study.py','ptcg_lab/isolated_policy.py',
           'ptcg_lab/public_agent.py','scripts/decision_opportunity_probe.py')
    bind(state,phase,'parity_binding','FROZEN_PANEL_PARITY_BINDING.json',{
        'runtime':list({r['path']:r for r in [*config['runtime'],*(ref(ROOT/f) for f in files)]}.values()),
        'development':phase['audit_readout'],'diagnostic_worlds_per_hand':config['diagnostic_worlds_per_hand'],
        'cases':eligible, 'test':'Exact same-world replay parity for full frozen policies with clean versus reusable isolated opponent state. Compare terminal, short-window prizes, step count and terminal turn in each arm.'
    },'parity_ready','Check exact full-policy replay parity without opening new sources')


def freeze(state, phase):
    parity=read_lanes(phase['parity'])
    audit=read_lanes(phase['judge_audit'])
    refer={identifier(r['case']):r for r in audit if r['status']=='scored'}
    errors=[]
    pairs=0
    for r in parity:
        source=identifier(r['case'])
        if r['status']!='scored':
            errors.append([source,r.get('reason',r['status'])]);continue
        for new,old in zip(r['banks'],refer[source]['hands'],strict=True):
            for match,w in zip(new,old['matched_worlds'],strict=True):
                pairs+=1
                if match!=w['same_world_full_panel']:
                    errors.append([source,match['seed']])
    if len(refer)!=12 or len(parity)!=12 or pairs!=96 or errors:
        raise ValueError(f'Full continuation parity not accepted: {pairs} matched assignments, mismatch samples {errors[:8]}')
    previous=state['forward_phases'][PARENT]
    forbidden_trajectory,forbidden_actor=map(set,old_exclusions(state))
    for r in read_lanes(previous['survey']):
        forbidden_trajectory.add(r['complete_public_trajectory']); forbidden_actor.add(r['source_trace_sha256'])
    meta=load(phase,'protocol')
    panel=read_json(verify(meta['official_sorting_panel']))['opponents']
    scenarios=[(o,s,i) for o in panel for s in (0,1) for i in range(3)]
    random.Random(202612070120).shuffle(scenarios)
    schedule=[{'task':{'id':1050000+i,'matched_slot':1050000+i,'policy_seed':202612071800+2*i,
                       'opponent':o,'seat':s,'replicate':r,'mode':'off'}} for i,(o,s,r) in enumerate(scenarios)]
    # Independent execution waves keep complete source identity and receipts
    # recoverable without repeating finished sources or changing weighting.
    cpu=max(.01, sum(r['wall_seconds'] for r in parity)/pairs)
    base=128; deep=(256,640); replicate=1024
    max_pairs=2*(16*base+4*sum(deep)+2*replicate)
    projected_cpu=cpu*max_pairs/6
    budget=authorize(state,30,max(20*3600, projected_cpu*1.3+4*3600))
    bind(state,phase,'fresh','PREREGISTRATION.json',{
        'runtime':load(phase,'parity_binding')['runtime'],'original_frozen_protocol':phase['protocol'],
        'legacy_power_and_noise':phase['old_banks'],'completed_native_attribution':phase['audit_readout'],
        'completed_exact_executor_parity':phase['parity'], 'full_panel_identical_pair_count':pairs,
        'estimated_single_worker_seconds_per_pair':cpu,'estimated_maximum_authorized_wall_seconds_at_six_workers':projected_cpu,
        'schedule':schedule,'excluded_actor_traces':sorted(forbidden_actor),'excluded_public_trajectories':sorted(forbidden_trajectory),
        'root_per_panel_seat':1,'selection_worlds':8, 'pairs_per_hand':{'base':base,'deep1':deep[0],'deep2':deep[1],'verify':replicate},
        'max_terminal_pairs':max_pairs,'budget':budget,
        'source_rules':'48 new full sources, three per opponent and physical seat. One source per cell by fixed hash among eligible and one eligible turn 1–10 Drakloak prompt per source by a separate fixed hash. All eligibility is pre-action. No replacement after outcomes or preference. Missing cells remain unfilled.',
        'estimand':'Two complete legal choose-one sequences at the same menu, two distinct naturally sampled compatible current hands. Future stays unknown. Common conditional deck priorities across the two hands preserve each exact marginal while reducing shared variance. Within each current hand both actions use identical current state and native random seed. Frozen A and the official opponent control the remainder of the entire game from their visible information and reconstructed memories.',
        'precision_design':'All eligible roots get 128 pairs per hand. If still unresolved, preassign up to four deeper roots (at most two per seat, prefer different opponents within each seat): one with strongest two-sided opposite signed preliminary evidence, one closest to a small interaction. Endpoint criteria and budget are unchanged. Two successive additions of 256 and 640 for unresolved selected roots. Allocation uses terminal data independent of HS2 and fixed priority. Unresolved roots never count as no flip.',
        'inference':'Per root, bounded betting confidence sequences with a pre-bound fraction mixture, six simultaneous tails at .05/6 including the interaction. Terminal draws count as half; censor charges possible payoff bounds. Verified directions must clear ±.05 in both hands with opposite sign; small interaction requires the joint bound inside ±.10. Any provisional reversal must independently repeat in a fixed new 1,024 pairs per hand using both one-sided directions at .05/16 each for family control. At most two provisional roots may get this independent replication (one per seat when possible), ordered by registered confidence priority. Provisional flips absent independent verification are never counted as confirmed.',
        'HS2_gate':'Open frozen HS2 scores only for independently confirmed reversals. Captured if the two truth-conditioned choices match both independent winning actions; otherwise missed. No ranking run and no miss-rate inference if no independently confirmed reversal. Newly trained or strength-tested models are out of scope.',
    },'fresh_ready','Generate only the locked fresh complete-source schedule')
    print({'fresh_BO3':len(schedule),'base':base,'maximum_pairs':max_pairs,'six_lane_wall_hours_at_old_measured_rate':projected_cpu/3600},flush=True)


def enroll(state,phase,plan):
    survey=read_lanes(phase['survey'])
    if {r['task']['id']:r['task'] for r in survey}!={r['task']['id']:r['task'] for r in plan['schedule']}:
        raise ValueError('The fixed balanced full-source schedule did not finish exactly')
    for k,exclude in (('source_trace_sha256','excluded_actor_traces'),('complete_public_trajectory','excluded_public_trajectories')):
        values={r[k] for r in survey}
        if len(values)!=len(survey) or values.intersection(plan[exclude]):
            raise ValueError(f'Forbidden prior or duplicate full-source identity: {k}')
    strata=defaultdict(list)
    for r in survey:
        strata[cell(r['task'])].append(r)
    cases=[]; census=[]
    for (o,s),pool in sorted(strata.items()):
        ready=[r for r in pool if r['eligible_roots']]
        census.append({'opponent':o,'seat':s,'BO3':len(pool),'with_opportunity':len(ready),
                       'eligible_roots':sum(len(r['eligible_roots']) for r in pool)})
        if ready:
            a=min(ready,key=lambda r:order('precision-new-source-v1',r['source_trace_sha256']))
            root=min(a['eligible_roots'],key=lambda r:order('precision-new-root-v1',a['source_trace_sha256'],r['step']))
            cases.append({'source':locator(a),'root':root,'eligible_roots':len(a['eligible_roots'])})
    bind(state,phase,'roster','FRESH_COMPLETE_BO3_AND_ROOT_ROSTER.json',{
        'preregistration':phase['fresh'],'full_source_receipt':phase['survey'],'census':census,'cases':cases,
    },'base_ready','Start native confirming banks before computing any HS2 choice')


def banks_by_root(phase):
    buckets=defaultdict(dict)
    for run in phase['runs']:
        mode=run['mode']
        if mode not in ('base','deep1','deep2','verify') or 'result' not in run:
            continue
        for row in read_lanes(run['result']):
            i=identifier(row['case'])
            if mode in buckets[i]:
                raise ValueError('A preregistered root/bank was executed twice')
            buckets[i][mode]=row
    return buckets


def analyze(modes):
    judged=[modes[k]['banks'] for k in ('base','deep1','deep2') if modes.get(k,{}).get('status')=='scored']
    return confidence(judged) if judged else {'verified_reversal':False, 'practical_reversal_excluded':False}


def priority_deep(state,phase):
    results=banks_by_root(phase)
    options=defaultdict(list)
    for case in load(phase,'roster')['cases']:
        r=analyze(results[identifier(case)])
        if 'points' in r and not r['verified_reversal'] and not r['practical_reversal_excluded']:
            a,b=r['points']; options[case['source']['task']['seat']].append((case,r,max(min(a,-b),min(-a,b))))
    chosen=[]
    for seat, items in sorted(options.items()):
        case,_,_=min(items,key=lambda i:(-i[2],order('deep-flip-priority',identifier(i[0]))))
        chosen.append({'case':case,'priority':'possible_opposite_signs'})
        remaining=[i for i in items if i[0]['source']['task']['opponent']!=case['source']['task']['opponent']]
        if remaining:
            neutral,_,_=min(remaining,key=lambda i:(abs(i[1]['points'][1]-i[1]['points'][0]),
                                                    order('deep-null-priority',identifier(i[0]))))
            chosen.append({'case':neutral,'priority':'possible_small_interaction'})
    bind(state,phase,'deep_roster','BOUND_HIGH_PRECISION_ROOTS.json',{
        'frozen_without_HS2':True,'items':chosen,
    },'deep1_ready','Continue only preallocated high-information roots under the paired confidence sequence')


def batch_score(state,phase,plan,mode,cases):
    n=plan['pairs_per_hand'][mode]
    done=banks_by_root(phase)
    pending=[]
    for case in cases:
        r=done[identifier(case)]
        if mode in r:
            continue
        seen={w['seed'] for v in r.values() for h in v.get('banks',[]) for w in h}
        pending.append({**case,'role':mode,'pairs_per_hand':n,'exclude_native_seeds':sorted(seen)})
    if not pending:
        return
    limit=min(43200,max(3600,int(2*n*plan['estimated_single_worker_seconds_per_pair']*2.5+1200)))
    for i in range(0,len(pending),8):
        job(state,phase,mode,pending[i:i+8],'fresh',limit)


def provisional(state,phase):
    results=banks_by_root(phase)
    candidates=defaultdict(list)
    for c in load(phase,'roster')['cases']:
        r=analyze(results[identifier(c)])
        if r['verified_reversal']:
            precision=min(max(iv[0],-iv[1]) for iv in r['intervals'])
            candidates[c['source']['task']['seat']].append((c,r,precision))
    picked=[]
    for key,items in sorted(candidates.items()):
        c,r,_=min(items,key=lambda x:(-x[2],order('replicate-provisional',identifier(x[0]))))
        picked.append({'case':c,'direction':[1 if iv[0]>.05 else -1 for iv in r['intervals']]})
    bind(state,phase,'verification_roster','INDEPENDENT_REVERSAL_REPLICATION_ROSTER.json',{
        'before_any_frozen_HS2_reading':True,'provisional_total':sum(map(len,candidates.values())),'allocated':picked,
    },'verify_ready','Independently repeat any provisionally adjudicated reversals')


def verify_flips(state,phase):
    results=banks_by_root(phase)
    out=[]
    for r in load(phase,'verification_roster')['allocated']:
        v=results[identifier(r['case'])].get('verify',{})
        row={**r,'verified':False}
        if v.get('status')=='scored':
            log_evidence=[]
            for bank,sign in zip(v['banks'],r['direction'],strict=True):
                d,e,_=paired_arrays(bank)
                log_evidence.append(float(log_e(frequencies(sign*d-e,VALUES),VALUES,.05)))
            row.update(log_evidence=log_evidence,verified=min(log_evidence)>=np.log(16/.05))
        out.append(row)
    bind(state,phase,'reference','TERMINAL_REFERENCE_BEFORE_HS2.json',{
        'preregistration':phase['fresh'],'verification':out,
    },'rank_ready' if any(r['verified'] for r in out) else 'readout_ready',
       'Use frozen HS2 only when both reference directions are independently confirmed')


def archive(state,phase):
    roster=load(phase,'roster'); receipts=banks_by_root(phase)
    reference=load(phase,'reference')['verification']
    confirmed={identifier(r['case']):r for r in reference if r['verified']}
    scores={identifier(r['case']):r for r in read_lanes(phase['rank'])} if 'rank' in phase else {}
    roots=[]
    for c in roster['cases']:
        i=identifier(c); old=analyze(receipts[i]); truth=confirmed.get(i)
        model=scores.get(i)
        matched=None
        if truth and model and model['status']=='both_hands_scored':
            matched=[h['choice'] for h in model['conditions']]==[int(x<0) for x in truth['direction']]
        roots.append({'root':c,'adjudication':old,'native_verified_reversal':bool(truth),'hs2_choices_match':matched,
                      'hs2_scores':model,'pair_blocks':{k:len(v.get('banks',[[]])[0]) if v.get('banks') else 0
                                                       for k,v in receipts[i].items()}})
    costs={k:v-phase['initial_budget'].get(k,0) for k,v in state['budget_used'].items() if isinstance(v,(int,float))}
    classification=Counter('confirmed_reversal' if r['native_verified_reversal'] else 'excluded_practical_reversal'
        if r['adjudication']['practical_reversal_excluded'] else 'unresolved' for r in roots)
    n_pair=sum(sum(r['pair_blocks'].values()) for r in roots)*2
    complete=sum(all(a['terminal'] is not None for a in w['arms'].values()) for stages in receipts.values()
        for row in stages.values() for h in row.get('banks',[]) for w in h)
    bind(state,phase,'decision','FINAL_RESULT.json',{
        'plan':phase['fresh'],'diagnosis':phase['audit_readout'],'roster':phase['roster'],'reference':phase['reference'],
        'run_receipts':phase['runs'],'fresh_complete_BO3':sum(x['BO3'] for x in roster['census']),
        'roots':roots,'diagnostic_classification':dict(classification),'native_pairs':n_pair,'native_complete_pairs':complete,
        'provisional_reversal_sources':load(phase,'verification_roster')['provisional_total'],
        'HS2_capture_count':sum(r['hs2_choices_match'] is True for r in roots),
        'HS2_miss_count':sum(r['hs2_choices_match'] is False for r in roots), 'HS2_opened':bool(scores),
        'scope':'Only frozen A against this opponent panel, early two-card looking menu. Deepening selects roots prospectively from initial paired evidence. Count and report unresolved roots as such. No estimate of general null or HS2 misses without independently reproduced flips.',
        'actual_cost':costs,
    },'archived','The fixed fresh native judge experiment has reached its registered stopping point')
    print(dict(classification),complete,n_pair,costs,flush=True)


def main(segment):
    with exclusive(LOCK):
        state=state_for_study(); phase=state['forward_phases'][STAGE]
        if phase['status']=='judge_audit_complete':
            audit_review(state,phase)
        if phase['status'] in ('parity_ready','parity_failed'):
            job(state,phase,'parity',load(phase,'parity_binding')['cases'],'parity_binding',7200)
        if segment=='parity':
            return
        if phase['status']=='parity_complete':
            freeze(state,phase)
        plan=load(phase,'fresh')
        if phase['status'] in ('fresh_ready','survey_failed'):
            job(state,phase,'survey',plan['schedule'],'fresh',7200)
        if phase['status']=='survey_complete':
            enroll(state,phase,plan)
        if phase['status'] in ('base_ready','base_failed','base_complete'):
            batch_score(state,phase,plan,'base',load(phase,'roster')['cases']); priority_deep(state,phase)
        if phase['status'] in ('deep1_ready','deep1_failed','deep1_complete'):
            cases=[r['case'] for r in load(phase,'deep_roster')['items']]
            batch_score(state,phase,plan,'deep1',cases)
            publish(state,phase,'deep2_ready','Deepen only the originally registered unresolved subset')
        if phase['status'] in ('deep2_ready','deep2_failed','deep2_complete'):
            buckets=banks_by_root(phase)
            cases=[]
            for r in load(phase,'deep_roster')['items']:
                c=r['case']; m=buckets[identifier(c)]
                current=analyze({k:v for k,v in m.items() if k!='deep2'})
                if not current['verified_reversal'] and not current['practical_reversal_excluded']:
                    cases.append(c)
            batch_score(state,phase,plan,'deep2',cases); provisional(state,phase)
        if phase['status'] in ('verify_ready','verify_failed','verify_complete'):
            cases=[x['case'] for x in load(phase,'verification_roster')['allocated']]
            batch_score(state,phase,plan,'verify',cases); verify_flips(state,phase)
        if phase['status'] in ('rank_ready','rank_failed'):
            cases=[x['case'] for x in load(phase,'reference')['verification'] if x['verified']]
            job(state,phase,'rank',cases,'fresh',3600)
        if phase['status'] in ('rank_complete','readout_ready'):
            archive(state,phase)


if __name__=='__main__':
    main(sys.argv[1] if len(sys.argv)>1 else 'all')
