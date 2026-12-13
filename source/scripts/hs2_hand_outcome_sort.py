"""Run native one-step state-head rankings against independent terminal worlds."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import torch

from ptcg_lab.hs2_features import stacked
from ptcg_lab.hs2_hand_outcome import ensemble
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.opponent_hand_search import Rollout
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone
from scripts.hs2_hand_outcome_data import order, public_digest
from scripts.hs2_hand_outcome_fit import load_heads
from scripts.hs4_register import ref, verify
from scripts.looking_action_worker import BranchOpponent
from scripts.panel_response_worker import branch, live_source, native_root, source_context
from scripts.split_ko_public_shadow import public_actor_setup


def candidate_list(view, base, rule):
    menu=view['select']
    if menu['context']!=0 or len(base)!=1:
        return None
    options=menu['option']
    original=options[base[0]]
    if original['type']!=8 or original.get('area')!=2:
        return None
    seat=view['current']['yourIndex']
    hand=view['current']['players'][seat]['hand']
    slot=original['index']
    if not hand or hand[slot]['id'] not in range(1,9):
        return None
    destination=original.get('inPlayArea'),original.get('inPlayIndex')
    candidates=[i for i,q in enumerate(options) if q['type']==8 and q.get('area')==2 and q['index']==slot
                and (q.get('inPlayArea'),q.get('inPlayIndex'))!=destination]
    if not candidates:
        return None
    alternate=max(candidates,key=lambda i:(rule.score(view,options[i]),-i))
    return [list(base),[alternate]]


def select_root(episode, task, aligned, key, rule):
    seat=task['seat']
    scope=[]
    for actor,label in aligned:
        if actor['seat']!=seat or actor['observation']['current']['turn']<=0:
            continue
        step=actor['step']
        base=episode['steps'][step+1][seat]['action']
        if isinstance(base,dict):
            base=base['action']
        actions=candidate_list(actor['observation'],base,rule)
        if actions:
            scope.append((actor,label,actions))
    if not scope:
        return None,0
    return min(scope,key=lambda row:order('sorting-root',key,row[0]['step'])),len(scope)


def hand_unchanged(view, origin):
    cur=view['current']
    seat=origin['current']['yourIndex']
    opponent=1-seat
    if cur['yourIndex']!=seat or cur['turn']!=origin['current']['turn'] or not view.get('select'):
        return False
    if cur['players'][opponent]['handCount']!=origin['current']['players'][opponent]['handCount']:
        return False
    for log in view.get('logs') or ():
        if log.get('playerIndex')!=opponent:
            continue
        if log['type'] in (0,4,5,'Shuffle','Draw','DrawReverse'):
            return False
        if log['type'] in (6,7,'MoveCard','MoveCardReverse') and (
                log.get('fromArea') in (2,'Hand') or log.get('toArea') in (2,'Hand')):
            return False
    return True


@torch.inference_mode()
def utility(views,hands,models,tag):
    predictor,heads,vocab=models
    features=predictor.model.encode_state(*stacked([predictor.encoder.state(o) for o in views]))
    encoded,_,_=predictor.encoder.hands(hands)
    p=ensemble(heads[tag],features,encoded,vocab,tag=='truth')
    return (p[:,2]+.5*p[:,1]).tolist()


def pick_grid(engine, origin, token, actions, worlds, seeds, models, tag, check):
    seats=origin['current']['yourIndex']
    outputs=[]
    for world,rng in zip(worlds,seeds,strict=True):
        check()
        values=[]
        try:
            root=native_root(engine,origin,token,world,rng)
            leaves,positions=[],[]
            for i,action in enumerate(actions):
                engine.reset_branch_rng(rng)
                leaf=decision_view(engine.step(root,action)['observation'],origin)
                result=leaf['current']['result']
                if result>=0:
                    values.append(.5 if result==2 else float(result==seats))
                elif hand_unchanged(leaf,origin):
                    values.append(None)
                    leaves.append(leaf)
                    positions.append(i)
                else:
                    raise ValueError('The one-step leaf does not preserve the same public decision maker and hand')
            if leaves:
                for index,value in zip(positions,utility(leaves,[sorted(world[4])]*len(leaves),models,tag),strict=True):
                    values[index]=value
        except ValueError:
            values=[None]*len(actions)
        finally:
            engine.end()
        outputs.append({'seed':rng,'values':values})
    return outputs


def pick(rows):
    if not all(all(v is not None for v in r['values']) for r in rows):
        return None
    totals=[sum(row['values'][i] for row in rows) for i in range(2)]
    return int(totals[1]>totals[0]+1e-7)


def finish_bank(engine,origin,token,actions,actor,task,binding,prefix,worlds,seeds,check):
    rule=Rollout(engine)
    records=[]
    for world,rng in zip(worlds,seeds,strict=True):
        check()
        arms={}
        try:
            root=native_root(engine,origin,token,world,rng)
            for index,action in enumerate(actions):
                opponent=BranchOpponent(task,binding,prefix)
                try:
                    outcome=branch(engine,root,origin,action,clone(actor),opponent,rule,rng,check,True,())
                    arms[str(index)]={'terminal':outcome['terminal'],'steps':outcome['steps']}
                finally:
                    opponent.close()
        except ValueError as err:
            arms={str(i):{'terminal':None,'reason':str(err)} for i in range(len(actions))}
        finally:
            engine.end()
        records.append({'seed':rng,'arms':arms})
    return records


def score_root(case,episode,source,binding,runtime,engine,prior,models,sizes,check,smoke=False):
    task=case['task']
    digest=source['source']['sha256']
    aligned,_,_,_,history=source_context(episode,digest)
    fingerprint=public_digest(aligned,episode)
    root,pool=select_root(episode,task,aligned,fingerprint,Rollout(engine))
    out={**source,'complete_public_trajectory':fingerprint,'eligible_roots':pool}
    if not root:
        return {**out,'status':'no_eligible_root'}
    row,label,actions=root
    step=row['step']
    seat=row['seat']
    origin,base,actor,token=public_actor_setup({**source,'step':step},runtime,check)
    if actions[0]!=base:
        raise ValueError('Root selection changed the original complete action')
    out.update(step=step,actions=actions,root_seat=seat,root_turn=origin['current']['turn'],inclusion_probability=1/pool)
    if not token:
        return {**out,'status':'no_opaque_native_token'}
    proposal=prior.proposal(actor.tracker._pf1_belief,origin,actor.deck)
    if proposal is None:
        return {**out,'status':'public_inventory_unavailable'}
    key=f'{fingerprint}:{step}:HS2WDL-native-one-step'
    true_hand=sorted(label['opponent_hand'])
    factual=proposal.condition(true_hand)
    if factual is None:
        return {**out,'status':'actual_current_hand_unsupported'}
    choices,_=proposal.bank(key+':different-hand','sample-hand',16)
    alternate=next((sorted(w[4]) for w in choices
                    if Counter(w[4])!=Counter(true_hand) and proposal.condition(w[4]) is not None),None)
    if alternate is None:
        return {**out,'status':'no_distinct_compatible_current_hand'}
    off_worlds,off_seeds=proposal.bank(key+':model-public','select-public',sizes[0])
    encoded=token.encode('ascii')
    off=pick_grid(engine,origin,encoded,actions,off_worlds,off_seeds,models,'off',check)
    prefix=[(view,action) for i,s,view,action in history if i<step and s==1-seat]
    arms={}
    seen=set(off_seeds)
    hands=[('factual',true_hand),('compatible_alternate',alternate)]
    for hand_type,hand in hands:
        conditional=proposal.condition(hand)
        select=proposal.bank(key+f':model-{hand_type}','select-conditional',sizes[0],conditional)
        if set(select[1]).intersection(seen):
            raise ValueError('Selection random streams overlap')
        seen.update(select[1])
        truth=pick_grid(engine,origin,encoded,actions,*select,models,'truth',check)
        banks=[]
        if pick(off) is not None and pick(truth) is not None:
            for part in range(2):
                worlds,seeds=proposal.bank(key+f':terminal-{hand_type}-{part}','score-terminal',sizes[1],conditional)
                if set(seeds).intersection(seen):
                    raise ValueError('The independent terminal stream overlaps selection')
                seen.update(seeds)
                if any(Counter(v[4])!=Counter(hand) for v in worlds):
                    raise ValueError('A sampled terminal hand differs from its current condition')
                banks.append(finish_bank(engine,origin,encoded,actions,actor,task,binding,prefix,worlds,seeds,check))
        arms[hand_type]={'hand_sha256':order('multiset',*hand),'hand_count':len(hand),'model_choice':pick(truth),
                         'model_scores':truth,'terminal_banks':banks}
    return {**out,'status':'root_reconstructed','public_score_choice':pick(off),
            'public_model_scores':off,'conditions':arms,'old_smoke':smoke}


def run(config):
    from ptcg_lab.evaluate import load_official

    cfg=read_json(config)
    protocol=read_json(verify(cfg['protocol']))
    plan=read_json(verify(cfg['sorting_binding']))
    for item in plan['runtime']:
        verify(item)
    calibration=read_json(verify(protocol['calibration']))
    native=read_json(verify(calibration['native_windows_official']))
    for item in native['files'].values():
        verify(item)
    panel=read_json(verify(protocol['official_sorting_panel']))
    runtime,engine,prior=components(calibration)
    model=load_heads(read_json(verify(plan['endpoints'])))
    smoke=cfg['mode']=='sorting_smoke'
    official=None if smoke else load_official(config.parent)
    out=config.parent/'JOURNAL.jsonl'
    attempts=0
    def check():
        if time.time()>=cfg['deadline']-45:
            raise TimeoutError('Sorting lane reached its fixed deadline')
    for case in cfg['assignments']:
        check()
        source=case if smoke else live_source(config.parent,case['task'],panel,runtime,official)
        with gzip.open(verify(source['source']),'rt',encoding='utf-8') as file:
            episode=json.load(file)
        try:
            result=score_root(case,episode,source,panel,runtime,engine,prior,model,
                              (2,2) if smoke else (4,4),check,smoke)
        except ValueError as exc:
            result={**source,'status':'native_unavailable','reason':str(exc)}
        append_series(out,result)
        attempts+=1
        atomic_json(config.parent/'PROGRESS.json',{'completed':attempts,'scheduled':len(cfg['assignments'])})
    atomic_json(config.parent/'RESULT.json',{'at':utcnow(),'attempted':attempts,'journal':ref(out)})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
