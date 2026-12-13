"""Restore the exact frozen opponent from legal observations and audit response risk."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]

from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.decision_opportunity_probe import clone,rank,verify_factual
from scripts.decision_opportunity_scoring import fact_opponent_prize
from scripts.hs4_register import ref,verify


def replay_prefix(policy,rows):
    """Actions are compared with fact after the actor has independently emitted one."""
    matched=0; initial=0
    for obs,fact in rows:
        got=policy.choose(obs)
        if got!=fact:
            return {'compared':matched+1,'matched':matched,'deck_calls':initial,'first_difference':matched}
        matched+=1;initial+=obs.get('select') is None
    return {'compared':matched,'matched':matched,'deck_calls':initial,'first_difference':None}


def frozen_opponent(task,binding):
    from ptcg_lab.direct_hand_agent import DirectHandOpponent
    seat=1-task['seat']
    return DirectHandOpponent(binding['opponents'][task['opponent']],None,seat,task['policy_seed']+seat)


def source_context(episode,digest):
    from ptcg_lab.agents import validate_action
    from ptcg_lab.hs1_replay_labels import extract_aligned
    from ptcg_lab.replay_data import actor_observation
    aligned,header=extract_aligned(episode,digest,native_archive=True)
    steps=episode['steps']; frames=steps[0][0]['visualize']; starts=[]
    for idx,step in enumerate(steps[:-1]):
        for seat,node in enumerate(step):
            if node['status']=='ACTIVE' and node['observation']['select'] is None:
                action=steps[idx+1][seat]['action']
                if isinstance(action,dict):action=action['action']
                validate_action(node['observation'],action)
                starts.append((idx,seat,actor_observation(node['observation']),action))
    history=[(row['step'],row['seat'],row['observation'],frames[target['visual_index']+1]['selected']) for row,target in aligned]
    return aligned,header,steps,frames,sorted(starts+history,key=lambda r:(r[0],r[1]))


def frozen_full_transcript(task,binding,history):
    policy=frozen_opponent(task,binding)
    try:
        return replay_prefix(policy,[(obs,a) for _,seat,obs,a in history if seat==1-task['seat']])
    finally:
        policy.close()


def timing(opponent):
    return {'family':Counter(),'attack_actions':0,'first_opponent_family':None,'first_difference':None,
            'matched_factual_actions':0,'matched_factual_prompts':0,'physical_seat':opponent}


def branch(engine,root,origin,first,actor,opp,rule,seed,check,full,transcript):
    from ptcg_lab.agents import validate_action
    from ptcg_lab.hs4_replay_audit import action_family,decision_view,reconcile_visible
    usr=origin['current'];seat=usr['yourIndex'];turn=usr['turn']; enemy=1-seat
    baseline=len(usr['players'][enemy]['prize']); engine.reset_branch_rng(seed)
    state=engine.step(root,first); risk=None; steps=0; audit=timing(enemy); mapping=({},{}); compare=True
    stream=iter(transcript)
    while steps<650:
        if steps%24==0:check()
        view=decision_view(state['observation'],origin); cur=view['current']
        if risk is None and (cur['result']>=0 or cur['turn']>=turn+2):
            risk=int(len(cur['players'][enemy]['prize'])<baseline)
        if cur['result']>=0:
            return {'risk':risk,'terminal':.5 if cur['result']==2 else int(cur['result']==seat),'steps':steps+1,**audit}
        if risk is not None and not full:
            return {'risk':risk,'terminal':None,'steps':steps+1,**audit}
        if view['select'] is None or cur['turn']>=turn+36:
            break
        who=cur['yourIndex']; player=(actor if who==seat else opp) if cur['turn']<=turn+2 else rule
        if view['current']['players'][1-who]['hand'] is not None:
            raise ValueError('Native strategy view unexpectedly contains the opposing private hand')
        action=player.choose(view); validate_action(view,action)
        family=action_family(view,action,engine.cards)
        if who==enemy and risk is None:
            audit['family'][family]+=1;audit['attack_actions']+='attack' in family.split('+')
            if audit['first_opponent_family'] is None:audit['first_opponent_family']=family
        if compare and risk is None:
            fact=next(stream,None)
            status='no_factual_prompt' if fact is None else reconcile_visible(decision_view(fact[0],origin),view,mapping)[0]
            if status=='matched':
                _,mapping=reconcile_visible(decision_view(fact[0],origin),view,mapping)
                audit['matched_factual_prompts']+=1
                if action==fact[1]:
                    audit['matched_factual_actions']+=1
                else:
                    audit['first_difference']={'type':'same_menu_order_change' if sorted(action)==sorted(fact[1]) else 'same_menu_action_choice',
                        'step_after_root':steps+1,'actor':who,'factual_family':action_family(view,fact[1],engine.cards),'simulated_family':family}
                    compare=False
            else:
                audit['first_difference']={'type':status,'step_after_root':steps+1,'actor':who}
                compare=False
        state=engine.step(state,action);steps+=1
    return {'risk':risk,'terminal':None,'steps':steps+1,'censored':True,**audit}


def material_check(world,proposal,truth):
    cur=proposal.constraints; counts=Counter(world[4]); hand=Counter(truth); known=Counter(cur['known_hand'])
    if counts!=hand or known-counts or len(world[0])!=cur['own_draws'] or len(world[2])!=cur['sizes'][0]:
        raise ValueError('Counterfactual current hands or deck counts do not match the frozen native prior')
    if len(world[1])!=len(cur['own_prizes']) or len(world[3])!=len(cur['other_prizes']):
        raise ValueError('Counterfactual prizes changed their public count')
    for index in (1,3):
        prizes=cur['own_prizes' if index==1 else 'other_prizes']
        if any(card is not None and card['id']!=value for card,value in zip(prizes,world[index],strict=True)):
            raise ValueError('Counterfactual world moved a public known prize')
    own=Counter(world[0])+Counter(v for c,v in zip(cur['own_prizes'],world[1],strict=True) if c is None)
    other=Counter(world[2])+Counter(v for c,v in zip(cur['other_prizes'],world[3],strict=True) if c is None)+(counts-known)
    if own!=Counter(cur['own_pool']) or cur['observed']-(cur['required']+other):
        raise ValueError('Hidden allocations contradict public inventory')


def factual_resources(aligned,frames,index,origin):
    row,target=aligned[index]; cur=origin['current']; turn,op=cur['turn'],1-cur['yourIndex']
    actual=frames[target['visual_index']]['current']['players'][op]
    hands={c['serial']:c['id'] for c in actual['hand']}; deck={c['serial']:c['id'] for c in actual['deck']}
    used_hand={}; used_draw={}; draws={}; first_attack=False
    for current,lab in aligned[index:]:
        now=current['observation']['current']
        if lab['terminal_visual_index']!=target['terminal_visual_index'] or now['turn']>=turn+2:
            break
        expected=frames[lab['visual_index']+1]
        for log in expected['logs']:
            if log.get('playerIndex')!=op:continue
            serial=log.get('serial'); kind=log['type']
            if kind=='Attack':first_attack=True
            if kind=='Draw' and serial in deck:draws[serial]=deck[serial]
            if kind in ('Play','Attach','Evolve') or (kind=='MoveCard' and log.get('fromArea')==2):
                if serial in hands:used_hand[serial]=hands[serial]
                if serial in draws:used_draw[serial]=draws[serial]
    return Counter(used_hand.values()),Counter(used_draw.values()),first_attack


def native_root(engine,origin,token,world,seed):
    from ptcg_lab.hs4_replay_audit import decision_view,reconcile_visible
    engine.reset_branch_rng(seed); state=engine.begin(token,world)
    status,_=reconcile_visible(decision_view(origin,origin),decision_view(state['observation'],origin),({},{}))
    if status!='matched':
        raise ValueError(f'Native public root or legal action order diverged: {status}')
    return state


def score_root(engine,prior,learned,player,task,binding,exact_ok,history,aligned,steps,frames,index,sample,source_digest,check):
    from ptcg_lab.hs4_replay_audit import exact_world
    from ptcg_lab.opponent_hand_search import Rollout
    item,target=aligned[index];origin=item['observation']; pos=origin['current']; seat=task['seat']; step=item['step']
    root_action=frames[target['visual_index']+1]['selected']; token=steps[step][seat]['observation'].get('search_begin_input')
    result={'step':step,'round':item['round'],'selection':sample['sample'],'factual':fact_opponent_prize(origin,frames,target),
            'root_action':root_action,'inclusion_probability':sample.get('inclusion_probability'),'status':'unavailable'}
    if not token or result['factual'] is None:
        result['unavailable_reason']='not_active_turn_or_missing_token';return result
    frozen_baseline=sample.get('candidate_actions',[])
    if frozen_baseline and root_action!=frozen_baseline[0]:
        raise ValueError('Historical full root action does not identify frozen DH1-off')
    if not exact_ok:
        result['unavailable_reason']='formal_opponent_prefix_parity';return result
    proposal=prior.proposal(player.tracker._pf1_belief,origin,player.deck)
    truth=target['opponent_hand']; condition=proposal.condition(truth) if proposal else None
    if condition is None:
        result['unavailable_reason']='frozen_joint_prior_no_support';return result
    prefix=[(obs,action) for k,who,obs,action in history if k<step and who==1-seat]
    token=token.encode('ascii'); rule=Rollout(engine)
    round_id=item['round']; turn=pos['turn']
    transcript=[(obs,act) for k,_,obs,act in history if k>step and obs['current'] is not None and obs['current']['round']==round_id]
    ground=[(origin,root_action),*transcript]; digest=f'{source_digest}:{step}'
    seed=rank(source_digest,'DH3_factual_route_only',step)&0xffffffff
    try:
        root=native_root(engine,origin,token,exact_world(origin,frames[target['visual_index']]['current']),seed)
        result['factual_exact_hidden_route']=verify_factual(engine,root,origin,ground,frames[target['terminal_visual_index']]['current'],seed,check)
    except ValueError as exc:
        result['factual_exact_hidden_route']={'status':'incompatible','error':str(exc)}
    finally:
        engine.end()
    hand_resources,draw_resources,attacked=factual_resources(aligned,frames,index,origin); worlds=[]
    bank,seeds=proposal.bank(digest+':factual_hand_calibration','independent-risk',8,condition)
    for number,(world,rng) in enumerate(zip(bank,seeds,strict=True)):
        check()
        summary={'root_world_index':number,'pair_seed':rng,'factual_hand_resources_supported':not bool(hand_resources-Counter(world[4])),
                 'factual_draw_resources_supported':not bool(draw_resources-Counter(world[2])),'outcomes':{}}
        try:
            material_check(world,proposal,truth)
            root=native_root(engine,origin,token,world,rng)
            for name,responder in (('old',rule),('learned',learned),('panel',None)):
                opponent=frozen_opponent(task,binding) if name=='panel' else responder
                try:
                    if name=='panel':
                        restored=replay_prefix(opponent,prefix)
                        summary['panel_prefix']=restored
                        if restored['first_difference'] is not None or restored['deck_calls']==0:
                            summary['outcomes'][name]={'risk':None,'terminal':None,'error':'opponent_prefix_parity'}
                            continue
                    summary['outcomes'][name]=branch(engine,root,origin,root_action,clone(player),opponent,rule,rng,check,number==0,transcript)
                finally:
                    if name=='panel':opponent.close()
        except ValueError as exc:
            summary['root_error']=str(exc)
        finally:
            engine.end()
        worlds.append(summary)
    status='scored' if all(all(name in w['outcomes'] for name in ('old','learned','panel')) for w in worlds) else 'incomplete_worlds'
    result.update(status=status,worlds=worlds,known_factual_hand_card_uses=hand_resources.total(),
        factual_draw_resource_uses=draw_resources.total(),factual_attack_observed=attacked,
        actual_game_winner=frames[target['terminal_visual_index']]['current']['result'])
    return result


def live_source(output,task,binding,runtime,make):
    from ptcg_lab.direct_hand_agent import DirectHandAgent,DirectHandOpponent
    from ptcg_lab.evaluate import play_series
    sid=2*task['id']+task['seat']; config={'candidate':{'id':'DH1'},'reference':binding['opponents'][task['opponent']],
                  'cell_id':task['opponent'],'policy_seed':task['policy_seed']-2*sid,'save_all_replays':True,'PF1_stream_replay':True}
    game=play_series(make,config,sid,output,candidate_factory=lambda spec,d,s,b:DirectHandAgent(runtime,s,task),reference_factory=DirectHandOpponent)
    if game['statuses']!=['DONE','DONE'] or game['policy_invalid_count'] or game['internal_random_fallback_count']:
        raise ValueError('Fresh calibration source failed its official complete BO3 guards')
    return {'task':task,'source':ref(output/f'episode-{sid:05d}.json.gz'),'result':game['result'],
            'source_trace_sha256':game['policy_diagnostics'][task['seat']][0]['actor_trace_sha256']}


def pick_blind_root(aligned,steps,seat,source_digest):
    from ptcg_lab.token_features import forced_selection
    roots=[]
    for actor,target in aligned:
        obs=actor['observation']; c=obs['current']
        if actor['seat']==seat and c['turn']>0 and (((c['turn']+1)^c['firstPlayer'])&1)==seat \
                and not forced_selection(obs['select']) and obs['select'].get('deck') is None:
            roots.append(actor)
    if not roots:
        return [],0
    selected=min(roots,key=lambda r:rank(source_digest,'DH3_blind_uniform_active_prompt',r['step']))
    return [{'step':selected['step'],'sample':'representative','inclusion_probability':1/len(roots)}],len(roots)


def worker(parameters):
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandAgent,DirectHandRuntime
    from ptcg_lab.evaluate import load_official
    from ptcg_lab.hs3_hand_reset import paired_native_engine
    from ptcg_lab.hs4_repaired_prior import PublicDeckPrior
    from ptcg_lab.hs4_response_policy import ResponseModel,ResponsePolicy

    torch.set_num_threads(1); params=read_json(parameters); output=parameters.parent
    for item in params['runtime']:verify(item)
    contract=read_json(verify(params['protocol'])); is_dev=params['mode']=='development'; started=time.monotonic()
    binding=read_json(verify(contract['official_formal_binding'])); schedule=read_json(verify(params['source_slice']))
    for component in read_json(verify(contract['native_windows_official']))['files'].values():verify(component)
    engine=paired_native_engine(verify(contract['native_windows_paired'])); runtime=DirectHandRuntime(ROOT,binding)
    cfg=read_json(verify(contract['DH1_protocol'])); decks=read_json(verify(cfg['training_prior']))['decks']; metadata=read_json(verify(cfg['card_metadata']))
    prior=PublicDeckPrior(metadata['cards'],[deck['cards'] for deck in decks]); model=ResponseModel()
    model.load_state_dict(torch.load(verify(contract['response_model']),map_location='cpu',weights_only=True)['model'],strict=True)
    learned=ResponsePolicy(model,engine.cards,engine.attacks); make=None if is_dev else load_official(output)
    journal=output/'CALIBRATION.jsonl'; manifest=schedule['subjects' if is_dev else 'tasks']; seen=set(schedule.get('excluded_trace_sha256',[]))
    def check():
        if time.time()>=params['deadline_unix']-10:
            raise TimeoutError('Calibration reached the original bounded wall time')
    for completed,subject in enumerate(manifest,1):
        check(); tick=time.monotonic()
        if not is_dev:
            subject=live_source(output,subject,binding,runtime,make)
        if subject['source_trace_sha256'] in seen:
            raise ValueError('An independent source duplicates a complete BO3 group')
        seen.add(subject['source_trace_sha256']);source=verify(subject['source']); task=subject['task']; digest=subject['source']['sha256']
        with gzip.open(source,'rt',encoding='utf-8') as stream:
            episode=json.load(stream)
        aligned,header,steps,frames,history=source_context(episode,digest)
        formal=frozen_full_transcript(task,binding,history)
        if is_dev:
            roots=subject['roots'];pool=None
        else:
            roots,pool=pick_blind_root(aligned,steps,task['seat'],digest)
        active={r['step']:r for r in roots}; own=DirectHandAgent(runtime,task['seat'],task); results=[]; own_checked=0
        for index,(actor,target) in enumerate(aligned):
            if actor['seat']!=task['seat']:continue
            obs=actor['observation']; action=own.choose(obs); own_checked+=1
            if action!=frames[target['visual_index']+1]['selected']:
                raise ValueError('Frozen DH1-off original prompt replay did not match the whole action')
            sample=active.get(actor['step'])
            if sample is None:continue
            if is_dev and not sample['calibratable']:
                results.append({'step':sample['step'],'selection':sample['sample'],'status':'unavailable','unavailable_reason':'original_DH2_unavailable'})
                continue
            item=score_root(engine,prior,learned,own,task,binding,formal['first_difference'] is None,history,aligned,steps,frames,index,sample,digest,check)
            results.append(item)
        if len(results)!=len(roots):raise ValueError('A preregistered root is missing from its complete source group')
        row={**{k:subject[k] for k in ('source','task','result','source_trace_sha256')},'roots':results,'eligible_active_prompts':pool,
                'official_opposing_replay':formal,'verified_DH1_off_prompts':own_checked,'completed_games':len(header['complete_games']),
                'elapsed_source_seconds':time.monotonic()-tick}
        append_series(journal,row)
        atomic_json(output/'PROGRESS.json',{'at':utcnow(),'accepted_complete_sources':completed,'target_sources':len(manifest),'mode':params['mode']})
    result=output/'CALIBRATION_RESULT.json'
    atomic_json(result,{'at':utcnow(),'mode':params['mode'],'accepted_complete_sources':len(manifest),'journal':ref(journal),
        'source_slice':params['source_slice'],'seconds':time.monotonic()-started,'optimizer_steps':0,'formal_BO3':0})
    print(ref(result),flush=True)


if __name__=='__main__':worker(Path(sys.argv[1]).resolve())
