"""Bounded official BO3 runner with first-trigger proof and compact provenance."""
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import torch

from ptcg_lab.evaluate import load_official,play_series
from ptcg_lab.fo_v2.durable import atomic_json as durable_json
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.pb1_replays import trajectory_digest
from ptcg_lab.replay_data import actor_observation
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs4_register import ref,verify
from scripts.panel_response_worker import source_context
from scripts.pb2_d_rule_overlay import resources
from scripts.pb2_d_rule_worker import load_gzip,memory
from scripts.pb2_d_tight_actor import TightD,offered
from scripts.pb2_d_tight_opponent import Gateway,Opponent


def series_number(case):
    t=case['task']; return 4*t['id']+2*(case['attempt']-1)+t['seat']


def attempt_files(lane,case):
    n=series_number(case)
    return (lane/'started'/f'{n}.json',lane/'official-identity'/f'{n}.json',lane/'attempt-records'/f'{n}.json')


def flat(root_steps):
    decks={}
    for i,frames in enumerate(root_steps[:-1]):
        for seat,n in enumerate(frames):
            if n['status']!='ACTIVE':continue
            o=n['observation']; a=root_steps[i+1][seat]['action']
            if isinstance(a,dict): a=a['action']
            if not o.get('select'):
                decks[seat]=a; continue
            yield {'seat':seat,'step':i,'round':o['current']['round'],'own_deck':decks[seat],
                   'observation':{k:o.get(k) for k in ('current','select','logs')},'action':a}


class NativeIdentity:
    """Use the unchanged official environment and hash both complete visible traces."""
    def __init__(self,env,identity): self.env=env; self.identity=identity

    def __getattr__(self,k): return getattr(self.env,k)

    def run(self,policies):
        result=self.env.run(policies)
        if [s.status for s in self.env.state]==['DONE','DONE']:
            durable_json(self.identity,{'episode_id':self.env.id,'trajectory':trajectory_digest(flat(self.env.steps)),
                'statuses':[s.status for s in self.env.state],'rewards':[s.reward for s in self.env.state]})
        return result


def classify(lane,case,plan,interrupted=False):
    t=case['task']; seat=t['seat']; n=series_number(case); start,identity,_=attempt_files(lane,case)
    row={'task':t,'attempt':case['attempt'],'series_id':n,'start':ref(start)}
    final=lane/'results'/f'{n:05d}.json'; replay=lane/f'episode-{n:05d}.json.gz'
    if not final.exists():
        if not interrupted: raise ValueError('No official complete-series result receipt')
        return {**row,'status':'technical_interruption','committed_identity':ref(identity) if identity.exists() else None}
    series=read_json(final); row['series']=ref(final)
    if replay.exists(): row['source']=ref(replay)
    if series['series_id']!=n or series['cell_id']!=t['opponent'] or series['candidate_seat']!=seat:
        raise ValueError('Official result does not match its frozen opponent and seat')
    policy_bad=(series['policy_invalid_count'] or 'TIMEOUT' in series['statuses'] or series['internal_random_fallback_count'])
    if policy_bad: return {**row,'status':'policy_protocol_failure','statuses':series['statuses']}
    if series['statuses']!=['DONE','DONE'] or series['result'] not in ('win','draw','loss'):
        return {**row,'status':'technical_failure','statuses':series['statuses']}
    d,=series['policy_diagnostics'][seat]
    cur=series['identities'][seat]; actual=read_json(identity); trigger=d['first_eligible_guard']
    if cur['model_sha256']!=plan['D']['model_sha256'] or cur['rule_arm']!=t['arm'] or actual['rewards']!=series['rewards']:
        raise ValueError('Original D weights, arm, native reward or complete-source identity changed')
    if (trigger or t.get('raw_audit')) and not replay.exists():
        raise ValueError('A complete activated or fixed sampled source lacked its required full native replay')
    return {**row,**actual,'official_identity':ref(identity),'status':'accepted','actor_sha':d['actor_observation_trace_sha256'],
            'first_eligible_guard':trigger,'win_strict':int(series['result']=='win'),'bo3_result':series['result']}


def official(lane,case,plan,panel,make,shared,cache,gateway):
    t=case['task']; seat=t['seat']; n=series_number(case); start,identity,end=attempt_files(lane,case)
    a=TightD(plan['D'],seat,t['policy_seed'],t['arm'],shared)
    if cache: a.model,a.features=cache
    settings={'candidate':plan['D'],'reference':panel['opponents'][t['opponent']],'cell_id':t['opponent'],
              'policy_seed':t['policy_seed']-2*n,'PF1_stream_replay':True,'save_all_replays':bool(t.get('raw_audit'))}

    def mark(flag): settings['save_all_replays']|=flag
    a.mark_archive=mark
    durable_json(start,{'at':utcnow(),'case':case,'series_id':n})
    play_series(lambda *args,**kw:NativeIdentity(make(*args,**kw),identity),settings,n,lane,
                candidate_factory=lambda *_:a,
                reference_factory=lambda spec,_,s,seed:Opponent(gateway,spec,s,seed,mark))
    if not cache and a.model is not None: cache.extend((a.model,a.features))
    result=classify(lane,case,plan)
    durable_json(end,result)
    return result


def fixture(case,plan,panel,shared,cache,gateway,check):
    t=case['task']; seat=t['seat']; source=case['source']; replay=load_gzip(verify(source))
    _,_,_,_,history=source_context(replay,source['sha256'])
    disabled=TightD(plan['D'],seat,t['policy_seed'],'D',shared)
    enabled=TightD(plan['D'],seat,t['policy_seed'],'TIGHT',shared)
    bare=ZoneMemoryAgent(plan['D'],seat,t['policy_seed']+seat)
    if cache:
        for a in (disabled,enabled,bare): a.model,a.features=cache
    checked=opp_checked=prefix=0; first=None
    old=Opponent(gateway,panel['opponents'][t['opponent']],1-seat,t['policy_seed']+1-seat)
    try:
        for step,who,public,actual in history:
            check()
            if who!=seat:
                if old.choose(public)!=actual:
                    raise ValueError(f'Durable opponent isolation changed an original source action at {t["id"]}:{step}')
                opp_checked+=1; continue
            inp=replay['steps'][step][seat]['observation']; base=bare.choose(inp)
            if not cache and bare.model is not None:
                cache.extend((bare.model,bare.features)); disabled.model,disabled.features=cache; enabled.model,enabled.features=cache
            shadow=disabled.choose(inp); x,y=memory(bare),memory(disabled)
            if base!=actual or shadow!=base or x[:-1]!=y[:-1] or (x[-1] is None)!=(y[-1] is None) or (x[-1] is not None and not torch.equal(x[-1],y[-1])):
                raise ValueError('Original D disabled overlay changed the factual action or recurrent state')
            checked+=1
            if first is None:
                active=enabled.choose(inp)
                if enabled.first_eligible is None and active!=base:
                    raise ValueError('Narrowed guard changed an output before first eligible opportunity')
                prefix+=1
                if enabled.first_eligible is not None:
                    if enabled.first_eligible!=disabled.first_eligible:
                        raise ValueError('First eligible guard diverged between the two arms')
                    proof=next(e['proof'] for e in reversed(enabled.events) if e.get('tight_eligible'))
                    if not offered(proof): raise ValueError('Live guard failed the validated narrower predicate')
                    first={'step':step,'eligible':enabled.first_eligible,'proof':proof,
                           'D':base,'tight':active,'first_prompt_differs':base!=active}
    finally:
        old.close()
    return {'case':case,'D_action_and_GRU_equal':checked,'opponent_exact_replayed_prompts':opp_checked,
            'identical_to_first_root_verified_prompts':prefix,'first_guard':first}


def run(path):
    cfg=read_json(path); plan=read_json(verify(cfg['protocol']))
    for p in plan['runtime']: verify(p)
    torch.set_num_threads(1)
    panel=read_json(verify(plan['official_panel'])); shared=resources(plan); cache=[]; g=Gateway()
    live=cfg['mode']!='fixture'; dest=path.parent/'JOURNAL.jsonl'
    if live: make=load_official(path.parent)
    def check():
        if time.time()>=cfg['deadline']-120:
            raise TimeoutError('The registered CPU ticket is stopping before another BO3')
    try:
        for i,case in enumerate(cfg['assignments'],1):
            check()
            result=official(path.parent,case,plan,panel,make,shared,cache,g) if live else fixture(case,plan,panel,shared,cache,g,check)
            append_series(dest,result)
            atomic_json(path.parent/'PROGRESS.json',{'completed':i,'scheduled':len(cfg['assignments'])})
    finally:
        g.close()
    atomic_json(path.parent/'RESULT.json',{'at':utcnow(),'attempted':len(cfg['assignments']),'journal':ref(dest)})


if __name__=='__main__': run(Path(sys.argv[1]).resolve())
