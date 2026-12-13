"""Run the attack route factorial on the original resident Linux archive."""
from collections import Counter
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs4_attack_follow import GUARDS
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.hs4_attack_follow_worker import trace_source
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import ref,verify
from scripts.hs4_response_fit import finalize,worker_inputs
import json


def main():
    torch.set_num_threads(1)
    _,job,out,cfg,roster,paths,deadline=worker_inputs('HS4_attackfollow_development')
    if len(paths)!=1:
        raise ValueError('Expected the exact one resident archive')
    cases=read_json(verify(cfg['panel']))['subjects']
    prior={r['source_SHA256']:r['banks'] for r in map(json.loads,verify(cfg['original_pairs']).read_bytes().splitlines())}
    schedule=read_json(verify(cfg['fresh_schedule'])); context=load_models(cfg,roster,roster['linux_native'])
    path=out/'DEVELOPMENT_ROUTES.jsonl'; total=Counter(); shared=[]
    def check():
        if time.time()>=deadline:
            raise TimeoutError('Frozen Linux causal route ticket finished')
    with ZipFile(paths[0]) as archive:
        for i,subject in enumerate(cases,1):
            result=trace_source(archive,subject,roster,context,cfg['native'],schedule['policy_seed'],shared,prior[subject['source_SHA256']],check)
            counts=Counter(world['status'] for world in result['traces']); total.update(counts)
            append_series(path,result)
            if i==1 or i%4==0 or i==len(cases):
                atomic_json(job/'progress.json',{'at':utcnow(),'stage':'linux_attack_route_factorial','sources_done':i,
                    'target':len(cases),'world_status_counts':dict(total),'new_holdout_reads':0})
            if i==1 and counts!=Counter(complete=cfg['worlds']):
                raise ValueError('Linux failed reproducing the original evaluator windows and terminal scores on the fixture')
    finalize(job,out,{'complete':True,'protocol':cfg['self_ref'],'journal':ref(path),'original_diagonal_parity':dict(total),
                      'source_count':len(cases),'public_rule_candidates':list(GUARDS),'new_holdout_reads':0})


if __name__=='__main__':
    main()
