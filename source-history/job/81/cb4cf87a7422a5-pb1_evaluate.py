"""Frozen balanced PB1 CPU BO3 panels using the unchanged official harness."""
import os
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
from pathlib import Path
import argparse
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
import hashlib
import json
import multiprocessing
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab import evaluate
from ptcg_lab.io import read_json,atomic_json,sha256,append_series,utcnow


def schedule(config):
    if (config.get('forward_phase')!='PB1' or config.get('PB1_role')!='evaluation'
            or config.get('job_kind')!='evaluation' or type(config.get('workers')) is not int
            or not 1<=config['workers']<=8):
        raise ValueError('Only the registered PB1 CPU evaluation role is admitted')
    cells=config['matchups']
    if (not cells or len({c['cell_id'] for c in cells})!=len(cells)
            or sum(c['series_count'] for c in cells)!=config['series_count']):
        raise ValueError('Distinct frozen cells must exactly cover the panel')
    records=[]
    used=set()
    for cell in cells:
        n=cell['series_count']
        if type(n) is not int or n<=0 or n%2:raise ValueError('Every frozen cell needs balanced physical seats')
        for local_id in range(n):
            global_id=len(records)
            # Generic official play_series derives its two policy seeds as
            # policy_seed + 2*series_id + physical_seat. Pin the resulting
            # pair here, with exact reproducible input strings and no draws.
            text=f"PB1|{config['PB1_evaluation_case']}|{config['policy_seed']}|{cell['cell_id']}|{local_id}"
            pair_base=int.from_bytes(hashlib.sha256(text.encode()).digest()[:4],'big')
            seeds=[pair_base,pair_base+1]
            if used.intersection(seeds):raise ValueError('Frozen seed collision; resolve before config registration')
            used.update(seeds)
            records.append({'series_id':global_id,'cell_id':cell['cell_id'],'cell_series_index':local_id,
                'candidate_seat':local_id%2,'policy_seeds':seeds,
                'generic_harness_policy_seed':pair_base-2*global_id})
    return records


def verify_policy(spec):
    if not isinstance(spec,dict) or not spec.get('files') or not spec.get('path'):
        raise ValueError('Every actual opponent/learner must bind concrete full policy and deck files')
    folder=(ROOT/spec['path']).resolve()
    if not folder.is_relative_to(ROOT) or folder.is_symlink():raise ValueError('Policy outside the frozen source snapshot')
    expected=spec['files']
    for name,digest in expected.items():
        path=(folder/name).resolve()
        if not path.is_relative_to(folder) or path.is_symlink() or sha256(path)!=digest:
            raise ValueError('Frozen policy-plus-deck changed: '+spec['id']+'/'+name)
    if 'deck.csv' not in expected or len((folder/'deck.csv').read_text(encoding='utf-8-sig').split())!=60:
        raise ValueError('A concrete exactly60-card deck is required')


_MAKE=None


def worker(config,record,output):
    global _MAKE
    import torch
    torch.set_num_threads(1)
    if torch.cuda.is_initialized():raise ValueError('Independent CPU evaluation cannot initialize CUDA')
    if _MAKE is None:
        torch.set_num_interop_threads(1)
        _MAKE=evaluate.load_official(output,'-PB1-worker-'+str(os.getpid()))
    row_config=evaluate.series_config(config,record['series_id'])
    if row_config['cell_id']!=record['cell_id']:raise ValueError('Cell schedule changed')
    row_config={**row_config,'policy_seed':record['generic_harness_policy_seed'],
        'save_replays_first':0,'save_all_replays':record['cell_series_index']<2}
    for key in ('candidate','reference'):verify_policy(row_config[key])
    actual=evaluate.policy_seeds(row_config,record['series_id'])
    if actual!=record['policy_seeds']:raise ValueError('Frozen physical-seat policy seeds differ')
    row=evaluate.play_series(_MAKE,row_config,record['series_id'],output)
    for key in ('candidate','reference'):verify_policy(row_config[key])
    if (row['candidate_seat']!=record['candidate_seat'] or row['cell_id']!=record['cell_id']):
        raise ValueError('Official result does not match the balanced frozen schedule')
    return row


def report(config,rows,records):
    by_id={row['series_id']:row for row in rows}
    if len(by_id)!=len(rows) or not set(by_id)<=set(range(len(records))):raise ValueError('Duplicate/extra complete BO3 result')
    for i,row in by_id.items():
        expected=records[i]
        if row['cell_id']!=expected['cell_id'] or row['candidate_seat']!=expected['candidate_seat']:
            raise ValueError('Recovered result changed its frozen cell or physical seat')
    metrics=evaluate.summarize(rows)
    reliable=not any(row['result']=='error' or row['policy_invalid_count'] or row['internal_random_fallback_count']
                     or row['statuses']!=['DONE','DONE'] for row in rows)
    metrics.update(complete=len(rows)==config['series_count'] and reliable,
        all_scheduled_BO3_returned=len(rows)==config['series_count'],all_recorded_BO3_reliable=reliable,
        at=utcnow(),forward_phase='PB1',
        evaluation_case=config['PB1_evaluation_case'],test_replay_actions_opened=False,
        environment_seed_exposed=False,paired_environment_replay_claimed=False,
        cells={cell['cell_id']:evaluate.summarize([r for r in rows if r['cell_id']==cell['cell_id']]) for cell in config['matchups']},
        policy_seed_rule='SHA256 PB1/case/frozen_seed/cell/local_series, adjacent physical-seat seeds; full schedule retained',
        Torch_threads_per_worker=1,CPU_workers=config['workers'],optimizer_steps=0,
        scientific_effective_decision_credit=0,promotion_eligible=False,
        scope='Frozen independent official CABT v2 CPU BO3 panel; full results and failed series retained')
    return metrics


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    config=read_json(args.config)
    # The original controller holds the sole OS job lock and hard deadline.
    if os.environ.get('PTCG_JOB_RUN_ID')!=args.output.name or not os.environ.get('PTCG_JOB_DEADLINE_UNIX'):
        raise ValueError('PB1 evaluation requires its finite original controlled case')
    from ptcg_lab.pb1_scope import validate
    validate(Path(config['project_path']),config)
    records=schedule(config)
    schedule_path=args.output/'PB1-policy-seed-schedule.json'
    if schedule_path.exists():
        if read_json(schedule_path)!=records:raise ValueError('An evaluation resume changed frozen seeds')
    else:atomic_json(schedule_path,records)
    rows=evaluate.recover_rows(args.output)
    report(config,rows,records)
    done={r['series_id'] for r in rows}
    remaining=iter(record for record in records if record['series_id'] not in done)
    pending=set()
    try:
        with ProcessPoolExecutor(max_workers=config['workers'],mp_context=multiprocessing.get_context('spawn')) as pool:
            for _ in range(config['workers']):
                item=next(remaining,None)
                if item is not None:pending.add(pool.submit(worker,config,item,str(args.output)))
            while pending:
                finished,pending=wait(pending,return_when=FIRST_COMPLETED)
                for future in finished:
                    row=future.result()
                    append_series(args.output/'series.jsonl',row)
                    rows.append(row)
                    atomic_json(args.output/'progress.json',{'at':utcnow(),'complete_BO3':len(rows),'target_BO3':len(records),
                        'cell_id':row['cell_id'],'last_series_id':row['series_id']})
                    if (row['result']=='error' or row['policy_invalid_count'] or row['internal_random_fallback_count']
                            or row['statuses']!=['DONE','DONE']):
                        raise RuntimeError('Frozen CPU BO3 failed legality/reliability; original result and replay retained')
                    item=next(remaining,None)
                    if item is not None:pending.add(pool.submit(worker,config,item,str(args.output)))
    finally:
        for future in pending:future.cancel()
        # Include every durably finished in-flight BO3, even after another cell
        # fails; never silently drop results because completion order differs.
        rows=evaluate.recover_rows(args.output)
        metrics=report(config,rows,records)
        metrics['seed_schedule_sha256']=sha256(schedule_path)
        atomic_json(args.output/'metrics.json',metrics)
    if not metrics['complete']:raise RuntimeError('Incomplete frozen evaluation')
    print(json.dumps(metrics,ensure_ascii=False))


if __name__=='__main__':main()
