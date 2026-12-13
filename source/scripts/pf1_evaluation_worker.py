"""Frozen complete-BO3 PF1 evaluation; own strict additive journal recovery."""
from pathlib import Path
import os,subprocess,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,append_series,atomic_json,sha256,utcnow

BO3_PER_PROCESS = 32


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


def run_batch(p, initial_count):
    import torch
    from ptcg_lab import evaluate

    job = Path(p['job'])
    folder = ROOT / p['output_folder']
    schedule = read_json(ROOT / p['schedule']['path'])
    arm = p['arm']
    candidate = schedule['policies'][arm]
    rows = recover(folder, schedule, arm)
    done = {row['series_id'] for row in rows}
    batch_start = len(rows)
    raw_max = p.get('maximum_new_BO3_this_raw', 1640)
    torch.set_num_threads(1)

    def report():
        result={'at':utcnow(),'case':p.get('case','PF1_evaluation'),'arm':arm,'complete':len(rows)==1640,'series_returned':len(rows),'series_target':1640,'new_BO3_this_raw':len(rows)-initial_count,'summary':evaluate.summarize(rows),'schedule':p['schedule'],'scientific_training_credit':0,'native_unseeded_no_pairing_claim':True,'known_development_panel_only':True}
        atomic_json(folder/'metrics.json',result);atomic_json(job/'progress.json',result);return result

    if report()['summary']['errors'] or len(rows) == 1640 or len(rows)-initial_count >= raw_max or time.time() > p['work_deadline_unix']-120:
        return
    make = evaluate.load_official(job, '-PF1-'+arm)
    for task in schedule['tasks']:
        sid=task['series_id']
        if sid in done:continue
        if time.time()>p['work_deadline_unix']-120:break
        spec={**candidate,'series_id':sid} if arm!='D' else candidate
        cfg={'candidate':spec,'reference':schedule['opponents'][task['opponent_id']]['policy'],'policy_seed':schedule['policy_seed'],'cell_id':candidate['id']+'__'+task['opponent_id'],'save_all_replays':True,'reference_process_isolation':True,'environment_seed_exposed':False,'paired_environment_replay_claimed':False,'PF1_stream_replay':True}
        row=evaluate.play_series(make,cfg,sid,folder);row.update(candidate_id=candidate['id'],opponent_id=task['opponent_id'],runtime_platform=sys.platform,hypothetical_branches_PPO_credit=0)
        rows.append(row);done.add(sid);append_series(folder/'series.jsonl',row);report()
        if row['result']=='error' or len(rows)-batch_start>=BO3_PER_PROCESS or len(rows)-initial_count>=raw_max:break


def main():
    parameter_file = Path(sys.argv[1]).resolve()
    p = read_json(parameter_file)
    assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv'
    if len(sys.argv) == 4 and sys.argv[2] == '--batch':
        run_batch(p, int(sys.argv[3]))
        return

    job = Path(p['job'])
    folder = ROOT / p['output_folder']
    folder.mkdir(parents=True, exist_ok=True)
    for ref in (p['protocol'],p['schedule'],*p['source_hashes']):assert sha256(ROOT/ref['path'])==ref['sha256']
    schedule=read_json(ROOT/p['schedule']['path']);assert schedule['protocol']==p['protocol'] and len(schedule['tasks'])==1640
    original_ids = {row['series_id'] for row in recover(folder, schedule, p['arm'])}
    initial_count = current_count = len(original_ids)
    # A fresh process releases the interpreter and model allocations between
    # batches. The service owns only one native batch at a time.
    while True:
        subprocess.run([sys.executable, '-B', __file__, str(parameter_file), '--batch', str(initial_count)], check=True)
        result = read_json(job/'progress.json')
        assert current_count <= result['series_returned'] <= current_count + BO3_PER_PROCESS
        if result['complete'] or result['summary']['errors'] or result['new_BO3_this_raw']>=p.get('maximum_new_BO3_this_raw',1640) or time.time()>p['work_deadline_unix']-120:
            break
        assert result['series_returned'] > current_count, 'Evaluation batch made no progress'
        current_count = result['series_returned']
    atomic_json(job/'metrics.json',result)
    new_ids = {row['series_id'] for row in read_series(folder/'series.jsonl')} - original_ids
    assert len(new_ids) == result['new_BO3_this_raw']
    # The inherited inputs are already archived. Return the cumulative journal
    # and each new result with its full replay and agent logs.
    files = [folder/'metrics.json']
    if (folder/'series.jsonl').exists():
        files.append(folder/'series.jsonl')
    for sid in sorted(new_ids):
        files.extend((folder/f'results/{sid:05}.json', folder/f'episode-{sid:05}.json.gz',
                      folder/f'agent-logs-{sid:05}.json'))
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for path in files:
            z.write(path,path.relative_to(ROOT).as_posix())
if __name__=='__main__':main()
