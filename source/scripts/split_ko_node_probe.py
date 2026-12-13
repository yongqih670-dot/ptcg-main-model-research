"""One legal intervention at the exposed Drakloak response in source 245."""
import argparse
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import psutil

from ptcg_lab.damage_counter_plan import DamageAllocation,allocation
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from ptcg_lab.processes import KillOnCloseJob
from scripts.damage_counter_expansion import ledger
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref,verify
from scripts.looking_action_worker import BranchOpponent
from scripts.looking_prior_control import GIB,JOB_LOCK,LOCK,state_for_study
from scripts.panel_response_worker import branch,material_check,native_root,source_context
from scripts.split_ko_trace_binding import STUDY
from scripts.split_ko_trace_control import STAGE,publish
from scripts.split_ko_trace_worker import ObservedEngine
from scripts.target_selection_precision import paired_stats


class ProbeOpponent(BranchOpponent):
    """Replace at most one selected evolution with a legal attack at that same node."""
    def __init__(self,task,binding,prefix,opp_turn,source_serial,original_active,override):
        super().__init__(task,binding,prefix)
        self.opp_turn=opp_turn
        self.source_serial=source_serial
        self.original_active=original_active
        self.override=override
        self.target=None
        self.offered_calls=0

    def choose(self,view):
        action=super().choose(view)
        self.offered_calls+=1
        cur=view['current'];m=view['select']
        if self.target or cur['turn']!=self.opp_turn or m['context']!=0 or len(action)!=1:
            return action
        chosen=m['option'][action[0]]
        own=cur['players'][cur['yourIndex']]
        if chosen['type']!=9 or own['hand'][chosen['index']]['id']!=121:
            return action
        slots=own['active'] if chosen.get('inPlayArea')==4 else own['bench']
        target=slots[chosen['inPlayIndex']]
        if (not target or target['serial']!=self.source_serial or target['id']!=120
                or not any(p and p['serial']==self.original_active for p in own['active'])):
            return action
        attack=next((i for i,opt in enumerate(m['option']) if opt['type']==13 and opt.get('attackId')==154),None)
        if attack is None:
            return action
        self.target={'opponent_decision':self.offered_calls,'would_evolve':list(action),'legal_attack':[attack]}
        return [attack] if self.override else action


def restore(case,runtime,prior,check):
    from ptcg_lab.direct_hand_agent import DirectHandAgent

    file=case['source'];task=case['task'];seat=task['seat'];step=case['step']
    with gzip.open(verify(file),'rt',encoding='utf-8') as f:
        replay=json.load(f)
    aligned,_,raw,frames,history=source_context(replay,file['sha256'])
    actor=DirectHandAgent(runtime,seat,task)
    for row,target in aligned:
        if row['seat']!=seat:
            continue
        check()
        origin=row['observation']
        action=actor.choose(origin)
        if action!=frames[target['visual_index']+1]['selected']:
            raise ValueError('Original DH1-off factual prefix changed')
        if row['step']==step:
            break
    else:
        raise ValueError('Registered root was not reached')
    prior_law=prior.proposal(actor.tracker._pf1_belief,origin,actor.deck)
    actual=target['opponent_hand']
    oldkey=f"{file['sha256']}:{step}:DH6-split-terminal"
    sampled,_=prior_law.bank(oldkey+':hand-choice','select-compatible',16)
    other=next((w[4] for w in sampled if Counter(w[4])!=Counter(actual) and prior_law.condition(w[4]) is not None),None)
    if prior_law.condition(actual) is None or other is None:
        raise ValueError('Cannot preserve the original two hand conditions')
    prefix=[(o,a) for k,who,o,a in history if k<step and who==1-seat]
    return origin,action,actor,raw[step][seat]['observation']['search_begin_input'].encode('ascii'),prior_law,{
        'factual':actual,'compatible':other},prefix


def experiment(path):
    cfg=read_json(path)
    plan=read_json(verify(cfg['plan']))
    for item in plan['runtime']:
        verify(item)
    case=plan['case']; task=case['task']; seat=task['seat']
    calibration=read_json(verify(plan['calibration_protocol']))
    runtime,engine,prior=components(calibration)
    binding=read_json(verify(calibration['official_formal_binding']))
    def check():
        if time.time()>=cfg['deadline']-25:
            raise TimeoutError('Native node probe reached its owned deadline')
    origin,old,actor,token,law,hands,prefix=restore(case,runtime,prior,check)
    hand_group=cfg['hand']
    hand=hands[hand_group]
    old_seeds={w['seed'] for b in ledger(plan['earlier_banks']) for w in b['paired_worlds']}
    key=f"{case['source']['sha256']}:{case['step']}:DH6R-node-intervention-v1:{hand_group}"
    worlds,seeds=law.bank(key,'independent-new-mechanism-probe',plan['worlds_per_hand'],law.condition(hand))
    if len(set(seeds))!=len(seeds) or set(seeds)&old_seeds:
        raise ValueError('A mechanism world repeats an earlier score')
    rule=Rollout(engine)
    journal=path.parent/'WINDOW_INTERVENTION.jsonl'
    for world,seed in zip(worlds,seeds,strict=True):
        check()
        material_check(world,law,hand)
        try:
            root=native_root(engine,origin,token,world,seed)
            visible=decision_view(root['observation'],origin)
            enemy=visible['current']['players'][1-seat]
            original_enemy=origin['current']['players'][1-seat]
            bench_index=next(i for i,p in enumerate(original_enemy['bench']) if p and p['serial']==21 and p['id']==120)
            retained=enemy['bench'][bench_index]['serial']
            old_front=enemy['active'][0]['serial']
            output=[]; events=[]; offers=[]
            for replace in (False,True):
                policy=DamageAllocation(clone(actor),visible,engine.cards,allocation(visible,engine.cards))
                first=policy.override(visible,old)
                opp=ProbeOpponent(task,binding,prefix,visible['current']['turn']+1,retained,old_front,replace)
                log=ObservedEngine(engine)
                try:
                    score=branch(log,root,origin,first,policy,opp,rule,seed,check,True,())
                finally:
                    opp.close()
                output.append({'terminal':score['terminal'],'opponent_prize':score['risk'],'steps':score['steps']})
                events.append(log.events)
                offers.append(opp.target)
            first_change=next((i for i,(a,b) in enumerate(zip(*events)) if a!=b),None)
            if offers[0]!=offers[1] or ((offers[0] is None)!=(first_change is None)):
                raise ValueError('The two arms did not follow the same path to the pre-registered node')
            if first_change is not None:
                a,b=(t[first_change]['selection_indices'] for t in events)
                if (a,b)!=(offers[0]['would_evolve'],offers[0]['legal_attack']):
                    raise ValueError('The first replaced native action differs from its causal boundary')
            elif output[0]!=output[1] or events[0]!=events[1]:
                raise ValueError('Untriggered deterministic twins differed')
            append_series(journal,{'seed':seed,'arms':output,'pure_target_reorder':False,'node':offers[0],
                'first_diverging_action_index':first_change,
                'first_replaced_actions':[e[first_change] for e in events] if first_change is not None else None})
        finally:
            engine.end()
    atomic_json(path.parent/'RESULT.json',{'hand':hand_group,'journal':ref(journal),'pairs':len(seeds)})


def run(state,p):
    if p['status']!='public_shadow_complete':
        raise ValueError('Wait for the full exact traces and public shadow evidence')
    r=read_json(STUDY/'ORIGINAL_WORLD_ROSTER.json')
    anchor=next(v for v in r['cases'] if v['case']['slot']==18)
    proof=STUDY/'ROUTE_ANALYSIS.json'
    data=read_json(proof)
    if len(data['cases'])!=8:
        raise ValueError('Before selecting the one-step intervention, all eight routes must be included')
    limit=5400
    budget=authorize(state,1,limit)
    protocol=STUDY/'NODE_INTERVENTION_PROTOCOL.json'
    atomic_json(protocol,{'at':utcnow(),'trace_analysis':ref(proof),'public_shadow':p['public_shadow_result'],
        'case':anchor['case'],'earlier_banks':anchor['world_bank'],'calibration_protocol':r['calibration_protocol'],
        'worlds_per_hand':32,'runtime':[ref(Path(__file__).resolve()),ref(ROOT/'scripts/split_ko_trace_worker.py')],
        'question':'Under the split allocation of 245, compare frozen opponent choice to immediately using a legal Phantom Dive with the original active. Only intervene when the original next-turn opponent would first evolve the retained Drakloak into Dragapult ex, while attack is already legal on the original active. Otherwise keep exactly the same actions.',
        'scope':'Paired independent future streams within one already-seen source. Before and after the named node both policies retain the original behavior. Choosing attack now also ends the opportunity to take other actions that turn; it does not isolate a biochemical or card effect of evolution. No additional source or whole BO3 strength credit.',
        'budget':budget})
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_split-ko-node_'+uuid4().hex[:6]
    out=ROOT/'runs'/rid;out.mkdir()
    started=time.monotonic()
    deadline=time.time()+limit
    active={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),
            'job_kind':'DH6_split_node_intervention','compute_kind':'cpu','limit_seconds':limit}
    with JOB_LOCK.open('x',encoding='utf-8') as f:json.dump(active,f)
    attempt={'run_id':rid,'mode':'node_intervention'}
    p['runs'].append(attempt)
    atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':active,'protocol':ref(protocol),'deadline':deadline})
    used=state['budget_used'];used['executed_research_experiments']+=1;state['research_stage']['regular_raw_runs']+=1
    state.update(active_job=active,active_run_id=rid)
    publish(state,p,'node_active','Run only the one bound legal intervention in the retained Drakloak response')
    print(active,flush=True)
    guard=KillOnCloseJob()
    children=[];failure=None
    try:
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'',
             'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        for name in ('factual','compatible'):
            path=out/name
            path.mkdir()
            args=path/'PARAMETERS.json'
            atomic_json(args,{'plan':ref(protocol),'hand':name,'deadline':deadline})
            with (path/'stdout.log').open('xb') as sout,(path/'stderr.log').open('xb') as serr:
                child=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'worker',str(args)],
                                       cwd=ROOT,env=env,stdout=sout,stderr=serr)
                children.append((child,path))
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
            atomic_json(path/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
        while any(child.poll() is None for child,_ in children):
            if time.time()>=deadline:raise TimeoutError('Native node probe hard deadline')
            if any(c.poll() not in (None,0) for c,_ in children):raise RuntimeError('A node proof lane failed')
            time.sleep(2)
        endpoints={}
        for c,d in children:
            if c.returncode!=0:raise RuntimeError(f'{d.name} did not finish')
            result=read_json(d/'RESULT.json')
            rows=ledger(result['journal'])
            if len(rows)!=32 or len({r['seed'] for r in rows})!=32:
                raise ValueError('Incorrect fixed paired world count')
            fired=[r for r in rows if r['node']]
            endpoints[result['hand']]={'all_worlds':paired_stats(rows),'activated_worlds':paired_stats(fired) if fired else None,
                'node_activated':len(fired),'opponent_prize_transitions':dict(Counter(
                    f'{r["arms"][0]["opponent_prize"]}->{r["arms"][1]["opponent_prize"]}' for r in rows)),
                'journal':result['journal']}
        f=STUDY/'NODE_INTERVENTION_RESULT.json'
        atomic_json(f,{'at':utcnow(),'binding':ref(protocol),'outcomes':endpoints,'distinct_source_BO3':1,'new_BO3':0})
        p['node_result']=attempt['result']=ref(f)
        print(p['node_result'],{k:v['node_activated'] for k,v in endpoints.items()},flush=True)
    except Exception as exc:
        failure=str(exc)
    finally:
        guard.close()
        for child,_ in children:
            if child.poll() is None:child.wait(timeout=20)
        elapsed=time.monotonic()-started
        status=out/'attempts.json'
        atomic_json(status,[{'status':'failed' if failure else 'complete','failure':failure,'counted_execution_seconds':elapsed}])
        attempt['attempt']=ref(status)
        used['cpu_job_wall_hours']+=elapsed/3600
        used['new_workspace_artifacts_gib']+=(sum(f.stat().st_size for f in out.rglob('*') if f.is_file())
            +protocol.stat().st_size+(verify(attempt['result']).stat().st_size if 'result' in attempt else 0))/GIB
        if read_json(JOB_LOCK)!=active:raise ValueError('Node proof lost its lease')
        state.update(active_job=None,active_run_id=None,last_run_id=rid)
        publish(state,p,'node_failed' if failure else 'node_complete','Document the earliest justified mechanism window and rule limitations')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=('worker','run'))
    ap.add_argument('path',nargs='?',type=Path)
    args=ap.parse_args()
    if args.mode=='worker':
        experiment(args.path.resolve())
    else:
        with exclusive(LOCK):
            s=state_for_study()
            run(s,s['forward_phases'][STAGE])
