"""Recover the exact terminal D001 partial; retain its failure and every fee."""
from pathlib import Path
import argparse,base64,hashlib,io,json,os,shutil,subprocess,sys,time,zlib
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
RID='20261113T005509Z_pb2-D-PPO-science-001_b53b8b'
RUN=ROOT/'runs'/RID
DEST=ROOT/'research/autonomy/activations/PB2-coverage-20261111/science-D001-recovery-20261113'
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

def collect():
    from ptcg_lab.pb2_ssh_stream import open_readonly_stream
    from ptcg_lab.archive_outbox import drain_available
    from ptcg_lab.server_environment import durable_bytes
    cfg=read_json(RUN/'config.json');lease=read_json(RUN/'remote-job.json');manifest=read_json(RUN/'remote-training-manifest.json')
    bound=json.loads(base64.b64decode(manifest['framework_v3_manifest_base64']));deadline=time.time()+1620
    stream=open_readonly_stream(cfg,RUN/'source/ptcg_lab',DEST,deadline)
    try:
        attached=stream.request('attach_terminal',{'lease':lease,'manifest_sha256':sha256(RUN/'remote-training-manifest.json'),
            'source_checker_hashes':bound['runtime_sources'],'deadline_unix':deadline},timeout=90)
        assert attached['service_properties']['ExecMainStatus']=='9' and not attached['service_properties']['ControlGroup']
        for name in ['metrics.json','trial-metrics.json','failure.json','recovery-v2.json','framework-v2-cadence.jsonl',
            'framework-v2-cold-recovery.json','latest-exact-GPU-restore.json','framework-v3-native-manifest.json',
            'payload-config.json','derived-inheritance.json','training-updates.json','league.json','progress.json',
            'checkpoint-commits/index.json','PB2-frozen-start-index.json','PB2-frozen-start.json','PB2-new-GPU-stream-origin.json',
            'complete-inherited-state-restore.json','PB2-real-input-parity.json','active-clock-server.json',
            'phase-timing-train.json','logs/payload.log']:
            offset=0;parts=[]
            while True:
                row=stream.request('read_file',{'path':name,'offset':offset,'count':256*1024,'optional':True})
                if row.get('exists') is False:break
                assert row['size']<=8*2**20
                raw=base64.b64decode(row['base64'],validate=True);assert hashlib.sha256(raw).hexdigest()==row['sha256']
                parts.append(raw);offset+=len(raw)
                if offset==row['size']:
                    target=RUN/'remote-results'/('payload.log' if name=='logs/payload.log' else name);data=b''.join(parts)
                    if target.exists():assert target.read_bytes()==data
                    else:durable_bytes(target,data)
                    break
        for name,row in stream.request('archive_final').items():
            durable_bytes(RUN/'remote-final-logs'/name,base64.b64decode(row['base64'],validate=True),row['sha256'])
        existing={r['sha256']:{'archive_root':ROOT/r['archive_root'],'ack':r['ack']} for r in cfg.get('local_archive_sources',[])}
        for p in (RUN/'online-archive'/RID/'acks').glob('*.json'):
            row=read_json(p);existing[row['sha256']]={'archive_root':RUN/'online-archive','ack':row}
        pending=stream.request('archive_pending',{'limit':128});atomic_json(DEST/'MISSING_OBJECTS.json',pending)
        old_progress=read_json(RUN/'progress.json');prefixes=[]
        for row in pending['objects']:
            if row['bytes']<16*2**20 or row['sha256'] in existing:continue
            target=DEST/('original-'+row['sha256']+'.bin');prefix=0
            if not target.exists() and row['object']==old_progress.get('object'):
                candidates=list((RUN/'online-archive'/RID/'objects'/Path(row['object']).parent).glob('.incoming-gzip-*'))
                if len(candidates)==1:
                    encoded=candidates[0];before=sha256(encoded);decoder=zlib.decompressobj(16+zlib.MAX_WBITS)
                    with encoded.open('rb') as inp,target.open('xb') as out:
                        while raw:=inp.read(1024*1024):
                            block=decoder.decompress(raw);prefix+=len(block);assert prefix<=row['bytes'];out.write(block)
                    assert sha256(encoded)==before
                    prefixes.append({'source':ref(encoded),'object':row['object'],'raw_prefix_bytes':prefix,'full_hash_required_before_ACK':True})
            began=time.monotonic()
            remote=cfg['server_project_root']+'/jobs/'+RID+'/'+row['object']
            options=['-C','-l','32768','-i',cfg['identity_file'],'-P',str(cfg['port']),'-o','IdentitiesOnly=yes',
                '-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10']
            if target.exists() and target.stat().st_size<row['bytes']:
                batch=DEST/('sftp-'+row['sha256']+'.txt');batch.write_text('reget "'+remote+'" "'+target.as_posix()+'"\n',encoding='utf8')
                command=[shutil.which('sftp') or 'sftp',*options,'-b',str(batch),cfg['user']+'@'+cfg['host']]
            elif not target.exists():
                command=[shutil.which('scp') or 'scp',*options,cfg['user']+'@'+cfg['host']+':'+remote,str(target)]
            else:command=None
            if command:
                z=subprocess.run(command,capture_output=True,timeout=min(650,max(1,deadline-time.time()-90)))
                if z.returncode:raise RuntimeError(z.stderr.decode(errors='replace')[-2000:])
            assert target.stat().st_size==row['bytes'] and sha256(target)==row['sha256']
            existing[row['sha256']]=target
            atomic_json(DEST/('TRANSFER-'+row['sha256']+'.json'),{'at':utcnow(),'object':row['object'],'full_bytes':row['bytes'],
                'sha256':row['sha256'],'reused_prefix_bytes':prefix,'seconds':time.monotonic()-began})
        atomic_json(DEST/'PREFIX_REUSE.json',prefixes)
        while True:
            drained=drain_available(stream,RUN/'online-archive',RID,lease['lease_epoch'],existing,
                progress=lambda row,done:atomic_json(DEST/'TRANSFER_PROGRESS.json',{'at':utcnow(),'object':row['object'],'done':done,'total':row['bytes']}),storage_codec='gzip')
            if not drained['pending_objects']:break
        stream.request('close')
    finally:stream.close()
    import torch
    from ptcg_lab.archive_compressed import verify_archive
    index=read_json(RUN/'remote-results/recovery-v2.json');point=index['points'][-1]
    acks=[read_json(p) for p in (RUN/'online-archive'/RID/'acks').glob('*.json')]
    ack=next(a for a in acks if a['object']==point['tail']['path'])
    tail=torch.load(io.BytesIO(verify_archive(RUN/'online-archive',ack,collect=True)),map_location='cpu',weights_only=False)
    partial=tail['partial_ppo'];assert partial and point['model']['state_revision']==195 and partial['positive_optimizer_steps']==30
    metrics={'at':utcnow(),'complete':False,'engineering_only':False,'learning_role':'D','unique_PPO_trained_decisions':tail['unique_PPO_trained_decisions'],
        'new_unique_PPO_trained_decisions':tail['unique_PPO_trained_decisions'],'partial_PPO_preserved':True,'model_revision':195,
        'original_controller_exit_unknown':True,'original_server_signal9_timeout_preserved':True,'promotion_eligible':False,
        'reconstructed_only_from_latest_complete_checkpoint':True,'remote_manifest_sha256':sha256(RUN/'remote-training-manifest.json'),
        'final_service_identity':lease['identity'],'controlled_outcome':'interrupted_original_partial_state_preserved'}
    assert not (RUN/'metrics.json').exists();atomic_json(RUN/'metrics.json',metrics)
    scope=RUN/'INTERRUPTED_RECOVERY_SCOPE.json';atomic_json(scope,{'at':utcnow(),'source_run_id':RID,
        'source_v2_index_sha256':sha256(RUN/'remote-results/recovery-v2.json'),'latest_original_partial_PPO_only':True,
        'original_runtime_unchanged':cfg['framework_v3_manifest'],'expected_latest_model_revision':195,
        'expected_partial_positive_steps':30,'expected_effective_unique':25025,'next_GPU_restore_required_inline_before_any_optimizer':True,
        'original_exit_signal9_timeout_not_reclassified':True})
    from ptcg_lab.pb2_archive_audit import run as audit
    out=RUN/'postflight'/RID;out.mkdir(parents=True,exist_ok=False)
    audit({'project_path':str(ROOT),'source_run_id':RID,'latest_only':True,'interrupted_CPU_only':True,'interrupted_scope':ref(scope)},out)
    atomic_json(DEST/'LATEST_ORIGINAL_PARTIAL_RECOVERED.json',{'at':utcnow(),'complete':True,'source_run_id':RID,
        'full_CPU_archive_proof':ref(out/'metrics.json'),'exact_latest_GPU_restore_required_inline':True,
        'new_GPU_work':False,'new_optimizer_steps':0,'no_partial_discard_or_parent_restart':True})

def main():
    p=argparse.ArgumentParser();p.add_argument('--child',action='store_true');a=p.parse_args()
    if a.child:collect();return
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);job=s['active_job'];lockpath=ROOT/'research/autonomy/job.lock'
    assert s['active_run_id']==RID and job['run_id']==RID
    actual=read_json(DEST/'READONLY_TERMINAL_AND_CLOCK.json');assert all(not r['same_process_alive'] for r in actual['local_original_processes'])
    lock=read_json(lockpath)
    for actor in [job,lock,lock['child']]:
        try:pr=psutil.Process(actor['pid']);assert abs(pr.create_time()-actor['created'])>=.01
        except psutil.NoSuchProcess:pass
    props=actual['service_properties'];assert actual['terminal'] and actual['empty_cgroup'] and not props['ControlGroup'] and props['ExecMainStatus']=='9' and props['Result']=='timeout'
    before=DEST/'before';before.mkdir(exist_ok=True)
    for name,path in [('state.json',sp),('latest-continuation.json',ROOT/'research/autonomy/latest-continuation.json'),('job.lock',lockpath)]:
        if (before/name).exists():assert (before/name).read_bytes()==path.read_bytes()
        else:(before/name).write_bytes(path.read_bytes())
    lease=read_json(RUN/'remote-job.json')
    terminal=RUN/'remote-terminal-reconciled.json';assert not terminal.exists()
    atomic_json(terminal,{**lease,'at':utcnow(),'host_boot_id':actual['host_boot_id'],'server_unix':actual['server_unix'],
        'service_properties':dict(props,unit=lease['unit']),
        'unit_property_alias_basis':'Exact queried unit in the immutable source lease and matching InvocationID/start/boot',
        'original_terminal_receipt_preserved':ref(RUN/'remote-terminal.json') if (RUN/'remote-terminal.json').exists() else None})
    lease.update(terminal_receipt_path=terminal.relative_to(ROOT).as_posix(),terminal_receipt_sha256=sha256(terminal));atomic_json(RUN/'remote-job.json',lease)
    clock=actual['files']['active-clock-server.json']['data'];assert clock['verified_wait_seconds']==0
    residual=max(0.,int(props['ExecMainExitTimestampMonotonic'])/1e6-clock['observed_monotonic'])
    total=max(job['accounted_seconds'],clock['counted_execution_seconds']+residual);added=total-job['accounted_seconds']
    original_attempt=[{'attempt':1,'at':utcnow(),'seconds':total,'counted_execution_seconds':total,'status':'failed',
        'exit_code':None,'original_local_process_exit_unknown':True,'native_ExecMainCode':props['ExecMainCode'],'native_signal':9,
        'native_Result':'timeout','compute_kind':'gpu','verified_shared_wait_seconds':0,'original_booked_seconds_preserved':job['accounted_seconds'],
        'append_only_final_clock_to_exit_seconds':added,'terminal_proof':ref(DEST/'READONLY_TERMINAL_AND_CLOCK.json')}]
    if (RUN/'attempts.json').exists():
        old=read_json(RUN/'attempts.json');assert len(old)==1 and old[0]['status']=='failed' and abs(old[0]['counted_execution_seconds']-total)<1e-6
    else:atomic_json(RUN/'attempts.json',original_attempt)
    from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
    s['budget_used']['gpu_job_wall_hours']+=added/3600;sync_remote_intent(ROOT,s,RID);validate_no_unreconciled_remote(ROOT,s)
    s.update(active_run_id=None,active_job=None,last_run_id=RID,updated_at=utcnow());atomic_json(sp,s);lockpath.unlink()
    remaining=min(28800-total,lease['deadline_unix']-time.time(),1750);assert remaining>=1700
    from ptcg_lab.processes import KillOnCloseJob
    own={'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':RID,'compute_kind':'cpu','limit_seconds':1700,
        'scope':'Same-original-raw exact terminal missing-byte/ACK and full partial-state recovery'}
    with lockpath.open('x',encoding='utf8') as f:json.dump(own,f)
    s.update(active_run_id=RID,active_job=own);atomic_json(sp,s)
    group=KillOnCloseJob();child=None;code=None
    try:
        child=subprocess.Popen([sys.executable,'-X','utf8','-B',__file__,'--child'],cwd=ROOT,
            env={**os.environ,'CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'})
        group.assign(child.pid);code=child.wait(timeout=1700)
    finally:
        group.close()
        if child and child.poll() is None:child.wait(timeout=10)
        pending=ROOT/'research/autonomy/activations/PB2-coverage-20261111/formal-C-live-20261113/PENDING_READONLY_CPU_RECEIPTS.json'
        pending_cost=read_json(pending)['CPU_seconds'];cost=time.monotonic()-began+actual['readonly_probe_CPU_seconds_pending']+pending_cost+10
        fee=DEST/'CPU_SUPPORT_ACCOUNTING.json';atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'exit_code':code,'new_raw':0,'new_GPU_work':False,
            'includes_pending_old_readonly_probes':ref(pending),'includes_terminal_probe':ref(DEST/'READONLY_TERMINAL_AND_CLOCK.json'),
            'original_GPU_debit_total':total,'append_only_GPU_supplement':added,'all_original_failures_and_costs_retained':True})
        s=read_json(sp);ph=s['forward_phases']['PB2'];s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['support_CPU_receipts'].append(ref(fee))
        ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
        s.update(active_run_id=None,active_job=None,last_run_id=RID,updated_at=utcnow(),last_completed_action='D001 exact original terminal partial recovery '+str(code));atomic_json(sp,s)
        lp=ROOT/'research/autonomy/latest-continuation.json';l=read_json(lp);l.update(at=utcnow(),PB2=ph,active_run_id=None,active_job_identity=None,
            active_cost_not_finalized=False,budget_snapshot=s['budget_used'],PB2_D001_recovery_CPU=ref(fee));atomic_json(lp,l)
        if lockpath.exists() and read_json(lockpath)['pid']==os.getpid():lockpath.unlink()
        print({'recovered':code==0,'CPU_seconds':cost,'original_GPU_seconds':total,'GPU_supplement':added},flush=True)
    if code:raise SystemExit(code)

if __name__=='__main__':main()
