"""Summarize the archived DH6 paired label evidence by context and sampling stratum."""
from collections import Counter
import json
from pathlib import Path
from statistics import mean, median
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import read_json
from scripts.hs4_register import verify


def outcomes(rows):
    totals=Counter()
    for row in rows:
        totals['worlds']+=1
        a,b=(x['terminal'] for x in row['arms'])
        totals['terminal_pairs']+=None not in (a,b)
        totals['complete_effect_paths']+=all('complete_effect_path' in x for x in row['arms'])
        totals['pure_target_reorders']+=row['pure_target_reorder']
        totals['reorder_raw_terminal_conflicts']+=row['pure_target_reorder'] and None not in (a,b) and a!=b
        totals['reorder_raw_terminal_censored']+=row['pure_target_reorder'] and None in (a,b)
    return dict(totals)


def review(receipt):
    data=read_json(verify(receipt))
    rows=[]
    for journal in data['journals']:
        rows.extend(json.loads(line) for line in verify(journal).read_text(encoding='utf-8').splitlines())
    rows.sort(key=lambda r:r['case']['slot'])
    if len(rows)!=12 or [r['case']['slot'] for r in rows]!=list(range(12)):
        raise ValueError('Evidence does not include the full frozen panel')
    if [row['case'] for row in rows]!=read_json(verify(data['protocol']))['cases']:
        raise ValueError('Rescored sources differ from the original preregistration')
    result={}
    per_case=[]
    for row in rows:
        if 'batches' not in row:
            per_case.append({'case':row['case']['slot'],'unavailable':row.get('unavailable')})
            continue
        worlds=[v for banks in row['batches'].values() for batch in banks for v in batch]
        per_case.append({'case':row['case']['slot'],'context':row['case']['context_name'],
            'stratum':row['case']['stratum'],'historical_16':row['case']['old_pair_gains'],
            'initial_64':row['initial_64'],'final':row['final'],'grade':row['final_label'],
            'original_reproduction':row['historical_16_reproduction'],'facts':row['engine_factual_route'],
            'independent_batches':row['initial_batch_labels'],'paired_evidence':outcomes(worlds)})
    for context in ('TO_HAND','DAMAGE_COUNTER_ANY'):
        selected=[r for r in per_case if r.get('context')==context]
        total=Counter()
        for r in selected:total.update(r['paired_evidence'])
        groups={name:[r for r in selected if r['stratum']==name] for name in {r['stratum'] for r in selected}}
        group_result={k:{'sources':len(v),'labels':dict(Counter(r['grade'] for r in v))} for k,v in groups.items()}
        fact=Counter(r['facts'].get('stop','incompatible') for r in selected)
        fact_prefix=[r['facts']['matched_prefix'] for r in selected if 'matched_prefix' in r['facts']]
        result[context]={'scored_sources':len(selected),'native_pairs':dict(total),'strata':group_result,'fact_route_stop':dict(fact),
            'median_matched_fact_prefix':median(fact_prefix) if fact_prefix else None,
            'mean_final_paired_point_by_hand':{name:mean(values) for name in ('factual','other')
                if (values:=[r['final'][name]['paired_point'][0] for r in selected if name in r['final']])}}
    return {'precision':receipt,'cases':per_case,'context':result,
            'limits':'Historical selections include control enrichment. Calibration, factual route reconstruction and sampled long-horizon branch ranking are separate checks.'}
