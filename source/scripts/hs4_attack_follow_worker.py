"""Trace exactly matched attack branches with independent promotion and reply factors."""
import argparse
from collections import Counter
from copy import copy,deepcopy
import json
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
from ptcg_lab.hs4_attack import attack_candidate
from ptcg_lab.hs4_attack_follow import GUARDS,public_attack_conditions
from ptcg_lab.hs4_hand_diagnostic import canonical_sha,trajectory_sha
from ptcg_lab.hs4_loss_choices import active_card
from ptcg_lab.hs4_replay_audit import action_family
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs4_attack_worker import factual_action,native_pair
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import ref,verify

ARMS={'rule_rule':(False,False,False),'old_old':(True,True,False),
      'old_rule':(True,False,False),'rule_old':(False,True,False),
      'rule_rule_A':(False,False,True),'old_old_A':(True,True,True)}


def board_frame(view,seat):
    cur=view['current']; players=cur['players']; select=view.get('select') or {}
    def card(c):
        return None if not c else [c['id'],c['serial'],c['hp'],len(c.get('energies') or ())]
    def player(p):
        return {'active':card(active_card(p)),'bench':[card(c) for c in p['bench'] if c],
                'prizes':len(p['prize']),'hand_count':p.get('handCount'),'deck_count':p.get('deckCount')}
    return {'actor_relative':'A' if cur['yourIndex']==seat else 'opponent',
        'A':player(players[seat]),'opponent':player(players[1-seat]),
        'attack_menu':[o.get('attackId') for o in select.get('option',()) if o['type']==13],
        'context':select.get('context'),'result':cur['result']}


def move_ids(view,action):
    return [o['attackId'] for i in action if (o:=view['select']['option'][i])['type']==13]


def resolved_promotion(view,action,physical):
    option=view['select']['option'][action[0]] if len(action)==1 else {}
    p=view['current']['players'][physical]
    index=option.get('index')
    if option.get('area')==5 and isinstance(index,int) and 0<=index<len(p['bench']):
        card=p['bench'][index]
        return [card['id'],card['serial'],card['hp'],len(card.get('energies') or ())] if card else None
    return None


def play(engine,root,view,seed,action,base,responder,arm,cfg,check):
    promotion_old,response_old,own_A=ARMS[arm]
    cur=view['current']; turn,seat,round_id=(cur[k] for k in ('turn','yourIndex','round'))
    wins=[p['win'] for p in cur['players']]
    engine.reset_branch_rng(seed); state=root; rule=Rollout(engine)
    actor=copy(base); actor.tracker=deepcopy(base.tracker)
    prizes=[Counter() for _ in range(3)]; main={}; transitions={}; promotions=[]; choices=[]
    tactics=[Counter() for _ in range(3)]; attack_ids=[[] for _ in range(3)]
    for step in range(cfg['terminal_step_limit']):
        cur=view['current']; offset=cur['turn']-turn; who=cur['yourIndex']; select=view.get('select')
        if cur['result']>=0 or offset>=cfg['terminal_turn_limit'] or not select:
            break
        if step%32==0:
            check()
        own=who==seat
        opponent_window=not own and offset<2
        promotion=opponent_window and select['context']==4 and not active_card(cur['players'][who])
        if offset<=3 and offset not in transitions:
            transitions[offset]=board_frame(view,seat)
        if offset<=3 and select['context']==0 and offset not in main:
            main[offset]=board_frame(view,seat)
        if opponent_window:
            old_pick=responder.choose(view); rule_pick=rule.choose(view)
            chosen=old_pick if (promotion_old if promotion else response_old) else rule_pick
            choices.append({'input':canonical_sha(view),'offset':offset,'context':select['context'],'promotion':promotion,
                'chosen':chosen,'old':old_pick,'rule':rule_pick,
                'old_family':action_family(view,old_pick,engine.cards),'rule_family':action_family(view,rule_pick,engine.cards),
                'old_target':resolved_promotion(view,old_pick,who) if promotion else None,
                'rule_target':resolved_promotion(view,rule_pick,who) if promotion else None})
        elif step==0:
            chosen=list(action)
        elif own and (offset==0 or own_A and offset==2):
            chosen,_=actor.choose_with_decision(view)
        else:
            if own and own_A and offset==1:
                actor.choose_with_decision(view)
            chosen=rule.choose(view)
        validate_action(view,chosen)
        if promotion:
            promotions.append({'offset':offset,'target':resolved_promotion(view,chosen,who)})
        if 0<=offset<3:
            family=action_family(view,chosen,engine.cards)
            tactics[offset][('A' if own else 'opponent')+'/'+family]+=1
            attack_ids[offset].extend(move_ids(view,chosen))
        new=engine.step(state,chosen); nxt=public_branch(new['observation'],round_id,wins)
        if 0<=offset<3:
            for subject,physical in (('A',seat),('opponent',1-seat)):
                prizes[offset][subject]+=len(cur['players'][physical]['prize'])-len(nxt['current']['players'][physical]['prize'])
        state,view=new,nxt
    cur=view['current']; result=cur['result']; score=None if result<0 else .5 if result==2 else float(result==seat)
    return {'terminal_score':score,'prize_windows':[dict(w) for w in prizes],'early_opponent_choices':choices,
        'promotions':promotions,'boundary':transitions,'main_entry':main,
        'action_families':[dict(w) for w in tactics],'attack_ids':attack_ids,'stop_turn':cur['turn']-turn,
        'step_count':step+1}


def original_equal(new,old):
    return (new['terminal_score']==old['terminal_score'] and all(new['prize_windows'][i].get(side,0)
            ==old['windows'][i].get(key,0) for i in range(3)
            for side,key in (('A','own_net_prizes'),('opponent','opp_net_prizes'))))


def native_trace(engine,obs,token,proposal,base,responder,actions,cfg,key,original,check):
    cur=obs['current']; expected=public_branch(obs,cur['round'],[p['win'] for p in cur['players']])
    worlds,seeds=proposal.bank(f'attack-terminal:{cfg["terminal_seed"]}:{key}','score-public',cfg['terminal_worlds'])
    memory=memory_snapshot(base)
    if original:
        mechanical,mechanical_seeds=proposal.bank(f'attack-mechanics:{cfg["mechanics_seed"]}:{key}','score-public',cfg['mechanics_worlds'])
        for world,seed in zip(mechanical,mechanical_seeds,strict=True):
            check()
            try:
                initial=engine.begin(token.encode('ascii'),world)
                native_pair(engine,initial,obs,actions,seed,cfg['mechanics_actions'])
            finally:
                engine.end()
    result=[{'world':i,'seed':seed,'status':'complete','arms':{}} for i,seed in enumerate(seeds)]
    # Match the archive by running the old and rule banks first, each with its own native root instances.
    order=('old_old','rule_rule','old_rule','rule_old','rule_rule_A','old_old_A')
    for arm in order:
        for row,world,seed in zip(result,worlds,seeds,strict=True):
            check()
            try:
                root=engine.begin(token.encode('ascii'),world)
                view=public_branch(root['observation'],cur['round'],[p['win'] for p in cur['players']])
                if any(view[k]!=expected[k] for k in ('current','select')):
                    row['status']='incompatible_public_root'; continue
                grid={role:play(engine,root,view,seed,action,base,responder,arm,cfg,check)
                      for role,action in zip(('A','attack'),actions,strict=True)}
                row['arms'][arm]=grid
                if original and arm in ('old_old','rule_rule'):
                    judge='old_responder' if arm=='old_old' else 'rule_responder'
                    if any(not original_equal(grid[role],original[judge][col][row['world']])
                           for role,col in (('A','A'),('attack','alternative'))):
                        row['status']='original_parity_mismatch'
            finally:
                engine.end()
    assert_memory(memory,memory_snapshot(base))
    return result


def trace_source(archive,row,roster,context,cfg,policy_seed,shared,original,check):
    repair,spec,engine,_,responder=context
    digest,replay=source_episode([archive],row); aligned,_=extract_aligned(replay,digest,native_archive=True)
    if digest!=row['source_SHA256'] or trajectory_sha(aligned)!=row['public_trajectory_SHA256']:
        raise ValueError('Development replay provenance differs from the frozen pair')
    selected=row['selected']; seat=row['candidate_seat']; base=ZoneMemoryAgent(roster['A'],seat,policy_seed+2*row['series_id']+seat)
    if shared:
        base.model,base.features=shared
    belief=IndexedHandBelief(spec['opponent_deck_priors']); parity=0
    try:
        for actor,anchor in aligned:
            step=actor['step']
            if step>selected['step']:
                break
            if actor['seat']!=seat:
                continue
            check(); obs=actor['observation']; action,_=base.choose_with_decision(obs); parity+=1
            if not shared:
                shared[:]=[base.model,base.features]
            if action!=factual_action(replay,step,seat):
                raise ValueError('Frozen A action differs from the source')
            belief.update(obs)
            if step!=selected['step']:
                continue
            picked=attack_candidate(obs,engine.attacks,action)
            if (not picked or picked['alternative']!=selected['alternative'] or
                    anchor['public_sha256']!=selected['public_sha256']):
                raise ValueError('The archived public attack decision has changed')
            prior=repair.proposal(belief,obs,base.deck)
            token=replay['steps'][step][seat]['observation'].get('search_begin_input')
            grid=native_trace(engine,obs,token,prior,base,responder,(action,[picked['alternative']]),cfg,
                              f'{digest}:{step}',original,check) if prior and token else []
            return {**row,'opportunities':None,'A_parity_calls':parity,'public_conditions':public_attack_conditions(obs,engine.cards,engine.attacks),
                'root_board':board_frame(obs,seat),'traces':grid,'proposal_available':bool(prior and token)}
    finally:
        base.close()
    raise ValueError('Missing frozen decision, despite aligned public frame')


def main(fixture):
    from ptcg_lab.fo_v2.durable import exclusive
    from scripts.hs4_attack_follow_control import FOLLOW,load,publish
    from scripts.hs4_value_control import LOCK

    started=time.monotonic(); torch.set_num_threads(1)
    with exclusive(LOCK):
        s,p=load()
        if p['status']!=('routes_admitted' if fixture else 'routes_fixture_passed'):
            raise ValueError('Native attack route status does not allow this mode')
        cfg=read_json(verify(p['protocol'])); roster=read_json(verify(cfg['source_roster']))
        panel=read_json(verify(cfg['panel']))['subjects']; expected={r['source_SHA256']:r for r in map(json.loads,verify(cfg['original_pairs']).read_bytes().splitlines())}
        schedule=read_json(verify(cfg['fresh_schedule'])); archive=cfg['source_archive']
        context=load_models(cfg,roster,roster['windows_native']); counts=Counter(); shared=[]
        runtime=[ref(ROOT/f) for f in ('scripts/hs4_attack_follow_worker.py','ptcg_lab/hs4_attack_follow.py')]
        if not fixture and runtime!=read_json(verify(p['fixture']))['runtime']:
            raise ValueError('Native route runtime differs from the exact reproduction fixture')
        def check():
            if time.monotonic()-started>cfg['runtime']['local_routes_seconds']:
                raise TimeoutError('Fixed native attack route ticket reached')
        selected=panel[:1] if fixture else panel
        path=FOLLOW/('FIXTURE_ROUTES.jsonl' if fixture else 'DEVELOPMENT_ROUTES.jsonl')
        if path.exists():
            raise FileExistsError(path)
        with ZipFile(verify({k:archive[k] for k in ('path','sha256')})) as stream:
            for i,row in enumerate(selected,1):
                traced=trace_source(stream,row,roster,context,cfg['native'],schedule['policy_seed'],shared,expected[row['source_SHA256']]['banks'],check)
                counts.update(world['status'] for world in traced['traces']); append_series(path,traced)
                if i==1 or i%8==0 or i==len(selected):
                    print(json.dumps({'complete_sources':i,'sources':len(selected),'world_statuses':counts}),flush=True)
        if fixture and counts!=Counter(complete=cfg['worlds']):
            raise ValueError('Original terminal and per-window prize identities failed the fixture')
        target=FOLLOW/('ROUTE_FIXTURE.json' if fixture else 'DEVELOPMENT_ROUTE_RECEIPT.json')
        atomic_json(target,{'at':utcnow(),'protocol':p['protocol'],'journal':ref(path),'original_diagonal_parity':dict(counts),
                           'source_count':len(selected),'runtime':runtime,'public_rule_candidates':list(GUARDS),'new_holdout_reads':0})
        p.update(status='routes_fixture_passed' if fixture else 'routes_archived',**{'fixture' if fixture else 'routes':ref(target)})
        publish(s,'ROUTES_FIXTURE' if fixture else 'ROUTES_ARCHIVED','Run fixed panel' if fixture else 'Analyze the fixed causal contrasts',started,[path,target])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--fixture',action='store_true')
    main(p.parse_args().fixture)
