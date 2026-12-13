"""Trace legal response routes missed by the frozen retreat responder."""
from collections import Counter
from contextlib import ExitStack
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
from ptcg_lab.hs1_search_agent import public_branch
from ptcg_lab.hs4_loss_choices import active_card
from ptcg_lab.hs4_prize_response import RetreatAttackResponse
from ptcg_lab.hs4_replay_audit import decision_view,exact_world,reconcile_visible
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_prize_reply_component import root_actor
from scripts.hs4_prize_reply_validation import proposal_match
from scripts.hs4_prize_replay import action_logs,end_view,fact_line,family,policy_path,summarize_action
from scripts.hs4_register import ref,verify

JUDGES=('old','rule')


def attach_card(player,option):
    zone={2:'hand',3:'discard'}.get(option.get('area'))
    if zone and option['index']<len(player.get(zone) or ()):
        card=player[zone][option['index']]
        return card['id'] if isinstance(card,dict) else None


def signature(view,action,cards):
    cur=view['current']; seat=cur['yourIndex']; ours=cur['players'][seat]
    options=[view['select']['option'][i] for i in action]
    steps=[]
    for opt in options:
        kind=opt['type']; item={'type':kind}
        if kind==7:
            item['played']=ours['hand'][opt['index']]['id']
        elif kind in (8,9):
            item['resource']=attach_card(ours,opt)
            zone='active' if opt['inPlayArea']==4 else 'bench'
            target=ours[zone][opt['inPlayIndex']]
            item['target']=target['id'] if target else None
        elif kind in (3,10):
            player=cur['players'][opt.get('playerIndex',seat)]
            zone={4:'active',5:'bench'}.get(opt.get('area'))
            if zone and opt['index']<len(player[zone]) and player[zone][opt['index']]:
                item['target']=player[zone][opt['index']]['id']
                item['target_side']=int(opt.get('playerIndex',seat)!=seat)
        elif kind==13:
            item['attack']=opt['attackId']
        steps.append(item)
    front=active_card(ours); face=active_card(cur['players'][1-seat])
    return {**summarize_action(view,action,cards),'action':steps,'opposing_active':face['id'] if face else None,
            'opposing_active_hp':face['hp'] if face else None,
            'our_active_hp':front['hp'] if front else None,
            'our_active_energy':front.get('energies') if front else None}


def verified_teacher(engine,root,origin,other,line,parents,base,seed,settings,check):
    engine.reset_branch_rng(seed); state=root; mapping=({},{}); furthest=0; compared={}; witness={}; ran=Counter()
    round_id=origin['current']['round']; wins=[p['win'] for p in origin['current']['players']]
    responders={j:RetreatAttackResponse(parent,engine.cards,engine.attacks) for j,parent in parents.items()}
    failure=None
    for i,frame in enumerate(line):
        if i%16==0:
            check()
        exact=decision_view(state['observation'],origin)
        expected=decision_view(frame['view'],origin)
        relation,mapping=reconcile_visible(expected,exact,mapping)
        if relation!='matched':
            failure={'step':i,'reason':relation,'stochastic_prefix':dict(ran)}
            break
        choice=frame['action']; validate_action(exact,choice)
        if exact['current']['yourIndex']==other:
            view=public_branch(state['observation'],round_id,wins)
            factual=signature(view,choice,engine.cards); f=factual['family']; sides={}
            for j,policy in responders.items():
                recommended=policy.choose(view)
                if recommended!=choice:
                    sides[j]=signature(view,recommended,engine.cards)
                    # The proposal was not played, so a route begun by that proposal cannot carry to this factual continuation.
                    policy.plan=None
                    compared.setdefault(j,{'step':i,'factual':factual,'response':sides[j]})
            if sides and f in settings['probe_families'] and f not in witness:
                witness[f]={'step':i,'factual':factual,'responses':sides}
        state=engine.step(state,choice); furthest=i+1
        ran.update(e['type'] for e in action_logs(state['observation'].get('logs') or (),other) if e['type'] in ('Coin','Shuffle','Draw'))
    label=end_view(decision_view(state['observation'],origin),origin,other)
    expected_after=line[-1]['after']; factual_gain=len(origin['current']['players'][other]['prize'])-len(expected_after['players'][other]['prize'])
    complete=bool(furthest==len(line) and label=={'prizes':factual_gain,'turn':expected_after['turn'],'result':expected_after['result']})
    responses={}
    for j,parent in parents.items():
        p=RetreatAttackResponse(parent,engine.cards,engine.attacks)
        responses[j]=policy_path(engine,root,origin,other,line[0]['action'],p,base,seed,settings,check)
    trials={}
    if complete and factual_gain and any(r.get('prizes')==0 for r in responses.values()):
        for name,case in witness.items():
            index=case['step']; first=line[0]['action']; prefix=[a['action'] for a in line[:index]]
            for j,r in case['responses'].items():
                if responses[j].get('prizes')!=0:
                    continue
                paired=[]
                for action in (r['indices'],line[index]['action']):
                    policy=RetreatAttackResponse(parents[j],engine.cards,engine.attacks)
                    path=policy_path(engine,root,origin,other,first,policy,base,seed,settings,check,forced=[*prefix,action])
                    paired.append(path.get('prizes'))
                trials.setdefault(name,{})[j]={'forced_factual_prefix_length':index,'compared_action_only':paired,
                                               'factual':case['factual'],'response':r}
    return {'complete_replay':complete,'matched_steps':furthest,'failure':failure,'choices':compared,'one_step_tests':trials,
            'free_prizes':{j:r.get('prizes') for j,r in responses.items()},'free_traces':{j:r['trace'] for j,r in responses.items()}}


def run_source(archive,subject,prior,settings,old_settings,roster,assets,policy_seed,shared,check):
    repair,spec,engine,_,learned=assets
    digest,replay,aligned,index,view,token,action,deck,base,belief=root_actor(archive,subject,roster,spec,policy_seed,shared,check)
    try:
        line,truth,labels=fact_line(replay,aligned,index); other=1-subject['candidate_seat']
        if labels['factual_prizes']!=prior['factual_prizes']:
            raise ValueError('Factual prize label diverges from the preceding independent report')
        parents={'old':learned,'rule':Rollout(engine)}
        proposal=repair.proposal(belief,view,deck)
        if not token or not proposal:
            raise ValueError('The preceding public proposal is missing')
        root_key=subject['selected']['public_sha256']
        worlds,seeds=proposal.bank(f'calibration:{old_settings["rng"]["calibration"]}:{root_key}','score-calibration',old_settings['worlds'])
        expected=public_branch(view,view['current']['round'],[p['win'] for p in view['current']['players']])
        parity=Counter(); baseline={}
        for w,(world,seed) in enumerate(zip(worlds,seeds,strict=True)):
            check()
            try:
                root=engine.begin(token.encode('ascii'),world)
                if not proposal_match(root,expected):
                    parity['native_root_mismatch']+=1
                    continue
                for j,p in parents.items():
                    response=RetreatAttackResponse(p,engine.cards,engine.attacks)
                    path=policy_path(engine,root,view,other,action,response,base,seed,settings,check)
                    new=int(path['prizes']>0) if path['status']=='complete' else None
                    before=prior['native']['probability']['corrected'][j][w]
                    parity['equal' if new==before else 'mismatch']+=1
                    baseline.setdefault(j,[]).append(path)
            finally:
                engine.end()
        exact=exact_world(view,truth); teachers=[]
        for seed in seeds[:settings['exact_seeds']]:
            check()
            try:
                start=engine.begin(token.encode('ascii'),exact)
                teachers.append(verified_teacher(engine,start,view,other,line,parents,base,seed,settings,check))
            finally:
                engine.end()
        timeline=[{**signature(f['view'],f['action'],engine.cards),
                    'visible_effects':[e['type'] for e in action_logs(f['logs'],other)]} for f in line]
        return {'source_SHA256':digest,'public_trajectory_SHA256':subject['public_trajectory_SHA256'],
                'opponent_id':subject['opponent_id'],'candidate_seat':subject['candidate_seat'],'development_fold':subject['development_fold'],
                'class':prior['class'],**labels,'previous_public_parity':dict(parity),'teacher':teachers,
                'factual':timeline,'public':baseline}
    finally:
        base.close()


def main(path):
    torch.set_num_threads(1)
    params=read_json(path); run=path.parent
    cfg=read_json(verify(params['protocol']))
    for item in cfg['runtime']:
        verify(item)
    prev=read_json(verify(cfg['prior_independent_protocol']))
    replay=read_json(verify(cfg['continuity_protocol'])); roster=read_json(verify(replay['source_roster']))
    sample=read_json(verify(cfg['development_inventory']))
    assets=load_models(replay,roster,roster['windows_native']); shared=[]
    old={r['source_SHA256']:r for block in sample['blocks'] for r in map(json.loads,verify(block['old_pairs']).read_bytes().splitlines())}
    subjects=sample['subjects']; journal=run/'LEGAL_REPLY_TRACES.jsonl'; journal.touch(exist_ok=False); counts=Counter()
    if len(subjects)!=181 or set(old)!={s['source_SHA256'] for s in subjects}:
        raise ValueError('The complete development cohort changed')
    def check():
        if time.time()>=params['deadline_unix']-60:
            raise TimeoutError('Frozen residual-diagnosis time reserve')
    with ExitStack() as stack:
        archives={b['cohort']:stack.enter_context(ZipFile(verify(b['archive']))) for b in sample['blocks']}
        seeds={b['cohort']:read_json(verify(b['schedule']))['policy_seed'] for b in sample['blocks']}
        for i,row in enumerate(subjects,1):
            prior={**old[row['source_SHA256']],'class':row['class']}
            result=run_source(archives[row['cohort']],row,prior,cfg['audit'],prev['search'],roster,assets,seeds[row['cohort']],shared,check)
            append_series(journal,result); counts.update(result['previous_public_parity'])
            if i==1 or i%4==0 or i==len(subjects):
                atomic_json(run/'progress.json',{'at':utcnow(),'stage':'verified_legal_reply_traces','completed':i,
                    'target':len(subjects),'reference_parity':dict(counts),'new_BO3_opened':0})
    atomic_json(run/'METRICS_INDEX.json',{'at':utcnow(),'source_BO3':len(subjects),'protocol':params['protocol'],'complete':True,
                'reference_parity':dict(counts),'journal':ref(journal),'formal_BO3':0})


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
