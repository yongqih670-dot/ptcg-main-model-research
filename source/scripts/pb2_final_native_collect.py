"""Return an existing immutable final-native archive; never execute another BO3."""
from pathlib import Path,PurePosixPath
from collections import Counter
import argparse,os,shutil,sys,zipfile,json,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow,read_series
from scripts.freeze_PB2_main_scheme import ref
from scripts.pb2_final_scores import normalize
from scripts.pb2_remote_transport import download_archive

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();run=ROOT/'runs'/a.run
    assert os.environ['PTCG_PB2_RUN']==a.run
    phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['PB2']
    original=ROOT/'runs'/phase['final_native_return_source']
    assert original.name in phase['evaluation_run_ids'] and read_json(original/'config.json')['operation']=='final_native'
    reference=phase['final_native_return_source_proof'];assert sha256(ROOT/reference['path'])==reference['sha256']
    proof=read_json(ROOT/reference['path']);assert read_json(original/'remote-job.json')==proof['identity']
    assert proof['terminal'] and proof['empty_owned_cgroup'] and proof['properties']['Result']=='success'
    role=proof['metrics']['candidate_id'];assert role in ['parent','BC','C','D'] and proof['metrics']['complete']
    archive=proof['archive'];package=original/'artifacts.zip';assert 0<archive['bytes']<4*2**30
    assert archive['path']=='/srv/storage4/project_user/ptcg-hybrid-v3/jobs/'+original.name+'/artifacts.zip'
    before=package.stat().st_size if package.exists() else 0;assert before<=archive['bytes']
    assert shutil.disk_usage(ROOT).free>archive['bytes']-before+20*2**30
    deadline=float(os.environ['PTCG_PB2_DEADLINE'])
    download_archive(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),ROOT,run,archive['path'],package,archive,
                     deadline,max(30,int(deadline-time.time()-120)))
    assert package.stat().st_size==archive['bytes'] and sha256(package)==archive['sha256']
    target=ROOT/'research/autonomy/activations/PB2-coverage-20261111/final-native-v1'/role;target.mkdir(parents=True,exist_ok=True)
    manifest=run/'RETURNED_FILES.jsonl';assert not manifest.exists()
    with zipfile.ZipFile(package) as z,manifest.open('x',encoding='utf-8') as log:
        expanded=sum(i.file_size for i in z.infolist());assert expanded<8*2**30 and shutil.disk_usage(ROOT).free>expanded+20*2**30
        names=set()
        for item in z.infolist():
            rel=PurePosixPath(item.filename)
            assert not rel.is_absolute() and '..' not in rel.parts and '\\' not in item.filename and ':' not in item.filename
            assert item.filename.casefold() not in names;names.add(item.filename.casefold())
            dest=ROOT/Path(*rel.parts);assert dest.is_relative_to(target)
            dest.parent.mkdir(parents=True,exist_ok=True);incoming=dest.with_name(dest.name+'.'+run.name+'.incoming');assert not incoming.exists()
            with z.open(item) as stream,incoming.open('xb') as out:shutil.copyfileobj(stream,out,256*1024)
            digest=sha256(incoming)
            if dest.exists():assert sha256(dest)==digest;incoming.unlink()
            else:os.replace(incoming,dest)
            log.write(json.dumps({'path':dest.relative_to(ROOT).as_posix(),'bytes':dest.stat().st_size,'sha256':digest})+'\n')
    rows=read_series(target/'series.jsonl');plan=read_json(target.parent/'FROZEN_SCHEDULE.json');normalized=normalize(rows,plan,require_complete=False)
    expected=set();offset=0
    for cell in plan['cells']:
        if cell['candidate_id']==role:expected.update(range(offset,offset+cell['series_count']))
        offset+=cell['series_count']
    assert {r['series_id'] for r in normalized}==expected and len(expected)==1700
    for row in rows:
        assert read_json(target/'results'/('%05d.json'%row['series_id']))==row
        assert (target/('episode-%05d.json.gz'%row['series_id'])).is_file()
        assert (target/('agent-logs-%05d.json'%row['series_id'])).is_file()
    counts=Counter(r['result'] for r in rows);invalid=sum(r['policy_invalid_count'] for r in rows)
    metrics=read_json(target/'metrics.json');assert metrics==proof['metrics']
    for name,result in [('wins','win'),('losses','loss'),('draws','draw'),('errors','error')]:assert counts[result]==sum(c[name] for c in metrics['cells'].values())
    assert invalid==sum(c['invalid_actions'] for c in metrics['cells'].values())
    reliable=not counts['error'] and not invalid and not any(r['internal_random_fallback_count'] or 'TIMEOUT' in r['statuses'] for r in rows)
    atomic_json(original/'metrics.json',metrics)
    receipt=original/'ORIGINAL_COMPLETE_NATIVE_ARCHIVE_RETURNED.json';assert not receipt.exists()
    atomic_json(receipt,{'at':utcnow(),'complete':True,'source_run_id':original.name,'return_run_id':run.name,'candidate_id':role,
      'full_archive_sha256':archive['sha256'],'full_archive_bytes':archive['bytes'],'returned_files':ref(manifest),
      'original_BO3_slots':1700,'wins':counts['win'],'draws':counts['draw'],'losses':counts['loss'],'errors':counts['error'],
      'invalid_actions':invalid,'original_local_attempt_unchanged':True,'reliability_passed':reliable,'new_BO3':0,'new_optimizer_steps':0})
    atomic_json(run/'metrics.json',{'at':utcnow(),'complete':True,'original_source_run_id':original.name,'original_complete_archive':ref(receipt),
      'original1700slots_and_all_replays_logs_retained':True,'new_BO3':0,'new_optimizer_steps':0,
      'original_error_results_not_replaced':True,'reliability_passed':reliable})
    print({'archive_return_complete':True,'candidate_id':role,'original_BO3_slots':1700,'errors_retained':counts['error'],'new_BO3':0},flush=True)

if __name__=='__main__':main()
