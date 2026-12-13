"""Score the frozen retreat and own Switch search on fresh complete BO3 roots."""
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
from ptcg_lab.hs1_search_agent import assert_memory,memory_snapshot,public_branch
from ptcg_lab.hs3_hand_reset import score_leaves
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from scripts.hs4_attack_continuity_worker import census_source,play
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_prize_reply_component import root_actor
from scripts.hs4_prize_reply_validation import decision_leaf,proposal_match
from scripts.hs4_prize_replay import fact_line,policy_path
from scripts.hs4_register import priority,ref,verify
from scripts.hs4_residual_prize_component import live_response


def score(view,token,base,proposal,assets,actions,key,cfg,check):
    _,_,engine,predictor,old=assets
    parents={'old':old,'rule':Rollout(engine)}
    cur=view['current']; seat=cur['yourIndex']
    origin=public_branch(view,cur['round'],[p['win'] for p in cur['players']])
    memory=memory_snapshot(base)
    banks={name:proposal.bank(f'{name}:{cfg["rng"][name]}:{key}',purpose,cfg['worlds']) for name,purpose in
          (('calibration','score-calibration'),('selection','select-public'),('terminal','score-terminal'))}
    if len(set(seed for _,ss in banks.values() for seed in ss))!=3*cfg['worlds']:
        raise ValueError('Independent calibration, selection and terminal banks overlap')
    probability={}; picked={}; terminal={}
    for arm in ('prior','corrected'):
        probability[arm]={}; by_judge={}
        for judge,parent in parents.items():
            world_bank,random_seeds=banks['calibration']; coins=[]
            for world,seed in zip(world_bank,random_seeds,strict=True):
                check()
                try:
                    root=engine.begin(token.encode('ascii'),world)
                    if not proposal_match(root,origin):
                        coins.append(None); continue
                    response=live_response(parent,engine,arm=='corrected')
                    path=policy_path(engine,root,view,1-seat,actions[0],response,base,seed,cfg,check)
                    coins.append(int(path['prizes']>0) if path['status']=='complete' else None)
                finally:
                    engine.end()
            probability[arm][judge]=coins
            bank,random_seeds=banks['selection']; leaves=[]
            for world,seed in zip(bank,random_seeds,strict=True):
                check()
                try:
                    root=engine.begin(token.encode('ascii'),world)
                    if not proposal_match(root,origin):
                        continue
                    pair=[decision_leaf(engine,root,view,base,live_response(parent,engine,arm=='corrected'),
                                        a,seed,cfg['action_limit'],check) for a in actions]
                    if all(p is not None for p in pair):
                        leaves.append(pair)
                finally:
                    engine.end()
            by_judge[judge]=score_leaves(predictor,leaves,seat) if leaves else []
        usable=[pair for bank in by_judge.values() for pair in bank]
        enough=len(usable)>=cfg['minimum_selection_pairs'] and all(
            len(trials)>=cfg['minimum_selection_each_judge'] for trials in by_judge.values())
        edge=sum(b-a for a,b in usable)/len(usable) if enough else None
        picked[arm]={'index':int(enough and edge>cfg['minimum_leaf_edge']),'edge':edge,'complete':len(usable)}
    bank,random_seeds=banks['terminal']
    for judge,parent in parents.items():
        terminal[judge]=[]
        for world,seed in zip(bank,random_seeds,strict=True):
            check()
            try:
                root=engine.begin(token.encode('ascii'),world)
                terminal[judge].append([play(engine,root,origin,seed,a,base,parent,'old',cfg,10,False,check)['terminal_score']
                    for a in actions] if proposal_match(root,origin) else [None,None])
            finally:
                engine.end()
    assert_memory(memory,memory_snapshot(base))
    return {'probability':probability,'choice':picked,'terminal':terminal,'rng_streams_disjoint':True}


def pair_row(archive,row,roster,seed,assets,shared,cfg,check):
    repair,spec,_,_,_=assets
    d,replay,aligned,index,view,token,first,deck,base,belief=root_actor(archive,row,roster,spec,seed,shared,check)
    try:
        _,_,facts=fact_line(replay,aligned,index)
        prior=repair.proposal(belief,view,deck)
        native=score(view,token,base,prior,assets,(first,[row['selected']['alternative']]),
                     row['selected']['public_sha256'],cfg,check) if token and prior else None
        return {**{k:row[k] for k in ('source_SHA256','cohort','opponent_id','candidate_seat','development_fold')},
                **facts,'native':native}
    finally:
        base.close()


def main(path):
    torch.set_num_threads(1)
    p=read_json(path); run=path.parent; blind=read_json(verify(p['validation_protocol']))
    study=read_json(verify(blind['audit_protocol'])); cont=read_json(verify(study['continuity_protocol']))
    for item in blind['runtime']:
        verify(item)
    roster=read_json(verify(cont['source_roster'])); assets=load_models(cont,roster,roster['windows_native'])
    engine=assets[2]; shared=[]
    def check():
        if time.time()>=p['deadline_unix']-60:
            raise TimeoutError('The fixed native independent stage reached its finishing reserve')
    block=read_json(verify(p['block'])); entry=p['source_blocks'][0]; metrics=read_json(verify(entry['metrics']))
    roster_doc=read_json(verify(metrics['source_manifest'])); seed=read_json(verify(roster_doc['schedule']))['policy_seed']
    if roster_doc['schedule']!=block['schedule'] or not roster_doc['normal_complete'] or len(roster_doc['subjects'])!=block['source_BO3']:
        raise ValueError('Normal independent source cohort differs from its exact schedule')
    exclude=set(read_json(verify(blind['preexisting_hashes']))['whole_source_and_trajectory_sha256'])
    with ZipFile(verify(metrics['source_archive'])) as archive:
        census=[]
        for i,subject in enumerate(roster_doc['subjects'],1):
            check()
            census.append(census_source(archive,subject,exclude,engine.cards,engine.attacks,blind['fold_seed'],entry['cohort']))
            if i==1 or i%128==0 or i==len(roster_doc['subjects']):
                atomic_json(run/'progress.json',{'at':utcnow(),'stage':'deduplicate_whole_BO3',
                    'scanned':i,'target':len(roster_doc['subjects']),'opened':False})
        if any(r['duplicate'] for r in census):
            raise ValueError('Independent source overlaps a whole historical trajectory')
        cp=run/'SOURCE_CENSUS.jsonl'; journal=run/'VALIDATION_PAIRS.jsonl'; journal.touch(exist_ok=False)
        for row in census:
            append_series(cp,row)
        chosen=[r for r in census if r['selected']]
        for i,row in enumerate(chosen,1):
            check()
            append_series(journal,pair_row(archive,row,roster,seed,assets,shared,blind['search'],check))
            if i==1 or i%8==0 or i==len(chosen):
                atomic_json(run/'progress.json',{'at':utcnow(),'stage':p['mode'],'scored':i,'target':len(chosen),
                    'source_BO3':len(census),'opened':False})
    atomic_json(run/'METRICS_INDEX.json',{'at':utcnow(),'complete':True,'source_BO3':len(census),'paired_source_BO3':len(chosen),
        'protocol':p['validation_protocol'],'mode':p['mode'],'journal':ref(journal),'census':ref(cp)})


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
