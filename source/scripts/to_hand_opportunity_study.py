"""Test whether a visible card choice unlocks a material native action this turn."""
import argparse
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

from ptcg_lab.agents import validate_action
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.to_hand_attack_opportunity import candidate
from scripts.damage_counter_expansion import collected
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone, rank
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.looking_action_worker import BranchOpponent
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.panel_response_worker import native_root, source_context
from scripts.target_selection_audit import STUDY
from scripts.target_selection_control import publish


def enumerate_roots(row,cards,attacks):
    task=row['task'];seat=task['seat']
    with gzip.open(verify(row['source']),'rt',encoding='utf-8') as f:
        episode=json.load(f)
    options=[]
    for step,frames in enumerate(episode['steps'][:-1]):
        frame=frames[seat]
        obs=frame['observation']
        if frame['status']!='ACTIVE' or not obs or not obs.get('select'):
            continue
        nominee=candidate(obs,cards,attacks)
        if nominee:
            actions=episode['steps'][step+1][seat]['action']
            if isinstance(actions,dict):
                actions=actions['action']
            options.append({'step':step,'actual':actions,'nominee':nominee,'token':bool(obs.get('search_begin_input'))})
    root=min(options,key=lambda x:rank(str(task['policy_seed']),'DH6_visible_energy_uniform_effect',x['step']),default=None)
    return {'task':task,'source':row['source'],'trace':row['source_trace_sha256'],
            'eligible':len(options),'selected':root,'different_logged_choices':sum([o['nominee']['option']]!=o['actual'] for o in options)}


def turn_effect(engine,root,origin,action,actor,opponent,seed,check):
    engine.reset_branch_rng(seed)
    old=origin['current']; seat=old['yourIndex']; turn=old['turn']
    initial=len(old['players'][seat]['prize'])
    state=engine.step(root,action)
    best=0
    actual_attack=None
    damage=0
    attachments=0
    for i in range(110):
        check()
        view=decision_view(state['observation'],origin)
        cur=view['current'];menu=view['select']
        for event in view.get('logs') or ():
            if event['type']==16 and event.get('playerIndex')==1-seat and event.get('value',0)<0:
                damage-=event['value']
        if cur['turn']!=turn or cur['result']>=0 or menu is None:
            return {'offered_base_damage':best,'actual_attack':actual_attack,'damage':damage,
                    'prizes':initial-len(cur['players'][seat]['prize']),'attachments':attachments,
                    'terminal':cur['result'],'visited_prompts':i,'complete':True}
        who=cur['yourIndex']
        if who==seat:
            best=max(best,max((engine.attacks.get(m.get('attackId'),{}).get('damage') or 0
                               for m in menu['option'] if m['type']==13),default=0))
        move=(actor if who==seat else opponent).choose(view)
        validate_action(view,move)
        if who==seat:
            for j in move:
                option=menu['option'][j]
                if option['type']==13:
                    actual_attack=option['attackId']
                attachments+=option['type']==8
        state=engine.step(state,move)
    return {'offered_base_damage':best,'actual_attack':actual_attack,'damage':damage,
            'attachments':attachments,'complete':False}


def score(subject,runtime,engine,prior,binding,worlds,check):
    from ptcg_lab.direct_hand_agent import DirectHandAgent

    task=subject['task']; seat=task['seat']; step=subject['selected']['step']
    digest=subject['source']['sha256']
    with gzip.open(verify(subject['source']),'rt',encoding='utf-8') as f:
        episode=json.load(f)
    aligned,_,raw,frames,history=source_context(episode,digest)
    player=DirectHandAgent(runtime,seat,task)
    for row,target in aligned:
        if row['seat']!=seat:
            continue
        origin=row['observation']; actual=player.choose(origin)
        if actual!=frames[target['visual_index']+1]['selected']:
            raise ValueError('Frozen DH1-off did not reproduce the source opening to this root')
        if row['step']==step:
            break
    else:
        raise ValueError('Target action is missing from its authenticated source')
    selected=candidate(origin,engine.cards,engine.attacks)
    if selected!=subject['selected']['nominee'] or actual!=subject['selected']['actual']:
        raise ValueError('Candidate or original action differs from the bound public root')
    if actual==[selected['option']]:
        return {'classification':'already_correct','pairs':[]}
    native=raw[step][seat]['observation'].get('search_begin_input')
    proposal=prior.proposal(player.tracker._pf1_belief,origin,player.deck)
    if not native or proposal is None:
        return {'classification':'unavailable','pairs':[]}
    token=native.encode('ascii')
    key=f'{digest}:{step}:DH6-pick-energy-current-turn'
    future,seeds=proposal.bank(key,'score-key-action',worlds)
    prefix=[(x,move) for k,who,x,move in history if k<step and who==1-seat]
    comparisons=[]
    for world,seed in zip(future,seeds,strict=True):
        try:
            r=native_root(engine,origin,token,world,seed)
            scores=[]
            for act in (actual,[selected['option']]):
                opp=BranchOpponent(task,binding,prefix)
                try:
                    scores.append(turn_effect(engine,r,origin,act,clone(player),opp,seed,check))
                finally:
                    opp.close()
            comparisons.append({'seed':seed,'base':scores[0],'candidate':scores[1]})
        except ValueError as error:
            comparisons.append({'seed':seed,'unavailable':str(error)})
        finally:
            engine.end()
    complete=[r for r in comparisons if 'base' in r and all(x['complete'] for x in (r['base'],r['candidate']))]
    if len(complete)!=worlds:
        return {'classification':'unavailable','pairs':comparisons}
    availability=[r['candidate']['offered_base_damage']-r['base']['offered_base_damage'] for r in complete]
    damage=[r['candidate']['damage']-r['base']['damage'] for r in complete]
    if min(availability)>=50 and min(damage)>0:
        label='native_attack_offer_and_damage_improved'
    elif min(availability)>=50:
        label='attack_offer_only'
    elif max(damage)<0:
        label='native_damage_worse'
    else:
        label='mixed_or_no_gain'
    return {'classification':label,'pairs':comparisons}


def freeze(s,p):
    if p['status']!='split_labels_complete':
        raise ValueError('The negative damage route must be preserved before advancing the TO_HAND branch')
    original=read_json(verify(p['protocol']))
    limits=authorize(s,2,7200)
    output=STUDY/'TO_HAND_OPPORTUNITY_BINDING.json'
    atomic_json(output,{'at':utcnow(),'terminal_split_result':p['split_label_review'],'development_pool':p['expansion_review'],
        'calibration_protocol':original['calibration_protocol'],'old_six_precision_labels':p['precision_review'],
        'runtime':[ref(ROOT/f) for f in ('ptcg_lab/to_hand_attack_opportunity.py','scripts/to_hand_opportunity_study.py')],
        'hypothesis':'A visible energy option that is not already in hand may unlock a materially stronger currently payable Active attack when the regular attach is still available. Only own active turn and one card picked from the visible looking area; compare against actual DH1-off action.',
        'eligible_pool':'All 384 complete already isolated development sources from the damage-only screen. None of their TO_HAND counterfactuals have been scored. Scan using public information only, and pick at most one root per source by exogenous seed irrespective of final results.',
        'native_measurements':'Same public world and seed in the paired arms. Compare actually offered legal attack, actually executed attack, real native HP change and prizes through the end of the current turn. Freeze all later DH1-off actions and original opponent. Higher base damage is a proposal filter; native engine decides legal actions and damage.',
        'scope':'No model training, no formal or blind strength evidence. Report source frequency, original already matches, directed native improvement, harm, unavailable and source stratification. Only independently repeated practical evidence justifies more terminal labels.',
        'worlds_per_root':4,'max_paired_sources':24,'limit_seconds':5400,'budget':limits})
    p['pick_mechanics_binding']=ref(output)
    s['budget_used']['new_workspace_artifacts_gib']+=output.stat().st_size/GIB
    publish(s,p,'pick_mechanics_ready','Scan the bounded TO_HAND root family for a native current-turn mechanism')
    print(p['pick_mechanics_binding'],flush=True)


def run(s,p):
    if p['status']!='pick_mechanics_ready':
        raise ValueError('TO_HAND run lacks its frozen source and candidate binding')
    start=time.monotonic()
    config=read_json(verify(p['pick_mechanics_binding']))
    for item in config['runtime']:
        verify(item)
    sources=collected(p)
    if len(sources)!=384:
        raise ValueError('The same complete 384 source pool is required')
    limit=config['limit_seconds']
    budget=authorize(s,1,limit)
    name=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh6-pick-mech_'+uuid4().hex[:6]
    root=ROOT/'runs'/name;root.mkdir()
    identity={'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
              'job_kind':'DH6_to_hand_mechanics','limit_seconds':limit}
    with JOB_LOCK.open('x',encoding='utf-8') as f:json.dump(identity,f)
    row={'mode':'pick_mechanics','run_id':name}
    p['runs'].append(row)
    atomic_json(root/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'protocol':p['pick_mechanics_binding'],'budget':budget})
    used=s['budget_used'];used['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
    s.update(active_job=identity,active_run_id=name)
    publish(s,p,'pick_mechanics_active','Scan the existing complete BO3, then compare only the sealed public action pairs')
    print(identity,flush=True)
    def check():
        if time.monotonic()-start>=limit-30:
            raise TimeoutError('TO_HAND opportunity study hit its fixed wall time')
    failure=None
    try:
        calibration=read_json(verify(config['calibration_protocol']))
        rt,engine,prior=components(calibration)
        binding=read_json(verify(calibration['official_formal_binding']))
        roster=[]
        eligible_log=root/'PUBLIC_ELIGIBILITY.jsonl'
        for source in sources:
            check()
            subject=enumerate_roots(source,engine.cards,engine.attacks)
            append_series(eligible_log,subject)
            if subject['eligible']:
                roster.append(subject)
        roster.sort(key=lambda r:rank(str(r['task']['policy_seed']),'DH6_visible_energy_source_priority',0))
        score_log=root/'PAIRED_CURRENT_TURN.jsonl'
        stats=[]
        for subject in roster[:config['max_paired_sources']]:
            check()
            result={**subject,**score(subject,rt,engine,prior,binding,config['worlds_per_root'],check)}
            append_series(score_log,result)
            stats.append(result['classification'])
        output=STUDY/'TO_HAND_OPPORTUNITY_RESULT.json'
        atomic_json(output,{'at':utcnow(),'binding':p['pick_mechanics_binding'],'screened_sources':len(sources),
            'all_eligible_effects':sum(r['eligible'] for r in roster),
            'eligible_source_BO3':len(roster),'eligible_source_with_any_different_logged_action':sum(r['different_logged_choices']>0 for r in roster),
            'all_different_logged_actions':sum(r['different_logged_choices'] for r in roster),
            'native_assayed_sources':len(stats),'native_labels':dict(Counter(stats)),'public_eligibility_journal':ref(eligible_log),
            'native_current_turn_journal':ref(score_log) if stats else None,'new_terminal_labels':0,'formal_BO3':0})
        p['pick_mechanics_review']=row['result']=ref(output)
        print(p['pick_mechanics_review'],dict(Counter(stats)),flush=True)
    except Exception as error:
        failure=str(error)
    finally:
        elapsed=time.monotonic()-start
        attempts=root/'attempts.json'
        atomic_json(attempts,[{'status':'failed' if failure else 'complete','counted_execution_seconds':elapsed,'failure':failure}])
        row['attempt']=ref(attempts)
        used['cpu_job_wall_hours']+=elapsed/3600
        used['new_workspace_artifacts_gib']+=(sum(f.stat().st_size for f in root.rglob('*') if f.is_file())
            +(verify(row['result']).stat().st_size if 'result' in row else 0))/GIB
        if read_json(JOB_LOCK)!=identity:
            raise ValueError('TO_HAND ownership differs from the recorded job')
        s.update(active_job=None,active_run_id=None,last_run_id=name)
        publish(s,p,'pick_mechanics_failed' if failure else 'pick_mechanics_complete',
                'Preserve native attack-access evidence and assess whether a deployment trial remains justified')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('freeze','run'))
    args=parser.parse_args()
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases']['DH6']
        freeze(state,phase) if args.mode=='freeze' else run(state,phase)
