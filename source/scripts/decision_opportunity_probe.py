"""Bounded original-DH1 replay and native branch reliability audit."""
from collections import Counter
from copy import copy,deepcopy
import argparse
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.decision_opportunity_setup import STUDY
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK,LOCK,idle


def rank(source,purpose,step):
    from hashlib import sha256 as digest
    return int.from_bytes(digest(f'DH2-v1:{source}:{purpose}:{step}'.encode()).digest()[:8],'big')


def clone(actor):
    """Rebind the PF1 update closure to the copied tracker on each branch."""
    branch=copy(actor)
    if actor.tracker is not None:
        if callable(vars(actor.tracker).get('update')):
            branch.tracker=actor.features.Tracker(actor.deck)
            vars(branch.tracker).update(deepcopy({key:value for key,value in vars(actor.tracker).items() if key!='update'}))
        else:
            branch.tracker=deepcopy(actor.tracker)
    if hasattr(actor,'trace'):
        branch.trace=actor.trace.copy()
    branch.rng=deepcopy(actor.rng)
    return branch


def candidate_actions(obs,base,alternative,rule):
    from ptcg_lab.agents import validate_action
    selected=obs['select']; order=sorted(range(len(selected['option'])),key=lambda i:(-rule.score(obs,selected['option'][i]),i))
    options=[base,alternative,rule.choose(obs)]
    if len(base)>selected['minCount']:
        options.append(base[:-1])
    for i in order:
        if i in base:
            continue
        if len(base)<selected['maxCount']:
            options.append(base+[i])
        if base:
            options.append(base[:-1]+[i])
    actions=[]; signatures=set(); limit=3 if sorted(alternative)!=sorted(base) else 2
    for action in options:
        validate_action(obs,action)
        signature=tuple(sorted(action))
        if signature in signatures:
            continue
        actions.append(action); signatures.add(signature)
        if len(actions)==limit:
            break
    return actions


def selected_roots(aligned,seat,token,source):
    from ptcg_lab.token_features import forced_selection
    pools=[(i,a) for i,(a,_) in enumerate(aligned) if a['seat']==seat and a['observation']['current']['turn']>0
           and not forced_selection(a['observation']['select']) and a['observation']['select'].get('deck') is None and token(a)]
    if not pools:
        return {},0,0
    main=min(pools,key=lambda row:rank(source,'representative',row[1]['step']))
    k={main[0]:('representative',len(pools))}
    tactical=[(i,a) for i,a in pools if i!=main[0] and len({o['type'] for o in a['observation']['select']['option']})>1]
    if tactical:
        i,_=min(tactical,key=lambda row:rank(source,'enriched',row[1]['step']))
        k[i]=('enriched',len(tactical))
    return k,len(pools),len(tactical)


def verify_factual(engine,root,origin,rows,terminal,seed,check):
    from ptcg_lab.hs4_replay_audit import decision_view,reconcile_visible
    engine.reset_branch_rng(seed); state=root; mapping=({},{}); steps=0; events=Counter()
    for expected,action in rows:
        if steps%32==0:
            check()
        actual=decision_view(state['observation'],origin)
        mismatch,mapping=reconcile_visible(decision_view(expected,origin),actual,mapping)
        if mismatch!='matched':
            return {'matched_prefix':steps,'next_transition_exact':steps>=2,'factual_terminal_exact':False,'stop':mismatch,
                    'events_before_divergence':dict(events)}
        state=engine.step(state,action);steps+=1
        events.update(str(x.get('type')) for x in state['observation'].get('logs') or ())
    last=decision_view(state['observation'],origin)['current']
    exact=last['result']==terminal['result'] and all(len(a['prize'])==len(b['prize']) for a,b in zip(last['players'],terminal['players'],strict=True))
    return {'matched_prefix':steps,'next_transition_exact':True,'factual_terminal_exact':exact,'stop':'terminal' if exact else 'terminal_mismatch',
            'events_before_divergence':dict(events)}


def branch(engine,root,origin,first,actor,seed,check):
    from ptcg_lab.hs4_replay_audit import decision_view
    from ptcg_lab.hs1_replay_labels import canonical_sha
    from ptcg_lab.opponent_hand_search import Rollout
    from ptcg_lab.agents import validate_action
    player=clone(actor); rule=Rollout(engine); turns=origin['current']['turn']; actions=[]
    engine.reset_branch_rng(seed)
    view=decision_view(root['observation'],origin)
    if player.choose(view)!=first:
        raise ValueError('Original DH1-off full action differs on the reconstructed prompt')
    validate_action(view,first); state=engine.step(root,first)
    for i in range(800):
        view=decision_view(state['observation'],origin); current=view['current']
        if current['result']>=0 or view['select'] is None or current['turn']>=turns+36:
            break
        if i%32==0:
            check()
        action=player.choose(view) if current['yourIndex']==player.seat and current['turn']<=turns+2 else rule.choose(view)
        actions.append((canonical_sha(view),tuple(action)))
        state=engine.step(state,action)
    current=decision_view(state['observation'],origin)['current']
    return {'digest':canonical_sha(actions),'winner':current['result'],'steps':len(actions)}


def probe_source(engine,runtime,contract,subject,episode,aligned,measure,check):
    from ptcg_lab.direct_hand_agent import DirectHandAgent,append_prompt
    from ptcg_lab.hs4_replay_audit import exact_world,permuted_world,decision_view,reconcile_visible,action_family
    from ptcg_lab.opponent_hand_search import Rollout
    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
    from hashlib import sha256 as digest

    task=subject['task'];seat=task['seat'];source=subject['source']['sha256']; steps=episode['steps'];frames=steps[0][0]['visualize']
    def token(a):return steps[a['step']][a['seat']]['observation'].get('search_begin_input')
    roots,population,high=selected_roots(aligned,seat,token,source)
    new=DirectHandAgent(runtime,seat,task); a=ZoneMemoryAgent(contract['frozen_A'],seat,task['policy_seed']+seat)
    if list(runtime.deck)!=next(row['own_deck'] for row,_ in aligned if row['seat']==seat):
        raise ValueError('Original DH1 deck is not the replayed learner deck')
    rule=Rollout(engine); mismatches=[]; exact=0; available=0; a_diff=Counter(); probes=[]; trace=digest()
    actual_actions=[]
    for row,target in aligned:
        actual_actions.append(frames[target['visual_index']+1]['selected'])
    for i,(row,target) in enumerate(aligned):
        if row['seat']!=seat:
            continue
        check(); obs=row['observation']; action=actual_actions[i]; append_prompt(trace,obs)
        snapshot=clone(new) if i in roots else None
        got=new.choose(obs); a_action=a.choose(obs)
        if got!=action:
            mismatches.append(row['step'])
        else:
            exact+=1
        base_legal=obs['current']['turn']>0 and len(obs['select']['option'])>1
        a_diff['all_prompts']+=a_action!=got
        a_diff['tactical_family_differences']+=base_legal and action_family(obs,a_action,engine.cards)!=action_family(obs,got,engine.cards)
        choices=candidate_actions(obs,got,a_action,rule) if base_legal else [got]
        available+=len(choices)>1
        if snapshot is None:
            continue
        selection,pool=roots[i]; terminal_idx=target['terminal_visual_index']; terminal=frames[terminal_idx]['current']
        record={'step':row['step'],'turn':obs['current']['turn'],'round':row['round'],'sample':selection,'pool':pool,
                'conditional_inclusion_probability':1/pool,'whole_actions':choices,'factual_actions':[list(action)],
                'action_families':[action_family(obs,c,engine.cards) for c in choices]}
        world=exact_world(obs,frames[target['visual_index']]['current']); fixed=rank(source,'factual_rng',row['step'])&0xffffffff
        try:
            engine.reset_branch_rng(fixed); root=engine.begin(token(row).encode('ascii'),world)
            visible=decision_view(root['observation'],obs)
            status,_=reconcile_visible(decision_view(obs,obs),visible,({},{}))
            record['factual_native_root']=status
            if status=='matched':
                transcript=[(ar['observation'],actual_actions[j]) for j,(ar,t) in enumerate(aligned[i:],i) if t['terminal_visual_index']==terminal_idx]
                record['forced_factual']=verify_factual(engine,root,obs,transcript,terminal,fixed,check)
        except ValueError as exc:
            record['factual_engine_error']=str(exc)
        finally:
            engine.end()
        try:
            seeded=rank(source,'future_rng',row['step'])&0xffffffff
            sample_world=permuted_world(world,random.Random(rank(source,'future_order',row['step'])))
            engine.reset_branch_rng(seeded); root=engine.begin(token(row).encode('ascii'),sample_world)
            visible=decision_view(root['observation'],obs)
            status,_=reconcile_visible(decision_view(obs,obs),visible,({},{}))
            if status=='matched':
                one=branch(engine,root,obs,got,snapshot,seeded,check)
                two=branch(engine,root,obs,got,snapshot,seeded,check)
                record['native_repeat']={'exact':one==two,'ended':one['winner']>=0,'steps':one['steps']}
            else:
                record['native_repeat']={'exact':False,'ended':False,'status':status}
        except ValueError as exc:
            record['native_repeat']={'exact':False,'ended':False,'error':str(exc)}
        finally:
            engine.end()
        probes.append(record)
    return {**measure,'task':task,'verified_prompt_trace':trace.hexdigest()==subject['DH1_trace_sha256'],
            'exact_DH1_off_actions':exact,'action_mismatches':mismatches,'DH1_vs_original_A':dict(a_diff),
            'candidate_opportunity_prompts':available,'representative_supported_prompts':population,'enrichment_pool':high,
            'roots':probes}


def worker(params):
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandRuntime
    from ptcg_lab.hs1_replay_labels import extract_aligned,canonical_sha
    from ptcg_lab.hs3_hand_reset import paired_native_engine
    from ptcg_lab.io import append_series

    torch.set_num_threads(1)
    work=read_json(params); verify(work['runtime']); contract=read_json(verify(work['protocol'])); output=params.parent
    binding=read_json(verify(contract['DH1_formal_binding'])); data=read_json(verify(contract['inventory']))
    runtime=DirectHandRuntime(ROOT,binding); engine=paired_native_engine(verify(contract['native_paired_engine']))
    def check():
        if time.time()>=work['deadline_unix']-5:
            raise TimeoutError('Bounded native reliability probe reached its deadline')
    seen=set(); reports=[]; journal=output/'AUDIT.jsonl'; started=time.monotonic()
    for subject in data['formal_full_examples_development_only']:
        check(); path=verify(subject['source'])
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            episode=json.load(stream)
        if episode['rewards']!=subject['rewards']:
            raise ValueError('Official archived results differ from the bound ledger')
        aligned,header=extract_aligned(episode,subject['source']['sha256'],native_archive=True)
        chronology=canonical_sha([(a['seat'],a['round'],t['public_sha256'],t['action_sha256']) for a,t in aligned])
        if chronology in seen:
            raise ValueError('Duplicate complete historical source trajectories')
        seen.add(chronology)
        nonforced_tokens=sum(bool(episode['steps'][a['step']][a['seat']]['observation'].get('search_begin_input')) for a,_ in aligned)
        measure={'task':subject['task'],'source':subject['source'],'trajectory_sha256':chronology,
                 'total_prompts':len(aligned),'with_token':nonforced_tokens,'finished_games':len(header['complete_games'])}
        if subject['task']['mode']=='off':
            measure=probe_source(engine,runtime,contract,subject,episode,aligned,measure,check)
        reports.append(measure); append_series(journal,measure)
        atomic_json(output/'PROGRESS.json',{'at':utcnow(),'complete_sources':len(reports),'total_sources':48})
    off=[r for r in reports if r['task']['mode']=='off']; roots=[r for row in off for r in row['roots']]
    factual=[r['forced_factual'] for r in roots if 'forced_factual' in r]
    repeats=[r['native_repeat'] for r in roots if 'native_repeat' in r]
    totals={'source_BO3':len(reports),'off_source_BO3':len(off),'prompts':sum(r['total_prompts'] for r in reports),
            'prompts_with_native_token':sum(r['with_token'] for r in reports),'off_exact_actions':sum(r['exact_DH1_off_actions'] for r in off),
            'off_action_mismatches':sum(len(r['action_mismatches']) for r in off),'off_trace_hash_matches':sum(r['verified_prompt_trace'] for r in off),
            'same_state_A_action_differences':sum(r['DH1_vs_original_A']['all_prompts'] for r in off),
            'same_state_A_tactical_family_differences':sum(r['DH1_vs_original_A']['tactical_family_differences'] for r in off),
            'native_roots':len(roots),'factual_native_roots':len(factual),'original_first_transition_matches':sum(x['next_transition_exact'] for x in factual),
            'original_terminal_exact':sum(x['factual_terminal_exact'] for x in factual),'paired_repeat_exact':sum(x['exact'] for x in repeats),
            'paired_repeat_terminal':sum(x['ended'] for x in repeats),'factual_divergence':dict(Counter(x['stop'] for x in factual)),
            'seconds':time.monotonic()-started,'journal':ref(journal),'fixture_only':True}
    atomic_json(output/'NATIVE_REPLAY_PROBE.json',totals); print(json.dumps(totals),flush=True)


def launch(live=False,development=False):
    import psutil
    start=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json');idle(state);phase=state['forward_phases']['DH2']
        pending=(('live_witness_complete','development_failed','development_extend') if development else
                 ('native_probe_complete','live_witness_failed') if live else ('native_probe_ready','native_probe_failed'))
        if phase['status'] not in pending:
            raise ValueError('Native replay probe is outside its registered stage')
        protocol=read_json(verify(phase['protocol'])); policy=read_json(AUTONOMY/'policy.json');cap=policy['budget'];used=state['budget_used']
        limit=7200 if development else protocol['engineering']['limit_seconds']
        if (shutil.disk_usage(ROOT).free < (cap['disk_free_gib_min']+1)*2**30
                or used['cpu_job_wall_hours']+limit/3600>cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments']+1+policy['stopping']['new_raw_research_runs_reserved_final']>cap['executed_research_experiments_max']):
            raise ValueError('Cannot preserve protected headroom')
        tag='development' if development else 'live_witness' if live else 'native_probe'
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh2-'+tag+'_'+uuid4().hex[:6]
        directory=ROOT/'runs'/rid;directory.mkdir();deadline=time.time()+limit
        p={'deadline_unix':deadline,'protocol':phase['protocol'],'runtime':ref(Path(__file__).resolve()),'live':live,'development':development}
        if live:
            frozen=read_json(verify(protocol['DH1_formal_binding'])); schedule=directory/'LIVE_WITNESS_PLAN.json'
            witness=[]
            for opponent in frozen['opponents']:
                for seat in (0,1):
                    index=len(witness)
                    witness.append({'id':index,'matched_slot':500000+index,'mode':'off','seat':seat,'opponent':opponent,
                                    'policy_seed':202612020900+2*index})
            atomic_json(schedule,{'at':utcnow(),'historical_probe':phase['native_probe'],'tasks':witness,
                'root':'First own non-forced legal menu with turn >=3 and own deck unexposed. One root per complete source.',
                'endpoint':'Complete factual native legal transitions, next actual opposing prize window, same-seed duplicate step, physical winner and prizes; no scientific credit.',
                'admission':'Same-world/action next-step repeat exact, at least 12 complete roots, at least 80% full factual terminal and 90% immediate match, both seats and at least four opponents.',
                'randomness':'Start official native match freshly. After the first prompt of each game seed only runtime stochastic effects; copy the full native MT state at the actual root before seeing any subsequent move. No future or hidden input to either strategy.'})
            p['live_schedule']=ref(schedule)
            p['witness_runtime']=[ref(ROOT/name) for name in ('scripts/decision_opportunity_live.py','ptcg_lab/dh2_native_witness.cpp')]
        if development:
            import gzip
            sealed=state['forward_phases']['DH1']; previous=read_json(verify(sealed['final_result']))
            frozen=read_json(verify(protocol['DH1_formal_binding'])); witness=read_json(verify(phase['live_witness']))
            if (witness['root_checked']<12 or witness['search_terminal_exact']<.80*witness['root_checked']
                    or witness['next_visible_transition_checked']<.90*witness['root_checked']
                    or witness['same_world_action_RNG_repeat']!=witness['root_checked']):
                raise ValueError('Live native conditional routing has not passed technical admission')
            seen={r['source_trace_sha256'] for r in map(json.loads,verify(witness['journal']).read_text(encoding='utf-8').splitlines())}
            with gzip.open(verify(previous['raw_results']),'rt',encoding='utf-8') as stream:
                seen.update(json.loads(line)['actor_trace_sha256'] for line in stream)
            seen.update(r['actor_trace_sha256'] for r in read_json(verify(previous['original_source_ledgers'][0]))['sources'])
            prior_cohorts=[r for r in phase['runs'] if r['mode']=='development' and r.get('result')]
            for old in prior_cohorts:
                result=read_json(verify(old['result']));seen.update(r['source_trace_sha256'] for r in map(json.loads,verify(result['journal']).read_text(encoding='utf-8').splitlines()))
            if len(prior_cohorts)>=4:
                raise ValueError('The fixed development source upper bound is exhausted')
            # A failed technical launch retains its source slot namespace and is
            # excluded from later samples, even when it produced no labels.
            attempt_no=sum(r['mode']=='development' for r in phase['runs'])
            for old in phase['runs']:
                if old['mode']=='development' and not old.get('result'):
                    journal=ROOT/'runs'/old['run_id']/'DEVELOPMENT.jsonl'
                    if journal.is_file():seen.update(r['source_trace_sha256'] for r in map(json.loads,journal.read_text(encoding='utf-8').splitlines()))
            tasks=[]
            for opponent in frozen['opponents']:
                for seat in (0,1):
                    index=16*attempt_no+len(tasks)
                    tasks.append({'id':index,'matched_slot':600000+index,'mode':'off','seat':seat,'opponent':opponent,
                                  'policy_seed':202612022000+2*index})
            hs4=state['forward_phases']['HS4']; con=read_json(verify(hs4['attackcontinuity']['protocol']))
            schedule=directory/'DEVELOPMENT_PLAN.json'
            atomic_json(schedule,{'at':utcnow(),'tasks':tasks,'witness':phase['live_witness'],'source_cap_BO3':64,
                'DH1_protocol':sealed['protocol'],'learned_response':con['response_model'],'witness_excluded_traces':sorted(seen),
                'branches':{'worlds_per_hand_per_bank':8,'action_cap':650,'turn_cap':36,'gap':.025},
                'statistical_scope':'Uniform representative root per source for population estimates, separate tactical enrichment, conditional score banks on two iid sampled hands, true current hand isolated for factual next-prize calibration only.',
                'judge_admission':{'maximum_factual_calibration_absolute_bias':.15,'minimum_completed_terminal_fraction':.85,
                  'minimum_valid_representative_fraction':.75,'minimum_factual_sources':12,'hard_stop_if_both_bias_censoring_inclusive_95interval_outside_practical_band':.15,
                  'otherwise_extend':'Extend fixed 16-source blocks through 64 by technical coverage and precision only. No structure/statistic selection on the independent score bank.'}})
            p['development_schedule']=ref(schedule)
            p['development_runtime']=ref(ROOT/'scripts/decision_opportunity_scoring.py')
        params=directory/'PARAMETERS.json';atomic_json(params,p)
        job={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','job_kind':'DH2_'+tag,'limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:json.dump(job,stream)
        atomic_json(directory/'REGISTRATION.json',{'identity':job,'parameters':ref(params),'at':utcnow()})
        entry={'run_id':rid,'mode':tag};phase['runs'].append(entry);phase['status']=tag+'_active'
        state.update(active_job=job,active_run_id=rid,current_phase='DH2_'+phase['status'].upper(),next_action='Read real replay parity and native world checks')
        used['executed_research_experiments']+=1;state['research_stage']['regular_raw_runs']+=1;save(state)
        print(json.dumps(job),flush=True)
        guard=KillOnCloseJob(); child=None;failure=None
        try:
            env={**os.environ,'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','CUDA_VISIBLE_DEVICES':'','PYTHONDONTWRITEBYTECODE':'1'}
            with (directory/'stdout.log').open('xb') as stdout,(directory/'stderr.log').open('xb') as stderr:
                child=subprocess.Popen([sys.executable,'-B',__file__,'--worker',str(params)],cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                try:guard.assign(child.pid)
                except BaseException:child.terminate();child.wait(timeout=20);raise
                if child.wait(timeout=max(1,deadline-time.time())):
                    raise RuntimeError(f'Replay audit process failed with exit code {child.returncode}')
            result=directory/('DEVELOPMENT_RESULT.json' if development else 'LIVE_WITNESS_RESULT.json' if live else 'NATIVE_REPLAY_PROBE.json');receipt=read_json(result)
            if receipt['source_BO3']!=(16 if live or development else 48) or sha256(verify(receipt['journal']))!=receipt['journal']['sha256']:
                raise ValueError('The independent archived ledger is incomplete')
            entry['result']=ref(result);phase[tag]=entry['result']
        except Exception as exc:
            failure=str(exc)
        finally:
            guard.close()
            if child is not None and child.poll() is None:child.wait(timeout=20)
            elapsed=time.monotonic()-start;attempt=directory/'attempts.json'
            atomic_json(attempt,[{'attempt':1,'status':'failed' if failure else 'complete','error':failure,'counted_execution_seconds':elapsed}])
            used['cpu_job_wall_hours']+=elapsed/3600;used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in directory.iterdir() if f.is_file())/2**30
            entry['attempt']=ref(attempt);phase['status']=tag+('_failed' if failure else '_complete')
            if read_json(JOB_LOCK)!=job:raise ValueError('Single job ownership changed')
            state.update(active_job=None,active_run_id=None,last_run_id=rid,current_phase='DH2_'+phase['status'].upper(),next_action='Read exact and paired replay receipts')
            save(state);latest=read_json(AUTONOMY/'latest-continuation.json');latest['DH2']=phase;atomic_json(AUTONOMY/'latest-continuation.json',latest)
            JOB_LOCK.unlink()
        if failure:raise RuntimeError(failure)
        print(json.dumps(entry),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('--worker',type=Path);cli.add_argument('--live',action='store_true');cli.add_argument('--development',action='store_true');args=cli.parse_args()
    registration=read_json(args.worker) if args.worker else None
    if registration and registration['development']:
        verify(registration['runtime']);verify(registration['development_runtime'])
        from scripts.decision_opportunity_scoring import development_worker
        development_worker(args.worker)
    elif registration and registration['live']:
        from scripts.decision_opportunity_live import live_worker
        for item in read_json(args.worker)['witness_runtime']:verify(item)
        live_worker(args.worker)
    elif args.worker:worker(args.worker)
    else:launch(args.live,args.development)
