"""Measure the single retreat route with unchanged public draws and A actions."""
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
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs1_search_agent import assert_memory,memory_snapshot
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.hs4_prize_response import RetreatAttackResponse
from ptcg_lab.hs4_replay_audit import decision_view,reconcile_visible
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs4_attack_worker import factual_action
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_prize_replay import policy_path
from scripts.hs4_register import ref,verify


def root_actor(archive,row,roster,spec,seed,shared,check):
    digest,replay=source_episode([archive],row); aligned,_=extract_aligned(replay,digest,native_archive=True)
    seat=row['candidate_seat']; selected=row['selected']
    if digest!=row['source_SHA256'] or trajectory_sha(aligned)!=row['public_trajectory_SHA256']:
        raise ValueError('Root differs from the authenticated census')
    base=ZoneMemoryAgent(roster['A'],seat,seed+2*row['series_id']+seat)
    if shared:
        base.model,base.features=shared
    belief=IndexedHandBelief(spec['opponent_deck_priors'])
    for i,(a,tag) in enumerate(aligned):
        if a['seat']!=seat:
            continue
        check(); view=a['observation']
        action,_=base.choose_with_decision(view); belief.update(view)
        if action!=factual_action(replay,a['step'],seat):
            raise ValueError('Frozen A differs from factual actions')
        if not shared:
            shared[:]=[base.model,base.features]
        if a['step']==selected['step']:
            if tag['public_sha256']!=selected['public_sha256'] or action!=selected['A_action']:
                raise ValueError('The public root differs')
            token=replay['steps'][a['step']][seat]['observation']['search_begin_input']
            return digest,replay,aligned,i,view,token,action,a['own_deck'],base,belief
    raise ValueError('Frozen A root was not reached')


def calibration_paths(engine,token,view,base,reply,worlds,seeds,first,settings,check):
    original=decision_view(view,view); seat=view['current']['yourIndex']; memory=memory_snapshot(base)
    tests=[]
    for world,random_seed in zip(worlds,seeds,strict=True):
        check()
        root=None
        try:
            root=engine.begin(token.encode('ascii'),world)
            status,_=reconcile_visible(original,decision_view(root['observation'],view),({},{}))
            if status!='matched':
                tests.append({'status':status}); continue
            result={'status':'matched','responders':{}}
            for judge,parent in reply.items():
                candidate=RetreatAttackResponse(parent,engine.cards,engine.attacks)
                path=policy_path(engine,root,view,1-seat,first,candidate,base,random_seed,settings,check)
                result['responders'][judge]={'status':path['status'],'prizes':path.get('prizes'),
                    'candidate_changes':dict(candidate.stats),'action_trace':path['trace']}
            tests.append(result)
        finally:
            if root is not None:
                engine.end()
    assert_memory(memory,memory_snapshot(base))
    return tests


def main(path):
    torch.set_num_threads(1)
    params=read_json(path); run=path.parent; component=read_json(verify(params['component_protocol']))
    diagnostic=read_json(verify(params['protocol'])); cfg=read_json(verify(diagnostic['continuity_protocol']))
    for item in component['runtime']:
        verify(item)
    roster=read_json(verify(cfg['source_roster'])); repair,spec,engine,_,learned=load_models(cfg,roster,roster['windows_native'])
    reply={'old':learned,'rule':Rollout(engine)}
    sample=[r for r in map(json.loads,verify(diagnostic['previous_census']).read_bytes().splitlines()) if r['selected']]
    audit=read_json(verify(component['replay_audit']))
    by_id={r['source_SHA256']:r for r in map(json.loads,verify(audit['journal']).read_bytes().splitlines())}
    if len(sample)!=192 or set(by_id)!={r['source_SHA256'] for r in sample}:
        raise ValueError('Expected the previous development roots only')
    seeds={name:read_json(verify(binding))['policy_seed'] for name,binding in diagnostic['source_schedules'].items()}
    journal=run/'COMPONENT_AUDIT.jsonl'; journal.touch(exist_ok=False); shared=[]; n=Counter()
    with ExitStack() as stack:
        archives={name:stack.enter_context(ZipFile(verify(binding))) for name,binding in diagnostic['source_archives'].items()}
        def check():
            if time.time()>=params['deadline_unix']-45:
                raise TimeoutError('Fixed component audit deadline')
        for k,row in enumerate(sample,1):
            check(); cohort=row['cohort']
            digest,_,_,_,view,token,action,deck,base,belief=root_actor(archives[cohort],row,roster,spec,seeds[cohort],shared,check)
            try:
                proposal=repair.proposal(belief,view,deck)
                if not proposal:
                    raise ValueError('Frozen root has no originally verified proposal')
                native=diagnostic['audit']
                bank,seeds_draw=proposal.bank(f'continuity-mechanics:{native["original_mechanics_seed"]}:{digest}:{row["selected"]["step"]}',
                                             'label-mechanics',native['worlds'])
                scores=calibration_paths(engine,token,view,base,reply,bank,seeds_draw,action,native,check)
                previous=by_id[digest]
                compare=[{'previous':{j:b.get('responders',{}).get(j,{}).get('prizes') for j in reply},'candidate':after}
                         for b,after in zip(previous['arms']['public'],scores,strict=True)]
                append_series(journal,{**{key:row[key] for key in ('source_SHA256','opponent_id','candidate_seat','development_fold')},
                              'factual_prizes':previous['factual_prizes'],'pair':compare})
                for w in scores:
                    for j,r in w.get('responders',{}).items():
                        n[j+'/executed']+=r['candidate_changes'].get('legal_attack_executed',0)
            finally:
                base.close()
            if k==1 or k%8==0:
                atomic_json(run/'progress.json',{'at':utcnow(),'stage':'public_only_retreat_response','completed':k,'target':len(sample),
                                                  'patch_executed':dict(n),'independent_BO3_opened':0})
    atomic_json(run/'METRICS_INDEX.json',{'at':utcnow(),'protocol':params['protocol'],'component_protocol':params['component_protocol'],
                'complete':True,'source_BO3':len(sample),'journal':ref(journal),'changed_attack_paths':dict(n)})


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
