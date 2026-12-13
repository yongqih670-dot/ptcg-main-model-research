"""Resolve the nine known looking-zone roots without changing a policy input."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))

from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_register import ref,verify
from scripts.panel_response_worker import material_check,native_root,source_context


def check_case(row,case,runtime,legacy,candidate,engine,deadline):
    from ptcg_lab.direct_hand_agent import DirectHandAgent
    from ptcg_lab.hs1_replay_labels import canonical_sha
    from ptcg_lab.own_looking_prior import inventory_view

    path=verify(row['source']); digest=row['source']['sha256']; task=row['task']; seat=task['seat']
    with gzip.open(path,'rt',encoding='utf-8') as stream:episode=json.load(stream)
    aligned,_,steps,frames,_=source_context(episode,digest); actor=DirectHandAgent(runtime,seat,task)
    for item,label in aligned:
        if time.time()>deadline-15:raise TimeoutError('Bounded looking inventory check')
        if item['seat']!=seat:continue
        obs=item['observation']; fact=frames[label['visual_index']+1]['selected']; before=canonical_sha(obs)
        if actor.choose(obs)!=fact:raise ValueError('Frozen DH1-off replay changed its selected action')
        if item['step']==case['step']:break
    else:raise ValueError('Known bound source root is missing')
    belief=actor.tracker._pf1_belief; old=legacy.proposal(belief,obs,actor.deck); new=candidate.proposal(belief,obs,actor.deck)
    if new is None:raise ValueError('The repaired prior did not support the registered root')
    truth=label['opponent_hand']; cond=new.condition(truth)
    if cond is None:raise ValueError('The repaired joint law could not condition on the known current hand')
    key=f'{digest}:{item["step"]}:factual_hand_calibration'; bank,seeds=new.bank(key,'independent-risk',8,cond)
    if case['rescue']:
        if old is not None or inventory_view(belief,obs,actor.deck) is obs:
            raise ValueError('Expected exactly a newly closing visible inventory')
        own=frames[label['visual_index']]['current']['players'][seat]; view=obs['current']['players'][seat]
        hidden=Counter(c['id'] for c in own['deck'])+Counter(c['id'] for c,p in zip(own['prize'],view['prize'],strict=True) if p is None)
        if Counter(new.constraints['own_pool'])!=hidden or before!=canonical_sha(obs):
            raise ValueError('Recovered inventory does not match the isolated native reference')
    else:
        if old is None or inventory_view(belief,obs,actor.deck) is not obs:
            raise ValueError('An already supported control was altered')
        old_cond=old.condition(truth)
        if old_cond is None or old.bank(key,'independent-risk',8,old_cond)!=(bank,seeds):
            raise ValueError('An unaffected legal world or RNG changed')
    token=steps[item['step']][seat]['observation']['search_begin_input'].encode('ascii')
    matches=0
    for world,seed in zip(bank,seeds,strict=True):
        try:
            material_check(world,new,truth); root=native_root(engine,obs,token,world,seed)
            engine.reset_branch_rng(seed)
            # Test the exact historical full action, with no ranking or risk labels.
            next_state=engine.step(root,fact)
            if next_state['observation']['current']['yourIndex'] not in (0,1):raise ValueError('Invalid resulting physical actor')
            matches+=1
        finally:engine.end()
    return {**case,'source':row['source'],'prior_before_supported':old is not None,'same_frozen_action':True,
            'public_prompt_unchanged':before==canonical_sha(obs),'native_worlds_with_ordered_legal_menu_and_step':matches,
            'unchanged_world_bank':not case['rescue']}


def worker(parameters):
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandRuntime
    from ptcg_lab.hs3_hand_reset import paired_native_engine
    from ptcg_lab.hs4_repaired_prior import PublicDeckPrior
    from ptcg_lab.own_looking_prior import OwnLookingPrior
    from scripts.panel_response_analysis import choose_rows

    p=read_json(parameters); source=read_json(verify(p['source_slice'])); torch.set_num_threads(1)
    for item in p['runtime']:verify(item)
    study=read_json(verify(p['protocol'])); prior_contract=read_json(verify(study['DH3_calibration']))
    binding=read_json(verify(prior_contract['official_formal_binding'])); runtime=DirectHandRuntime(ROOT,binding)
    model=read_json(verify(prior_contract['DH1_protocol'])); cards=read_json(verify(model['card_metadata']))['cards']
    decks=[d['cards'] for d in read_json(verify(model['training_prior']))['decks']]
    old=PublicDeckPrior(cards,decks); new=OwnLookingPrior(cards,decks); engine=paired_native_engine(verify(prior_contract['native_windows_paired']))
    rows=[]
    for case in source['cases']:
        row=case['bound_source']
        rows.append(check_case(row,{k:v for k,v in case.items() if k!='bound_source'},runtime,old,new,engine,p['deadline_unix']))
        atomic_json(parameters.parent/'PROGRESS.json',{'at':utcnow(),'checked_cases':len(rows),'total':len(source['cases'])})
    fixes=[r for r in rows if r['rescue']]; controls=[r for r in rows if not r['rescue']]
    if len(fixes)!=9 or len(controls)!=8 or any(r['native_worlds_with_ordered_legal_menu_and_step']!=8 for r in rows):
        raise ValueError('All nine prior repairs and eight parity controls are required')
    out=parameters.parent/'LOOKING_FIXTURE_RESULT.json'
    atomic_json(out,{'at':utcnow(),'source_slice':p['source_slice'],'recovered_roots':len(fixes),'unchanged_control_roots':len(controls),
        'native_repaired_worlds':sum(r['native_worlds_with_ordered_legal_menu_and_step'] for r in fixes),
        'native_unchanged_worlds':sum(r['native_worlds_with_ordered_legal_menu_and_step'] for r in controls),
        'same_frozen_actions':all(r['same_frozen_action'] for r in rows),'details':rows,'new_BO3_or_training_credit':0})
    print(ref(out),flush=True)


if __name__=='__main__':worker(Path(sys.argv[1]).resolve())
