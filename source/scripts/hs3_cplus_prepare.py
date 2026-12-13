"""Build source-bound paired labels from earlier development BO3 and fit one C+ gate."""
from collections import Counter
from datetime import datetime
from pathlib import Path
import gzip
import hashlib
import json
import math
import os
import random
import shutil
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import psutil
import torch
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs1_search_agent import public_branch
from ptcg_lab.hs3_advantage_gate import features
from ptcg_lab.hs3_hand_reset import JUDGE, UNFAIR_STAMP, IncompatiblePublicRoot, IncompleteGrid
from ptcg_lab.hs3_hand_reset import legal_hand_resets, paired_native_engine, rank_common_grid
from ptcg_lab.hs3_hand_reset import root_candidates, score_leaves, simulate_common_grid
from ptcg_lab.hs3_hand_reset_agent import LocalResetAgent
from ptcg_lab.hs2_predictor import load
from ptcg_lab.io import append_series, atomic_json, read_json, sha256, utcnow
from ptcg_lab.opponent_hand_search import Rollout
from ptcg_lab.replay_data import actor_observation
from scripts.hs3_launch_branch_training import AUTONOMY, BASE as OLD, LOCK, ref, save as save_project


PHASE='HS3_CPLUS'
BASE=AUTONOMY/'activations/HS3-cplus-20261121'
PROTOCOL=BASE/'CPLUS_PROTOCOL_FROZEN.json'
JOURNAL=BASE/'PAIRED_DEVELOPMENT.jsonl'
TICKET=21600


def save(state):
    save_project(state)
    path=AUTONOMY/'latest-continuation.json'
    latest=read_json(path)
    latest[PHASE]=state['forward_phases'][PHASE]
    atomic_json(path,latest)


def verify(item):
    path=ROOT/item['path']
    if sha256(path)!=item['sha256']:
        raise ValueError(f'Frozen source differs: {item["path"]}')
    return path


def read_paired_journal(recover_tail=False, *, path=JOURNAL):
    if not path.exists():
        return []
    data=path.read_bytes()
    if data and not data.endswith(b'\n'):
        if not recover_tail:
            raise ValueError('Incomplete paired BO3 journal append')
        end=data.rfind(b'\n')+1
        atomic_json(path.parent/f'PAIRED_TAIL_RECOVERY_{time.time_ns()}.json',{'at':utcnow(),
                    'discarded_uncommitted_bytes':len(data)-end})
        with path.open('r+b') as stream:
            stream.truncate(end)
            stream.flush()
            os.fsync(stream.fileno())
        data=data[:end]
    rows=[json.loads(line) for line in data.splitlines()]
    assert len({row['source_BO3'] for row in rows})==len(rows)
    return rows


def hash_key(seed, value):
    return hashlib.sha256(f'{seed}:{value}'.encode()).hexdigest()


def select_roots(replay, seat, seed, terminal_retest=False, pressure_candidates_per_turn=3):
    buckets={}
    pressure_turns={}
    for i,step in enumerate(replay['steps'][:-1]):
        player=step[seat]
        obs=player['observation']
        cur=obs.get('current')
        if player['status']!='ACTIVE' or not cur or cur['yourIndex']!=seat or not obs.get('search_begin_input'):
            continue
        legal=legal_hand_resets(obs)
        if not legal or len(legal)==len(obs['select']['option']):
            continue
        action=replay['steps'][i+1][seat]['action']
        if not isinstance(action,list) or len(action)!=1:
            continue
        own,opp=cur['players'][seat],cur['players'][1-seat]
        pressure=len(own['prize'])>len(opp['prize']) and len(opp['prize'])<=2
        category=(bool(pressure), bool(action[0] in legal), JUDGE in legal.values())
        priority=hash_key(seed,i)
        buckets.setdefault(category,[]).append((priority,i))
        if terminal_retest and pressure and JUDGE in legal.values() and legal.get(action[0])!=JUDGE:
            key=cur['round'],cur['turn']
            pressure_turns.setdefault(key,[]).append((priority,i))
    shortlist=[]
    for bucket in sorted(buckets,key=lambda k:(not k[0],not k[2],not k[1])):
        shortlist.extend(i for _,i in sorted(buckets[bucket])[:2])
    if terminal_retest:
        for items in pressure_turns.values():
            shortlist.extend(i for _,i in sorted(items)[:pressure_candidates_per_turn])
    return set(shortlist)


def long_grid(engine, public, token, worlds, actions, seeds, short, protocol, deadline):
    """Rewind each A/C branch to the same world and RNG, before extending its horizon."""
    current=public['current']; turn=current['turn']; rnd=current['round']
    wins=[p['win'] for p in current['players']]
    rollout=Rollout(engine)
    leaves=[[],[]]; stamp_played=[[],[]]; steps=0
    seat=current['yourIndex']; root_legal=legal_hand_resets(public)
    track_stamp=any(root_legal.get(action[0])==UNFAIR_STAMP for action in actions)
    for wi,(world,seed) in enumerate(zip(worlds,seeds)):
        if time.time()>=deadline:
            raise TimeoutError('Local C+ label ticket expired')
        try:
            root=engine.begin(token.encode('ascii'),world)
            for j,action in enumerate(actions):
                engine.reset_branch_rng(seed)
                raw=engine.step(root,list(action)); steps+=1
                used_stamp=root_legal.get(action[0])==UNFAIR_STAMP
                short_verified=False
                for i in range(protocol['long_branch_max_steps']):
                    leaf=public_branch(raw['observation'],rnd,wins)
                    pos=leaf['current']
                    if not short_verified and (pos['result']>=0 or pos['turn']>=turn+2):
                        if leaf!=short[j][wi]:
                            raise ValueError('Long branch diverged before the shared short anchor')
                        short_verified=True
                    if pos['result']>=0 or pos['turn']>=turn+protocol['long_branch_max_turns']:
                        break
                    if i+1==protocol['long_branch_max_steps'] or leaf['select'] is None:
                        break
                    chosen=rollout.choose(leaf)
                    if track_stamp and pos['turn']==turn and pos['yourIndex']==seat and len(chosen)==1:
                        used_stamp |= legal_hand_resets(leaf).get(chosen[0])==UNFAIR_STAMP
                    raw=engine.step(raw,chosen); steps+=1
                if not short_verified or (pos['result']<0 and pos['turn']<turn+3):
                    raise IncompleteGrid('Extended branch did not finish the learner’s next full turn')
                leaves[j].append(leaf)
                stamp_played[j].append(used_stamp)
        finally:
            engine.end()
    return leaves,stamp_played,steps


def make_labels(subject, quota, spec, protocol, engine, predictor, deadline):
    path=verify(subject['replay']); seat=subject['seat']
    with gzip.open(path,'rt',encoding='utf-8') as stream:
        replay=json.load(stream)
    assert replay['statuses']==['DONE','DONE']
    retest=protocol.get('terminal_retest',False)
    shortlist=select_roots(replay,seat,protocol['feature_seed']+subject['series_id'],retest,
                           protocol.get('pressure_candidates_per_turn',3))
    last_root=max(shortlist,default=-1)
    agent=LocalResetAgent(spec,seat,subject['policy_seed'])
    proposals=[]; labelled=[]; excluded=Counter(); parity=0
    try:
        for i,step in enumerate(replay['steps'][:-1]):
            if retest and i>last_root:
                break
            if time.time()>=deadline:
                raise TimeoutError('Local C+ label ticket expired')
            player=step[seat]
            if player['status']!='ACTIVE':
                continue
            obs=player['observation']
            if obs.get('select') is not None and obs['current']['yourIndex']!=seat:
                continue
            public=actor_observation(obs)
            original,decision=agent.base.choose_with_decision(public)
            if original!=replay['steps'][i+1][seat]['action']:
                raise ValueError(f'Frozen A replay differs at {subject["series_id"]}:{i}')
            parity+=1
            if public['select'] is None:
                continue
            agent.belief.update(public)
            agent.history.update(public)
            if i not in shortlist or decision is None:
                continue
            legal=legal_hand_resets(public)
            acts=root_candidates(public,original,decision['steps'][0]['old_full_logp'])
            if len(acts)<2:
                continue
            digest=hashlib.sha256(json.dumps(public,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            rng=random.Random(f'HS3:{agent.seed}:{digest}')
            worlds=agent.belief.sample(public,agent.base.deck,rng,spec['worlds'])
            if len(worlds)!=spec['worlds']:
                excluded['no_complete_compatible_world_set']+=1
                continue
            seeds=[rng.getrandbits(32) for _ in worlds]
            token=obs['search_begin_input']
            try:
                grid,nshort=simulate_common_grid(engine,public,token,worlds,acts,spec['step_limit'],seeds)
                weights=predictor.posterior(public,agent.history.events,worlds)
                teacher=score_leaves(predictor,grid,seat)
                head=agent._head_values(public,acts,legal,grid,teacher)
                rank=rank_common_grid(acts,teacher,weights,original,spec['minimum_edge'],spec['minimum_ess'])['C_posterior']
                votes=rank_common_grid(acts,head,weights,original,0.,spec['minimum_ess'])['C_posterior']['scores']
                ia=acts.index(tuple(original))
                ib=max((j for j in range(len(acts)) if j!=ia),key=lambda j:rank['scores'][j])
                proposal=acts[ib]
                eligible=rank['action']==proposal
                if retest and not eligible:
                    excluded['not_admissible_under_frozen_C_search']+=1
                    continue
            except IncompleteGrid:
                excluded['incomplete_paired_horizon']+=1
                continue
            except IncompatiblePublicRoot:
                if not retest:
                    raise
                excluded['incompatible_public_native_root']+=1
                continue
            cur=public['current']; own,other=cur['players'][seat],cur['players'][1-seat]
            pressure=len(own['prize'])>len(other['prize']) and len(other['prize'])<=2
            high=pressure and legal.get(proposal[0])==JUDGE
            stamp=legal.get(original[0])==UNFAIR_STAMP and legal.get(proposal[0])!=UNFAIR_STAMP
            category='pressure_Judge' if high and eligible else 'Stamp_displaced' if stamp else 'other'
            label={'source_BO3':subject['replay']['sha256'],'series_id':subject['series_id'],'step':i,'round':cur['round'],
                   'turn':cur['turn'],'split':subject['split'],'deck_sha256':subject['deck_sha256'],'public_root_sha256':digest,
                   'original':original,'proposal':list(proposal),'short_steps':nshort,'world_seed':seeds,'world_weights':weights,
                   'eligible':eligible,'old_C_accept':eligible and votes[ib]>votes[ia],'high_pressure_Judge':high,
                   'original_Stamp_proposal_other':stamp,'sampling_cohort':category,
                   'x':features(public,acts,legal,original,proposal,grid,teacher,head,weights)}
            proposals.append((category,hash_key(protocol['feature_seed'],f'{subject["series_id"]}:{i}'),
                              label,public,token,worlds,(acts[ia],proposal),seeds,(grid[ia],grid[ib])))
    finally:
        agent.close()
    ordered=[]
    cohorts=(('pressure_Judge',quota),('Stamp_displaced',quota),('other',quota)) if retest else (
             ('pressure_Judge',2),('Stamp_displaced',1),('other',1))
    for category,take in cohorts:
        picks=sorted((x for x in proposals if x[0]==category),key=lambda x:x[1])[:take]
        ordered.extend(picks)
    chosen_keys={x[1] for x in ordered}
    ordered.extend(sorted((x for x in proposals if x[1] not in chosen_keys),key=lambda x:x[1]))
    retained_round_cohorts=set()
    for _,_,label,public,token,worlds,actions,seeds,short in ordered:
        key=(label['round'],label['high_pressure_Judge'])
        if retest and key in retained_round_cohorts:
            continue
        try:
            extended,stamp_played,nlong=long_grid(engine,public,token,worlds,actions,seeds,short,protocol,deadline)
        except IncompleteGrid:
            excluded['incomplete_paired_horizon']+=1
            continue
        terminal=[l['current']['result']>=0 and r['current']['result']>=0 for l,r in zip(*extended)]
        weights=label['world_weights']
        wsum=math.fsum(weights)
        terminal_weight=math.fsum(w for w,t in zip(weights,terminal) if t)
        if retest and (sum(terminal)<4 or terminal_weight<.4*wsum):
            excluded['insufficient_paired_terminal_evidence']+=1
            continue
        if retest:
            long_scores=[[None if leaf['current']['result']<0 else .5 if leaf['current']['result']==2
                          else float(leaf['current']['result']==seat) for leaf in branch] for branch in extended]
            delta=[b-a if t else 0. for a,b,t in zip(*long_scores,terminal)]
        else:
            long_scores=score_leaves(predictor,extended,seat)
            delta=[b-a for a,b in zip(*long_scores)]
        label.update(long_steps=nlong,branch_scores=long_scores,paired_terminal=terminal,
            label=math.fsum(w*d for w,d in zip(weights,delta))/wsum,
            terminal_label=math.fsum(w*d for w,d,t in zip(weights,delta,terminal) if t)/terminal_weight if terminal_weight else None,
            confidence_weight=.35+.65*terminal_weight/wsum)
        if label['original_Stamp_proposal_other']:
            label['same_turn_Stamp_on_search_branch']=stamp_played[1]
        if retest:
            label['label']=label['terminal_label']
            retained_round_cohorts.add(key)
        labelled.append(label)
        if len(labelled)>=quota:
            break
    return labelled,excluded,parity


def admit_local():
    state=read_json(AUTONOMY/'state.json'); phase=state['forward_phases'][PHASE]
    assert phase['protocol']==ref(PROTOCOL) and not state['active_run_id'] and not LOCK.exists()
    assert not (BASE/'OFFLINE_GATE_REPORT.json').exists()
    policy=read_json(AUTONOMY/'policy.json'); budget=policy['budget']; used=state['budget_used']
    max_raw=budget['executed_research_experiments_max']
    if used['executed_research_experiments']+7>max_raw:
        budget['executed_research_experiments_max']=used['executed_research_experiments']+7
        atomic_json(AUTONOMY/'policy.json',policy)
        atomic_json(BASE/f'LOCAL_RAW_AMENDMENT_{time.time_ns()}.json',{'at':utcnow(),'authority':phase['authority'],
            'before':max_raw,'after':budget['executed_research_experiments_max'],'single_corpus_and_fit_ticket':True})
    assert used['cpu_job_wall_hours']+TICKET/3600<=budget['cpu_job_wall_hours_max']-12
    assert shutil.disk_usage(ROOT).free>20*2**30+40*2**20
    run=ROOT/'runs'/(time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs3-cplus-prepare_'+uuid.uuid4().hex[:6])
    run.mkdir()
    deadline=time.time()+TICKET
    identity={'run_id':run.name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','limit_seconds':TICKET}
    with LOCK.open('x',encoding='utf-8') as stream:
        json.dump(identity,stream)
    phase['status']='paired_corpus_build'; phase['preparation_run_id']=run.name
    state.update(current_phase='HS3_CPLUS_PAIRED_CORPUS',active_run_id=run.name,active_job=identity,
                 next_action='Build paired labels from the frozen development pool.')
    used['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'protocol':phase['protocol'],'authority':phase['authority'],
                'owner':identity,'deadline_unix':deadline,'source':ref(Path(__file__))})
    save(state)
    return run,state,deadline


def attach_local():
    """Reclaim a dead local owner, using only the already committed BO3 and fit points."""
    state=read_json(AUTONOMY/'state.json'); phase=state['forward_phases'][PHASE]
    rid=phase['preparation_run_id']; previous=read_json(LOCK)
    assert state['active_run_id']==rid==previous['run_id'] and state['active_job']==previous
    assert previous['compute_kind']=='cpu' and '_hs3-cplus-prepare_' in rid
    from scripts.pf1_eval_reattach import assert_exited
    assert_exited(previous)
    run=ROOT/'runs'/rid; registration=read_json(run/'REGISTRATION.json')
    assert registration['protocol']==phase['protocol']==ref(PROTOCOL) and registration['authority']==phase['authority']
    assert not (run/'attempts.json').exists()
    deadline=registration['deadline_unix']
    elapsed=min(time.time(),deadline)-datetime.fromisoformat(registration['at']).timestamp()
    assert elapsed>0
    if deadline-time.time()<180:
        atomic_json(run/'attempts.json',[{'attempt':1,'result':'original_local_deadline_or_closing_reserve_reached',
                   'counted_execution_seconds':elapsed,'original_exit_unknown':True,'journal_retained':True}])
        state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
        state.update(active_run_id=None,active_job=None)
        save(state); LOCK.unlink()
        new,state,deadline=admit_local()
        return new,state,deadline,0.
    identity={**previous,'pid':os.getpid(),'created':psutil.Process().create_time()}
    atomic_json(run/f'LOCAL_REATTACH_{time.time_ns()}.json',{'at':utcnow(),'previous':previous,'new':identity,
                'committed_groups':len(read_paired_journal(recover_tail=True)),'original_deadline_unix':deadline})
    atomic_json(LOCK,identity)
    state['active_job']=identity; save(state)
    return run,state,deadline,elapsed


def build(run, protocol, deadline):
    schedule=read_json(verify(protocol['old_schedules']))
    native=OLD/'dev-native/hs3_pair.dll'
    assert sha256(native)==read_json(OLD/'EXPANDED_DEVELOPMENT_PAIRED_GRID.json')['native_library_sha256']
    spec={**schedule['policies']['C'],'paired_library':ref(native)}
    predictor=load(verify(spec['predictor'])); engine=paired_native_engine(native.resolve())
    totals=Counter(); excluded=Counter(); source_count=0
    roster={x['replay']['sha256']:x for x in protocol['development_roster']}
    committed=read_paired_journal(recover_tail=True)
    done=set()
    for row in committed:
        subject=roster[row['source_BO3']]
        assert row['source_BO3'] not in done and all(x['split']==subject['split'] for x in row['labels'])
        done.add(row['source_BO3']); totals[subject['split']]+=len(row['labels']); source_count+=bool(row['labels'])
        excluded.update(row['excluded'])
    for subject in protocol['development_roster']:
        if time.time()+180>=deadline:
            break
        split=subject['split']; source_id=subject['replay']['sha256']
        remaining=protocol['split_targets'][split]-totals[split]
        if not remaining or source_id in done:
            continue
        quota=min(protocol['max_roots_per_source_BO3'],remaining)
        labels,misses,parity=make_labels(subject,quota,spec,protocol,engine,predictor,deadline)
        append_series(JOURNAL,{'source_BO3':source_id,'labels':labels,'excluded':dict(misses),'action_parity':parity})
        done.add(source_id); totals[split]+=len(labels); source_count+=bool(labels); excluded.update(misses)
        progress={'at':utcnow(),'stage':'paired_corpus_build','roots':dict(totals),'unique_BO3_with_pairs':source_count,
                  'excluded':dict(excluded),'finished_source_BO3':len(done),'target':protocol['split_targets']}
        atomic_json(run/'progress.json',progress)
        if len(done)==1 or len(done)%25==0: print(json.dumps(progress),flush=True)
    return totals,source_count


def main():
    torch.set_num_threads(1)
    protocol=read_json(PROTOCOL)
    verify(protocol['authority']); verify(protocol['old_design'])
    verify(protocol['development_journal']); verify(protocol['development_schedule'])
    if sys.argv[1:] not in ([],['--resume']):
        raise SystemExit('Usage: hs3_cplus_prepare.py [--resume]')
    with exclusive(BASE/'controller.lock'):
        if sys.argv[1:]:
            run,state,deadline,carried=attach_local()
        else:
            run,state,deadline=admit_local(); carried=0.
        started=time.monotonic()
        phase=state['forward_phases'][PHASE]
        status='failed'
        try:
            counts,games=build(run,protocol,deadline)
            if counts!=protocol['split_targets'] or games<300:
                status='corpus_incomplete'
            else:
                from scripts.hs3_cplus_train import fit_and_test
                phase['status']='gate_training'; phase['corpus']=ref(JOURNAL)
                state['current_phase']='HS3_CPLUS_GATE_TRAINING'; save(state)
                result=fit_and_test(protocol,run)
                phase['offline_gate']=ref(BASE/'OFFLINE_GATE_REPORT.json')
                status='offline_passed' if result['passed'] else 'offline_not_passed'
        finally:
            seconds=carried+time.monotonic()-started
            atomic_json(run/'attempts.json',[{'attempt':1,'result':status,'counted_execution_seconds':seconds}])
            state['budget_used']['cpu_job_wall_hours']+=seconds/3600
            phase['status']=status
            state.update(active_run_id=None,active_job=None,current_phase='HS3_CPLUS_'+status.upper(),
                         next_action='Start frozen A/C/C+ evaluation.' if status=='offline_passed' else
                         'Use the recorded C+ preparation result to decide whether the frozen gate allows evaluation.')
            save(state)
            assert read_json(LOCK)['run_id']==run.name
            LOCK.unlink()
    if status=='offline_passed':
        print('Offline C+ gate passed. Starting the frozen new BO3 sequence.',flush=True)
        from scripts.hs3_cplus_evaluate import evaluate_all
        evaluate_all()


if __name__=='__main__':
    main()
