"""Preserve the acting side and the current hand while comparing Boss targets."""
from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import torch

from ptcg_lab.direct_hand_agent import DirectHandOpponent, append_prompt
from ptcg_lab.hand_belief import HandBelief
from ptcg_lab.hs2_features import stacked
from ptcg_lab.hs2_hand_outcome import ensemble, hand_counts
from ptcg_lab.hs4_attack_continuity import nominal_prizes
from ptcg_lab.hs4_boss import BOSS, switch_targets
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.opponent_hand_search import Rollout
from ptcg_lab.replay_data import actor_observation
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.damage_counter_mechanics import components
from scripts.hs2_hand_outcome_data import order, public_digest
from scripts.hs2_hand_outcome_revealed_fit import load_heads
from scripts.hs2_hand_outcome_sort import finish_bank, hand_unchanged, pick
from scripts.hs4_register import ref, verify
from scripts.panel_response_worker import native_root, source_context


def qualified(view):
    menu=view.get('select') or {}
    effect=menu.get('effect') or {}
    if effect.get('id')!=BOSS:
        return {}
    cur=view['current']
    seat=cur['yourIndex']
    if effect.get('id')!=BOSS or effect.get('playerIndex')!=seat or cur['turn']<1:
        return {}
    targets=switch_targets(view,seat)
    return targets if len(targets)>=2 else {}


def census(episode, seat):
    roots=[]
    for step,frame in enumerate(episode['steps'][:-1]):
        row=frame[seat]
        view=row.get('observation')
        if row.get('status')!='ACTIVE' or not view:
            continue
        targets=qualified(view)
        if not targets:
            continue
        turn=view['current']['turn']
        roots.append({'step':step,'turn':turn,'period':'late' if turn>=11 else 'nonlate',
                      'legal_targets':len(targets),'token_present':bool(view.get('search_begin_input'))})
    return roots


class SourceA(ZoneMemoryAgent):
    def __init__(self,spec,seat,seed):
        super().__init__(spec,seat,seed)
        self.trace=sha256()

    def choose(self,obs):
        if obs.get('select'):
            append_prompt(self.trace,actor_observation(obs))
        return super().choose(obs)

    def close(self):
        super().close()
        self.diagnostics[:]=[{'actor_trace_sha256':self.trace.hexdigest(),'weights_sha256':self.spec['model_sha256']}]


def generate(make,plan,panel,task,folder,cache):
    from ptcg_lab.evaluate import play_series
    seat=task['seat']
    number=2*task['id']+seat
    policy=SourceA(plan['frozen_A'],seat,task['policy_seed']+seat)
    if cache:
        policy.model,policy.features=cache
    config={'candidate':plan['frozen_A'],'reference':panel['opponents'][task['opponent']],
            'cell_id':task['opponent'],'policy_seed':task['policy_seed']-2*number,
            'PF1_stream_replay':True,'save_all_replays':True}
    result=play_series(make,config,number,folder,candidate_factory=lambda *_:policy,reference_factory=DirectHandOpponent)
    if not cache:
        cache.extend((policy.model,policy.features))
    if (result['statuses']!=['DONE','DONE'] or result['policy_invalid_count']
            or result['internal_random_fallback_count'] or result['candidate_seat']!=seat):
        raise ValueError('The frozen A official source did not finish normally under its fixed policies')
    locator=ref(folder/f'episode-{number:05d}.json.gz')
    return {'task':task,'source':locator,'source_trace_sha256':policy.trace.hexdigest(),'result':result['result']}


def load_episode(source):
    with gzip.open(verify(source['source']),'rt',encoding='utf-8') as f:
        return json.load(f)


def prepare(case,episode,engine,prior,protocol,cache,smoke):
    source=case['source']
    task=source['task']
    step=case['root']['step']
    seat=task['seat']
    digest=source['source']['sha256']
    aligned,_,steps,frames,history=source_context(episode,digest)
    trajectory=public_digest(aligned,episode)
    if trajectory!=source['complete_public_trajectory']:
        raise ValueError('Scoped public source trajectory does not match the receipt')
    actor=ZoneMemoryAgent(protocol['frozen_A'],seat,task['policy_seed']+seat)
    if cache:
        actor.model,actor.features=cache
    belief=HandBelief([[1]*60])
    match=None
    for row,label in aligned:
        if row['seat']!=seat:
            continue
        view=row['observation']
        if sorted(row['own_deck'])!=sorted(actor.deck):
            raise ValueError('Frozen A and generated seat deck differ')
        belief.update(view)
        base=actor.choose(view)
        if not cache:
            cache.extend((actor.model,actor.features))
        if not smoke and base!=frames[label['visual_index']+1]['selected']:
            raise ValueError('Frozen A fails replayed decision parity before the target prompt')
        if row['step']==step:
            match=(view,base,label)
            break
    if match is None:
        raise ValueError('Root prompt missing from the exact aligned series')
    view,base,label=match
    possible=qualified(view)
    if len(base)!=1 or base[0] not in possible:
        raise ValueError('Frozen A choice does not address a legal opposing bench target')
    other=min((i for i in possible if i!=base[0]),
              key=lambda i:(possible[i]['hp'],-nominal_prizes(possible[i],engine.cards),i))
    actions=[base,[other]]
    serials=[possible[base[0]]['serial'],possible[other]['serial']]
    token=steps[step][seat]['observation'].get('search_begin_input')
    if not token:
        raise ValueError('No native serialization for the exact legal target menu')
    proposal=prior.proposal(belief,view,actor.deck)
    if proposal is None:
        raise ValueError('Public inventory has no compatible hidden allocation')
    known=sorted(belief.hand.values())
    truth=sorted(label['opponent_hand'])
    truth_proposal=proposal.condition(truth)
    if truth_proposal is None:
        raise ValueError('The factual current hand has no support under the shared prior')
    prefix=[(v,a) for j,who,v,a in history if j<step and who==1-seat]
    key=f"{trajectory}:{step}:HS2-late-Boss-target-v1"
    probes,_=proposal.bank(key+':sample-hand','sample-distinct',16)
    variants=[('factual',truth,truth_proposal)]
    for w in probes:
        hand=sorted(w[4])
        if hand!=truth:
            condition=proposal.condition(hand)
            if condition is not None:
                variants.append(('alternate',hand,condition))
                break
    return view,actor,actions,serials,token.encode('ascii'),proposal,known,prefix,key,variants


@torch.inference_mode()
def value(models,views,known,world_hand,tag):
    predictor,heads,vocab=models
    state=predictor.model.encode_state(*stacked([predictor.encoder.state(o) for o in views]))
    revealed,_,_=predictor.encoder.hands([known]*len(views))
    extra,_,_=predictor.encoder.hands([world_hand]*len(views))
    z=torch.cat((state,hand_counts(revealed,vocab,True)),dim=-1)
    return (ensemble(heads[tag],z,extra,vocab,tag=='truth')@torch.tensor([0.,.5,1.])).tolist()


def choose_grid(engine,context,worlds,seeds,models,tag,check):
    origin,_,moves,serials,token,_,known,_,_,_=context
    reply=1-origin['current']['yourIndex']
    rows=[]
    for world,seed in zip(worlds,seeds,strict=True):
        check()
        try:
            root=native_root(engine,origin,token,world,seed)
            leaves=[]
            for action,serial in zip(moves,serials,strict=True):
                engine.reset_branch_rng(seed)
                leaf=decision_view(engine.step(root,action)['observation'],origin)
                front=next((c for c in leaf['current']['players'][reply]['active'] if c),None)
                if (not front or front['serial']!=serial or leaf['current']['result']>=0
                        or not hand_unchanged(leaf,origin)):
                    raise ValueError('Gust did not preserve the same actor and unchanged opposing hand at the scored target')
                leaves.append(leaf)
            values=value(models,leaves,known,sorted(world[4]),tag)
        except ValueError:
            values=[None,None]
        finally:
            engine.end()
        rows.append({'seed':seed,'values':values})
    return rows


def select(context,case,engine,models,selection_worlds,check):
    origin,_,moves,serials,_,law,known,_,key,hands=context
    public=choose_grid(engine,context,*law.bank(key+':select-off','select-public',selection_worlds),models,'off',check)
    variants={}
    for tag,hand,condition in hands:
        draws=law.bank(key+f':select-{tag}','select-hand',selection_worlds,condition)
        block=choose_grid(engine,context,*draws,models,'truth',check)
        variants[tag]={'truth_choice':pick(block),'selection_scores':block,'hand_sha':order('boss-hand',*hand)}
    off=pick(public)
    return {'case':case,'status':'selection_read' if off is not None and variants['factual']['truth_choice'] is not None
            else 'native_leaf_unavailable','choices':moves,'active_serials':serials,
            'unseen_count':origin['current']['players'][1-origin['current']['yourIndex']]['handCount']-len(known),
            'off_choice':off,'public_model_scores':public,'conditions':variants}


def terminals(context,selection,engine,panel,n,check):
    origin,actor,moves,_,token,law,_,prefix,key,hands=context
    off=selection['off_choice']
    task=selection['case']['source']['task']
    out={}
    all_seeds={r['seed'] for r in selection['public_model_scores']}
    all_seeds.update(r['seed'] for hand in selection['conditions'].values() for r in hand['selection_scores'])
    for tag,hand,cond in hands:
        if tag not in selection['terminal_conditions']:
            continue
        if order('boss-hand',*hand)!=selection['conditions'][tag]['hand_sha']:
            raise ValueError('The registered scoring condition differs from the selected hand')
        blocks=[]
        for i in range(2):
            worlds,seeds=law.bank(key+f':score-{tag}-{i}','score-terminal',n,cond)
            if len(set(seeds))!=n or all_seeds.intersection(seeds) or any(Counter(w[4])!=Counter(hand) for w in worlds):
                raise ValueError('Terminal worlds do not match their independent conditional binding')
            all_seeds.update(seeds)
            blocks.append(finish_bank(engine,origin,token,moves,actor,task,panel,prefix,worlds,seeds,check))
        out[tag]=blocks
    return {'selection':selection,'terminal_banks':out,'off_choice':off}


def run(path):
    from ptcg_lab.evaluate import load_official

    cfg=read_json(path)
    p=read_json(verify(cfg['protocol']))
    plan=read_json(verify(cfg['action_binding']))
    for item in plan['runtime']:
        verify(item)
    calibration=read_json(verify(p['calibration']))
    panel=read_json(verify(p['official_sorting_panel']))
    torch.set_num_threads(1)
    mode=cfg['mode']
    make=load_official(path.parent) if mode=='survey' else None
    if mode!='survey':
        _,engine,prior=components(calibration)
        models=load_heads(read_json(verify(p['endpoints'])))
    cache=[]
    journal=path.parent/'JOURNAL.jsonl'

    def check():
        if time.time()>=cfg['deadline']-35:
            raise TimeoutError('Late gust-target lane approached its registered deadline')

    for i,item in enumerate(cfg['assignments'],1):
        check()
        if mode=='survey':
            s=generate(make,p,panel,item['task'],path.parent,cache)
            episode=load_episode(s)
            aligned,_,_,_,_=source_context(episode,s['source']['sha256'])
            result={**s,'complete_public_trajectory':public_digest(aligned,episode),
                    'roots':census(episode,item['task']['seat'])}
        else:
            case=item['case'] if mode=='terminal' else item
            source=case['source']
            episode=load_episode(source)
            try:
                context=prepare(case,episode,engine,prior,p,cache,mode=='mapping_smoke')
                if mode=='terminal':
                    regenerated=select(context,case,engine,models,plan['selection_worlds'],check)
                    original={k:item[k] for k in regenerated}
                    if regenerated!=original:
                        raise ValueError('The pre-bound root, score and picks do not regenerate exactly')
                    result=terminals(context,item,engine,panel,plan['worlds_per_terminal_bank'],check)
                else:
                    result=select(context,case,engine,models,2 if mode=='mapping_smoke' else plan['selection_worlds'],check)
                    if mode=='mapping_smoke' and result['status']=='selection_read':
                        pilot=terminals(context,{**result,'terminal_conditions':['factual']},engine,panel,2,check)
                        result['development_terminal_banks']=pilot['terminal_banks']['factual']
            except ValueError as exc:
                if mode=='terminal':
                    result={'selection':item,'terminal_banks':{},'reason':str(exc)}
                else:
                    result={'case':case,'status':'unsupported','reason':str(exc)}
        append_series(journal,result)
        atomic_json(path.parent/'PROGRESS.json',{'completed':i,'scheduled':len(cfg['assignments'])})
    atomic_json(path.parent/'RESULT.json',{'at':utcnow(),'attempted':len(cfg['assignments']),'journal':ref(journal)})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
