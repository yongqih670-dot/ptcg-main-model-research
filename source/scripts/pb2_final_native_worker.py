"""Evaluate missing frozen BO3 only, on server CPU after all models are sealed."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
import json,multiprocessing,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,append_series,sha256,utcnow
from ptcg_lab import evaluate


def play(task):
    import torch
    torch.set_num_threads(1)
    folder=task['folder'];make=evaluate.load_official(folder,'-'+str(os.getpid()))
    row=evaluate.play_series(make,task['config'],task['series_id'],folder)
    row.update(candidate_id=task['candidate_id'],opponent_id=task['opponent_id'],overlaps_PPO_training_opponents=task['overlap'],
               frozen_model_sha256=task['model_sha256'],runtime_platform=sys.platform)
    atomic_json(Path(folder)/'results'/('%05d.json'%row['series_id']),row)
    return row


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv'
    assert os.getuid()==1005 and job.resolve()==job
    plan_path=ROOT/p['frozen_schedule']['path'];assert sha256(plan_path)==p['frozen_schedule']['sha256'];plan=read_json(plan_path)
    model=plan['policies'][p['candidate_id']];assert sha256(ROOT/model['path']/'model.pt')==model['model_sha256']
    opponents=plan['opponents'];folder=ROOT/p['output_folder'];folder.mkdir(parents=True,exist_ok=True)
    schedule=[]
    for cell in plan['cells']:
        for _ in range(cell['series_count']):
            sid=len(schedule)
            schedule.append({'series_id':sid,'cell':cell})
    selected={r['series_id']:r for r in schedule if r['cell']['candidate_id']==p['candidate_id']}
    rows=evaluate.recover_rows(folder)
    for row in rows:
        assert row['series_id'] in selected and row['candidate_id']==p['candidate_id'] and row['frozen_model_sha256']==model['model_sha256']
        assert row['cell_id']==selected[row['series_id']]['cell']['cell_id'] and row['candidate_seat']==row['series_id']%2
    done={r['series_id'] for r in rows};assert len(done)==len(rows)
    tasks=[]
    for sid,record in selected.items():
        if sid in done:continue
        cell=record['cell'];opponent=opponents[cell['opponent_id']]
        feature_files=lambda spec:{k:v for k,v in spec['files'].items() if k.startswith(('ptcg/','data/'))}
        isolate=bool(p.get('isolate_incompatible_references') and opponent['policy'].get('lineage')=='dipam_unown_gradiant_ppo'
            and feature_files(model)!=feature_files(opponent['policy']))
        tasks.append({'series_id':sid,'folder':str(folder),'candidate_id':p['candidate_id'],'opponent_id':cell['opponent_id'],
            'overlap':opponent['overlaps_PPO_training_opponents'],'model_sha256':model['model_sha256'],
            'config':{'candidate':model,'reference':opponent['policy'],'policy_seed':plan['policy_seed'],'cell_id':cell['cell_id'],
                      'save_all_replays':True,'workers':2,'environment_seed_exposed':False,'paired_environment_replay_claimed':False,
                      'reference_process_isolation':isolate}})
    todo=iter(tasks);pending=set()
    def report():
        cells={}
        for cell in plan['cells']:
            if cell['candidate_id']!=p['candidate_id']:continue
            values=[r for r in rows if r['cell_id']==cell['cell_id']];cells[cell['cell_id']]={**evaluate.summarize(values),'planned_BO3':cell['series_count'],
                'scope':'Official native CABT v2 complete BO3 on HDD4 server CPU; independent environment draws'}
        result={'at':utcnow(),'complete':len(rows)==len(selected),'candidate_id':p['candidate_id'],'series_returned':len(rows),'series_target':len(selected),
                'cells':cells,'frozen_schedule':p['frozen_schedule'],'actual_frozen_model_sha256':model['model_sha256'],'new_optimizer_steps':0,
                'all_failures_and_seats_retained':True,'no_replacement_of_error_results':True,'CPU_workers':2,'host_scope':'HDD4 server CPU','no_environment_pairing_claim':True}
        atomic_json(folder/'metrics.json',result);atomic_json(job/'progress.json',{'at':utcnow(),'stage':'native_evaluation','candidate_id':p['candidate_id'],'series_returned':len(rows),'series_target':len(selected)})
        return result
    report()
    with ProcessPoolExecutor(max_workers=2,mp_context=multiprocessing.get_context('spawn')) as pool:
        for _ in range(2):
            task=next(todo,None)
            if task:pending.add(pool.submit(play,task))
        while pending:
            finished,pending=wait(pending,timeout=1,return_when=FIRST_COMPLETED)
            for future in finished:
                row=future.result();rows.append(row);append_series(folder/'series.jsonl',row);report()
                if time.time()<p['work_deadline_unix']-60:
                    task=next(todo,None)
                    if task:pending.add(pool.submit(play,task))
    result=report();atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for f in folder.rglob('*'):
            if f.is_file() and (not f.name.startswith('optional-environment-imports') or f.stat().st_size<2*2**20):z.write(f,f.relative_to(ROOT).as_posix())


if __name__=='__main__':main()
