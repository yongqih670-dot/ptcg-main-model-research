"""Independent calibration, action selection, and paired terminal scoring."""
from collections import Counter
from contextlib import ExitStack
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
from ptcg_lab.hs1_search_agent import assert_memory,memory_snapshot,public_branch
from ptcg_lab.hs3_hand_reset import score_leaves
from ptcg_lab.hs4_prize_response import RetreatAttackResponse
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from scripts.hs4_attack_continuity_worker import census_source,play
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_prize_replay import fact_line,policy_path
from scripts.hs4_prize_reply_component import root_actor
from scripts.hs4_register import ref,verify


def decision_leaf(engine,root,origin,base,policy,first,seed,limit,check):
    cur=origin['current']; seat=cur['yourIndex']; turn=cur['turn']; r=cur['round']; wins=[p['win'] for p in cur['players']]
    engine.reset_branch_rng(seed)
    a=copy(base); a.tracker=deepcopy(base.tracker); state=root
    for i in range(limit+1):
        view=public_branch(state['observation'],r,wins); cur=view['current']
        if cur['result']>=0 or cur['turn']>=turn+2:
            return view
        if i==limit or not view['select']:
            return None
        if i%16==0:
            check()
        action=first if i==0 else a.choose_with_decision(view)[0] if cur['yourIndex']==seat else policy.choose(view)
        state=engine.step(state,action)
    raise AssertionError('Leaf exceeded its legal limit')


def proposal_match(native,expected):
    cur=expected['current']
    actual=public_branch(native['observation'],cur['round'],[p['win'] for p in cur['players']])
    return actual['current']==expected['current'] and actual['select']==expected['select']


def score_root(view,token,base,proposal,assets,actions,key,cfg,check):
    _,_,engine,predictor,old=assets
    parents={'old':old,'rule':Rollout(engine)}
    seat=view['current']['yourIndex']; origin=public_branch(view,view['current']['round'],[p['win'] for p in view['current']['players']])
    memory=memory_snapshot(base)
    jobs={bank:proposal.bank(f'{bank}:{cfg["rng"][bank]}:{key}',purpose,cfg['worlds']) for bank,purpose in
          (('calibration','score-calibration'),('selection','select-public'),('terminal','score-terminal'))}
    if len(set(seed for _,ss in jobs.values() for seed in ss))!=3*cfg['worlds']:
        raise ValueError('Three independently keyed branch RNG banks overlap')
    probability={}; scores={}; picked={}; terminal={}
    for arm in ('prior','corrected'):
        probability[arm]={}; scores[arm]={}; packed={'old':[],'rule':[]}
        for judge,parent in parents.items():
            def responder():
                return RetreatAttackResponse(parent,engine.cards,engine.attacks) if arm=='corrected' else parent
            world_bank,random_seeds=jobs['calibration']; coins=[]
            for world,seed in zip(world_bank,random_seeds,strict=True):
                check()
                try:
                    root=engine.begin(token.encode('ascii'),world)
                    if not proposal_match(root,origin):
                        coins.append(None); continue
                    path=policy_path(engine,root,view,1-seat,actions[0],responder(),base,seed,cfg,check)
                    coins.append(int(path['prizes']>0) if path['status']=='complete' else None)
                finally:
                    engine.end()
            probability[arm][judge]=coins
            worlds,seeds=jobs['selection']; two=[]
            for world,seed in zip(worlds,seeds,strict=True):
                check()
                try:
                    root=engine.begin(token.encode('ascii'),world)
                    if not proposal_match(root,origin):
                        two.append(None); continue
                    leaves=[decision_leaf(engine,root,view,base,responder(),a,seed,cfg['action_limit'],check) for a in actions]
                    two.append(leaves if all(x is not None for x in leaves) else None)
                finally:
                    engine.end()
            ok=[v for v in two if v]
            if ok:
                evaluated=iter(score_leaves(predictor,ok,seat))
                packed[judge]=[next(evaluated) if value else None for value in two]
            else:
                packed[judge]=two
            scores[arm][judge]=packed[judge]
        merged=[v for bank in packed.values() for v in bank if v]
        if len(merged)>=cfg['minimum_selection_pairs'] and all(
                sum(x is not None for x in bank)>=cfg['minimum_selection_each_judge'] for bank in packed.values()):
            edge=sum(b-a for a,b in merged)/len(merged)
            picked[arm]={'index':int(edge>cfg['minimum_leaf_edge']),'edge':edge,'complete':len(merged)}
        else:
            picked[arm]={'index':0,'edge':None,'complete':len(merged)}
    worlds,seeds=jobs['terminal']
    for judge,parent in parents.items():
        terminal[judge]=[]
        for world,seed in zip(worlds,seeds,strict=True):
            check()
            try:
                root=engine.begin(token.encode('ascii'),world)
                if not proposal_match(root,origin):
                    terminal[judge].append([None,None]); continue
                # The same unchanged evaluator scores all action choices on a held-out bank.
                terminal[judge].append([play(engine,root,origin,seed,a,base,parent,'old',cfg,10,False,check)['terminal_score']
                                        for a in actions])
            finally:
                engine.end()
    assert_memory(memory,memory_snapshot(base))
    return {'probability':probability,'choice':picked,'terminal':terminal,'rng_streams_disjoint':True}


def main(parameter):
    torch.set_num_threads(1)
    params=read_json(parameter); run=parameter.parent
    experiment=read_json(verify(params['validation_protocol']))
    diagnostic=read_json(verify(experiment['audit_protocol'])); cont=read_json(verify(diagnostic['continuity_protocol']))
    for item in experiment['runtime']:
        verify(item)
    roster=read_json(verify(cont['source_roster']))
    assets=load_models(cont,roster,roster['windows_native'])
    repair,spec,engine,_,_=assets; seen=set(); shared=[]
    def check():
        if time.time()>=params['deadline_unix']-60:
            raise TimeoutError('Validation measurement reached its time reserve')
    journal=run/'VALIDATION_PAIRS.jsonl'; journal.touch(exist_ok=False)
    if params['mode']=='planning':
        source_archives=diagnostic['source_archives']; source_schedules=diagnostic['source_schedules']
        census=[r for r in map(json.loads,verify(diagnostic['previous_census']).read_bytes().splitlines())
                if r['development_fold'] in experiment['development_folds']]
        selected=[r for r in census if r['selected']]
    else:
        census=[]; source_archives={}; source_schedules={}
        seen.update(read_json(verify(experiment['preexisting_hashes']))['whole_source_and_trajectory_sha256'])
        with ExitStack() as stack:
            for entry in params['source_blocks']:
                receipt=read_json(verify(entry['metrics'])); src=read_json(verify(receipt['source_manifest']))
                cohort=entry['cohort']; source_archives[cohort]=receipt['source_archive']; source_schedules[cohort]=src['schedule']
                archive=stack.enter_context(ZipFile(verify(receipt['source_archive'])))
                for subject in src['subjects']:
                    check()
                    census.append(census_source(archive,subject,seen,engine.cards,engine.attacks,experiment['fold_seed'],cohort))
        expected=read_json(verify(params['block']))['source_BO3']
        if len(census)!=expected or any(r['duplicate'] for r in census):
            raise ValueError('Blind source set is incomplete or overlaps a whole past trajectory')
        selected=[r for r in census if r['selected']]
    census_path=run/'SOURCE_CENSUS.jsonl'
    for row in census:
        append_series(census_path,row)
    seeds={j:read_json(verify(k))['policy_seed'] for j,k in source_schedules.items()}
    with ExitStack() as stack:
        zips={key:stack.enter_context(ZipFile(verify(binding))) for key,binding in source_archives.items()}
        for i,row in enumerate(selected,1):
            name=row['cohort']; check()
            d,replay,aligned,index,view,token,action,deck,base,belief=root_actor(zips[name],row,roster,spec,seeds[name],shared,check)
            try:
                _,_,factual=fact_line(replay,aligned,index)
                proposal=repair.proposal(belief,view,deck)
                native=score_root(view,token,base,proposal,assets,(action,[row['selected']['alternative']]),
                                  row['selected']['public_sha256'],experiment['search'],check) if token and proposal else None
                append_series(journal,{**{k:row[k] for k in ('source_SHA256','cohort','opponent_id','candidate_seat','development_fold')},
                              **factual,'native':native})
            finally:
                base.close()
            if i==1 or i%8==0 or i==len(selected):
                atomic_json(run/'progress.json',{'at':utcnow(),'stage':params['mode'],'scored':i,'target':len(selected),
                                                  'source_BO3':len(census)})
    atomic_json(run/'METRICS_INDEX.json',{'at':utcnow(),'complete':True,'source_BO3':len(census),'paired_source_BO3':len(selected),
        'protocol':params['validation_protocol'],'mode':params['mode'],'journal':ref(journal),'census':ref(census_path)})


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
