"""Predict the two complete immediate allocations using only the acting view."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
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
from scripts.damage_counter_mechanics import components,resolve_effect
from scripts.decision_opportunity_probe import clone
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref,verify
from scripts.looking_prior_control import GIB,JOB_LOCK,LOCK,state_for_study
from scripts.panel_response_worker import native_root,source_context
from scripts.split_ko_trace_binding import STUDY
from scripts.split_ko_trace_control import STAGE,publish
from scripts.split_ko_trace_worker import ObservedEngine,board


def public_actor_setup(subject,runtime,check):
    from ptcg_lab.direct_hand_agent import DirectHandAgent

    f=subject['source']
    with gzip.open(verify(f),'rt',encoding='utf-8') as stream:
        replay=json.load(stream)
    aligned,_,steps,frames,_=source_context(replay,f['sha256'])
    t=subject['task'];seat=t['seat'];step=subject['step']
    actor=DirectHandAgent(runtime,seat,t)
    for row,target in aligned:
        if row['seat']!=seat:
            continue
        check()
        origin=row['observation']
        old=actor.choose(origin)
        if old!=frames[target['visual_index']+1]['selected']:
            raise ValueError('Frozen learner disagrees with the source prefix')
        if row['step']==step:
            return origin,old,actor,steps[step][seat]['observation'].get('search_begin_input')
    raise ValueError('Registered public root is missing')


def predicted(subject,runtime,engine,prior,count,check):
    origin,old,actor,token=public_actor_setup(subject,runtime,check)
    public=origin['current']; seat=public['yourIndex']
    if public['players'][1-seat]['hand'] is not None:
        raise ValueError('Hidden hand unexpectedly in public guard view')
    watched=board(public)
    if not token:
        return {'initial_board':watched,'unavailable':'no_native_token'}
    proposal=prior.proposal(actor.tracker._pf1_belief,origin,actor.deck)
    if proposal is None:
        return {'initial_board':watched,'unavailable':'public_prior_unsupported'}
    # Crucially independent of any actual hand, deck order, or historical score bank.
    key=f"{subject['source']['sha256']}:{subject['step']}:DH6R-public-allocation-proof"
    worlds,seeds=proposal.bank(key,'public-shadow-only',count)
    values=[]
    for w,seed in zip(worlds,seeds,strict=True):
        check()
        try:
            root=native_root(engine,origin,token.encode('ascii'),w,seed)
            view=decision_view(root['observation'],origin)
            from_actual=public['players'][1-seat]
            from_native=view['current']['players'][1-seat]
            mapping={new['serial']:old_card['serial'] for zone in ('active','bench')
                     for old_card,new in zip(from_actual[zone],from_native[zone],strict=True)
                     if old_card and new and old_card['id']==new['id']}
            program=allocation(view,engine.cards)
            if not program:
                raise ValueError('The frozen native allocation is no longer supported')
            chooser=DamageAllocation(clone(actor),view,engine.cards,program)
            alternate=chooser.override(view,old)
            row={}
            for name,action,who in (('base',old,clone(actor)),('split',alternate,chooser)):
                recorder=ObservedEngine(engine)
                proof=resolve_effect(recorder,root,origin,action,who,seed)
                if proof['pending_boundary']=='step_cap' or not recorder.events:
                    raise ValueError('Public proof did not reach the resolving boundary')
                record=recorder.events[-1]['after']
                ko=sorted(mapping[s] for s in proof['knocked_out_targets'])
                row[name]={'KO':ko,'prizes_taken':proof['prizes_taken'],'terminal':proof['terminal'],
                           'boundary':proof['pending_boundary'],'remaining_ready_board':record['board']}
            values.append({'seed':seed,**row})
        except (ValueError,KeyError) as e:
            values.append({'seed':seed,'error':str(e)})
        finally:
            engine.end()
    return {'initial_board':watched,'seat':seat,'worlds':values}


def run(state,p):
    if p['status']!='trace_complete':
        raise ValueError('Do not overlap the forensic replay and public shadow')
    opened=time.monotonic()
    trace=read_json(verify(p['trace_receipt']))
    plan=read_json(verify(p['protocol']))
    roster=read_json(verify(plan['roster']))
    rows=[{**x['case'],'discovery_group':'additional_prize'} for x in roster['cases']]
    rows.extend({**x,'discovery_group':'immediate_tie'} for x in roster['tied_development_controls'])
    if len(rows)!=66:
        raise ValueError('The entire original development pool is required')
    budget=authorize(state,1,3600)
    protocol=STUDY/'PUBLIC_SHADOW_PROTOCOL.json'
    atomic_json(protocol,{'at':utcnow(),'roster':plan['roster'],'old_trace':p['trace_receipt'],
        'fixed_sources':66,'public_sample_worlds':2,'hard_seconds':3600,
        'method':'From the pre-allocation acting view and frozen actor memory, use two new unconditional public prior worlds to forecast original and split full allocations. Reconcile native target serials to visible source objects. Never condition on factual hand or future deck order. Holding both KOs unchanged across trials defines forecast stability, not an outcome guarantee.',
        'runtime':[ref(Path(__file__).resolve()),ref(ROOT/'scripts/split_ko_trace_worker.py'),
                   ref(ROOT/'scripts/damage_counter_mechanics.py')],'budget':budget})
    p['public_shadow_protocol']=ref(protocol)
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_split-public-shadow_'+uuid4().hex[:6]
    folder=ROOT/'runs'/rid;folder.mkdir()
    j={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
       'job_kind':'DH6_split_KO_public_shadow','limit_seconds':3600}
    with JOB_LOCK.open('x',encoding='utf-8') as f:
        json.dump(j,f)
    receipt={'run_id':rid,'mode':'public_shadow'}
    p['runs'].append(receipt)
    atomic_json(folder/'REGISTRATION.json',{'at':utcnow(),'ownership':j,'protocol':p['public_shadow_protocol']})
    spent=state['budget_used'];spent['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    state.update(active_job=j,active_run_id=rid)
    publish(state,p,'public_shadow_active','Measure registered public features on all six dozen original source BO3')
    print(j,flush=True)
    def check():
        if time.monotonic()-opened>=3575:
            raise TimeoutError('The fixed public proxy check exceeded its owned deadline')
    failure=None
    try:
        runtime,engine,prior=components(read_json(verify(roster['calibration_protocol'])))
        data=[]
        journal=folder/'PUBLIC_SHADOW.jsonl'
        for item in rows:
            check()
            prediction=predicted(item,runtime,engine,prior,2,check)
            v={'source':item['source'],'task':item['task'],'step':item['step'],'group':item['discovery_group'],**prediction}
            data.append(v)
            append_series(journal,v)
        effective=sum(len(x.get('worlds',[]))==2 and all('base' in w for w in x['worlds']) for x in data)
        out=STUDY/'PUBLIC_SHADOW_RESULT.json'
        atomic_json(out,{'at':utcnow(),'binding':p['public_shadow_protocol'],'old_exact_trace_receipt':p['trace_receipt'],
            'journal':ref(journal),'sources':len(data),'two_world_coverage':effective,'new_BO3':0})
        p['public_shadow_result']=receipt['result']=ref(out)
        print(p['public_shadow_result'],effective,flush=True)
    except Exception as e:
        failure=str(e)
    finally:
        proof=folder/'attempts.json'
        elapsed=time.monotonic()-opened
        atomic_json(proof,[{'status':'failed' if failure else 'complete','failure':failure,'counted_execution_seconds':elapsed}])
        receipt['attempt']=ref(proof)
        spent['cpu_job_wall_hours']+=elapsed/3600
        spent['new_workspace_artifacts_gib']+=(sum(x.stat().st_size for x in folder.rglob('*') if x.is_file())+
            protocol.stat().st_size+(verify(receipt['result']).stat().st_size if 'result' in receipt else 0))/GIB
        if read_json(JOB_LOCK)!=j:
            raise ValueError('Bound public-shadow job identity changed')
        state.update(active_job=None,active_run_id=None,last_run_id=rid)
        publish(state,p,'public_shadow_failed' if failure else 'public_shadow_complete',
                'Restrict any public rule claims to the observed development evidence')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)


if __name__=='__main__':
    with exclusive(LOCK):
        s=state_for_study()
        run(s,s['forward_phases'][STAGE])
