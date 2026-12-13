"""Independent native single-attachment branches for Phantom Dive continuity."""
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from ptcg_lab.phantom_active_energy import choose_active_energy,scan_manual_choices
from ptcg_lab.phantom_reserve_energy import has_phantom
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone
from scripts.hs4_register import ref,verify
from scripts.looking_action_worker import BranchOpponent
from scripts.panel_response_worker import branch,live_source,native_root,source_context
from scripts.phantom_energy_diagnostic import STUDY
from scripts.split_ko_public_shadow import public_actor_setup


def charged(cur,seat):
    side=cur['players'][seat]
    return {'front':next((c['serial'] for c in side['active'] if c and has_phantom(c)),None),
            'bench':sorted(c['serial'] for c in side['bench'] if has_phantom(c))}


class PassiveWindow:
    def __init__(self,engine,origin):
        self.engine=engine
        self.origin=origin
        cur=origin['current']
        self.seat,self.turn=cur['yourIndex'],cur['turn']
        self.first=None
        self.post_attach_legal=False
        self.current_phantom_used=False
        self.entry=None
        self.legal=False
        self.executed=False
        self.attacker=None
        self.opponent_window_finished=False

    def __getattr__(self,name):
        return getattr(self.engine,name)

    def step(self,state,action):
        cur=state['observation']['current']
        menu=state['observation']['select']
        turn=cur['turn']
        attacks=lambda options: any(o['type'] in (13,'Attack') and o.get('attackId')==154 for o in options)
        if turn==self.turn and cur['yourIndex']==self.seat:
            self.current_phantom_used |= attacks(menu['option'][i] for i in action)
        if turn==self.turn+2 and cur['yourIndex']==self.seat and menu['context'] in (0,'Main'):
            if self.entry is None:
                self.entry=charged(cur,self.seat)
            self.legal |= attacks(menu['option'])
            if attacks(menu['option'][i] for i in action):
                self.executed=True
                self.attacker=next((p['serial'] for p in cur['players'][self.seat]['active'] if p),None)
        new=self.engine.step(state,action)
        after=new['observation']['current']
        if self.first is None:
            self.first=charged(after,self.seat)
            following=new['observation'].get('select')
            self.post_attach_legal=bool(following and after['yourIndex']==self.seat and attacks(following['option']))
        self.opponent_window_finished |= after['turn']>=self.turn+2
        return new

    def evidence(self):
        return {'after_attachment':self.first,'post_attach_phantom_legal':self.post_attach_legal,
                'current_phantom_used':self.current_phantom_used,
                'next_main_entry':self.entry,'next_phantom_legal':self.legal,
                'next_phantom_used':self.executed,'which_attacker':self.attacker,
                'opponent_turn_completed':self.opponent_window_finished}


def load_context(case,runtime,prior,check):
    origin,old,actor,token=public_actor_setup(case,runtime,check)
    actual=choose_active_energy(origin,old)
    if actual!=case['alternative']:
        raise ValueError('Recorded original target or visible payment changed during native preparation')
    if not token:
        raise ValueError('No branch serialization at the scoped public attachment')
    law=prior.proposal(actor.tracker._pf1_belief,origin,actor.deck)
    if law is None:
        raise ValueError('The calibrated public inventory for a branch is unavailable')
    return origin,old,actor,token,law


def score(case,runtime,engine,prior,binding,check,write_bank,bank_size):
    prepared=load_context(case,runtime,prior,check)
    origin,old,actor,token,law=prepared
    with gzip.open(verify(case['source']),'rt',encoding='utf-8') as handle:
        raw=json.load(handle)
    _,_,_,_,history=source_context(raw,case['source']['sha256'])
    seat=case['task']['seat']
    prefix=[(view,choice) for i,who,view,choice in history if i<case['step'] and who==1-seat]
    key=f"{case['source']['sha256']}:{case['step']}:PHANTOM-active-attach-v1"
    rules=Rollout(engine)
    disjoint=set()
    for block in (0,1):
        worlds,seeds=law.bank(f'{key}:heldout-score-bank-{block}','score-native',bank_size)
        if len(set(seeds))!=bank_size or disjoint.intersection(seeds):
            raise ValueError('The two paired scoring banks must use disjoint seeds')
        disjoint.update(seeds)
        records=[]
        for world,seed in zip(worlds,seeds,strict=True):
            check()
            arms={}
            try:
                root=native_root(engine,origin,token.encode('ascii'),world,seed)
                view=decision_view(root['observation'],origin)
                alt=choose_active_energy(view,old)
                if not alt or alt['action']!=case['alternative']['action'] or alt['color']!=case['alternative']['color']:
                    raise ValueError('Native attachment candidates or energy colors differ from the legal visible root')
                for name,action in [('base',old),('guarded',alt['action'])]:
                    watched=PassiveWindow(engine,origin)
                    opponent=BranchOpponent(case['task'],binding,prefix)
                    try:
                        result=branch(watched,root,origin,action,clone(actor),opponent,rules,seed,check,True,())
                    finally:
                        opponent.close()
                    arms[name]={'terminal':result['terminal'],'opponent_prize':result['risk'],'steps':result['steps'],
                                **watched.evidence()}
                a,b=(arms[tag]['after_attachment'] for tag in ('base','guarded'))
                if not (a['front'] is None and b['front']==alt['recipient']):
                    raise ValueError('Native action does not complete the nominated active attack payment')
            except (KeyError,ValueError) as issue:
                arms={tag:{'terminal':None,'error':str(issue)} for tag in ('base','guarded')}
            finally:
                engine.end()
            records.append({'seed':seed,'arms':arms})
        write_bank({'task_id':case['task']['id'],'step':case['step'],'batch':block,'pairs':records})


def worker(path):
    from ptcg_lab.evaluate import load_official

    cfg=read_json(path)
    protocol=read_json(verify(cfg['protocol']))
    for item in protocol['runtime']:
        verify(item)
    calibration=read_json(verify(protocol['calibration']))
    for item in read_json(verify(calibration['native_windows_official']))['files'].values():
        verify(item)
    binding=read_json(verify(protocol['panel']))
    runtime,engine,prior=components(calibration)
    folder=path.parent

    def check():
        if time.time()>=cfg['deadline']-30:
            raise TimeoutError('Owned native attachment task reached its fixed deadline')

    if cfg['mode']=='survey':
        official=load_official(folder)
        seen=set(cfg['already_seen'])|set(protocol['excluded_full_BO3'])
        planned=cfg['tasks']
        for i,task in enumerate(planned,1):
            check()
            record=live_source(folder,task,binding,runtime,official)
            digest=record['source_trace_sha256']
            if digest in seen:
                raise ValueError('Fresh official source repeats an older complete trajectory')
            seen.add(digest)
            with gzip.open(verify(record['source']),'rt',encoding='utf-8') as stream:
                shapes=scan_manual_choices(json.load(stream),task['seat'])
            append_series(folder/'JOURNAL.jsonl',{**record,**shapes})
            atomic_json(folder/'PROGRESS.json',{'completed':i,'expected':len(planned),'mode':'survey'})
    else:
        assignment=read_json(verify(cfg['label_roster']))
        known={(x['task']['id'],x['step']):x for x in assignment['cases']}
        planned=cfg['cases']
        for i,case in enumerate(planned,1):
            check()
            if known[case['task']['id'],case['step']]!=case:
                raise ValueError('A native root differs from the assigned roster')
            output=folder/f"BANKS_{case['task']['id']}_{case['step']}.jsonl"
            try:
                score(case,runtime,engine,prior,binding,check,lambda b:append_series(output,b),protocol['worlds_per_bank'])
                value={'case':case,'banks':ref(output)}
            except ValueError as error:
                if output.exists():
                    raise
                value={'case':case,'banks':None,'unavailable':str(error)}
            append_series(folder/'JOURNAL.jsonl',value)
            atomic_json(folder/'PROGRESS.json',{'completed':i,'expected':len(planned),'mode':'score'})
    atomic_json(folder/'RESULT.json',{'journal':ref(folder/'JOURNAL.jsonl')})


def fixture():
    from scripts.hs4_register import AUTONOMY

    started=time.monotonic()
    old=read_json(STUDY/'ACTIVE_ENERGY_OLD_CENSUS.json')
    row=next(iter(old['sources_with_opportunity']))
    case={**row,**row['opportunities'][0]}
    s=read_json(AUTONOMY/'state.json')
    phase=s['forward_phases']['DH6_PHANTOM_FOLLOWUP']
    frozen=read_json(verify(phase['protocol']))
    calibration=read_json(verify(frozen['calibration']))
    binding=read_json(verify(frozen['panel']))
    runtime,engine,prior=components(calibration)
    samples=[]

    def check():
        if time.monotonic()-started>180:
            raise TimeoutError('One native engineering fixture deadline reached')

    score(case,runtime,engine,prior,binding,check,samples.append,1)
    if len(samples)!=2 or any(not v['arms']['guarded'].get('post_attach_phantom_legal')
                              for row in samples for v in row['pairs']):
        raise ValueError(f'Failed actual single-attachment parity: {samples}')
    out=STUDY/'NATIVE_ATTACH_FIXTURE.json'
    atomic_json(out,{'at':utcnow(),'seconds':time.monotonic()-started,'case':case,'runtime':ref(Path(__file__).resolve()),
                     'worlds':samples,'new_independent_BO3':0})
    print(ref(out),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='fixture':
        fixture()
    else:
        worker(Path(sys.argv[1]).resolve())
