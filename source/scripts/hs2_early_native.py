"""Paired native worlds for Drakloak's exact two-card public looking choice."""
from collections import Counter
import random
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import torch

from ptcg_lab.hand_belief import HandBelief,_fill_prizes
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.own_looking_prior import inventory_view
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.damage_counter_mechanics import components
from scripts.hs2_hand_outcome_data import order,public_digest
from scripts.hs2_hand_outcome_revealed_fit import load_heads
from scripts.hs2_hand_outcome_sort import finish_bank,hand_unchanged,pick
from scripts.hs2_late_action import generate,load_episode,value
from scripts.hs4_register import ref,verify
from scripts.panel_response_worker import native_root,source_context


def looking_options(view):
    menu=view.get('select') or {}
    effect=menu.get('effect') or {}
    if effect.get('id')!=120 or (menu.get('context'),menu.get('minCount'),menu.get('maxCount'))!=(7,1,1):
        return {}
    cur=view['current']
    seat=cur['yourIndex']
    if effect.get('playerIndex')!=seat or not 1<=cur['turn']<=10:
        return {}
    known=cur.get('looking') or []
    options=menu['option']
    if len(options)!=2 or any(o['type']!=3 or o.get('area')!=12 or o.get('playerIndex')!=seat
                              or not 0<=o['index']<len(known) for o in options):
        return {}
    a,b=(known[o['index']] for o in options)
    if not a or not b or a['id']==b['id']:
        return {}
    return {0:a,1:b}


def scout(episode,seat):
    counts=Counter()
    eligible=[]
    for step,frames in enumerate(episode['steps'][:-1]):
        row=frames[seat]
        view=row.get('observation')
        if row.get('status')!='ACTIVE' or not view or not view.get('select'):
            continue
        cur,menu=view['current'],view['select']
        turn=cur['turn']
        if not 1<=turn<=10:
            continue
        options=menu['option']
        types={r['type'] for r in options}
        if menu['context']==0 and 14 in types:
            counts['main_end_plus_active' if types-{14} else 'main_end_only']+=1
        if menu['context'] in (5,6) and len(options)>=2:
            counts['bench_or_field_multiple_legal_slots']+=1
        if (menu['context']==7 and menu.get('deck') is not None and len(options)>=2):
            counts['deck_to_hand_multiple_legal_cards']+=1
        cards=looking_options(view)
        if cards:
            counts['distinct_recon_directive']+=1
            eligible.append({'step':step,'turn':turn,'opaque_token_present':bool(view.get('search_begin_input')),
                             'options':[cards[i]['id'] for i in (0,1)]})
    return {'geometry':counts,'eligible_roots':eligible}


class DeckWorlds:
    """Allocate current hand, unknown prizes and future deck from verified exact lists."""
    def __init__(self,proposal):
        self.p=proposal

    def bank(self,key,stream,n,condition=None):
        p=self.p
        (pool,_),=p['compatible']
        own=p['known_hand']
        if condition is not None:
            given=Counter(condition)
            known=Counter(own)
            additional=given-known
            if known-given or additional-Counter(pool) or sum(additional.values())!=p['sizes'][2]:
                raise ValueError('Current opponent hand contradicts its verified deck or public history')
            remainder=list((Counter(pool)-additional).elements())
        worlds,seeds=[],[]
        for i in range(n):
            r=random.Random(f'HS2EARLY:{key}:{stream}:{i}')
            seeds.append(r.getrandbits(32))
            a=r.sample(p['own_pool'],len(p['own_pool']))
            draws,prizes,_=p['sizes']
            if condition is None:
                ordered=r.sample(pool,len(pool))
                hand=ordered[draws+prizes:]+own
            else:
                ordered=r.sample(remainder,len(remainder))
                hand=list(condition)
            r.shuffle(hand)
            world=(a[:p['own_draws']],_fill_prizes(p['own_prizes'],a[p['own_draws']:]),
                   ordered[:draws],_fill_prizes(p['other_prizes'],ordered[draws:draws+prizes]),hand,[])
            worlds.append(world)
        return worlds,seeds


def prepare(case,episode,engine,protocol,panel,cache,smoke):
    source=case['source']
    task=source['task']
    step=case['root']['step']
    seat=task['seat']
    aligned,_,steps,frames,history=source_context(episode,source['source']['sha256'])
    signature=public_digest(aligned,episode)
    if signature!=source['complete_public_trajectory']:
        raise ValueError('The registered complete-BO3 trajectory changed')
    other=panel['opponents'][task['opponent']]
    deck_binding={'path':other['path']+'/deck.csv','sha256':other['files']['deck.csv']}
    deck=list(map(int,verify(deck_binding).read_text(encoding='utf-8-sig').split()))
    other_submitted=next(a['own_deck'] for a,_ in aligned if a['seat']==1-seat)
    if Counter(deck)!=Counter(other_submitted):
        raise ValueError('Exact frozen opponent deck differs from the original submission')
    tracker=HandBelief([deck])
    actor=ZoneMemoryAgent(protocol['frozen_A'],seat,task['policy_seed']+seat)
    if cache:
        actor.model,actor.features=cache
    current=None
    for row,label in aligned:
        if row['seat']!=seat:
            continue
        if Counter(row['own_deck'])!=Counter(actor.deck):
            raise ValueError('The A deck and physical actor source disagree')
        v=row['observation']
        tracker.update(v)
        original=actor.choose(v)
        if not cache:
            cache.extend((actor.model,actor.features))
        if not smoke and original!=frames[label['visual_index']+1]['selected']:
            raise ValueError('Frozen A did not exactly replay the visible decision prefix')
        if row['step']==step:
            current=v,original
            break
    if current is None:
        raise ValueError('No aligned early candidate root')
    origin,a_choice=current
    cards=looking_options(origin)
    if not cards or len(a_choice)!=1 or a_choice[0] not in cards:
        raise ValueError('The exact Drakloak two-card candidate menu changed')
    indices=sorted(cards,key=lambda i:(cards[i]['id'],i))
    moves=[[i] for i in indices]
    a=moves.index(a_choice)
    token=steps[step][seat]['observation'].get('search_begin_input')
    if not token:
        raise ValueError('The legal menu has no native rematerialization token')
    law=tracker.proposal(inventory_view(tracker,origin,actor.deck),actor.deck)
    if law is None or len(law['compatible'])!=1:
        raise ValueError('The public inventory cannot reconstruct the fixed exact decks')
    model=DeckWorlds(law)
    key=f'{signature}:{step}:HS2-EARLY-Drakloak-v1'
    natural,natural_seeds=model.bank(key,'natural-current-hand-proposals',16)
    draws=[sorted(w[4]) for w in natural]
    first=draws[0]
    different=next((i for i,h in enumerate(draws[1:],1) if h!=first),None)
    if different is None:
        return {'status':'no_two_naturally_distinct_hands','first_two_equal':True}
    hands=[first,draws[different]]
    prefix=[(v,choice) for i,who,v,choice in history if i<step and who==1-seat]
    return {'status':'ready','origin':origin,'actor':actor,'moves':moves,'A_index':a,
            'target_cards':[cards[i] for i in indices],'token':token.encode('ascii'),'worlds':model,'key':key,
            'known':sorted(tracker.hand.values()),'hands':hands,'hand_proposal_seeds':[natural_seeds[0],natural_seeds[different]],
            'first_two_equal':draws[0]==draws[1],'distinct_draw_index':different,'prefix':prefix,
            'own_looking_cards_only':True,'verified_opponent_deck':deck_binding}


def outcomes_grid(case,x,engine,models,n,hand,role,tag,check):
    worlds,seeds=x['worlds'].bank(x['key'],role,n,hand)
    o=x['origin']
    seat=o['current']['yourIndex']
    base_hand={c['serial'] for c in o['current']['players'][seat]['hand'] if c}
    rows=[]
    for world,seed in zip(worlds,seeds,strict=True):
        check()
        try:
            root=native_root(engine,o,x['token'],world,seed)
            native=decision_view(root['observation'],o)
            options=looking_options(native)
            leaves=[]
            for move,card in zip(x['moves'],x['target_cards'],strict=True):
                current=options[move[0]]
                if current['id']!=card['id']:
                    raise ValueError('Different cards in the paired native ordered menu')
                engine.reset_branch_rng(seed)
                leaf=decision_view(engine.step(root,move)['observation'],o)
                if not hand_unchanged(leaf,o) or leaf['current']['result']>=0:
                    raise ValueError('Scored leaf must preserve the same acting player and opposing hand')
                after=leaf['current']['players'][seat]['hand'] or ()
                if not any(c and c['serial']==current['serial'] and c['id']==current['id'] for c in after):
                    raise ValueError('The nominated looking card did not reach the acting hand')
                if not base_hand.issubset({c['serial'] for c in after if c}):
                    raise ValueError('Unexpected removal from the acting hand during the fixed choice')
                leaves.append(leaf)
            scores=value(models,leaves,x['known'],sorted(world[4]),tag)
        except (KeyError,ValueError):
            scores=[None,None]
        finally:
            engine.end()
        rows.append({'seed':seed,'values':scores})
    return rows


def select(case,x,engine,models,n,check):
    off=outcomes_grid(case,x,engine,models,n,None,'selection-public','off',check)
    conditions=[]
    for i,hand in enumerate(x['hands']):
        rows=outcomes_grid(case,x,engine,models,n,hand,f'selection-true-{i}','truth',check)
        conditions.append({'hand_sha256':order('early-natural-hand',*hand),'selection':rows,'choice':pick(rows)})
    seeds=[r['seed'] for r in off]+[r['seed'] for h in conditions for r in h['selection']]+x['hand_proposal_seeds']
    if len(seeds)!=len(set(seeds)):
        raise ValueError('Selection and natural hand proposal RNG streams collide')
    return {'case':case,'status':'both_hands_scored' if pick(off) is not None and all(h['choice'] is not None for h in conditions)
            else 'leaf_mapping_unavailable','public_grid':off,'public_choice':pick(off),'conditions':conditions,
            'A_choice':x['A_index'],'actions':x['moves'],'action_card_ids':[c['id'] for c in x['target_cards']],
            'known_cards':len(x['known']),'first_two_equal':x['first_two_equal'],'distinct_draw_index':x['distinct_draw_index'],
            'random_seed_proposals':x['hand_proposal_seeds'],'verified_opponent_deck':x['verified_opponent_deck']}


def terminal(case,x,engine,panel,plan,condition,stage,check):
    previous=case['selection']
    off={r['seed'] for r in previous['public_grid']}
    off.update(r['seed'] for hand in previous['conditions'] for r in hand['selection'])
    off.update(previous['random_seed_proposals'])
    off.update(case.get('exclude_native_seeds',[]))
    out=[]
    for i,hand in enumerate(x['hands']):
        if order('early-natural-hand',*hand)!=previous['conditions'][i]['hand_sha256']:
            raise ValueError('The current-hand specimens differ from selection')
        worlds,seeds=x['worlds'].bank(x['key'],f'{stage}-independent-terminal-hand-{i}',condition,hand)
        if off.intersection(seeds) or len(set(seeds))!=len(seeds) or any(sorted(w[4])!=hand for w in worlds):
            raise ValueError('Contaminated terminal stream or incorrect sampled hand')
        off.update(seeds)
        out.append(finish_bank(engine,x['origin'],x['token'],x['moves'],x['actor'],previous['case']['source']['task'],
                               panel,x['prefix'],worlds,seeds,check))
    return out


def run(path):
    from ptcg_lab.evaluate import load_official

    cfg=read_json(path)
    p=read_json(verify(cfg['protocol']))
    plan=read_json(verify(cfg['action_binding']))
    for item in plan['runtime']:
        verify(item)
    torch.set_num_threads(1)
    calibration=read_json(verify(p['calibration']))
    panel=read_json(verify(p['official_sorting_panel']))
    mode=cfg['mode']
    if mode=='survey':
        make=load_official(path.parent)
    else:
        _,engine,_=components(calibration)
        models=load_heads(read_json(verify(p['endpoints'])))
    cache=[]
    dest=path.parent/'JOURNAL.jsonl'
    def check():
        if time.time()>=cfg['deadline']-35:
            raise TimeoutError('Early two-hand native tranche reached its hard deadline')
    for i,item in enumerate(cfg['assignments'],1):
        check()
        if mode=='survey':
            s=generate(make,p,panel,item['task'],path.parent,cache)
            ep=load_episode(s)
            rows,_,_,_,_=source_context(ep,s['source']['sha256'])
            result={**s,'complete_public_trajectory':public_digest(rows,ep),**scout(ep,item['task']['seat'])}
        else:
            case=item['selection']['case'] if mode in ('screen','confirm','extension') else item
            ep=load_episode(case['source'])
            try:
                x=prepare(case,ep,engine,p,panel,cache,mode=='mapping')
                if x['status']!='ready':
                    result={'case':case,**x}
                elif mode in ('mapping','selection'):
                    result=select(case,x,engine,models,2 if mode=='mapping' else plan['selection_worlds'],check)
                    if mode=='mapping' and result['status']=='both_hands_scored':
                        result['development_banks']=terminal({'selection':result},x,engine,panel,plan,2,'fixture',check)
                else:
                    rebuilt=select(case,x,engine,models,plan['selection_worlds'],check)
                    if rebuilt!=item['selection']:
                        raise ValueError('The pre-bound native ranking fields are not reproduced')
                    result={'case':case,'status':'scored','banks':terminal(item,x,engine,panel,plan,plan['pairs_per_hand'][mode],mode,check)}
            except ValueError as exc:
                result={'case':case,'status':'unavailable','reason':str(exc)}
        append_series(dest,result)
        atomic_json(path.parent/'PROGRESS.json',{'completed':i,'scheduled':len(cfg['assignments'])})
    atomic_json(path.parent/'RESULT.json',{'at':utcnow(),'attempted':len(cfg['assignments']),'journal':ref(dest)})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
