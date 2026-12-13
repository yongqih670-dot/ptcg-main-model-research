"""Finite CPU completion of the same already-successful GPU acceptance raw."""
from pathlib import Path
import argparse,base64,json,os,shutil,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
RUN='20261110T022303Z_pb1-joint-supervised-005_82dd5b'


def work(folder,limit):
    from ptcg_lab.server_boundary_audit import ssh_command
    from ptcg_lab.pb1_ssh_stream import open_readonly_stream
    from ptcg_lab.archive_outbox import drain_available
    from ptcg_lab.pb1_archive_audit import run as audit
    run=ROOT/'runs'/RUN;c=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
    remote=r'''import json,base64,subprocess,os,time,hashlib
from pathlib import Path
lease=LEASE
job=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/lease['run_id']
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();assert boot==lease['identity']['host_boot_id']
p=subprocess.run(['systemctl','--user','show',lease['unit'],'--property=LoadState,ActiveState,SubState,InvocationID,ExecMainPID,MainPID,ExecMainCode,ExecMainStatus,ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic,MemoryMax,ControlGroup,Result'],check=True,capture_output=True,text=True,timeout=10)
props=dict(x.split('=',1) for x in p.stdout.splitlines() if '=' in x);props['unit']=lease['unit']
assert props['MainPID']=='0' and not props['ControlGroup'] and props['Result']=='success' and props['ExecMainStatus']=='0'
assert props['InvocationID']==lease['identity']['invocation_id'] and props['ExecMainStartTimestampMonotonic']==lease['identity']['start_monotonic']
files={}
for name in ['trial-metrics.json','recovery-v2.json','framework-v2-cadence.jsonl','framework-v2-cold-recovery.json','latest-exact-GPU-restore.json','PB1-frozen-start-index.json','PB1-BC-next-step-reference.json','PB1-BC-cold-next-step-comparison.json','PB1-BC-next-step-timing.json','PB1-real-full-BPTT.json','BC-validation-before.json','payload-config.json','derived-inheritance.json','training-updates.json','league.json','progress.json','logs/payload.log']:
 path=job/name;assert path.is_file() and not path.is_symlink() and path.stat().st_size<2**20
 raw=path.read_bytes();files[name]={'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest()}
model=job/'model.pt';assert not model.is_symlink() and model.stat().st_uid==os.getuid() and model.stat().st_size<128*2**20
metrics=json.loads((job/'trial-metrics.json').read_text());assert metrics['complete'] and metrics['engineering_only']
print(json.dumps({'service_properties':props,'host_boot_id':boot,'server_unix':time.time(),'files':files,'model_bytes':model.stat().st_size,'model_sha256':metrics['model_sha256']}))
'''.replace('LEASE',repr(lease),1)
    response=subprocess.run(ssh_command(c),input=remote,text=True,capture_output=True,timeout=min(15,limit))
    if response.returncode:raise RuntimeError(response.stderr[-1500:])
    observed=json.loads(response.stdout)
    (run/'remote-results').mkdir(exist_ok=True)
    for name,item in observed.pop('files').items():
        raw=base64.b64decode(item['base64'],validate=True)
        import hashlib
        if hashlib.sha256(raw).hexdigest()!=item['sha256']:raise ValueError('Original metadata changed')
        dest=run/'remote-results'/('payload.log' if name=='logs/payload.log' else name)
        if dest.exists():
            if dest.read_bytes()!=raw:raise ValueError('Never replace prior original metadata')
        else:dest.write_bytes(raw)
    receipt={**lease,**observed,'at':utcnow(),'exact_owned_terminal_and_empty':True}
    receipt_path=folder/'remote-terminal-CPU.json';atomic_json(receipt_path,receipt)
    lease.update(terminal_receipt_path=receipt_path.relative_to(ROOT).as_posix(),terminal_receipt_sha256=sha256(receipt_path))
    atomic_json(run/'remote-job.json',lease)
    # Standard OpenSSH SCP reads just this immutable owned file. Its bandwidth
    # cap is4MiB/s; original full-content receive/ACK checks still follow.
    model=folder/'original-endpoint-model.pt'
    scp=[shutil.which('scp'),'-C','-l','32768','-i',c['identity_file'],'-P',str(c['port']),
         '-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',
         c['user']+'@'+c['host']+':'+c['server_project_root']+'/jobs/'+RUN+'/model.pt',str(model)]
    done=subprocess.run(scp,capture_output=True,timeout=max(1,limit-25))
    if done.returncode:raise RuntimeError('Bounded immutable endpoint SCP failed: '+done.stderr.decode(errors='replace')[-1000:])
    if model.stat().st_size!=observed['model_bytes'] or sha256(model)!=observed['model_sha256']:raise ValueError('Original endpoint full bytes differ')
    atomic_json(folder/'SCP_READONLY_TRANSFER.json',{'at':utcnow(),'source_object':'model.pt','bytes':model.stat().st_size,
        'sha256':sha256(model),'maximum_network_Kbit_per_second':32768,'no_remote_writes':True,'full_original_SHA_verified':True})
    deadline=time.time()+max(31,limit-8)
    stream=open_readonly_stream(c,run/'source/ptcg_lab',folder,deadline)
    try:
        manifest=read_json(run/'remote-training-manifest.json')
        bound=json.loads(base64.b64decode(manifest['framework_v3_manifest_base64']))
        attach=stream.request('attach_terminal',{'lease':lease,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
            'source_checker_hashes':bound['runtime_sources'],'deadline_unix':deadline})
        if not attach['attached_terminal_only']:raise ValueError('Exact terminal-only attachment required')
        while True:
            drained=drain_available(stream,run/'online-archive',RUN,lease['lease_epoch'],{observed['model_sha256']:model},storage_codec='gzip')
            if not drained['pending_objects']:break
        stream.request('close')
    finally:stream.close()
    output=run/'postflight'/RUN;output.mkdir(parents=True,exist_ok=False)
    audit({'project_path':str(ROOT),'source_run_id':RUN},output)
    # Compare the separately transferred original endpoint with the already
    # verified full reliable checkpoint; retain the original wrapper failure.
    import io,torch
    from ptcg_lab.archive_compressed import verify_archive
    from ptcg_lab.framework_v2_training import semantic_digest
    index=read_json(run/'remote-results/recovery-v2.json');obj=index['points'][-1]['model']['object']
    acks=[read_json(p) for p in (run/'online-archive'/RUN/'acks').glob('*.json')]
    ack=next(a for a in acks if a['object']==obj['path'])
    state=torch.load(io.BytesIO(verify_archive(run/'online-archive',ack,collect=True)),map_location='cpu',weights_only=False)
    weights=torch.load(model,map_location='cpu',weights_only=True)
    if semantic_digest(weights)!=semantic_digest(state['model']):raise ValueError('Endpoint actor differs from reliable state')
    atomic_json(folder/'ACTUAL_ENGINEERING_COMPLETED.json',{'at':utcnow(),'complete':True,
        'actual_GPU_service_successful':True,'actual_terminal':{'path':receipt_path.relative_to(ROOT).as_posix(),'sha256':sha256(receipt_path)},
        'all_queued_original_bytes_ACK_verified':True,'endpoint_exact_full_reliable_model_verified':True,
        'CPU_archive_proof':{'path':(output/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(output/'metrics.json')},
        'original_wrapper_exit15_and_failure_status_not_reclassified':True,'new_GPU_optimizer_attempt_or_raw':False})


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--child',action='store_true');parser.add_argument('--limit',type=float)
    parser.add_argument('--support-label',choices=['001','002'],default='001');args=parser.parse_args()
    run=ROOT/'runs'/RUN;folder=run/('CPU-terminal-completion-'+args.support_label)
    if args.child:work(folder,args.limit);return
    started=time.monotonic();state_path=ROOT/'research/autonomy/state.json';s=read_json(state_path)
    if s.get('active_run_id') or s.get('active_job'):raise ValueError('Original wrapper must first close')
    spent=sum(a['counted_execution_seconds'] for a in read_json(run/'attempts.json'))+read_json(run/'controller-preparation-CPU.json')['CPU_seconds']
    prior=sum(read_json(p)['CPU_seconds'] for p in run.glob('CPU-terminal-completion-*/attempt.json'))
    probes=0. if prior else sum(read_json(p)['CPU_seconds'] for p in run.glob('LIVE_OWNED_READONLY_*.json'))
    extra=0. if prior else 8.;limit=min(80.,1800-spent-prior-probes-extra-3.)
    if limit<30:raise ValueError('Original same-case1800s remainder insufficient')
    folder.mkdir(exist_ok=False);(folder/'controller-source.py').write_bytes(Path(__file__).read_bytes())
    lock=ROOT/'research/autonomy/job.lock'
    with lock.open('x') as f:json.dump({'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':RUN,'scope':'same raw finite CPU terminal completion'},f)
    s.update(active_run_id=RUN,active_job={'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':RUN,'compute_kind':'cpu','limit_seconds':limit})
    atomic_json(state_path,s);code=None;process=None
    try:
        job=KillOnCloseJob()
        try:
            with (folder/'stdout.log').open('wb') as out,(folder/'stderr.log').open('wb') as err:
                process=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-B',str(Path(__file__).resolve()),'--child','--limit',str(limit),'--support-label',args.support_label],
                    cwd=ROOT,stdout=out,stderr=err,env={**os.environ,'CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'})
                job.assign(process.pid)
                try:code=process.wait(timeout=max(1,limit-(time.monotonic()-started)))
                except subprocess.TimeoutExpired:pass
        finally:
            job.close()
            if process and process.poll() is None:process.kill();process.wait(timeout=5)
    finally:
        elapsed=time.monotonic()-started;charge=elapsed+probes+extra
        receipt=folder/'attempt.json';atomic_json(receipt,{'at':utcnow(),'complete':code==0,'CPU_seconds':charge,
            'support_elapsed_seconds':elapsed,'prior_probes_seconds':probes,'prior_local_preflight_support_upper_bound_seconds':extra,
            'original_GPU_and_CPU_preparation_seconds':spent,'prior_CPU_terminal_support_seconds':prior,'combined_original_raw_seconds':spent+prior+charge,
            'original_same_case_ceiling_seconds':1800,'exit_code':code,'one_attempt':True,'new_raw_GPU_optimizer':False})
        s=read_json(state_path);s['budget_used']['cpu_job_wall_hours']+=charge/3600;p=s['forward_phases']['PB1']
        for upper,lower in [('CPU','cpu'),('GPU','gpu')]:p[upper+'_seconds_charged']=(s['budget_used'][lower+'_job_wall_hours']-p['baseline_budget_used'][lower+'_job_wall_hours'])*3600
        p.setdefault('support_CPU_receipts',[]).append({'path':receipt.relative_to(ROOT).as_posix(),'sha256':sha256(receipt),'CPU_seconds':charge})
        s.update(active_run_id=None,active_job=None,updated_at=utcnow(),remote_job=read_json(run/'remote-job.json'),last_completed_action='PB1 original same-case CPU terminal completion '+str(code));atomic_json(state_path,s)
        if lock.exists() and read_json(lock)['pid']==os.getpid():lock.unlink()
        print({'complete':code==0,'CPU_seconds':charge,'combined_original_raw_seconds':spent+prior+charge,'new_raw':False},flush=True)
    if code!=0:raise SystemExit(code or 1)


if __name__=='__main__':main()
