"""Return the existing immutable BC archive; never execute another BO3."""
from pathlib import Path,PurePosixPath
from collections import Counter
import argparse,json,os,shutil,subprocess,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow,read_series
from ptcg_lab.server_boundary_audit import ssh_command
from scripts.freeze_PB2_main_scheme import ref
from scripts.pb2_final_scores import normalize

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args();run=ROOT/'runs'/a.run
    assert os.environ['PTCG_PB2_RUN']==a.run
    state=read_json(ROOT/'research/autonomy/state.json');phase=state['forward_phases']['PB2']
    source=ROOT/'runs'/phase['final_native_return_source'];assert source.name=='20261113T113715Z_pb2-final_native_169127'
    evidence=phase['final_native_return_source_proof'];assert sha256(ROOT/evidence['path'])==evidence['sha256']
    proof=read_json(ROOT/evidence['path']);handle=read_json(source/'remote-job.json');assert handle==proof['identity']
    assert proof['terminal'] and proof['empty_owned_cgroup'] and proof['properties']['Result']=='success'
    archive=proof['archive'];package=source/'artifacts.zip';assert archive['bytes']==997798107
    prior=package.stat().st_size if package.exists() else 0;assert prior<=archive['bytes']
    assert shutil.disk_usage(ROOT).free>archive['bytes']-prior+20*2**30
    config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json')
    options=ssh_command(config)[2:];options=options[:options.index('project_user@192.0.2.1')];options[options.index('-p')]='-P'
    batch='reget '+archive['path']+' '+package.relative_to(ROOT).as_posix()+'\nbye\n'
    (run/'sftp-batch.txt').write_text(batch,encoding='ascii')
    began=time.monotonic();deadline=float(os.environ['PTCG_PB2_DEADLINE'])
    command=[shutil.which('sftp') or 'sftp',*options,'-B','262144','-R','32','-l','32768','-b','-','project_user@192.0.2.1']
    with (run/'sftp-stdout.log').open('wb') as out,(run/'sftp-stderr.log').open('wb') as err:
        child=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.PIPE,stdout=out,stderr=err)
        try:
            child.stdin.write(batch.encode('ascii'));child.stdin.close()
            while child.poll() is None:
                n=package.stat().st_size if package.exists() else 0
                atomic_json(run/'TRANSFER_PROGRESS.json',{'at':utcnow(),'received_bytes':n,'target_bytes':archive['bytes'],
                  'resumed_original_prefix_bytes':prior,'elapsed_seconds':time.monotonic()-began,'new_BO3':0})
                if time.time()>deadline-180:raise TimeoutError('New bounded return-only CPU ticket closing reserve; original archive prefix retained')
                time.sleep(5)
        finally:
            if child.poll() is None:child.kill();child.wait(timeout=10)
    transfer={'at':utcnow(),'seconds':time.monotonic()-began,'exit_code':child.returncode,'prior_prefix_bytes':prior,
       'received_bytes':package.stat().st_size,'expected':archive,'original_bound_unchanged':True,'new_return_only_ticket':run.name,'new_BO3':0}
    atomic_json(run/'RESUMED_TRANSFER.json',transfer)
    assert child.returncode==0 and package.stat().st_size==archive['bytes'] and sha256(package)==archive['sha256']
    target=ROOT/'research/autonomy/activations/PB2-coverage-20261111/final-native-v1/BC';target.mkdir(parents=True,exist_ok=True)
    manifest=run/'RETURNED_FILES.jsonl';assert not manifest.exists()
    with zipfile.ZipFile(package) as z,manifest.open('x',encoding='utf-8') as log:
        expanded=sum(i.file_size for i in z.infolist());assert expanded<8*2**30 and shutil.disk_usage(ROOT).free>expanded+20*2**30
        names=set()
        for item in z.infolist():
            rel=PurePosixPath(item.filename);assert not rel.is_absolute() and '..' not in rel.parts and '\\' not in item.filename and ':' not in item.filename
            assert item.filename.casefold() not in names;names.add(item.filename.casefold())
            dst=ROOT/Path(*rel.parts);assert dst.is_relative_to(target)
            dst.parent.mkdir(parents=True,exist_ok=True);incoming=dst.with_name(dst.name+'.'+run.name+'.incoming')
            assert not incoming.exists()
            with z.open(item) as stream,incoming.open('xb') as out:shutil.copyfileobj(stream,out,256*1024)
            digest=sha256(incoming)
            if dst.exists():assert sha256(dst)==digest;incoming.unlink()
            else:os.replace(incoming,dst)
            log.write(json.dumps({'path':dst.relative_to(ROOT).as_posix(),'bytes':dst.stat().st_size,'sha256':digest})+'\n')
    rows=read_series(target/'series.jsonl');plan=read_json(target.parent/'FROZEN_SCHEDULE.json')
    normalized=normalize(rows,plan,require_complete=False);assert {r['series_id'] for r in normalized}==set(range(1700,3400))
    for row in rows:
        assert read_json(target/'results'/('%05d.json'%row['series_id']))==row
        assert (target/('episode-%05d.json.gz'%row['series_id'])).is_file()
        assert (target/('agent-logs-%05d.json'%row['series_id'])).is_file()
    counts=Counter(r['result'] for r in rows);invalid=sum(r['policy_invalid_count'] for r in rows)
    assert counts=={'win':1192,'loss':388,'error':120} and invalid==120
    metrics=read_json(target/'metrics.json');assert metrics==proof['metrics']
    atomic_json(source/'metrics.json',metrics)
    receipt=source/'ORIGINAL_COMPLETE_NATIVE_ARCHIVE_RETURNED.json'
    assert not receipt.exists();atomic_json(receipt,{'at':utcnow(),'complete':True,'source_run_id':source.name,
      'return_run_id':run.name,'full_archive_sha256':archive['sha256'],'full_archive_bytes':archive['bytes'],
      'returned_files':ref(manifest),'original_BO3_slots':1700,'wins':1192,'losses':388,'errors':120,'invalid_actions':120,
      'original_local_failure_and_unknown_exit_preserved':True,'reliability_passed':False,'new_BO3':0,'new_optimizer_steps':0})
    atomic_json(run/'metrics.json',{'at':utcnow(),'complete':True,'original_source_run_id':source.name,
      'original_complete_archive':ref(receipt),'original1700slots_and_all_replays_logs_retained':True,
      'new_BO3':0,'new_optimizer_steps':0,'original_error_results_not_replaced':True,'reliability_passed':False})
    print({'archive_return_complete':True,'original_BO3_slots':1700,'errors_retained':120,'new_BO3':0},flush=True)

if __name__=='__main__':main()
