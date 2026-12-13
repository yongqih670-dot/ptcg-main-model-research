"""Freeze the legal tactical test, its coverage, and independent terminal banks."""
from collections import Counter, defaultdict
import math
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_hand_outcome_control import launch
from scripts.hs2_hand_outcome_data import order, public_digest
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs2_late_action import census,load_episode
from scripts.hs2_late_control import PARENT, PRELIMINARY, STAGE, STUDY, publish
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.ko_guard_terminal_control import paired
from scripts.looking_prior_control import GIB, LOCK, state_for_study
from scripts.panel_response_worker import source_context
from scripts.phantom_followup_control import rows

PERIODS=('late','nonlate')


def book(state,*paths):
    state['budget_used']['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in paths)/GIB


def old_scope(state,phase):
    snapshot=state['forward_phases']['DH6_PHANTOM_REACTION']
    old=[r for r in rows(snapshot,'survey') if r['task']['replicate']<8]
    panel_cells=Counter((r['task']['opponent'],r['task']['seat']) for r in old)
    if len(old)!=128 or len(panel_cells)!=16 or set(panel_cells.values())!={8}:
        raise ValueError('The original sole coverage scan is not balanced')
    exposure=defaultdict(Counter)
    smoke={}
    for row in old:
        task=row['task']
        episode=load_episode(row)
        roots=census(episode,task['seat'])
        for group in PERIODS:
            pool=[x for x in roots if x['period']==group]
            cell=(group,task['opponent'],task['seat'])
            exposure[cell].update(sources=1,qualifying_sources=bool(pool),roots=len(pool),
                                  native_tokens=sum(r['token_present'] for r in pool))
            available=[x for x in pool if x['token_present']]
            if available and cell not in smoke:
                r=min(available,key=lambda b:order('boss-native-old-pilot',task['id'],b['step']))
                smoke[cell]=(row,r)
    examples=[]
    occupied=set()
    for group in PERIODS:
        picked=0
        for key in sorted(smoke,key=lambda k:order('tactic-fixture-order',*k)):
            if key[0]!=group or picked==8:
                continue
            row,r=smoke[key]
            if row['task']['id'] in occupied:
                continue
            episode=load_episode(row)
            aligned,_,_,_,_=source_context(episode,row['source']['sha256'])
            source={**{k:row[k] for k in ('task','source','source_trace_sha256')},
                    'complete_public_trajectory':public_digest(aligned,episode)}
            examples.append({'source':source,'root':r,'development_only':True})
            occupied.add(row['task']['id'])
            picked+=1
    if len(examples)<12:
        raise ValueError('Insufficient isolated old native mapping fixtures')
    p=STUDY/'DEVELOPMENT_PUBLIC_COVERAGE.json'
    atomic_json(p,{'at':utcnow(),'historical_sources':128,'public_counts_by_panel_cell':[
        {'period':g,'opponent':o,'seat':s,**v} for (g,o,s),v in sorted(exposure.items())],
        'all_private_outcomes_ignored':True,
        'family':'Boss’s Orders effect 1182, same-turn opposing bench Switch, at least two legal distinct targets.',
        'smoke_examples':examples})
    phase['old_action_coverage']=ref(p)
    book(state,p)
    print(phase['old_action_coverage'],{g:{'sources':sum(v['qualifying_sources'] for k,v in exposure.items() if k[0]==g),
                                         'roots':sum(v['roots'] for k,v in exposure.items() if k[0]==g)} for g in PERIODS},flush=True)
    return examples


def freeze_mapping(state,phase):
    examples=old_scope(state,phase)
    path=STUDY/'NATIVE_MAPPING_BINDING.json'
    inputs=('scripts/hs2_late_action.py','scripts/hs2_late_action_control.py','scripts/hs2_hand_outcome_sort.py',
            'scripts/hs2_hand_outcome_revealed_fit.py','scripts/panel_response_worker.py','ptcg_lab/hs4_boss.py',
            'ptcg_lab/tr17_memory_agent.py','ptcg_lab/own_looking_prior.py','ptcg_lab/hand_belief.py')
    atomic_json(path,{'at':utcnow(),'protocol':phase['protocol'],'old_coverage':phase['old_action_coverage'],
        'runtime':[ref(ROOT/f) for f in inputs],'old_fixtures':examples,'selection_worlds':8,
        'validation':'The opponent bench target must actually become active. Scores use the same acting seat and turn after one native action. At the leaf the opponent hand cannot change. Unsupported, other seat or changed hand never reaches either model. Exact root legal menu is required.',
        'baseline':'Frozen original A PB2-D, root choice and following own turns. The alternate is the legal different bench target with smallest current HP, then largest printed prize value, then native menu index, chosen before accessing labels or hands.',
        'old_terminal_probe':'Two independent size-2 physical terminal banks in the factual current-hand condition. Used to size, not to choose treatment or report held-out performance.'})
    phase['mapping_binding']=ref(path)
    book(state,path)
    publish(state,phase,'mapping_ready','Run the old tactical one-step legality and current-hand mapping fixture')
    return path


def freeze_action(state,phase):
    pilot=read_lanes(phase['mapping_smoke'])
    ok=[row for row in pilot if row['status']=='selection_read']
    per=Counter(row['case']['root']['period'] for row in ok)
    if len(ok)<8 or min(per.values(),default=0)<3 or set(per)!=set(PERIODS):
        raise ValueError('The registered Boss one-step leaf does not have adequate old native coverage')
    pred=read_json(verify(phase['protocol']))
    panel=read_json(verify(pred['official_sorting_panel']))['opponents']
    old=read_json(verify(phase['old_action_coverage']))
    hit={g:sum(r['qualifying_sources'] for r in old['public_counts_by_panel_cell'] if r['period']==g)/128 for g in PERIODS}
    sds={}
    maximum={'late':96,'nonlate':64}
    caps={}
    for g in PERIODS:
        values=[paired([x for b in row['development_terminal_banks'] for x in b],'1','0')['paired_point'][0]
                for row in ok if row['case']['root']['period']==g]
        values_mean=sum(values)/len(values)
        sds[g]=(sum((v-values_mean)**2 for v in values)/(len(values)-1))**.5 if len(values)>1 else 0.
        caps[g]=min(maximum[g],max(48,math.ceil((1.96*sds[g]/.05)**2)))
    candidates=max(math.ceil(caps[g]/max(.01,hit[g]*.85)) for g in PERIODS)
    n=min(384,max(256,64*math.ceil(candidates/64)))
    tasks=[(key,seat,i) for key in panel for seat in (0,1) for i in range(n//16)]
    random.Random(202612062324).shuffle(tasks)
    sources=[{'task':{'id':1030000+i,'matched_slot':1030000+i,'opponent':o,'seat':s,'replicate':r,
                      'mode':'off','policy_seed':202612063100+2*i}} for i,(o,s,r) in enumerate(tasks)]
    previous=state['forward_phases']
    base=read_json(verify(previous['DH6_PHANTOM_REACTION']['protocol']))
    banned=set(base['excluded_full_BO3'])
    for key in ('DH6_PHANTOM_ACTIVE_ENERGY','DH6_PHANTOM_REACTION'):
        banned.update(r['source_trace_sha256'] for r in rows(previous[key],'survey'))
    banned.update(r['source_trace_sha256'] for r in read_lanes(previous[PRELIMINARY]['sorting']))
    if len(sources)!=n:
        raise ValueError('The frozen panel and seat schedule are not equal-sized')
    mapping=read_json(verify(phase['mapping_binding']))
    budget=authorize(state,4+math.ceil(sum(caps.values())/24),15*3600)
    path=STUDY/'ACTION_PREREGISTRATION.json'
    atomic_json(path,{**mapping,'at':utcnow(),'native_old_mapping':phase['mapping_smoke'],'old_root_availability':dict(per),
      'old_candidate_terminal_sd':sds,'old_observed_source_rate':hit,'fixed_balanced_source_limit':n,
      'assignments':sources,'root_caps':caps,'excluded_actor_traces':sorted(banned),
      'comparison':'Primary late factual truth vs off and reference A, equal candidate set and model-world budget. Nonlate same decision is the comparison class. Report all eligible decision-root-weighted effects and actual changes separately, with complete BO3 clusters and panel-seat strata.',
      'root_sampling':'One fixed hash-priority root per period/source before labels; equal-panel round robin of sources capped per period. Record source-cell sampling rate and within-source inclusion probability. Unknown roots are named and both arms fall back to A; worst-case unscorable sensitivity is separate.',
      'terminal_rule':'After selection, score both candidate actions for every factual or compatible condition with a change from A, both conditions when truth ranking flips, plus eight deterministic no-change audit cases per period. Equal choices have an exact zero policy contrast even when full candidate direction is unknown. No terminal results affect selection or recruitment.',
      'selection_worlds':8,'worlds_per_terminal_bank':12,'terminal_banks_per_condition':2,
      'precision':{'changed_root_practical_band':[-.025,.025],'all_eligible_practical_band':[-.0025,.0025],
                   'sizing_target_changed_aggregate_halfwidth':.05,'factual_min_coverage':.75,'min_terminal_world_pair_fraction':.85,
                   'rule':'95% interval entirely within a practical band supports exclusion at that scale. Lower endpoint above the positive margin in late actual changes and all eligible, with coverage, supports a practical gain. Otherwise report insufficient evidence; also report interval and rarity.'},
      'bootstrap':{'replicates':20000,'seed':202612062327,'cluster':'complete source BO3 within opponent and physical seat'},
      'no_formal_strength_or_new_training':True,'budget':budget})
    phase['action_binding']=ref(path)
    book(state,path)
    publish(state,phase,'survey_ready','Generate only the fixed, equal-opponent and equal-seat frozen A source cohort')
    print(phase['action_binding'],{'fixed_source_BO3':n,'root_caps':caps,'old_terminal_candidate_SD':sds},flush=True)


def enroll(state,phase):
    plan=read_json(verify(phase['action_binding']))
    survey=read_lanes(phase['survey'])
    actors={row['source_trace_sha256'] for row in survey}
    trajectories={row['complete_public_trajectory'] for row in survey}
    if (sorted((r['task'] for r in survey),key=lambda x:x['id'])!=sorted((r['task'] for r in plan['assignments']),key=lambda x:x['id'])
            or len(actors)!=len(survey) or len(trajectories)!=len(survey) or actors.intersection(plan['excluded_actor_traces'])):
        raise ValueError('Fresh action archive is duplicated or schedule identity differs')
    inv=read_json(verify(phase['inventory']))
    forecast=read_json(verify(phase['forecast']))
    import gzip,json
    with gzip.open(verify(forecast['raw_paired_forecasts']),'rt',encoding='utf-8') as f:
        blocked={json.loads(line)['fingerprint'] for line in f}
    if trajectories.intersection(blocked|set(inv['protected_public_trajectories'])):
        raise ValueError('A tactical source overlaps any factual forecast or historical learning source')
    output=[]
    for period in PERIODS:
        pools=defaultdict(list)
        for row in survey:
            options=[r for r in row['roots'] if r['period']==period]
            if not options:
                continue
            root=min(options,key=lambda item:order('boss-fresh-root',row['source_trace_sha256'],item['step']))
            task=row['task']
            source={k:row[k] for k in ('task','source','source_trace_sha256','complete_public_trajectory')}
            pools[task['opponent'],task['seat']].append({'source':source,'root':root,'root_count':len(options)})
        for slot in pools.values():
            slot.sort(key=lambda r:order('boss-source-enrollment',r['source']['source_trace_sha256']))
        selected=[]
        for depth in range(max(map(len,pools.values()),default=0)):
            for cell in sorted(pools):
                if depth<len(pools[cell]) and len(selected)<plan['root_caps'][period]:
                    selected.append(pools[cell][depth])
        picked=Counter((r['source']['task']['opponent'],r['source']['task']['seat']) for r in selected)
        for row in selected:
            task=row['source']['task']
            key=(task['opponent'],task['seat'])
            row.update(weight=row['root_count']*len(pools[key])/picked[key],source_cell_n=len(pools[key]),
                       source_sample_n=picked[key],inclusion=1/row['root_count'])
        output.extend(selected)
    path=STUDY/'SELECTION_ROSTER.json'
    atomic_json(path,{'at':utcnow(),'plan':phase['action_binding'],'cases':output,'source_receipt':phase['survey'],
                      'fixed_complete_BO3':len(survey),'opened_terminal_worlds':0})
    phase['selection_roster']=ref(path)
    book(state,path)
    publish(state,phase,'selection_ready','Choose each matched budget policy on the locked roots')
    print(phase['selection_roster'],dict(Counter(r['root']['period'] for r in output)),flush=True)


def freeze_terminals(state,phase):
    selected=read_lanes(phase['selection'])
    planned=read_json(verify(phase['selection_roster']))['cases']
    keys=lambda items:sorted((r['source']['task']['id'],r['root']['step']) for r in items)
    if keys(r['case'] for r in selected)!=keys(planned):
        raise ValueError('Model rankings do not cover the exact pre-bound candidate roster')
    supported=[r for r in selected if r['status']=='selection_read']
    neutral=defaultdict(list)
    chosen=[]
    for row in supported:
        alternatives={k:w['truth_choice'] for k,w in row['conditions'].items() if w['truth_choice'] is not None}
        names=[tag for tag,ac in alternatives.items() if ac!=0 or row['off_choice']!=0]
        if len(set(alternatives.values()))>1:
            names=sorted(alternatives)
        if names:
            chosen.append({**row,'terminal_conditions':names})
        else:
            neutral[row['case']['root']['period']].append(row)
    for group,options in neutral.items():
        safe=sorted(options,key=lambda r:order('boss-zero-action-audit',group,r['case']['source']['task']['id']))
        chosen.extend({**row,'terminal_conditions':sorted(row['conditions'])} for row in safe[:8])
    path=STUDY/'TERMINAL_ROSTER.json'
    atomic_json(path,{'at':utcnow(),'plan':phase['action_binding'],'selection_receipt':phase['selection'],
                      'selected':chosen,'fixed_rule_did_not_access_terminal_outputs':True})
    phase['terminal_roster']=ref(path)
    book(state,path)
    publish(state,phase,'terminal_ready','Score only the fixed independent continuation banks')
    print(phase['terminal_roster'],{'paired_roots':len(chosen),'score_roots_by_period':dict(
        Counter(row['case']['root']['period'] for row in chosen))},flush=True)


def actions():
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'][STAGE]
        initial_path=phase.get('mapping_binding')
        if phase['status']=='forecast_complete':
            freeze_mapping(state,phase)
        if phase['status'] in ('mapping_ready','mapping_smoke_failed'):
            binding=read_json(verify(phase['mapping_binding']))
            launch(state,phase,'mapping_smoke',binding['old_fixtures'],'scripts/hs2_late_action.py',4500,
                   {'action_binding':phase['mapping_binding']},publisher=publish)
        if phase['status']=='mapping_smoke_complete':
            freeze_action(state,phase)
        plan=read_json(verify(phase['action_binding']))
        extra={'action_binding':phase['action_binding']}
        if phase['status'] in ('survey_ready','survey_failed'):
            launch(state,phase,'survey',plan['assignments'],'scripts/hs2_late_action.py',10800,extra,publisher=publish)
        if phase['status']=='survey_complete':
            enroll(state,phase)
        if phase['status'] in ('selection_ready','selection_failed'):
            selection=read_json(verify(phase['selection_roster']))
            launch(state,phase,'selection',selection['cases'],'scripts/hs2_late_action.py',7200,extra,publisher=publish)
        if phase['status']=='selection_complete':
            freeze_terminals(state,phase)
        if phase['status'] in ('terminal_ready','terminal_partial','terminal_failed'):
            terminal=read_json(verify(phase['terminal_roster']))['selected']
            covered={ (r['selection']['case']['source']['task']['id'],r['selection']['case']['root']['period'])
                     for run in phase['runs'] if run['mode']=='terminal' and run.get('result')
                     for r in read_lanes(run['result'])}
            remaining=[row for row in terminal if (row['case']['source']['task']['id'],row['case']['root']['period']) not in covered]
            while remaining:
                launch(state,phase,'terminal',remaining[:24],'scripts/hs2_late_action.py',7200,extra,publisher=publish)
                remaining=remaining[24:]
                if remaining:
                    publish(state,phase,'terminal_partial','Continue only the pre-bound root roster')
            publish(state,phase,'actions_ready_for_readout','Compute the frozen independent tactical outcomes')


if __name__=='__main__':
    actions()
