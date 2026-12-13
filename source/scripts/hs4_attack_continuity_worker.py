"""Census, factual calibration, and one-step native A-through-next-turn pairs."""
from collections import Counter
from copy import copy,deepcopy
import json
import os
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
os.environ['CUDA_VISIBLE_DEVICES']=''

import torch
from ptcg_lab.agents import validate_action
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs1_search_agent import assert_memory,memory_snapshot,public_branch
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs4_attack_continuity import GUARDS,legal_root,public_continuity
from ptcg_lab.hs4_attack_continuity_events import TurnEvidence
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs4_attack_worker import factual_action
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import priority,ref,verify

JUDGES=('old','rule')


def census_source(stream,subject,seen,cards,attacks,seed,cohort):
    digest,replay=source_episode([stream],subject); aligned,_=extract_aligned(replay,digest,native_archive=True)
    trajectory=trajectory_sha(aligned); double=digest in seen or trajectory in seen
    seen.update((digest,trajectory))
    seat=subject['candidate_seat']; opportunities=[]; turns=set(); calls=0
    if not double:
        for actor,anchor in aligned:
            if actor['seat']!=seat:
                continue
            calls+=1; step=actor['step']; obs=actor['observation']; rd=actor['round']; turn=obs['current']['turn']
            if (rd,turn) in turns:
                continue
            action=factual_action(replay,step,seat); candidate=legal_root(obs,attacks,action)
            if candidate:
                turns.add((rd,turn))
                opportunities.append({**candidate,'step':step,'A_action':action,'round':rd,'turn':turn,
                    'public_sha256':anchor['public_sha256'],'public':public_continuity(obs,cards,attacks,candidate)})
    picked=min(opportunities,key=lambda w:priority(f'continuity-root:{seed}:{digest}:{w["step"]}'),default=None)
    fold=(subject['series_id']//2)%4
    return {**subject,'cohort':cohort,'source_SHA256':digest,'public_trajectory_SHA256':trajectory,
        'duplicate':double,'official_A_decisions':calls,'opportunities':opportunities,'selected':picked,'development_fold':fold}


def factual_trace(replay,aligned,index,practical):
    first,anchor=aligned[index]; seat=first['seat']; current=first['observation']['current']; turn=current['turn']
    frames=replay['steps'][0][0]['visualize']; state=TurnEvidence(first['observation'],seat,practical)
    for actor,after_id in aligned[index:]:
        before=actor['observation']; offset=before['current']['turn']-turn
        if actor['round']!=first['round'] or offset>=3:
            break
        # The following visualization frame carries the executed (already verified) action and public board transition.
        after=frames[after_id['visual_index']+1]; next_obs={'current':after['current'],'select':after.get('select')}
        action=factual_action(replay,actor['step'],actor['seat'])
        state.add(before,action,next_obs,after['logs'])
    return state.result()


def play(engine,root,view,seed,first,base,responder,judge,cfg,practical,short,check):
    cur=view['current']; seat=cur['yourIndex']; turn=cur['turn']; rd=cur['round']; wins=[p['win'] for p in cur['players']]
    state=root; engine.reset_branch_rng(seed); actor=copy(base); actor.tracker=deepcopy(base.tracker); rule=Rollout(engine)
    labels=TurnEvidence(view,seat,practical) if short else None
    limit=cfg['terminal_step_limit']; horizon=3 if short else cfg['terminal_turn_limit']
    for step in range(limit):
        cur=view['current']; off=cur['turn']-turn
        if cur['result']>=0 or off>=horizon or not view.get('select'):
            break
        if step%32==0:
            check()
        who=cur['yourIndex']
        if step==0:
            action=first
        elif who==seat and off<3:
            action,_=actor.choose_with_decision(view)
        elif who!=seat and off<2 and judge=='old':
            action=responder.choose(view)
        else:
            action=rule.choose(view)
        validate_action(view,action)
        new=engine.step(state,action); nxt=public_branch(new['observation'],rd,wins)
        if off<3 and labels is not None:
            labels.add(view,action,nxt,nxt.get('logs') or [])
        state,view=new,nxt
    finish=view['current']['result']; score=None if finish<0 else .5 if finish==2 else float(finish==seat)
    return {'terminal_score':score,'simulation_actions':step+1,**(labels.result() if labels is not None else {})}


def simulate(engine,obs,token,proposal,base,responder,actions,cfg,practical,key,check):
    cur=obs['current']; expected=public_branch(obs,cur['round'],[p['win'] for p in cur['players']])
    hkey=f'continuity-mechanics:{cfg["mechanics_seed"]}:{key}'
    tkey=f'continuity-terminal:{cfg["terminal_seed"]}:{key}'
    meh,ms=proposal.bank(hkey,'label-mechanics',cfg['mechanics_worlds'])
    teh,ts=proposal.bank(tkey,'score-terminal',cfg['terminal_worlds'])
    if set(ms)&set(ts):
        raise ValueError('Mechanism and terminal RNG overlap')
    memory=memory_snapshot(base); output={'status':'complete','mechanics':{},'scores':{}}
    for field,worlds,seeds in (('mechanics',meh,ms),('scores',teh,ts)):
        out=output[field]
        for judge in JUDGES:
            packed=[]
            for seed,world in zip(seeds,worlds,strict=True):
                check()
                try:
                    root=engine.begin(token.encode('ascii'),world)
                    view=public_branch(root['observation'],cur['round'],[p['win'] for p in cur['players']])
                    if any(view[k]!=expected[k] for k in ('current','select')):
                        packed.append({'status':'incompatible_public_root'}); continue
                    pair={name:play(engine,root,view,seed,action,base,responder,judge,cfg,practical,field=='mechanics',check)
                          for name,action in zip(('A','attack'),actions,strict=True)}
                    packed.append({'status':'complete',**pair})
                finally:
                    engine.end()
            out[judge]=packed
    assert_memory(memory,memory_snapshot(base))
    return output


def score_source(archive,row,roster,assets,native,practical,seed,shared,check):
    repair,spec,engine,_,responder=assets
    digest,replay=source_episode([archive],row); aligned,_=extract_aligned(replay,digest,native_archive=True)
    if digest!=row['source_SHA256'] or trajectory_sha(aligned)!=row['public_trajectory_SHA256']:
        raise ValueError('Selected full-source root is not from the immutable census')
    pick=row['selected']; seat=row['candidate_seat']; a=ZoneMemoryAgent(roster['A'],seat,seed+2*row['series_id']+seat)
    if shared:
        a.model,a.features=shared
    belief=IndexedHandBelief(spec['opponent_deck_priors']); parity=0
    try:
        for i,(actor,anchor) in enumerate(aligned):
            step=actor['step']
            if step>pick['step']:
                break
            if actor['seat']!=seat:
                continue
            check(); obs=actor['observation']; action,_=a.choose_with_decision(obs); parity+=1
            if not shared:
                shared[:]=[a.model,a.features]
            if action!=factual_action(replay,step,seat):
                raise ValueError('Frozen actor decision did not reproduce a factual source move')
            belief.update(obs)
            if step!=pick['step']:
                continue
            candidate=legal_root(obs,engine.attacks,action)
            if (not candidate or candidate['alternative']!=pick['alternative'] or
                    anchor['public_sha256']!=pick['public_sha256'] or public_continuity(obs,engine.cards,engine.attacks,candidate)!=pick['public']):
                raise ValueError('Root guard features differ from the public census')
            token=replay['steps'][step][seat]['observation'].get('search_begin_input')
            proposal=repair.proposal(belief,obs,a.deck)
            factual=factual_trace(replay,aligned,i,practical)
            result=simulate(engine,obs,token,proposal,a,responder,(action,[candidate['alternative']]),native,practical,
                            f'{digest}:{step}',check) if token and proposal else {'status':'proposal_unavailable','mechanics':{},'scores':{}}
            return {**{k:row[k] for k in ('source_SHA256','public_trajectory_SHA256','cohort','opponent_id','candidate_seat','development_fold','selected')},
                    'fact_A':factual,'A_parity_calls':parity,**result}
    finally:
        a.close()
    raise ValueError('Native trace did not reach the frozen root')


def load_census_sources(metrics):
    source=read_json(verify(metrics['source_manifest'])); result=[]
    if not source['normal_complete'] or len(source['subjects'])!=metrics['source_BO3']:
        raise ValueError('Cannot survey an unsealed official cohort')
    return source['subjects']


def run_census(source_entries,cfg,root,check):
    metadata=read_json(verify(cfg['card_metadata'])); cards={x['cardId']:x for x in metadata['cards']}; attacks={x['attackId']:x for x in metadata['attacks']}
    exclusions=set(read_json(verify(cfg['historical_exclusions']))['keys']); out=root/'PUBLIC_CENSUS.jsonl'
    if out.exists():
        raise FileExistsError(out)
    completed=0; counts=Counter(); by_seat=Counter(); by_opp=Counter(); public=Counter()
    for block,entry in enumerate(source_entries):
        m=read_json(verify(entry['metrics'])); emit=load_census_sources(m)
        with ZipFile(verify(m['source_archive'])) as archive:
            for subject in emit:
                check(); r=census_source(archive,subject,exclusions,cards,attacks,cfg['cohorts']['fold_seed'],entry['cohort'])
                append_series(out,r); completed+=1; counts['duplicates']+=r['duplicate']
                if r['selected']:
                    counts['trigger_BO3']+=1; by_seat[r['candidate_seat']]+=1; by_opp[r['opponent_id']]+=1
                    public.update(k for k,v in r['selected']['public']['attack_if'].items() if v)
                if completed==1 or completed%64==0:
                    atomic_json(root/'progress.json',{'at':utcnow(),'stage':'public_only_census','complete_source_BO3':completed,
                        'trigger_BO3':counts['trigger_BO3'],'terminal_scores_opened':0})
    enough=counts['trigger_BO3']>=120 and len(by_opp)>=6 and all(by_seat[i]>=40 for i in range(2)) and max(public.values(),default=0)>=55
    target=root/'CENSUS_RECEIPT.json'
    atomic_json(target,{'at':utcnow(),'sources':completed,'census':ref(out),'coverage_sufficient':enough,
                        'duplicates':counts['duplicates'],'trigger_BO3':counts['trigger_BO3'],'by_seat':dict(by_seat),
                        'by_opponent':dict(by_opp),'public_guard_support':dict(public),'terminal_scores_opened':0})
    return ref(target)


def run_pairs(census,source_entries,cfg,root,check):
    roster=read_json(verify(cfg['source_roster'])); context=load_models(cfg,roster,roster['windows_native'])
    sources={entry['cohort']:read_json(verify(entry['metrics'])) for entry in source_entries}
    seeds={cohort:read_json(verify(read_json(verify(m['source_manifest']))['schedule']))['policy_seed'] for cohort,m in sources.items()}
    rows=[r for r in map(json.loads,verify(census['census']).read_bytes().splitlines()) if r['selected']]
    if len(rows)!=census['trigger_BO3'] or len({r['source_SHA256'] for r in rows})!=len(rows):
        raise ValueError('The BO3 panel did not survive census uniqueness')
    output=root/'CONTINUITY_PAIRS.jsonl'; output.touch(exist_ok=False); shared=[]; statuses=Counter()
    from contextlib import ExitStack
    with ExitStack() as files:
        archives={c:files.enter_context(ZipFile(verify(m['source_archive']))) for c,m in sources.items()}
        for i,r in enumerate(rows,1):
            check(); name=r['cohort']; paired=score_source(archives[name],r,roster,context,cfg['native'],
                cfg['analysis']['practical_damage'],seeds[name],shared,check)
            append_series(output,paired); statuses[paired['status']]+=1
            if i==1 or i%4==0 or i==len(rows):
                atomic_json(root/'progress.json',{'at':utcnow(),'stage':'native_full_next_own_turn_pairs','completed':i,
                    'total':len(rows),'source_status_counts':dict(statuses)})
    target=root/'PAIRS_RECEIPT.json'
    atomic_json(target,{'at':utcnow(),'complete':True,'journal':ref(output),'unique_sources':len(rows),
        'planned_mechanics_per_action_and_judge':cfg['native']['mechanics_worlds'],
        'planned_terminal_per_action_and_judge':cfg['native']['terminal_worlds'],'status_counts':dict(statuses),'formal_BO3':0})
    return ref(target)


def main(path):
    params=read_json(path); output=path.parent; cfg=read_json(verify(params['protocol']))
    for item in params['runtime']:
        verify(item)
    torch.set_num_threads(1)
    def check():
        if time.time()>=params['deadline_unix']-45:
            raise TimeoutError('Continuity diagnosis reached its hard time boundary')
    if params['mode']=='census':
        result=run_census(params['sources'],cfg,output,check)
    elif params['mode']=='pairs':
        result=run_pairs(read_json(verify(params['census_receipt'])),params['sources'],cfg,output,check)
    else:
        raise ValueError('Unknown authorized native measurement')
    atomic_json(output/'METRICS_INDEX.json',{'at':utcnow(),'completed':True,'data':result,'protocol':params['protocol'],
        'mode':params['mode']})
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
