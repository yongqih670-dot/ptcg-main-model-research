"""Fresh development BO3s and disjoint native paired action scoring banks."""
from collections import Counter
import gzip
import json
from pathlib import Path
import time

from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.decision_opportunity_probe import candidate_actions,clone,rank,selected_roots
from scripts.hs4_register import ROOT,ref,verify


def terminal(engine,state,origin,player,first,rule,opponent,seed,check,settings):
    from ptcg_lab.hs4_replay_audit import decision_view
    engine.reset_branch_rng(seed)
    obs=origin['current']; seat,turn=obs['yourIndex'],obs['turn']
    enemy_prizes=len(obs['players'][1-seat]['prize']); next_enemy=None
    state=engine.step(state,first)
    for i in range(settings['action_cap']):
        view=decision_view(state['observation'],origin); pos=view['current']; winner=pos['result']
        if next_enemy is None and (winner>=0 or pos['turn']>=turn+2):
            next_enemy=int(len(pos['players'][1-seat]['prize'])<enemy_prizes)
        if winner>=0:
            return [.5 if winner==2 else float(winner==seat),next_enemy,i+1]
        if view['select'] is None or pos['turn']>=turn+settings['turn_cap']:
            break
        if i%32==0:
            check()
        chooser=rule
        if pos['turn']<=turn+2:
            chooser=player if pos['yourIndex']==seat else opponent
        state=engine.step(state,chooser.choose(view))
    return [None,next_enemy,i+1]


def native_grid(engine,origin,token,anchors,actions,snapshot,rule,trained,check,settings):
    from ptcg_lab.hs4_replay_audit import decision_view,reconcile_visible
    from ptcg_lab.agents import validate_action
    output={name:[] for name in ('old','learned')};unsupported=0
    for world,seed in zip(*anchors,strict=True):
        check(); per={}
        try:
            engine.reset_branch_rng(seed)
            root=engine.begin(token,world)
            status,_=reconcile_visible(decision_view(origin,origin),decision_view(root['observation'],origin),({},{}))
            if status!='matched':
                raise ValueError('native_root_'+status)
            # The platform-visible prompt contains logs erased by SearchBegin.
            # The frozen DH1 memory already consumed that exact official root.
            for action in actions:
                validate_action(root['observation'],action)
            for name,responder in (('old',rule),('learned',trained)):
                per[name]=[terminal(engine,root,origin,clone(snapshot),action,rule,responder,seed,check,settings) for action in actions]
        except ValueError:
            unsupported+=1
            per={name:[[None,None,0] for _ in actions] for name in output}
        finally:
            engine.end()
        for name in output:
            output[name].append(per[name])
    return output,unsupported


def action_choice(grid,actions,gap):
    from statistics import mean
    means={judge:[mean(.5 if entries[i][0] is None else entries[i][0] for entries in bundle) for i in range(len(actions))]
           for judge,bundle in grid.items()}
    val=[mean(scores[i] for scores in means.values()) for i in range(len(actions))]
    index=max(range(len(actions)),key=lambda i:(val[i],-i))
    return index if val[index]-val[0]>=gap else 0


def paired_diff(bundle,new,old):
    if new==old:
        return [0.,0.,0.]
    hi=lo=central=0.
    for rows in bundle:
        a,b=rows[new][0],rows[old][0]
        central+=(.5 if a is None else a)-(.5 if b is None else b)
        lo+=(0. if a is None else a)-(1. if b is None else b)
        hi+=(1. if a is None else a)-(0. if b is None else b)
    return [x/len(bundle) for x in (central,lo,hi)]


def fact_opponent_prize(origin,frames,target):
    cur=origin['current'];turn,seat=cur['turn'],cur['yourIndex']
    if ((turn+1)^cur['firstPlayer'])&1!=seat:
        return None
    stop=next((x['current'] for x in frames[target['visual_index']+1:target['terminal_visual_index']+1]
               if x['current']['turn']>=turn+2 or x['current']['result']>=0),None)
    if stop is None:
        return None
    return int(len(stop['players'][1-seat]['prize'])<len(cur['players'][1-seat]['prize']))


def labels(engine,prior,rule,learned,snapshot,origin,token,actions,target,frames,identity,check,settings):
    from statistics import mean
    belief=snapshot.tracker._pf1_belief
    proposal=prior.proposal(belief,origin,snapshot.deck)
    if proposal is None:
        return {'status':'public_world_unavailable'}
    w=settings['worlds_per_hand_per_bank']; sampled,_=proposal.bank(identity+':random_hands','hand_sample',2)
    unsupported=0
    def grid(key,purpose,n=w,condition=None,opts=actions):
        nonlocal unsupported
        result,missing=native_grid(engine,origin,token,proposal.bank(f'{identity}:{key}',purpose,n,condition),opts,
                                   snapshot,rule,learned,check,settings)
        unsupported+=missing
        return result
    public_grid=grid('public_selection','select-public'); public=action_choice(public_grid,actions,settings['gap'])
    models=[]; fact=target['opponent_hand']
    from hashlib import sha256
    for i,world in enumerate(sampled):
        hand=world[4]; conditional=proposal.condition(hand)
        if conditional is None:
            return {'status':'sampled_hand_unavailable'}
        fit=grid(f'hand_{i}_pick','select-conditional',condition=conditional)
        score=grid(f'hand_{i}_score','independent-score',condition=conditional)
        pick=action_choice(fit,actions,settings['gap'])
        # Keep individual actions in independent worlds to audit a true reversal.
        models.append({'hand_sha256':sha256(json.dumps(sorted(hand)).encode('ascii')).hexdigest(),'pick':pick,'score':score,
            'hand_vs_public':{judge:paired_diff(bundle,pick,public) for judge,bundle in score.items()},
            'public_vs_off':{judge:paired_diff(bundle,public,0) for judge,bundle in score.items()},
            'hand_vs_off':{judge:paired_diff(bundle,pick,0) for judge,bundle in score.items()}})
    actual_win=fact_opponent_prize(origin,frames,target);calibration={};conditional=proposal.condition(fact)
    if conditional is not None and actual_win is not None:
        cue=grid('factual_hand_calibration','independent-risk',condition=conditional,opts=actions[:1]);
        for judge,bundle in cue.items():
            observed=[row[0][1] for row in bundle if row[0][1] is not None]
            calibration[judge]={'risk':mean(observed) if observed else None,'answered_worlds':len(observed)}
    selected=[m['pick'] for m in models];a,b=selected
    gap=settings['gap']
    tail=sum(row[0] is not None for result in models for bank in result['score'].values() for batch in bank for row in batch)
    total=2*2*w*len(actions)
    reversal=(a!=b and models[0]['hand_sha256']!=models[1]['hand_sha256']
        and all(paired_diff(models[i]['score'][j],selected[i],selected[1-i])[1]>=gap for i in (0,1) for j in ('old','learned'))
        and all(mean(model['hand_vs_public'][j][1] for model in models)>=gap for j in ('old','learned')))
    public_gain=public!=0 and all(mean(model['public_vs_off'][j][1] for model in models)>=gap for j in ('old','learned'))
    original_supported=bool(tail==total and all(paired_diff(m['score'][j],c,0)[2]<=0. for m in models for j in ('old','learned') for c in range(1,len(actions))))
    kind='hand_flip' if reversal else 'public_gain' if public_gain else 'original_empirical' if original_supported else 'uncertain'
    return {'status':'scored','classification':kind,'selection_public':public,'hands':models,'factual_next_opp_prize':actual_win,
            'calibration':calibration,'score_terminal':tail,'score_total':total,'unsupported_worlds':unsupported}


def analyze_source(subject,episode,runtime,engine,prior,learned,frozen_A,check,settings):
    from ptcg_lab.direct_hand_agent import DirectHandAgent
    from ptcg_lab.hs1_replay_labels import extract_aligned
    from ptcg_lab.hs4_replay_audit import action_family
    from ptcg_lab.opponent_hand_search import Rollout
    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
    task=subject['task'];identity=subject['source']['sha256'];seat=task['seat'];steps=episode['steps'];frames=steps[0][0]['visualize']
    aligned,header=extract_aligned(episode,identity,native_archive=True)
    def token(row):return steps[row['step']][row['seat']]['observation'].get('search_begin_input')
    roots,n,high=selected_roots(aligned,seat,token,identity)
    player=DirectHandAgent(runtime,seat,task); A=ZoneMemoryAgent(frozen_A,seat,task['policy_seed']+seat);rule=Rollout(engine)
    output=[]; candidate_count=0; differences=0; prompts=0
    for index,(row,target) in enumerate(aligned):
        if row['seat']!=seat:
            continue
        check(); origin=row['observation']; factual=frames[target['visual_index']+1]['selected']
        base=player.choose(origin); alternate=A.choose(origin);prompts+=1
        if base!=factual:
            raise ValueError('Fresh frozen DH1 complete action failed factual parity')
        open_prompt=origin['current']['turn']>0 and len(origin['select']['option'])>1
        alternatives=candidate_actions(origin,base,alternate,rule) if open_prompt else [base]
        candidate_count+=len(alternatives)>1;differences+=base!=alternate
        if index not in roots:
            continue
        sample,pool=roots[index]; record={'sample':sample,'pool':pool,'root_step':row['step'],'round':row['round'],
                        'conditional_inclusion_probability':1/pool,'actions':alternatives,
                        'families':[action_family(origin,a,engine.cards) for a in alternatives]}
        if len(alternatives)<2:
            record.update(status='one_candidate')
        else:
            record.update(labels(engine,prior,rule,learned,clone(player),origin,token(row).encode('ascii'),alternatives,target,frames,
                                f'{identity}:{row["step"]}',check,settings))
        output.append(record)
    return {**subject,'roots':output,'BO3_games':header['complete_games'],'all_prompt_count':prompts,
            'candidate_prompt_count':candidate_count,'original_A_diff_count':differences,'representative_pool':n,'enrichment_pool':high}


def development_worker(parameters):
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandAgent,DirectHandOpponent,DirectHandRuntime
    from ptcg_lab.evaluate import play_series,load_official
    from ptcg_lab.hs3_hand_reset import paired_native_engine
    from ptcg_lab.hs4_repaired_prior import PublicDeckPrior
    from ptcg_lab.hs4_response_policy import ResponseModel,ResponsePolicy

    torch.set_num_threads(1); started=time.monotonic()
    work=read_json(parameters); contract=read_json(verify(work['protocol'])); plan=read_json(verify(work['development_schedule'])); output=parameters.parent
    binding=read_json(verify(contract['DH1_formal_binding'])); old=read_json(verify(plan['DH1_protocol']))
    settings=plan['branches']; runtime=DirectHandRuntime(ROOT,binding); make=load_official(output)
    engine=paired_native_engine(verify(contract['native_paired_engine']))
    meta=read_json(verify(old['card_metadata'])); prior_decks=read_json(verify(old['training_prior']))['decks']
    prior=PublicDeckPrior(meta['cards'],[r['cards'] for r in prior_decks])
    model=ResponseModel(); model.load_state_dict(torch.load(verify(plan['learned_response']),map_location='cpu',weights_only=True)['model'],strict=True)
    learned=ResponsePolicy(model,engine.cards,engine.attacks); journal=output/'DEVELOPMENT.jsonl'; seen=set(); complete=0
    def check():
        if time.time()>=work['deadline_unix']-10:
            raise TimeoutError('Bounded paired development run reached its wall limit')
    for task in plan['tasks']:
        check(); sid=2*task['id']+task['seat']
        config={'candidate':{'id':'DH1'},'reference':binding['opponents'][task['opponent']],
                    'cell_id':task['opponent'],'policy_seed':task['policy_seed']-2*sid,
                    'save_all_replays':True,'PF1_stream_replay':True}
        play_started=time.monotonic()
        result=play_series(make,config,sid,output,candidate_factory=lambda spec,d,seat,s:DirectHandAgent(runtime,seat,task),reference_factory=DirectHandOpponent)
        if result['statuses']!=['DONE','DONE'] or result['policy_invalid_count']:
            raise ValueError('Fresh representative source is not a complete official BO3')
        trace=result['policy_diagnostics'][task['seat']][0]['actor_trace_sha256']
        if trace in seen or trace in plan['witness_excluded_traces']:
            raise ValueError('Source BO3 overlaps a frozen development or witness group')
        seen.add(trace)
        source=output/f'episode-{sid:05d}.json.gz'
        with gzip.open(source,'rt',encoding='utf-8') as stream:
            episode=json.load(stream)
        witness={'task':task,'source':ref(source),'result':result['result'],'source_trace_sha256':trace,
                 'source_seconds':time.monotonic()-play_started}
        branching_started=time.monotonic()
        row=analyze_source(witness,episode,runtime,engine,prior,learned,contract['frozen_A'],check,settings)
        row['branch_seconds']=time.monotonic()-branching_started;append_series(journal,row);complete+=1
        atomic_json(output/'PROGRESS.json',{'at':utcnow(),'complete_sources':complete,'total_sources':len(plan['tasks']),
                    'valid_fresh_root_labels':sum(r['status']=='scored' for r in row['roots'])})
    atomic_json(output/'DEVELOPMENT_RESULT.json',{'source_BO3':complete,'journal':ref(journal),'seconds':time.monotonic()-started,'fixture_only':False})
