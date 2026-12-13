"""Pair legal Boss target/timing plans across public and private-label worlds."""
from collections import Counter
from copy import copy,deepcopy
import json
from math import isfinite
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.agents import validate_action
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs1_search_agent import assert_memory,memory_snapshot,public_branch
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs3_hand_reset import IncompatiblePublicRoot,score_leaves
from ptcg_lab.hs4_boss import battle_events,boss_plays,switch_targets
from ptcg_lab.hs4_hand_diagnostic import selected_action,trajectory_sha
from ptcg_lab.hs4_repaired_prior import regularize_posterior
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.learned_hand import PublicHistory
from ptcg_lab.opponent_hand_search import Rollout,rollout_choice
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import priority,ref,verify
from scripts.hs4_response_fit import finalize,worker_inputs

ARMS=('A','rule','predicted','current_hand')


def best_legal(indices, decision):
    if not indices:
        return None
    if decision is None:
        return min(indices)
    scores=decision['steps'][0]['old_full_logp']
    good=[i for i in indices if isfinite(float(scores[i]))]
    return max(good,key=lambda i:(float(scores[i]),-i)) if good else None


def plan_panel(obs, action, decision, cards):
    seat=obs['current']['yourIndex']
    plays=boss_plays(obs)
    options=obs['select']['option']
    targets=[card['serial'] for card in obs['current']['players'][1-seat]['bench'] if card is not None]
    plans=[('A',tuple(action),None)]
    if not plays or not targets:
        return plans
    play=best_legal(plays,decision)
    none=best_legal([i for i in range(len(options)) if i not in plays],decision)
    hand=obs['current']['players'][seat]['hand']
    def setup(option):
        t=option['type']
        return t in (8,9,10,12) or (t==7 and cards[hand[option['index']]['id']]['cardType']!=3)
    delay=best_legal([i for i,option in enumerate(options) if i not in plays and setup(option)],decision)
    if play is not None:
        plans.extend(('now',(play,),serial) for serial in targets)
        if delay is not None:
            plans.extend(('later',(delay,),serial) for serial in targets)
    if none is not None:
        plans.append(('none',(none,),None))
    return plans


def branch(engine, root, root_view, seed, plan, base, responder, limit, classifier, check):
    kind, initial, target=plan
    turn,seat,round_id=(root_view['current'][k] for k in ('turn','yourIndex','round'))
    wins=[p['win'] for p in root_view['current']['players']]
    engine.reset_branch_rng(seed)
    actor=copy(base)
    actor.tracker=deepcopy(base.tracker)
    heuristic=Rollout(engine)
    actual_target=None
    boss_offset=None
    pending=False
    owner_moves=0
    state,view=root,root_view
    windows=[Counter() for _ in range(3)]
    for step in range(limit):
        current=view['current']
        done=current['result']>=0
        offset=current['turn']-turn
        if done or offset>=classifier or view['select'] is None:
            break
        if step%16==0:
            check()
        own_turn=offset==0 and current['yourIndex']==seat
        plays=boss_plays(view) if own_turn else ()
        follow=switch_targets(view,seat) if pending and own_turn else {}
        if pending and not follow:
            raise IncompatiblePublicRoot('Native Boss did not lead to the expected opposing bench selection')
        if step==0:
            action=list(initial)
        elif own_turn:
            action,decision=actor.choose_with_decision(view)
            if follow and kind in ('now','later'):
                option=next((i for i,c in follow.items() if c['serial']==target),None)
                action=[option] if option is not None else action
            elif plays and kind=='later' and boss_offset is None:
                option=best_legal(plays,decision)
                if option is not None:
                    action=[option]
            elif plays and kind=='none' and any(i in plays for i in action):
                option=best_legal([i for i in range(len(view['select']['option'])) if i not in plays],decision)
                action=[option] if option is not None else action
        else:
            action=rollout_choice(heuristic,view,seat,turn,responder)
        validate_action(view,action)
        if follow:
            if len(action)!=1 or action[0] not in follow:
                raise ValueError('Boss target option was not a legal opposing bench card')
            actual_target=follow[action[0]]['serial']
        pending=bool(plays and len(action)==1 and action[0] in plays)
        if pending:
            boss_offset=owner_moves
        if own_turn:
            owner_moves+=1
        new=engine.step(state,action)
        next_view=public_branch(new['observation'],round_id,wins)
        if offset<3:
            if own_turn and any(view['select']['option'][i]['type'] in (13,'Attack') for i in action):
                windows[0]['attack']=next((view['select']['option'][i].get('attackId',-1) for i in action if view['select']['option'][i]['type'] in (13,'Attack')),-1)
            events=battle_events(view,next_view,next_view.get('logs') or [])
            for name in ('knockouts','prize_draws','net_prizes'):
                for who in (seat,1-seat):
                    windows[offset][('own_' if who==seat else 'opp_')+name]+=events[name][who]
        state,view=new,next_view
    result=view['current']['result']
    finished=result>=0 or view['current']['turn']>=turn+classifier
    outcome=None if result<0 else .5 if result==2 else float(result==seat)
    realized=(kind=='A' or (kind=='none' and boss_offset is None) or
        (actual_target==target and boss_offset is not None and ((kind=='now')==(boss_offset==0))))
    return view,{'realized':realized,'terminal_score':outcome,'short_complete':finished,'target':actual_target,
        'timing':'none' if boss_offset is None else 'now' if boss_offset==0 else 'later','windows':[dict(w) for w in windows],
        'action_steps':step+1}


def bank(engine,observation,token,plans,indices,worlds,seeds,base,responder,cfg,terminal,check):
    turn,seat,round_id=(observation['current'][k] for k in ('turn','yourIndex','round'))
    wins=[p['win'] for p in observation['current']['players']]
    expected=public_branch(observation,round_id,wins)
    grid={str(i):[] for i in indices}
    leaves=[[] for _ in indices]
    limit=cfg['terminal_step_limit'] if terminal else cfg['short_step_limit']
    horizon=cfg['terminal_turn_limit'] if terminal else 2
    for world,seed in zip(worlds,seeds,strict=True):
        check()
        try:
            root=engine.begin(token.encode('ascii'),world)
            visible=public_branch(root['observation'],round_id,wins)
            if any(visible[key]!=expected[key] for key in ('current','select')):
                raise IncompatiblePublicRoot('Native sampled Boss root differs from public state')
            for p,index in enumerate(indices):
                leaf,result=branch(engine,root,visible,seed,plans[index],base,responder,limit,horizon,check)
                leaves[p].append(leaf)
                grid[str(index)].append(result)
        finally:
            engine.end()
    return leaves,grid


def choose_scores(plans, scores, grid, weights, cfg):
    keep=[i for i in range(len(plans)) if all(row['realized'] and row['short_complete'] for row in grid[str(i)])]
    if 0 not in keep:
        return 0,'incomplete_A'
    if len(keep)==1:
        return 0,'no_candidate_realized'
    actions=[plans[i] for i in keep]
    result=selected_action(actions,[scores[i] for i in keep],weights,plans[0],cfg['edge'],cfg['ess_minimum'])
    return keep[result['index']],'complete'


def analyze_root(engine,observation,token,base,action,decision,proposal,history,target,predictor,responder,cfg,key,check):
    plans=plan_panel(observation,action,decision,engine.cards)
    out={'plans':plans,'choices':dict.fromkeys(ARMS,0),'statuses':dict.fromkeys(ARMS[1:],'missing_token' if not token else 'no_public_prior'),'banks':{}}
    if not token or proposal is None or len(plans)<2:
        return out
    n=cfg['worlds']; seat=observation['current']['yourIndex']; indices=list(range(len(plans)))
    worlds,seeds=proposal.bank(key,'select-public',n)
    try:
        leaves,grid=bank(engine,observation,token,plans,indices,worlds,seeds,base,responder,cfg,False,check)
        posterior,diag=regularize_posterior(predictor.posterior(observation,history,worlds),cfg['ess_floor'])
        out['posterior_ESS']=diag
        scores=score_leaves(predictor,leaves,seat)
        for arm,weights in (('rule',[1.]*n),('predicted',posterior)):
            out['choices'][arm],out['statuses'][arm]=choose_scores(plans,scores,grid,weights,cfg)
        out['selection_plan_realizations']={i:sum(r['realized'] for r in rows) for i,rows in grid.items()}
        # This is deliberately an offline ceiling and never participates in public selection.
        truth=proposal.condition(target['opponent_hand'])
        out['statuses']['current_hand']='unsupported_hand'
        if truth is not None:
            known,known_seeds=proposal.bank(key,'select-current-hand',n,truth)
            if any(Counter(w[4])!=Counter(target['opponent_hand']) for w in known):
                raise ValueError('Offline label bank has the wrong factual current hand')
            leaves,grid=bank(engine,observation,token,plans,indices,known,known_seeds,base,responder,cfg,False,check)
            out['choices']['current_hand'],out['statuses']['current_hand']=choose_scores(plans,score_leaves(predictor,leaves,seat),grid,[1.]*n,cfg)
        selected=sorted(set(out['choices'].values()))
        for name,condition in [('public',None)]+([('current_hand',truth)] if truth is not None else []):
            score_worlds,score_seeds=proposal.bank(key,'score-'+name,n,condition)
            if set(seeds)&set(score_seeds):
                raise ValueError('Selection and terminal evaluation streams intersect')
            _,out['banks'][name]=bank(engine,observation,token,plans,selected,score_worlds,score_seeds,base,responder,cfg,True,check)
    except IncompatiblePublicRoot:
        out.update(choices=dict.fromkeys(ARMS,0),statuses=dict.fromkeys(ARMS[1:],'native_incompatible'),banks={})
    return out


def run_source(archive,subject,roster,schedule,context,cfg,shared,check,expected=None,excluded=()):
    repair,spec,engine,predictor,responder=context
    digest,replay=source_episode([archive],subject)
    seat=subject['candidate_seat']
    aligned,_=extract_aligned(replay,digest,native_archive=True)
    trajectory=trajectory_sha(aligned)
    if expected and (digest!=expected['source_SHA256'] or trajectory!=expected['public_trajectory_SHA256']):
        raise ValueError('Factual and simulation source identity differs')
    record={**subject,'source_SHA256':digest,'public_trajectory_SHA256':trajectory,'roots':[],
            'A_calls':sum(row['seat']==seat for row,_ in aligned),'A_parity_calls':0}
    if digest in excluded or trajectory in excluded:
        record.update(excluded=True,opportunities=0)
        return record
    if expected is None:
        from scripts.hs4_boss_inventory import factual_routes
        main=factual_routes(replay,aligned,seat)
    else:
        main=expected['roots']
    record['opportunities']=len(main)
    if not main:
        return record
    samples=sorted(main,key=lambda row:priority(f'HS4Boss:{cfg["root_seed"]}:{digest}:{row["step"]}'))[:cfg['max_roots_per_BO3']]
    selected={r['step']:r for r in samples}; stop=max(selected)
    player=ZoneMemoryAgent(roster['A'],seat,schedule['policy_seed']+2*subject['series_id']+seat)
    if shared:
        player.model,player.features=shared
    belief=IndexedHandBelief(spec['opponent_deck_priors']); history=PublicHistory()
    for actor,target in aligned:
        step=actor['step']
        if step>stop:
            break
        if actor['seat']!=seat:
            continue
        check(); obs=actor['observation']
        action,decision=player.choose_with_decision(obs)
        original=replay['steps'][step+1][seat]['action']; original=original['action'] if isinstance(original,dict) else original
        if action!=original:
            raise ValueError(f'Frozen A replay parity differs at source {subject["series_id"]} step {step}')
        if not shared:
            shared[:]=[player.model,player.features]
        record['A_parity_calls']+=1
        belief.update(obs); history.update(obs)
        if step not in selected:
            continue
        factual=selected[step]
        if factual['public_sha256']!=target['public_sha256'] or not boss_plays(obs):
            raise ValueError('Frozen first legal prompt differs from canonical source')
        tok=replay['steps'][step][seat]['observation'].get('search_begin_input')
        memo=memory_snapshot(player)
        proposal=repair.proposal(belief,obs,player.deck)
        result=analyze_root(engine,obs,tok,player,action,decision,proposal,history.events,target,predictor,responder,cfg,
                            f'HS4-Boss:{cfg["world_seed"]}:{digest}:{step}',check)
        assert_memory(memo,memory_snapshot(player))
        record['roots'].append({'step':step,'weight':len(main)/len(samples),'factual':factual,**result})
    player.close()
    if len(record['roots'])!=len(samples):
        raise ValueError('Failed to score all preassigned sampled turns')
    return record


def main():
    torch.set_num_threads(1)
    case=read_json(Path(sys.argv[1]))['case']
    if case=='HS4_boss_source':
        from scripts.hs4_pressure_source import main as fresh
        fresh(case)
        return
    params,job,output,contract,roster,archives,deadline=worker_inputs(case)
    if case not in ('HS4_boss_development','HS4_boss_holdout') or len(archives)!=1:
        raise ValueError('Expected exactly one Boss development or fresh source archive')
    dev=case=='HS4_boss_development'
    if dev:
        cohort=read_json(verify(contract['development_sources']))
        subjects=cohort['subjects']; schedule=read_json(verify(cohort['previous_schedule']))
        facts={row['series_id']:row for row in map(json.loads,verify(contract['factual_journal']).read_bytes().splitlines())}
        excluded=()
    else:
        sources=read_json(verify(params['fresh_slot_manifest']))
        if sources['schedule']!=contract['fresh_schedule']:
            raise ValueError('Fresh Boss source roster changed')
        subjects=sources['subjects']; schedule=read_json(verify(contract['fresh_schedule']))
        facts={}; excluded=set(read_json(verify(contract['exclusion_index']))['keys'])
    cfg=contract['simulation']
    context=load_models(contract,roster,roster['linux_native'])
    journal=output/'PAIRED_BO3.jsonl'; shared=[]; roots=0

    def check():
        if time.time()>=deadline:
            raise TimeoutError('Boss paired study reached the frozen job deadline')

    with ZipFile(archives[0]) as archive:
        for j,subject in enumerate(subjects,1):
            row=run_source(archive,subject,roster,schedule,context,cfg,shared,check,facts.get(subject['series_id']),excluded)
            roots+=len(row['roots']); append_series(journal,row)
            if j==1 or j%4==0 or j==len(subjects):
                atomic_json(job/'progress.json',{'at':utcnow(),'stage':case,'complete_BO3':j,'target_BO3':len(subjects),
                                                 'paired_turns':roots,'optimizer_steps':0,'formal_BO3':0})
    finalize(job,output,{'complete':True,'protocol':contract['self_ref'],'source_BO3':len(subjects),'paired_turns':roots,
                         'source_journal':ref(journal),'optimizer_steps':0,'formal_BO3':0})


if __name__=='__main__':
    main()
