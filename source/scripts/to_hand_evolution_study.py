"""Prospectively audit attack access through either visible energy or evolution."""
import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np
import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.to_hand_evolution_opportunity import candidate
from scripts import to_hand_opportunity_study as base
from scripts.damage_counter_expansion import collected, ledger
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import rank
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.target_selection_audit import STUDY
from scripts.target_selection_control import publish


def coverage(rows,previous):
    groups=defaultdict(list)
    counts=Counter()
    for item in rows:
        task=item['task']
        old=previous[item['trace']]
        changed=bool(item['different_logged_choices'])
        was=bool(old['different_logged_choices'])
        any_change=was or changed
        groups[task['opponent'],task['seat']].append(int(any_change))
        counts['energy_BO3']+=was
        counts['evolution_BO3']+=changed
        counts['union_BO3']+=any_change
    rng=np.random.default_rng(20261204518)
    samples=np.stack([rng.choice(v,size=(20000,len(v))).mean(axis=1) for v in groups.values()])
    bounds=np.quantile(samples.mean(axis=0),[.025,.975]).tolist()
    return {'counts':dict(counts),'union_rate':float(np.mean([np.mean(v) for v in groups.values()])),
            'source_stratified_bootstrap_95':bounds}


def freeze(s,p):
    if p['status']!='pick_mechanics_complete':
        raise ValueError('The visible-energy study must be sealed first')
    old=read_json(verify(p['pick_mechanics_binding']))
    source=read_json(verify(p['pick_mechanics_review']))
    if source['screened_sources']!=384:
        raise ValueError('Use the same fixed complete source universe')
    budget=authorize(s,1,5400)
    dest=STUDY/'TO_HAND_EVOLUTION_BINDING.json'
    atomic_json(dest,{'at':utcnow(),'energy_result':p['pick_mechanics_review'],
        'development_pool':p['expansion_review'],'calibration_protocol':old['calibration_protocol'],
        'prior_energy_public_rows':source['public_eligibility_journal'],
        'runtime':[*old['runtime'],ref(ROOT/'ptcg_lab/to_hand_evolution_opportunity.py'),ref(Path(__file__).resolve())],
        'candidate':'During the original one-card visible looking selection, choose an evolution that the current Active could reach using only visible resources already held, including an eligible Rare Candy route. At least 50 more payable base damage and at least 100 resulting base damage. The native engine must confirm any actual play, attack and damage.',
        'coverage':'Exact first differing action on whole factual frozen-DH1 source, before any counterfactual state divergence. Count union with the fixed energy candidate. This is a necessary exposure envelope for policies that may only enable either fixed proposal, not a strength estimate.',
        'run_native_if':'Only if the conservative upper coverage can reach 5 pp, sample up to 24 registered source roots and four shared public worlds. Otherwise report that the current measured coverage does not support pursuing these narrow variants as a five-point improvement.',
        'limit_seconds':5400,'max_paired_sources':24,'worlds_per_root':4,'budget':budget})
    p['evolutions_binding']=ref(dest)
    s['budget_used']['new_workspace_artifacts_gib']+=dest.stat().st_size/GIB
    publish(s,p,'pick_evolution_ready','Measure the fixed alternate TO_HAND proposal and the joint eligibility ceiling')
    print(p['evolutions_binding'],flush=True)


def run(s,p):
    if p['status']!='pick_evolution_ready':
        raise ValueError('TO_HAND evolution does not have a sealed run')
    started=time.monotonic()
    model=read_json(verify(p['evolutions_binding']))
    for a in model['runtime']:
        verify(a)
    old={r['trace']:r for r in ledger(model['prior_energy_public_rows'])}
    raw=collected(p)
    if len(raw)!=384 or set(old)!={r['source_trace_sha256'] for r in raw}:
        raise ValueError('Evolution and energy must use the same authenticated BO3 universe')
    limit=model['limit_seconds']
    cap=authorize(s,1,limit)
    run_id=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh6-pick-evo_'+uuid4().hex[:6]
    output=ROOT/'runs'/run_id;output.mkdir()
    job={'run_id':run_id,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
         'job_kind':'DH6_to_hand_evolution','limit_seconds':limit}
    with JOB_LOCK.open('x',encoding='utf-8') as f:json.dump(job,f)
    account={'run_id':run_id,'mode':'pick_evolution'}
    p['runs'].append(account)
    atomic_json(output/'REGISTRATION.json',{'at':utcnow(),'identity':job,'binding':p['evolutions_binding'],'budget':cap})
    used=s['budget_used']
    used['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
    s.update(active_job=job,active_run_id=run_id)
    publish(s,p,'pick_evolution_active','Count source envelopes before any optional paired native evaluation')
    print(job,flush=True)
    def check():
        if time.monotonic()-started>=limit-25:raise TimeoutError('The TO_HAND alternate screen hit its bound')
    failure=None
    try:
        cfg=read_json(verify(model['calibration_protocol']))
        runtime,engine,prior=components(cfg)
        panel=read_json(verify(cfg['official_formal_binding']))
        store=output/'ELIGIBILITY.jsonl';native=output/'PAIRED_CURRENT_TURN.jsonl'
        rows=[]; labels=Counter()
        with patch.object(base,'candidate',candidate):
            for source in raw:
                check()
                row=base.enumerate_roots(source,engine.cards,engine.attacks)
                append_series(store,row);rows.append(row)
            screen=coverage(rows,old)
            authorized=screen['source_stratified_bootstrap_95'][1]>=.05
            if authorized:
                roster=sorted((r for r in rows if r['eligible']),key=lambda x:rank(str(x['task']['policy_seed']),'DH6_visible_evolution_source_priority',0))
                for case in roster[:model['max_paired_sources']]:
                    result=base.score(case,runtime,engine,prior,panel,model['worlds_per_root'],check)
                    append_series(native,{**case,**result});labels[result['classification']]+=1
        final=STUDY/'TO_HAND_EVOLUTION_RESULT.json'
        atomic_json(final,{'at':utcnow(),'binding':p['evolutions_binding'],'source_BO3':len(rows),
            'candidate_eligible_sources':sum(r['eligible']>0 for r in rows),'candidate_eligible_prompts':sum(r['eligible'] for r in rows),
            'paired_authorized_by_frozen_coverage':authorized,'eligible_control':screen,'native_labels':dict(labels),
            'eligibility_journal':ref(store),'native_journal':ref(native) if native.exists() else None,'training_steps':0,'formal_BO3':0})
        p['evolutions_review']=account['result']=ref(final)
        print(p['evolutions_review'],screen,dict(labels),flush=True)
    except Exception as exc:failure=str(exc)
    finally:
        spent=time.monotonic()-started
        proof=output/'attempts.json'
        atomic_json(proof,[{'status':'failed' if failure else 'complete','counted_execution_seconds':spent,'failure':failure}])
        account['attempt']=ref(proof)
        used['cpu_job_wall_hours']+=spent/3600
        used['new_workspace_artifacts_gib']+=(sum(f.stat().st_size for f in output.rglob('*') if f.is_file())
            +(verify(account['result']).stat().st_size if 'result' in account else 0))/GIB
        if read_json(JOB_LOCK)!=job:raise ValueError('Alternate source run identity no longer matches')
        s.update(active_job=None,active_run_id=None,last_run_id=run_id)
        publish(s,p,'pick_evolution_failed' if failure else 'pick_evolution_complete',
                'Assess the measured envelope alongside the damage-counter evidence before considering training')
        JOB_LOCK.unlink()
    if failure:raise RuntimeError(failure)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('freeze','run'))
    args=parser.parse_args()
    with exclusive(LOCK):
        s=state_for_study();p=s['forward_phases']['DH6']
        freeze(s,p) if args.mode=='freeze' else run(s,p)
