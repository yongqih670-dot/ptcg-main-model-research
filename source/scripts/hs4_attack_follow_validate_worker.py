"""Generate and score a new fixed local BO3 source panel without transport."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import os
import shutil
import sys
import time
from zipfile import ZIP_STORED,ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['CUDA_VISIBLE_DEVICES']=''

import torch
from ptcg_lab import evaluate
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.hs4_attack_follow_worker import trace_source
from scripts.hs4_attack_worker import panel,scan
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import ref,verify


def progress(run,phase,**data):
    atomic_json(run/'progress.json',{'at':utcnow(),'stage':phase,**data})


def generate(run,out,schedule,contract,check):
    spec={'matchups':[{'candidate':schedule['A'],'reference':v['policy'],'cell_id':v['opponent_id'],
                        'series_count':v['BO3'],'family':v['family']} for v in schedule['opponents']],
          'series_count':schedule['source_BO3'],'policy_seed':schedule['policy_seed'],'workers':2,
          'save_all_replays':True,'reference_process_isolation':True,'PF1_stream_replay':True}
    info={}
    for row in evaluate.run_rows(spec,range(spec['series_count']),out):
        check(); index=row['series_id']; seat=index%2; cell=evaluate.series_config(spec,index)
        if (index in info or row['statuses']!=['DONE','DONE'] or row['result']=='error' or row['candidate_seat']!=seat
                or row['cell_id']!=cell['cell_id'] or row['names'][seat]!=schedule['A']['id']
                or row['names'][1-seat]!=cell['reference']['id'] or row['policy_invalid_count']
                or row['internal_random_fallback_count']):
            raise ValueError(f'Official fresh source {index} failed reliability or identity')
        episode=out/f'episode-{index:05d}.json.gz'
        info[index]={'series_id':index,'candidate_seat':seat,'opponent_id':row['cell_id'],
                     'family':cell['family'],'replay':episode.relative_to(ROOT).as_posix()}
        append_series(out/'series.jsonl',row)
        if len(info)%16==0 or len(info)==1:
            progress(run,'fresh_complete_BO3',done=len(info),target=spec['series_count'],paired_scores_read=0)
    ids=sorted(info)
    if ids!=list(range(spec['series_count'])):
        raise ValueError('New source pool is incomplete')
    cases=[info[i] for i in ids]
    manifest=run/'SOURCE_MANIFEST.json'; archive=run/'COMPLETE_SOURCE_REPLAYS.zip'
    atomic_json(manifest,{'at':utcnow(),'schedule':contract['fresh_schedule'],'subjects':cases,
                         'normal_complete':True,'official_game_seed_exposed':False})
    with ZipFile(archive,'x',compression=ZIP_STORED) as package:
        for subject in cases:
            check(); package.write(ROOT/subject['replay'],subject['replay'])
    return manifest,archive,cases


def main(param_file):
    params=read_json(param_file); run=param_file.parent; torch.set_num_threads(1)
    deadline=params['deadline_unix']; cfg=read_json(verify(params['protocol']))
    settings=cfg['validation']; native=cfg['native']
    for binding in cfg['runtime_bindings']:
        verify(binding)
    roster=read_json(verify(cfg['source_roster'])); schedule=read_json(verify(cfg['fresh_schedule']))
    exclude=read_json(verify(cfg['exclusion_index']))
    out=run/'source'; out.mkdir()
    def check():
        if time.time()>=deadline-45:
            raise TimeoutError('Follow-up local CPU work reserve reached')
        if shutil.disk_usage(ROOT).free<cfg['free_reserve_bytes']:
            raise OSError('The workspace physical reserve was reached')
    manifest,archive,subjects=generate(run,out,schedule,cfg,check)
    context=load_models(cfg,roster,roster['windows_native']); engine=context[2]
    found=[]; seen=set(exclude['keys'])
    census=run/'FRESH_CENSUS.jsonl'; selected=run/'FROZEN_SOURCE_PANEL.json'; journal=run/'FRESH_ROUTE_PAIRS.jsonl'
    with ZipFile(archive) as stream:
        for i,row in enumerate(subjects,1):
            check(); info=scan(stream,row,seen,engine,settings); found.append(info); append_series(census,info)
            if i%64==0 or i==1:
                progress(run,'new_source_deduplication',done=i,target=len(subjects),paired_scores_read=0)
        cases=panel(found,settings); unique=sum(not r['duplicate'] for r in found)
        atomic_json(selected,{'at':utcnow(),'protocol':params['protocol'],'census':ref(census),'subjects':cases,
            'unique_complete_BO3':unique,'duplicates':len(found)-unique})
        shared=[]; journal.touch(exist_ok=False); traced=Counter()
        for i,row in enumerate(cases,1):
            check(); detail=trace_source(stream,row,roster,context,native,schedule['policy_seed'],shared,None,check)
            append_series(journal,detail); traced.update(w['status'] for w in detail['traces'])
            if i%4==0 or i==1:
                progress(run,'independent_native_pairs',done=i,target=len(cases),source_BO3=len(found),statuses=dict(traced))
    result=run/'metrics.json'
    atomic_json(result,{'at':utcnow(),'protocol':params['protocol'],'source_manifest':ref(manifest),'source_archive':ref(archive),
        'source_score_journal':ref(out/'series.jsonl'),'census':ref(census),'panel':ref(selected),'route_journal':ref(journal),
        'source_BO3':len(found),'source_duplicates':len(found)-unique,'paired_BO3':len(cases),'status_counts':dict(traced),
        'official_BO3_strength_credit':0,'optimizer_steps':0,'complete':True})
    progress(run,'sealed_independent_evidence',done=len(cases),target=len(cases),source_BO3=len(found))
    print(json.dumps({'metrics':ref(result),'source_BO3':len(found),'native_pairs':len(cases)}),flush=True)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
