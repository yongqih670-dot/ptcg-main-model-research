"""PB2-D public overlay acceptance and fixed official BO3 lane."""
import gzip
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import torch

from ptcg_lab.direct_hand_agent import DirectHandOpponent
from ptcg_lab.evaluate import load_official, play_series
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.replay_data import actor_observation
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs2_hand_outcome_data import public_digest
from scripts.hs4_register import ref, verify
from scripts.panel_response_worker import native_root, source_context
from scripts.pb2_d_rule_overlay import RuleOverlay, resources
from scripts.phantom_active_worker import PassiveWindow


def load_gzip(path):
    with gzip.open(path,'rt',encoding='utf-8') as file:
        return json.load(file)


def memory(actor):
    return (actor.round, actor.forced, actor.rng.getstate(), getattr(actor.tracker,'_policy_sequence_index',None),
            getattr(actor.tracker,'_policy_memory',None))


def energy_check(actor, obs, base, offered, engine, prior, check):
    view = actor_observation(obs)
    token = obs.get('search_begin_input')
    law = prior.proposal(actor.belief, view, actor.deck)
    if not token or not law:
        return {'covered':False,'reason':'missing_native_token_or_inventory'}
    cur=view['current']; stamp=f'{actor.seed_for_proof}:{cur["round"]}:{cur["turn"]}:{cur["turnActionCount"]}'
    worlds,seeds = law.bank('PB2-D-attachment-fixture:'+stamp,'proof-only',2)
    checks=[]
    for world,seed in zip(worlds,seeds,strict=True):
        check()
        try:
            root = native_root(engine,view,token.encode('ascii'),world,seed)
            current=decision_view(root['observation'],view)['current']
            front=next(c for c in current['players'][actor.seat]['active'] if c)['serial']
            metrics={}
            for key,action in (('D',base),('attach',offered['action'])):
                engine.reset_branch_rng(seed)
                meter=PassiveWindow(engine,view); meter.step(root,action)
                metrics[key]=meter.evidence()
            a,b=metrics['D'],metrics['attach']
            if a['after_attachment']['front'] is not None or b['after_attachment']['front']!=front:
                raise ValueError('Native payment does not match the exact frozen basic attachment offer')
            checks.append(metrics)
        except (KeyError,ValueError) as exc:
            return {'covered':False,'reason':str(exc)}
        finally:
            engine.end()
    return {'covered':True,'worlds':checks}


def fixture(case,plan,shared,cache,check):
    source=case['source']; task=source['task']; seat=task['seat']
    episode=load_gzip(verify(source['source']))
    actor=RuleOverlay(plan['D'],seat,task['policy_seed'],'D',shared)
    bare=ZoneMemoryAgent(plan['D'],seat,task['policy_seed']+seat)
    if cache:
        bare.model,bare.features=cache
        actor.model,actor.features=cache
    steps=episode['steps']; match=0; energies=[]
    for i,frames in enumerate(steps[:-1]):
        node=frames[seat]
        if node['status']!='ACTIVE':
            continue
        check(); obs=node['observation']
        actual=steps[i+1][seat]['action']
        if isinstance(actual,dict): actual=actual['action']
        baseline=bare.choose(obs)
        if not cache and bare.model is not None:
            cache.extend((bare.model,bare.features)); actor.model,actor.features=cache
        prior=len(actor.events)
        chosen=actor.choose(obs)
        am,bm=memory(actor),memory(bare)
        if (baseline!=actual or chosen!=baseline or am[:-1]!=bm[:-1]
            or (am[-1] is None)!=(bm[-1] is None) or (am[-1] is not None and not torch.equal(am[-1],bm[-1]))):
            raise ValueError(f'Original D action or recurrent-state mismatch at source {task["id"]} step {i}')
        match+=1
        for event in actor.events[prior:]:
            if event['kind']=='ENERGY':
                energies.append({'step':i,**energy_check(actor,obs,baseline,event['offer'],*shared[:2],check)})
    actor.close(); bare.close()
    return {'case':case,'complete_actor_prompts_exact':match, 'stats':dict(actor.stats),
            'ko_proofs':[e for e in actor.events if e['kind']=='KO'], 'native_energy_checks':energies}


def evaluate(task,plan,panel,make,folder,shared,cache):
    seat=task['seat']; failures=[]
    for attempt in range(2):
        number=4*task['id']+2*attempt+seat
        actor=RuleOverlay(plan['D'],seat,task['policy_seed'],task['arm'],shared)
        if cache: actor.model,actor.features=cache
        pars={'candidate':plan['D'],'reference':panel['opponents'][task['opponent']], 'cell_id':task['opponent'],
              'policy_seed':task['policy_seed']-2*number,'PF1_stream_replay':True,'save_all_replays':True}
        row=play_series(make,pars,number,folder,candidate_factory=lambda *_:actor,reference_factory=DirectHandOpponent)
        if not cache and actor.model is not None: cache.extend((actor.model,actor.features))
        source=ref(folder/f'episode-{number:05d}.json.gz')
        valid=(row['statuses']==['DONE','DONE'] and row['result'] in ('win','draw','loss')
               and row['policy_invalid_count']==0 and row['internal_random_fallback_count']==0 and row['candidate_seat']==seat)
        if valid:
            episode=load_gzip(ROOT/source['path']); aligned,*_=source_context(episode,source['sha256'])
            return {'task':task,'attempt':attempt+1,'failed_attempts':failures,'series':row,'source':source,
                    'episode_id':episode['id'],'trajectory':public_digest(aligned,episode)}
        failures.append({'attempt':attempt+1,'source':source,'series':ref(folder/'results'/f'{number:05d}.json'),
                         'statuses':row['statuses'],'invalid':row['policy_invalid_count'],
                         'rule_random_fallbacks':row['internal_random_fallback_count']})
        # A decision-policy error, timeout or guard event cannot be discarded as an infrastructure retry.
        if row['policy_invalid_count'] or 'TIMEOUT' in row['statuses'] or row['internal_random_fallback_count']:
            break
    return {'task':task,'status':'protocol_failure','failed_attempts':failures}


def run(path):
    config=read_json(path); plan=read_json(verify(config['protocol']))
    for r in plan['runtime']: verify(r)
    torch.set_num_threads(1)
    shared=resources(plan); cache=[]
    live=config['mode']=='formal'
    if live:
        panel=read_json(verify(plan['official_panel']))
        make=load_official(path.parent)

    def check():
        if time.time()>=config['deadline']-45:
            raise TimeoutError('Owned PB2-D rule lane reached the hard deadline')

    output=path.parent/'JOURNAL.jsonl'
    for i,case in enumerate(config['assignments'],1):
        check()
        result=evaluate(case,plan,panel,make,path.parent,shared,cache) if live else fixture(case,plan,shared,cache,check)
        append_series(output,result)
        atomic_json(path.parent/'PROGRESS.json',{'at':utcnow(),'completed':i,'scheduled':len(config['assignments'])})
    atomic_json(path.parent/'RESULT.json',{'at':utcnow(),'journal':ref(output),'attempted':len(config['assignments'])})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
