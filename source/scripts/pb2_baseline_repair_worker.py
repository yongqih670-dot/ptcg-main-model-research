"""New, append-only executions of the original240 package-error baseline slots."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
import multiprocessing,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,append_series,sha256,utcnow
from ptcg_lab import evaluate
from scripts.pb2_final_native_worker import play


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv'
    protocol_path=ROOT/p['correction_protocol']['path'];assert sha256(protocol_path)==p['correction_protocol']['sha256'];protocol=read_json(protocol_path)
    schedule_path=ROOT/protocol['original_schedule']['path'];assert sha256(schedule_path)==protocol['original_schedule']['sha256'];schedule=read_json(schedule_path)
    output=ROOT/p['output_folder'];output.mkdir(parents=True,exist_ok=True);rows=[];selected={v['series_id']:v for v in protocol['selected_failed_slots']}
    assert len(selected)==protocol['new_native_BO3_max']==240
    for role in ['parent','BC']:
        folder=output/role;folder.mkdir(exist_ok=True);(folder/'results').mkdir(exist_ok=True)
        model=schedule['policies'][role];assert sha256(ROOT/model['path']/'model.pt')==model['model_sha256']
        rows.extend(evaluate.recover_rows(folder))
    for row in rows:
        expected=selected[row['series_id']];assert all(row[k]==expected[k] for k in ['candidate_id','opponent_id','cell_id','candidate_seat'])
        assert row['frozen_model_sha256']==schedule['policies'][row['candidate_id']]['model_sha256']
    done={v['series_id'] for v in rows};assert len(done)==len(rows)
    tasks=[]
    for sid,slot in selected.items():
        if sid in done:continue
        role=slot['candidate_id'];model=schedule['policies'][role];opponent=schedule['opponents'][slot['opponent_id']]
        features=lambda spec:{k:v for k,v in spec['files'].items() if k.startswith(('ptcg/','data/'))}
        isolate=opponent['policy'].get('lineage')=='dipam_unown_gradiant_ppo' and features(model)!=features(opponent['policy'])
        assert isolate and sid%2==slot['candidate_seat']
        tasks.append({'series_id':sid,'folder':str(output/role),'candidate_id':role,'opponent_id':slot['opponent_id'],
            'overlap':opponent['overlaps_PPO_training_opponents'],'model_sha256':model['model_sha256'],
            'config':{'candidate':model,'reference':opponent['policy'],'policy_seed':schedule['policy_seed'],'cell_id':slot['cell_id'],
                'save_all_replays':True,'workers':2,'environment_seed_exposed':False,'paired_environment_replay_claimed':False,
                'reference_process_isolation':isolate}})
    def report():
        counts={role:evaluate.summarize([v for v in rows if v['candidate_id']==role]) for role in ['parent','BC']}
        result={'at':utcnow(),'complete':len(rows)==240,'case':'baseline_repair','correction_protocol':p['correction_protocol'],
            'series_returned':len(rows),'series_target':240,'per_policy':counts,'errors':sum(v['result']=='error' for v in rows),
            'invalid_actions':sum(v['policy_invalid_count'] for v in rows),'new_optimizer_steps':0,
            'original240_error_rows_not_overwritten':True,'no_replacement_of_new_losses_or_errors':True}
        atomic_json(output/'metrics.json',result);atomic_json(job/'progress.json',result);return result
    report();todo=iter(tasks);pending=set()
    with ProcessPoolExecutor(max_workers=2,mp_context=multiprocessing.get_context('spawn')) as pool:
        for _ in range(2):
            task=next(todo,None)
            if task:pending.add(pool.submit(play,task))
        while pending:
            finished,pending=wait(pending,timeout=1,return_when=FIRST_COMPLETED)
            for future in finished:
                row=future.result();rows.append(row);append_series(output/row['candidate_id']/'series.jsonl',row);current=report()
                if not current['errors'] and not current['invalid_actions'] and time.time()<p['work_deadline_unix']-60:
                    task=next(todo,None)
                    if task:pending.add(pool.submit(play,task))
    result=report();atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for file in output.rglob('*'):
            if file.is_file() and (not file.name.startswith('optional-environment-imports') or file.stat().st_size<2*2**20):archive.write(file,file.relative_to(ROOT).as_posix())


if __name__=='__main__':main()
