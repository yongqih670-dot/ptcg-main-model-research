"""Frozen complete-BO3 PF1 evaluation; own strict additive journal recovery."""
from pathlib import Path
import json,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import torch
from ptcg_lab.io import read_json,read_series,append_series,atomic_json,sha256,utcnow
from ptcg_lab import evaluate


def recover(folder,schedule,arm):
    tasks={x['series_id']:x for x in schedule['tasks']};candidate=schedule['policies'][arm]['id']
    rows=read_series(folder/'series.jsonl',recover_tail=True);by={r['series_id']:r for r in rows};assert len(by)==len(rows)
    def decorate(row):
        sid=row['series_id'];task=tasks[sid];seat=sid%2;opponent=task['opponent_id']
        assert row['candidate_seat']==seat and row['names'][seat]==candidate and row['names'][1-seat]==opponent and row['cell_id']==candidate+'__'+opponent
        for key,value in {'candidate_id':candidate,'opponent_id':opponent,'runtime_platform':'linux','hypothetical_branches_PPO_credit':0}.items():
            assert key not in row or row[key]==value;row={**row,key:value}
        return row
    for row in rows:assert decorate(row)==row
    for path in sorted((folder/'results').glob('*.json')):
        row=decorate(read_json(path));sid=row['series_id']
        if sid in by:assert row==by[sid],'Committed BO3 game evidence differs'
        else:append_series(folder/'series.jsonl',row);rows.append(row);by[sid]=row
    return sorted(rows,key=lambda r:r['series_id'])


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);folder=ROOT/p['output_folder'];folder.mkdir(parents=True,exist_ok=True)
    assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv';torch.set_num_threads(1)
    for ref in (p['protocol'],p['schedule'],*p['source_hashes']):assert sha256(ROOT/ref['path'])==ref['sha256']
    schedule=read_json(ROOT/p['schedule']['path']);assert schedule['protocol']==p['protocol'] and len(schedule['tasks'])==1640
    arm=p['arm'];candidate=schedule['policies'][arm];make=evaluate.load_official(folder,'-PF1-'+arm);rows=recover(folder,schedule,arm);done={r['series_id'] for r in rows};new=0
    def report():
        result={'at':utcnow(),'case':'PF1_evaluation','arm':arm,'complete':len(rows)==1640,'series_returned':len(rows),'series_target':1640,'new_BO3_this_raw':new,'summary':evaluate.summarize(rows),'schedule':p['schedule'],'scientific_training_credit':0,'native_unseeded_no_pairing_claim':True,'known_development_panel_only':True}
        atomic_json(folder/'metrics.json',result);atomic_json(job/'progress.json',result);return result
    report()
    for task in schedule['tasks']:
        sid=task['series_id']
        if sid in done:continue
        if time.time()>p['work_deadline_unix']-120:break
        spec={**candidate,'series_id':sid} if arm!='D' else candidate
        cfg={'candidate':spec,'reference':schedule['opponents'][task['opponent_id']]['policy'],'policy_seed':schedule['policy_seed'],'cell_id':candidate['id']+'__'+task['opponent_id'],'save_all_replays':True,'reference_process_isolation':True,'environment_seed_exposed':False,'paired_environment_replay_claimed':False}
        row=evaluate.play_series(make,cfg,sid,folder);row.update(candidate_id=candidate['id'],opponent_id=task['opponent_id'],runtime_platform=sys.platform,hypothetical_branches_PPO_credit=0)
        rows.append(row);done.add(sid);new+=1;append_series(folder/'series.jsonl',row);report()
        if row['result']=='error':break
    result=report();atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for path in folder.rglob('*'):
            if path.is_file():z.write(path,path.relative_to(ROOT).as_posix())
if __name__=='__main__':main()
