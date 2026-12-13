"""Check the archived factual A routes against prior next-own-turn simulations."""
from collections import Counter
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_continuity_control import STUDY
from scripts.hs4_attack_continuity_worker import factual_trace
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_register import ref,verify


def main():
    started=time.monotonic()
    parent=ref(STUDY/'DEVELOPMENT_PROTOCOL.json'); cfg=read_json(verify(parent))
    old=read_json(verify(cfg['inventory']))['development_only']
    rows=[]; labels=('opponent_prize','own_next_prize','own_next_attack')
    for cohort in old:
        pair_journal=(read_json(verify(cohort['same_platform_causal_replay']))['journal']
                      if 'same_platform_causal_replay' in cohort else cohort['native_pairs'])
        simulated={r['source_SHA256']:r for r in map(json.loads,verify(pair_journal).read_bytes().splitlines())}
        subjects=read_json(verify(cohort['panel']))['subjects']; bound=cohort['archive']
        with ZipFile(verify({k:bound[k] for k in ('path','sha256')})) as archive:
            for subject in subjects:
                if time.monotonic()-started>180:
                    raise TimeoutError('Old factual label audit exceeded its accounting cap')
                digest,ep=source_episode([archive],subject); aligned,_=extract_aligned(ep,digest,native_archive=True)
                if digest!=subject['source_SHA256'] or trajectory_sha(aligned)!=subject['public_trajectory_SHA256']:
                    raise ValueError('Archived factual trajectory is not the exact simulated source')
                old_result=simulated[digest]
                ix=next(i for i,(a,t) in enumerate(aligned) if a['step']==subject['selected']['step'])
                actual=factual_trace(ep,aligned,ix,cfg['analysis']['practical_damage'])
                factual=(actual['prize_windows'][1].get('opponent',0)>0,actual['prize_windows'][2].get('A',0)>0,
                         actual['next_own_attack_executed'])
                response={}
                for judge in ('old','rule'):
                    branch='old_old_A' if judge=='old' else 'rule_rule_A'
                    seq=[w['arms'][branch]['A'] for w in old_result['traces'] if w['status']=='complete']
                    numerators=[(x['prize_windows'][1].get('opponent',0)>0,x['prize_windows'][2].get('A',0)>0,
                                 bool(x['attack_ids'][2])) for x in seq]
                    response[judge]=dict(zip(labels,[sum(n[k] for n in numerators)/len(seq) for k in range(3)],strict=True))
                rows.append({'source':digest,'cohort':cohort['label'],'actual_next_own_status':actual['next_own_status'],
                    'factual':dict(zip(labels,factual,strict=True)),'previous_restored_A_prediction':response})
    if len(rows)!=126 or len({r['source'] for r in rows})!=126:
        raise ValueError('Unintended overlap in prior factual dataset')
    stats={}
    for name in labels:
        ys=[r['factual'][name] for r in rows]; average=sum(ys)/len(ys)
        pred={judge:[r['previous_restored_A_prediction'][judge][name] for r in rows] for judge in ('old','rule')}
        stats[name]={'fact_rate':average,'old_and_rule':{judge:{'mean':sum(p)/len(p),
            'bias':sum(p)/len(p)-average,'Brier':sum((truth-x)**2 for truth,x in zip(ys,p,strict=True))/len(p)}
             for judge,p in pred.items()}}
    target=STUDY/'HISTORICAL_REAL_PATH_AUDIT.json'
    if target.exists():
        raise FileExistsError(target)
    atomic_json(target,{'at':utcnow(),'protocol':parent,'data_scope':'Previously opened, no new release credit. Simple per-source rates. Complete fresh prospective calibration still required.',
                        'source_count':len(rows),'factual_statuses':dict(Counter(r['actual_next_own_status'] for r in rows)),
                        'labels':stats,'sources':rows,'elapsed_cpu_seconds':time.monotonic()-started})
    print(json.dumps({'archive':ref(target),'sources':len(rows),'labels':stats}),flush=True)


if __name__=='__main__':
    main()
