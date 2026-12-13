"""Evaluate one deterministic legal perturbation without reading opponent hands."""
from contextlib import ExitStack
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs1_search_agent import assert_memory,memory_snapshot
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs3_hand_reset import IncompatiblePublicRoot
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.hs4_loss_choices import score_options
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs4_boss_worker import bank
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import ref,verify
from scripts.hs4_response_fit import finalize,worker_inputs


def run_source(archives,subject,roster,context,cfg,shared,check):
    repair,spec,engine,_,responder=context
    digest,replay=source_episode(archives,subject); aligned,_=extract_aligned(replay,digest,native_archive=True)
    if digest!=subject['source_SHA256'] or trajectory_sha(aligned)!=subject['public_trajectory_SHA256']:
        raise ValueError('Native pair source differs from sealed screen')
    bystep={}
    for root in subject['roots']:
        bystep.setdefault(root['step'],[]).append(root)
    seat=subject['candidate_seat']; base=ZoneMemoryAgent(roster['A'],seat,subject['policy_seed']+2*subject['series_id']+seat)
    if shared:
        base.model,base.features=shared
    belief=IndexedHandBelief(spec['opponent_deck_priors']); output=[]; calls=0
    for actor,labels in aligned:
        step=actor['step']
        if step>max(bystep):
            break
        if actor['seat']!=seat:
            continue
        check(); obs=actor['observation']; action,_=base.choose_with_decision(obs)
        if not shared:
            shared[:]=[base.model,base.features]
        factual=replay['steps'][step+1][seat]['action']; factual=factual['action'] if isinstance(factual,dict) else factual
        if action!=factual:
            raise ValueError(f'Frozen A did not match official replay at {subject["series_id"]}:{step}')
        calls+=1; belief.update(obs)
        if step not in bystep:
            continue
        proposal=repair.proposal(belief,obs,base.deck); token=replay['steps'][step][seat]['observation'].get('search_begin_input')
        alternatives=score_options(obs,(engine.cards,engine.attacks),action)
        memory=memory_snapshot(base)
        for root in bystep[step]:
            label=root['mechanism']; alt=alternatives[label]
            if (not alt['risk'] or alt['alternative']!=root['alternative'] or action!=root['A_action']
                    or labels['public_sha256']!=root['public_SHA256'] or action==[alt['alternative']]):
                raise ValueError('Counterfactual proposal differs from the sealed visible alternative')
            row={**root,'status':'missing_token' if not token else 'unsupported_public_worlds','banks':{}}
            if proposal is not None and token:
                world,seeds=proposal.bank(f'loss:{cfg["world_seed"]}:{digest}:{step}:{label}','score-public',cfg['worlds'])
                panel=[('A',tuple(action),None),('A',(alt['alternative'],),None)]
                try:
                    for name,policy in (('old_responder',responder),('rule_responder',None)):
                        _,scored=bank(engine,obs,token,panel,[0,1],world,seeds,base,policy,cfg,True,check)
                        row['banks'][name]={'A':scored['0'],'alternative':scored['1']}
                    row['status']='complete'
                except IncompatiblePublicRoot:
                    row.update(status='native_incompatible',banks={})
            assert_memory(memory,memory_snapshot(base)); output.append(row)
    base.close()
    if len(output)!=len(subject['roots']):
        raise ValueError('Frozen root plan did not reach every sampled action')
    return {**subject,'roots':output,'A_parity_calls':calls}


def main():
    torch.set_num_threads(1)
    _,job,output,cfg,roster,paths,deadline=worker_inputs('HS4_losses_development')
    source=read_json(verify(cfg['paired_sources'])); subjects=source['subjects']
    context=load_models(cfg,roster,roster['linux_native']); shared=[]; root_count=0
    path=output/'PAIRED_BO3.jsonl'
    def check():
        if time.time()>=deadline:
            raise TimeoutError('One-action counterfactual ticket reached the hard work reserve')
    with ExitStack() as stack:
        archives=[stack.enter_context(ZipFile(path)) for path in paths]
        for i,subject in enumerate(subjects,1):
            row=run_source(archives,subject,roster,context,cfg['native'],shared,check); root_count+=len(row['roots'])
            append_series(path,row)
            if i==1 or i%4==0 or i==len(subjects):
                atomic_json(job/'progress.json',{'at':utcnow(),'stage':'single_legal_action_counterfactuals',
                    'complete_BO3':i,'target_BO3':len(subjects),'complete_roots':root_count,'new_training_steps':0,'fresh_holdout_opened':0})
    finalize(job,output,{'complete':True,'protocol':cfg['self_ref'],'sources':len(subjects),'roots':root_count,
        'source_journal':ref(path),'optimizer_steps':0,'fresh_holdout_opened':0,'formal_BO3':0})


if __name__=='__main__':
    main()
