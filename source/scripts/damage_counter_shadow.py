"""Measure how often the split allocation could change a full factual BO3."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np

from ptcg_lab.damage_counter_plan import DamageAllocation, allocation, effect_identity
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.damage_counter_expansion import collected
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.target_selection_audit import STUDY


def check_series(source,task,metadata):
    with gzip.open(verify(source),'rt',encoding='utf-8') as f:
        episode=json.load(f)
    seat=task['seat']
    steps=episode['steps']
    previous=None
    shadow=None
    changes=[]
    opportunities=0
    for step,states in enumerate(steps[:-1]):
        node=states[seat]
        obs=node['observation']
        if node['status']!='ACTIVE' or not obs or not obs.get('select'):
            if any(x['status']=='ACTIVE' for x in states):
                previous,shadow=None,None
            continue
        if obs['select']['context']!=14:
            previous,shadow=None,None
            continue
        key=effect_identity(obs)
        if key!=previous:
            previous=key
            program=allocation(obs,metadata)
            shadow=DamageAllocation(None,obs,metadata,program) if program else None
            opportunities+=bool(program)
        if shadow is None:
            continue
        action=steps[step+1][seat]['action']
        if isinstance(action,dict):
            action=action['action']
        new=shadow.override(obs,action)
        if sorted(new)!=sorted(action):
            changes.append({'step':step,'round':obs['current']['round'],'counter_budget':obs['select']['remainDamageCounter'],
                            'baseline':action,'program':new})
            shadow=None
    return {'opportunities':opportunities,'effects_where_program_first_diverged':changes}


def measure(rows,metadata):
    groups=defaultdict(list)
    result=[]
    for r in rows:
        facts=check_series(r['source'],r['task'],metadata)
        hit=bool(facts['effects_where_program_first_diverged'])
        task=r['task']
        groups[task['opponent'],task['seat']].append(int(hit))
        result.append({'task':task,'source':r['source'],'trace_sha256':r['source_trace_sha256'],**facts})
    rng=np.random.default_rng(202612042405)
    means=np.stack([rng.choice(group,size=(20000,len(group))).mean(axis=1) for group in groups.values()])
    distribution=means.mean(axis=0)
    return {'sources':len(result),'observed_BO3_first_divergence':sum(bool(f['effects_where_program_first_diverged']) for f in result),
            'rate':float(np.mean([np.mean(g) for g in groups.values()])),
            'bootstrap_95':np.quantile(distribution,[.025,.975]).tolist(),
            'opportunity_effects_total':sum(f['opportunities'] for f in result),
            'all_first_divergences':sum(len(f['effects_where_program_first_diverged']) for f in result),'rows':result}


if __name__=='__main__':
    state=read_json(AUTONOMY/'state.json')
    phase=state['forward_phases']['DH6']
    assert phase['status']=='expansion_complete'
    plan=read_json(verify(phase['expansion_binding']))
    cfg=read_json(verify(plan['calibration_protocol']))
    direct=read_json(verify(cfg['DH1_protocol']))
    meta={entry['cardId']:entry for entry in read_json(verify(direct['card_metadata']))['cards']}
    output=STUDY/'SPLIT_KO_PUBLIC_DIVERGENCE.json'
    if output.exists():
        raise FileExistsError(output)
    result=measure(collected(phase),meta)
    atomic_json(output,{'at':utcnow(),'expansion':phase['expansion_review'],'runtime':ref(Path(__file__).resolve()),
        'scope':'Factual DH1-off BO3 trajectory, with purely legal public shadow plan. An intervening deployment change may alter later states. Whether an always-split policy can change at all by first divergence is a coverage ceiling for policies that only enable this same program, not measured strength.',
        **result})
    print({k:v for k,v in result.items() if k!='rows'},flush=True)
