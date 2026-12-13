"""Matched prize and true search-threshold testing of one response component."""
from contextlib import ExitStack
from functools import partial
import importlib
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
from scripts.hs4_prize_reply_component import root_actor
from scripts.hs4_prize_reply_validation import decision_leaf,proposal_match
from scripts.hs4_prize_replay import fact_line,policy_path
from scripts.hs4_register import ref,verify


def score(view,token,base,proposal,assets,actions,key,cfg,candidate,check,reference=None):
    _,_,engine,predictor,learned=assets
    parents={'old':learned,'rule':Rollout(engine)}
    cur=view['current']; seat=cur['yourIndex']
    origin=public_branch(view,cur['round'],[p['win'] for p in cur['players']])
    memory=memory_snapshot(base)
    banks={name:proposal.bank(f'{name}:{cfg["rng"][name]}:{key}',purpose,cfg['worlds']) for name,purpose in
           (('calibration','score-calibration'),('selection','select-public'),('terminal','score-terminal'))}
    if len({s for _,ss in banks.values() for s in ss})!=3*cfg['worlds']:
        raise ValueError('Outcome, selection and terminal random domains overlap')
    archive={}; picks={}; terminal={}
    for arm in ('prior','corrected'):
        archive[arm]={}; leaf={}
        for judge,parent in parents.items():
            def response():
                old=RetreatAttackResponse(parent,engine.cards,engine.attacks)
                return candidate(old,engine.cards,engine.attacks) if arm=='corrected' else old

            public,seeds=banks['calibration']; prizes=[]
            for world,seed in zip(public,seeds,strict=True):
                check()
                try:
                    state=engine.begin(token.encode('ascii'),world)
                    if not proposal_match(state,origin):
                        prizes.append(None); continue
                    data=policy_path(engine,state,view,1-seat,actions[0],response(),base,seed,cfg,check)
                    prizes.append(int(data['prizes']>0) if data['status']=='complete' else None)
                finally:
                    engine.end()
            archive[arm][judge]=prizes
            public,seeds=banks['selection']; pairs=[]
            for world,seed in zip(public,seeds,strict=True):
                check()
                try:
                    state=engine.begin(token.encode('ascii'),world)
                    if not proposal_match(state,origin):
                        continue
                    leaves=[decision_leaf(engine,state,view,base,response(),action,seed,cfg['action_limit'],check)
                            for action in actions]
                    if all(x is not None for x in leaves):
                        pairs.append(leaves)
                finally:
                    engine.end()
            leaf[judge]=score_leaves(predictor,pairs,seat) if pairs else []
        pairs=[pair for values in leaf.values() for pair in values]
        enough=len(pairs)>=cfg['minimum_selection_pairs'] and all(
            len(x)>=cfg['minimum_selection_each_judge'] for x in leaf.values())
        edge=sum(b-a for a,b in pairs)/len(pairs) if enough else None
        picks[arm]={'index':int(enough and edge>cfg['minimum_leaf_edge']),'edge':edge,'complete':len(pairs)}
    if reference:
        if archive['prior']!=reference['probability']['prior'] or picks['prior']!=reference['choice']['prior']:
            raise ValueError('Frozen retreat calibration or actual threshold choice does not reproduce')
        terminal=reference['terminal']
    else:
        public,seeds=banks['terminal']
        for judge,parent in parents.items():
            terminal[judge]=[]
            for world,seed in zip(public,seeds,strict=True):
                check()
                try:
                    state=engine.begin(token.encode('ascii'),world)
                    terminal[judge].append([play(engine,state,origin,seed,a,base,parent,'old',cfg,10,False,check)['terminal_score']
                        for a in actions] if proposal_match(state,origin) else [None,None])
                finally:
                    engine.end()
    assert_memory(memory,memory_snapshot(base))
    return {'probability':archive,'choice':picks,'terminal':terminal,'rng_streams_disjoint':True}


def pair_row(archive,row,roster,seed,assets,shared,cfg,candidate,check,reference=None):
    repair,spec,_,_,_=assets
    _,replay,aligned,index,view,token,first,deck,base,belief=root_actor(archive,row,roster,spec,seed,shared,check)
    try:
        _,_,facts=fact_line(replay,aligned,index); prior=repair.proposal(belief,view,deck)
        if not token or not prior:
            raise ValueError('Native public root lacks usable belief or token')
        observed=score(view,token,base,prior,assets,(first,[row['selected']['alternative']]),
                       row['selected']['public_sha256'],cfg,candidate,check,reference)
        return {k:row[k] for k in ('source_SHA256','cohort','opponent_id','candidate_seat','development_fold')}|facts|{'native':observed}
    finally:
        base.close()


def opened_screen(p,run,contract,study,roster,assets,candidate,check):
    inv=read_json(verify(study['development_inventory']))
    subjects=inv['subjects']; output=run/'JOINT_SCREEN.jsonl'; output.touch(exist_ok=False); shared=[]
    old={r['source_SHA256']:r for b in inv['blocks'] for r in map(json.loads,verify(b['pairs']).read_bytes().splitlines())}
    flips=0; bridges=0
    with ExitStack() as stack:
        archives={b['cohort']:stack.enter_context(ZipFile(verify(b['archive']))) for b in inv['blocks']}
        seeds={b['cohort']:read_json(verify(b['schedule']))['policy_seed'] for b in inv['blocks']}
        for i,row in enumerate(subjects,1):
            before=old[row['source_SHA256']]; c=row['cohort']
            found=pair_row(archives[c],row,roster,seeds[c],assets,shared,contract['search'],candidate,check,before['native'])
            if found['factual_prizes']!=before['factual_prizes']:
                raise ValueError('Archived factual prize observation differs')
            found['class']=row['class']
            prizes={arm:sum(v or 0 for values in data.values() for v in values) for arm,data in found['native']['probability'].items()}
            diff=found['native']['choice']['prior']['index']!=found['native']['choice']['corrected']['index']
            flips+=diff; bridges+=diff and prizes['corrected']>prizes['prior'] and found['factual_prizes']>0
            append_series(output,found)
            if i==1 or i%8==0 or i==len(subjects):
                atomic_json(run/'progress.json',{'at':utcnow(),'stage':'same_world_joint_development',
                    'completed':i,'target':len(subjects),'flips':flips,'observed_joint':bridges})
    atomic_json(run/'METRICS_INDEX.json',{'at':utcnow(),'protocol':p['protocol'],'complete':True,'source_BO3':len(subjects),
        'journal':ref(output),'reference_prize_and_selection_parity':len(subjects),'flips':flips,'joint_basic_count':bridges})


def independent(p,run,contract,roster,assets,candidate,check):
    e=p['source_blocks'][0]; block=read_json(verify(p['block'])); m=read_json(verify(e['metrics']))
    manifest=read_json(verify(m['source_manifest'])); engine=assets[2]
    if (manifest['schedule']!=block['schedule'] or not manifest['normal_complete']
            or len(manifest['subjects'])!=block['source_BO3']):
        raise ValueError('Independent complete source differs from precommitted schedule')
    seed=read_json(verify(block['schedule']))['policy_seed']; shared=[]
    forbidden=set(read_json(verify(contract['preexisting_hashes']))['whole_source_and_trajectory_sha256'])
    census=[]; out=run/'VALIDATION_PAIRS.jsonl'; out.touch(exist_ok=False)
    with ZipFile(verify(m['source_archive'])) as archive:
        for i,subject in enumerate(manifest['subjects'],1):
            check()
            census.append(census_source(archive,subject,forbidden,engine.cards,engine.attacks,contract['fold_seed'],e['cohort']))
            if i==1 or i%128==0 or i==len(manifest['subjects']):
                atomic_json(run/'progress.json',{'at':utcnow(),'stage':'deduplicate_whole_BO3','scanned':i,
                    'target':len(manifest['subjects']),'opened':False})
        if any(r['duplicate'] for r in census):
            raise ValueError('Independent validations have an old whole-source or trajectory overlap')
        cp=run/'SOURCE_CENSUS.jsonl'
        for row in census:
            append_series(cp,row)
        selected=[r for r in census if r['selected']]
        for i,row in enumerate(selected,1):
            check()
            append_series(out,pair_row(archive,row,roster,seed,assets,shared,contract['search'],candidate,check))
            if i==1 or i%8==0 or i==len(selected):
                atomic_json(run/'progress.json',{'at':utcnow(),'stage':p['mode'],'scored':i,'target':len(selected),
                    'source_BO3':len(census),'opened':False})
    atomic_json(run/'METRICS_INDEX.json',{'at':utcnow(),'complete':True,'source_BO3':len(census),
        'paired_source_BO3':len(selected),'protocol':p['validation_protocol'],'mode':p['mode'],
        'journal':ref(out),'census':ref(cp)})


def main(parameters):
    torch.set_num_threads(1)
    p=read_json(parameters); run=parameters.parent
    contract=read_json(verify(p.get('validation_protocol') or p['protocol']))
    for f in contract['runtime']:
        verify(f)
    study=read_json(verify(contract['audit_protocol'])); cont=read_json(verify(study['continuity_protocol']))
    roster=read_json(verify(cont['source_roster'])); assets=load_models(cont,roster,roster['windows_native'])
    module,attribute=contract['response_factory'].split(':')
    factory=getattr(importlib.import_module(module),attribute)
    candidate=partial(factory,**contract.get('factory_parameters',{}))
    def check():
        if time.time()>=p['deadline_unix']-60:
            raise TimeoutError('The fixed response test reached its reserve')
    if 'validation_protocol' in p:
        independent(p,run,contract,roster,assets,candidate,check)
    else:
        opened_screen(p,run,contract,study,roster,assets,candidate,check)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
