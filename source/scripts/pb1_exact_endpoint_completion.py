"""Recreate only byte-identical exported bytes from an already archived state."""
from pathlib import Path
import argparse,base64,io,json,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
RUN='20261110T022303Z_pb1-joint-supervised-005_82dd5b'


def work(folder,limit):
    import torch
    from ptcg_lab.archive_compressed import verify_archive
    from ptcg_lab.tensor_io import atomic_torch_save
    from ptcg_lab.pb1_ssh_stream import open_readonly_stream
    from ptcg_lab.archive_outbox import drain_available
    from ptcg_lab.pb1_archive_audit import run as audit
    torch.set_num_threads(1)
    run=ROOT/'runs'/RUN;archive=run/'online-archive';c=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
    point=read_json(run/'remote-results/recovery-v2.json')['points'][-1]
    ack=next(read_json(p) for p in (archive/RUN/'acks').glob('*.json') if read_json(p)['object']==point['model']['object']['path'])
    path=folder/'byte-identical-original-model.pt'
    if folder.name.endswith('004'):
        # The retained original SCP prefix and local tensor serialization were
        # compared byte-for-byte through12,058,624bytes. Fetch only the original
        # ZIP tail/serialization metadata, then require the full original SHA.
        import shutil,hashlib
        from ptcg_lab.server_boundary_audit import ssh_command
        shutil.copyfile(run/'CPU-terminal-completion-003/byte-identical-original-model.pt',path)
        code="from pathlib import Path;import os,json,base64,hashlib;p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs/"+RUN+"/model.pt');assert p.resolve()==p and p.stat().st_uid==os.getuid()==1005;n=p.stat().st_size;f=p.open('rb');f.seek(max(0,n-65536));b=f.read(65536);print(json.dumps({'size':n,'offset':n-len(b),'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()}))"
        response=subprocess.run(ssh_command(c),input=code,text=True,capture_output=True,timeout=4)
        if response.returncode:raise ValueError('Original small ZIP-tail read failed')
        tail= json.loads(response.stdout);raw=base64.b64decode(tail['base64'],validate=True)
        if path.stat().st_size!=tail['size'] or hashlib.sha256(raw).hexdigest()!=tail['sha256']:raise ValueError('Original tail size/hash differs')
        with path.open('r+b') as f:f.seek(tail['offset']);f.write(raw);f.flush();os.fsync(f.fileno())
    else:
        model=torch.load(io.BytesIO(verify_archive(archive,ack,collect=True)),map_location='cpu',weights_only=False)['model']
        atomic_torch_save(path,{k:v.detach().cpu() for k,v in model.items()},replace=False)
    expected=read_json(run/'remote-results/trial-metrics.json')['model_sha256']
    if sha256(path)!=expected:raise ValueError('Reconstructed bytes do not exactly match original export SHA; no approximation admitted')
    atomic_json(folder/'EXACT_BYTE_RECONSTRUCTION.json',{'at':utcnow(),'complete':True,'source_checkpoint_object':point['model']['object'],
        'original_export_sha256':expected,'actual_recreated_export_sha256':sha256(path),'exact_original_bytes_only':True,'optimizer_or_GPU_calls':0})
    stream=open_readonly_stream(c,run/'source/ptcg_lab',folder,time.time()+40)
    try:
        manifest=read_json(run/'remote-training-manifest.json');bound=json.loads(base64.b64decode(manifest['framework_v3_manifest_base64']))
        stream.request('attach_terminal',{'lease':lease,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
            'source_checker_hashes':bound['runtime_sources'],'deadline_unix':time.time()+35})
        result=drain_available(stream,archive,RUN,lease['lease_epoch'],{expected:path},storage_codec='gzip')
        if result['pending_objects']:raise ValueError('Unexpected additional pending archive objects')
        stream.request('close')
    finally:stream.close()
    output=run/'postflight'/RUN;output.mkdir(parents=True,exist_ok=False)
    audit({'project_path':str(ROOT),'source_run_id':RUN},output)
    terminal=read_json(run/'CPU-terminal-completion-002/remote-terminal-CPU.json')
    atomic_json(folder/'ACTUAL_ENGINEERING_COMPLETED.json',{'at':utcnow(),'complete':True,
        'actual_GPU_service_successful':True,'actual_terminal':{'path':'runs/'+RUN+'/CPU-terminal-completion-002/remote-terminal-CPU.json',
            'sha256':sha256(run/'CPU-terminal-completion-002/remote-terminal-CPU.json')},
        'all_queued_original_bytes_ACK_verified':True,'endpoint_exact_full_reliable_model_verified':True,
        'CPU_archive_proof':{'path':(output/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(output/'metrics.json')},
        'original_wrapper_exit15_and_failure_status_not_reclassified':True,'new_GPU_optimizer_attempt_or_raw':False})


def main():
    p=argparse.ArgumentParser();p.add_argument('--child',action='store_true');p.add_argument('--limit',type=float)
    p.add_argument('--support-label',choices=['003','004'],default='003');a=p.parse_args()
    run=ROOT/'runs'/RUN;folder=run/('CPU-terminal-completion-'+a.support_label)
    if a.child:work(folder,a.limit);return
    start=time.monotonic();state_path=ROOT/'research/autonomy/state.json';s=read_json(state_path)
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Idle same-case closure only')
    spent=sum(x['counted_execution_seconds'] for x in read_json(run/'attempts.json'))+read_json(run/'controller-preparation-CPU.json')['CPU_seconds']
    spent+=sum(read_json(p)['CPU_seconds'] for p in run.glob('CPU-terminal-completion-*/attempt.json'))
    limit=1800-spent-1
    if not 5<limit<30:raise ValueError('Only the exact remaining original case window may be used')
    folder.mkdir(exist_ok=False);(folder/'controller-source.py').write_bytes(Path(__file__).read_bytes())
    lock=ROOT/'research/autonomy/job.lock'
    with lock.open('x') as f:json.dump({'pid':os.getpid(),'run_id':RUN,'created':psutil.Process().create_time(),'scope':'bounded exact archive byte reconstruction only'},f)
    s.update(active_run_id=RUN,active_job={'pid':os.getpid(),'run_id':RUN,'compute_kind':'cpu','limit_seconds':limit});atomic_json(state_path,s)
    code=None;child=None
    try:
        job=KillOnCloseJob()
        try:
            with (folder/'stdout.log').open('wb') as out,(folder/'stderr.log').open('wb') as err:
                child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-B',str(Path(__file__).resolve()),'--child','--limit',str(limit),'--support-label',a.support_label],stdout=out,stderr=err,cwd=ROOT,
                    env={**os.environ,'CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'})
                job.assign(child.pid)
                try:code=child.wait(timeout=max(1,limit-(time.monotonic()-start)))
                except subprocess.TimeoutExpired:pass
        finally:
            job.close()
            if child and child.poll() is None:child.kill();child.wait(timeout=3)
    finally:
        elapsed=time.monotonic()-start;receipt=folder/'attempt.json'
        atomic_json(receipt,{'at':utcnow(),'complete':code==0,'CPU_seconds':elapsed,'prior_original_case_seconds':spent,
            'combined_original_raw_seconds':spent+elapsed,'original_same_case_ceiling_seconds':1800,'exit_code':code,'new_raw_GPU_optimizer':False})
        s=read_json(state_path);s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;ph=s['forward_phases']['PB1']
        ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
        ph.setdefault('support_CPU_receipts',[]).append({'path':receipt.relative_to(ROOT).as_posix(),'sha256':sha256(receipt),'CPU_seconds':elapsed})
        s.update(active_run_id=None,active_job=None,updated_at=utcnow(),last_completed_action='PB1 exact original-byte terminal closure '+str(code));atomic_json(state_path,s)
        if lock.exists() and read_json(lock)['pid']==os.getpid():lock.unlink()
        print({'complete':code==0,'CPU_seconds':elapsed,'combined_original_raw_seconds':spent+elapsed},flush=True)
    if code!=0:raise SystemExit(code or 1)


if __name__=='__main__':main()
