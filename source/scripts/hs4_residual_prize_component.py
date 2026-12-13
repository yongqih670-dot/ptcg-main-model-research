"""Test the own Switch repair with identical public sample worlds."""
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
from ptcg_lab.hs1_search_agent import assert_memory,memory_snapshot,public_branch
from ptcg_lab.hs4_prize_response import RetreatAttackResponse
from ptcg_lab.hs4_switch_prize_response import OwnSwitchAttackResponse
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_prize_reply_component import root_actor
from scripts.hs4_prize_reply_validation import proposal_match
from scripts.hs4_prize_replay import policy_path
from scripts.hs4_register import ref,verify


def live_response(parent,engine,repaired):
    original=RetreatAttackResponse(parent,engine.cards,engine.attacks)
    return OwnSwitchAttackResponse(original,engine.cards,engine.attacks) if repaired else original


def main(path):
    torch.set_num_threads(1)
    p=read_json(path); run=path.parent
    cfg=read_json(verify(p['protocol'])); c=read_json(verify(p['component']))
    for runtime in c['runtime']:
        verify(runtime)
    previous=read_json(verify(cfg['prior_independent_protocol']))['search']
    cont=read_json(verify(cfg['continuity_protocol'])); roster=read_json(verify(cont['source_roster']))
    sample=read_json(verify(cfg['development_inventory']))
    assets=load_models(cont,roster,roster['windows_native']); repair,spec,engine,_,learned=assets
    parents={'old':learned,'rule':Rollout(engine)}
    audit=read_json(verify(c['audit']))
    data={r['source_SHA256']:r for r in map(json.loads,verify(audit['journal']).read_bytes().splitlines())}
    shared=[]; counts=Counter(); rows=run/'COMPONENT_PAIRS.jsonl'; rows.touch(exist_ok=False)
    def check():
        if time.time()>=p['deadline_unix']-60:
            raise TimeoutError('Fixed Switch component development ceiling')
    with ExitStack() as stack:
        archives={b['cohort']:stack.enter_context(ZipFile(verify(b['archive']))) for b in sample['blocks']}
        seeds={b['cohort']:read_json(verify(b['schedule']))['policy_seed'] for b in sample['blocks']}
        for i,s in enumerate(sample['subjects'],1):
            check(); cohort=s['cohort']; op=1-s['candidate_seat']
            d,_,_,_,view,token,action,deck,base,belief=root_actor(archives[cohort],s,roster,spec,seeds[cohort],shared,check)
            try:
                q=data[d]; proposal=repair.proposal(belief,view,deck); memory=memory_snapshot(base)
                root_key=s['selected']['public_sha256']; settings=cfg['audit']
                worlds,random=proposal.bank(f'calibration:{previous["rng"]["calibration"]}:{root_key}','score-calibration',previous['worlds'])
                expected=public_branch(view,view['current']['round'],[n['win'] for n in view['current']['players']]); tests=[]
                for k,(w,seed) in enumerate(zip(worlds,random,strict=True)):
                    try:
                        root=engine.begin(token.encode('ascii'),w)
                        if not proposal_match(root,expected):
                            raise ValueError('The matched public bank root differs from earlier experiments')
                        branches={}
                        for j,parent in parents.items():
                            policy=live_response(parent,engine,True)
                            r=policy_path(engine,root,view,op,action,policy,base,seed,settings,check)
                            stats=dict(policy.stats); counts.update({j+'/'+name:v for name,v in stats.items()})
                            stats['legal_attack_executed']=stats.get('resolved_attack',0)
                            branches[j]={'status':r['status'],'prizes':r.get('prizes'),'candidate_changes':stats}
                        tests.append({'previous':{j:q['public'][j][k].get('prizes') for j in parents},
                                      'candidate':{'responders':branches}})
                    finally:
                        engine.end()
                assert_memory(memory,memory_snapshot(base))
                append_series(rows,{k:q[k] for k in ('source_SHA256','opponent_id','candidate_seat','class','factual_prizes')}|{'pair':tests})
            finally:
                base.close()
            if i==1 or i%8==0 or i==len(data):
                atomic_json(run/'progress.json',{'at':utcnow(),'stage':'single_own_switch_repair',
                    'completed':i,'target':len(data),'component_events':dict(counts),'new_BO3_opened':0})
    atomic_json(run/'METRICS_INDEX.json',{'at':utcnow(),'journal':ref(rows),'source_BO3':len(data),'complete':True,
        'component':p['component'],'protocol':p['protocol'],'component_events':dict(counts)})


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
