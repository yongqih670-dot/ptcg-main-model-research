"""Return an already completed native panel; execute no new BO3 or optimizer."""
from pathlib import Path
import argparse,json,os,shutil,subprocess,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.storage_profile import ACTIVE
from pb2_remote_transport import render


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();run=ROOT/'runs'/a.run
    assert os.environ['PTCG_PB2_RUN']==a.run
    state=read_json(ROOT/'research/autonomy/state.json');phase=state['forward_phases']['PB2'];source_id=phase['native_development_return_source']
    source=ROOT/'runs'/source_id;assert source_id in phase['evaluation_run_ids'] and read_json(source/'config.json')['operation']=='native_hdd4'
    handle=read_json(source/'remote-job.json');config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');job=ACTIVE+'/jobs/'+source_id
    code=render(r'''import pathlib,json,subprocess,hashlib,signal
signal.alarm(45)
h=HANDLE;job=pathlib.Path(JOB)
x=subprocess.run(['systemctl','--user','show',h['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10);d=dict(v.split('=',1) for v in x.stdout.splitlines() if '=' in v)
assert d['InvocationID']==h['invocation_id'] and d['ExecMainStartTimestampMonotonic']==h['start_monotonic']
assert d['Result']=='success' and d['ExecMainStatus']=='0' and d['ActiveState']=='active' and d['SubState']=='exited'
if d['ControlGroup']:
 cg=pathlib.Path('/sys/fs/cgroup')/d['ControlGroup'].lstrip('/');assert not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
m=json.loads((job/'metrics.json').read_text());assert m['complete'] and m['series_returned']==360
p=job/'native-results.zip'
with p.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
print(json.dumps({'terminal':True,'properties':d,'metrics':m,'zip_bytes':p.stat().st_size,'zip_sha256':digest}))
''',HANDLE=handle,JOB=job)
    x=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=55)
    if x.returncode:
        atomic_json(run/'READONLY_FAILURE.json',{'at':utcnow(),'exit_code':x.returncode,'stderr':x.stderr[-5000:]});raise RuntimeError('Original native source identity is unresolved; no new BO3 admitted')
    terminal=json.loads(x.stdout);atomic_json(run/'ORIGINAL_SOURCE_TERMINAL.json',terminal);assert 0<terminal['zip_bytes']<512*2**20
    package=source/'native-results.zip';assert package.stat().st_size<=terminal['zip_bytes']
    options=ssh_command(config)[2:];options=options[:options.index('project_user@<PTCG_SERVER_HOST>')];options[options.index('-p')]='-P'
    batch='reget '+job+'/native-results.zip '+package.relative_to(ROOT).as_posix()+'\nbye\n'
    (run/'sftp-batch.txt').write_text(batch,encoding='ascii');timeout=min(1600,int(float(os.environ['PTCG_PB2_DEADLINE'])-time.time()-90));assert timeout>30
    started=time.monotonic();result=subprocess.run([shutil.which('sftp') or 'sftp',*options,'-b','-','project_user@<PTCG_SERVER_HOST>'],input=batch,cwd=ROOT,text=True,capture_output=True,timeout=timeout)
    atomic_json(run/'RESUMED_TRANSFER.json',{'at':utcnow(),'seconds':time.monotonic()-started,'exit_code':result.returncode,'stderr_tail':result.stderr[-3000:],'remote':{'bytes':terminal['zip_bytes'],'sha256':terminal['zip_sha256']},'local_bytes':package.stat().st_size,'new_BO3':0})
    assert result.returncode==0 and package.stat().st_size==terminal['zip_bytes'] and sha256(package)==terminal['zip_sha256']
    target_root=ROOT/'research/autonomy/activations/PB2-coverage-20261111/native-development-v1'
    with zipfile.ZipFile(package) as z:
        for item in z.infolist():
            rel=Path(item.filename);assert not rel.is_absolute() and '..' not in rel.parts
            target=target_root/rel;target.parent.mkdir(parents=True,exist_ok=True);incoming=target.with_name(target.name+'.server-incoming');assert not incoming.exists()
            with z.open(item) as data,incoming.open('xb') as out:shutil.copyfileobj(data,out,256*1024)
            if target.exists() and sha256(target)!=sha256(incoming):
                if rel.as_posix()=='series.jsonl':
                    with target.open('rb') as old,incoming.open('rb') as new:
                        while block:=old.read(256*1024):assert new.read(len(block))==block
                elif rel.as_posix()!='metrics.json':raise ValueError('Original immutable completed series/evidence changed: '+str(rel))
            os.replace(incoming,target)
    metrics=terminal['metrics'];atomic_json(source/'ACTUAL_COMPLETE_NATIVE_DATA_RETURNED.json',{'at':utcnow(),'original_work_source_run_id':source_id,'return_run_id':a.run,'source_unit':handle,'zip_sha256':terminal['zip_sha256'],'original_failed_attempt_fees_and_1800s_bound_retained':True,'new_BO3':0})
    atomic_json(source/'metrics.json',dict(metrics,actual_remote_work_complete=True,local_control_exit_status_unchanged=True,return_support_run_id=a.run))
    atomic_json(run/'metrics.json',{'at':utcnow(),'complete':True,'original_source_run_id':source_id,'new_BO3':0,'new_optimizer_steps':0,'whole_original360_results_and_replays_retained':True,'zip_sha256':terminal['zip_sha256']})
    print({'complete':True,'original_native_BO3':360,'new_BO3':0,'return_only':True},flush=True)


if __name__=='__main__':main()
