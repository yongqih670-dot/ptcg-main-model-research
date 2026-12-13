"""Recover one stopped scientific raw; preserve its latest positive state."""
from pathlib import Path
import argparse,base64,hashlib,json,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
RID='20261112T054821Z_pb2-opponent-bc-science-010_a3601f'
RUN=ROOT/'runs'/RID
DEST=ROOT/'research/autonomy/activations/PB2-coverage-20261111/science010-recovery-20261112'
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

def collect():
    from ptcg_lab.pb2_ssh_stream import open_readonly_stream
    from ptcg_lab.archive_outbox import drain_available
    from ptcg_lab.server_environment import durable_bytes
    cfg=read_json(RUN/'config.json');lease=read_json(RUN/'remote-job.json')
    manifest=read_json(RUN/'remote-training-manifest.json')
    bound=json.loads(base64.b64decode(manifest['framework_v3_manifest_base64']))
    deadline=time.time()+1650
    stream=open_readonly_stream(cfg,RUN/'source/ptcg_lab',DEST,deadline)
    try:
        stream.request('attach_terminal',{'lease':lease,'manifest_sha256':sha256(RUN/'remote-training-manifest.json'),
            'source_checker_hashes':bound['runtime_sources'],'deadline_unix':deadline})
        for name in ['metrics.json','trial-metrics.json','failure.json','recovery-v2.json','framework-v2-cadence.jsonl','framework-v2-cold-recovery.json',
            'latest-exact-GPU-restore.json','framework-v3-native-manifest.json','payload-config.json','derived-inheritance.json',
            'training-updates.json','league.json','progress.json','checkpoint-commits/index.json','BC-validation-before.json',
            'active-clock-server.json','phase-timing-train.json','logs/payload.log']:
            offset=0;chunks=[]
            while True:
                row=stream.request('read_file',{'path':name,'offset':offset,'count':256*1024,'optional':name in ('metrics.json','phase-timing-train.json','BC-validation-before.json','trial-metrics.json','failure.json','framework-v2-cold-recovery.json')})
                if row.get('exists') is False:break
                if row['size']>4*2**20:raise ValueError('Bounded metadata only')
                data=base64.b64decode(row['base64'],validate=True)
                if hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('Metadata chunk changed')
                chunks.append(data);offset+=len(data)
                if offset==row['size']:
                    durable_bytes(RUN/'remote-results'/('payload.log' if name=='logs/payload.log' else name),b''.join(chunks));break
        for name,row in stream.request('archive_final').items():
            durable_bytes(RUN/'remote-final-logs'/name,base64.b64decode(row['base64'],validate=True),row['sha256'])
        # Existing verified objects and ACKs are reused; transfer missing bytes only.
        existing={row['sha256']:{'archive_root':ROOT/row['archive_root'],'ack':row['ack']}
            for row in cfg.get('local_archive_sources',[])}
        for p in (RUN/'online-archive'/RID/'acks').glob('*.json'):
            row=read_json(p);existing[row['sha256']]={'archive_root':RUN/'online-archive','ack':row}
        import shutil
        pending=stream.request('archive_pending',{'limit':128})
        for row in pending['objects']:
            if row['bytes']<16*2**20 or row['sha256'] in existing:continue
            target=DEST/('original-'+row['sha256']+'.bin')
            if not target.exists():
                scp=[shutil.which('scp'),'-C','-l','32768','-i',cfg['identity_file'],'-P',str(cfg['port']),
                    '-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',
                    cfg['user']+'@'+cfg['host']+':'+cfg['server_project_root']+'/jobs/'+RID+'/'+row['object'],str(target)]
                done=subprocess.run(scp,capture_output=True,timeout=min(600,max(1,deadline-time.time()-60)))
                if done.returncode:raise RuntimeError('Read-only SCP failed: '+done.stderr.decode(errors='replace')[-800:])
            if target.stat().st_size!=row['bytes'] or sha256(target)!=row['sha256']:raise ValueError('Original SCP full bytes differ')
            existing[row['sha256']]=target
        while True:
            drained=drain_available(stream,RUN/'online-archive',RID,lease['lease_epoch'],existing,
                progress=lambda row,done:atomic_json(DEST/'TRANSFER_PROGRESS.json',{'at':utcnow(),'object':row['object'],'done':done,'total':row['bytes']}),storage_codec='gzip')
            if not drained['pending_objects']:break
        stream.request('close')
    finally:stream.close()
    original_metrics=RUN/'remote-results/metrics.json'
    if original_metrics.exists():metrics=read_json(original_metrics)
    else:
        import io,torch
        from ptcg_lab.archive_compressed import verify_archive
        index=read_json(RUN/'remote-results/recovery-v2.json');last=index['points'][-1]
        acks=[read_json(p) for p in (RUN/'online-archive'/RID/'acks').glob('*.json')]
        ack=next(a for a in acks if a['object']==last['tail']['path'])
        tail=torch.load(io.BytesIO(verify_archive(RUN/'online-archive',ack,collect=True)),map_location='cpu',weights_only=False)
        q=tail['supervised_state']
        metrics={'at':utcnow(),'complete':False,'engineering_only':False,'learning_role':'OPPONENT_BC',
            'BC_checkpoint_complete':True,'BC_stage_endpoint_reached':False,
            'BC_finished_full_frozen_pass':q['finished'],'complete_training_BO3':q['complete_training_BO3'],
            'complete_actor_games':q['complete_actor_games'],'nonforced_exposures':q['nonforced_exposures'],
            'positive_supervised_optimizer_steps':q['positive_optimizer_steps'],'PPO_effective_unique_credit':0,
            'unique_PPO_trained_decisions':0,'new_unique_PPO_trained_decisions':0,
            'validation_before':tail['supervised_initial_validation'],'validation_after':tail.get('supervised_latest_validation'),
            'reconstructed_only_from_actual_latest_complete_checkpoint':True,
            'volatile842_updates_not_adopted_or_counted':True,'source_v2_index_sha256':sha256(RUN/'remote-results/recovery-v2.json')}

    metrics.update(remote_manifest_sha256=sha256(RUN/'remote-training-manifest.json'),final_service_identity=lease['identity'],
        promotion_eligible=False,controlled_outcome='checkpointed_after_controller_loss',engineering_only=False,
        original_local_controller_exit_unknown=True,terminal_completion_support=True)
    if (RUN/'metrics.json').exists():raise FileExistsError('Preserve original metrics')
    atomic_json(RUN/'metrics.json',metrics)
    from ptcg_lab.pb2_archive_audit import run as audit
    out=RUN/'postflight'/RID;out.mkdir(parents=True,exist_ok=False)
    scope=RUN/'INTERRUPTED_RECOVERY_SCOPE.json'
    atomic_json(scope,{'at':utcnow(),'source_run_id':RID,'source_v2_index_sha256':sha256(RUN/'remote-results/recovery-v2.json'),
        'next_GPU_restore_required_inline_before_any_optimizer':True,'original_exit1_and_CPU_only_recovery_not_reclassified':True})
    audit({'project_path':str(ROOT),'source_run_id':RID,'latest_only':True,'interrupted_CPU_only':True,'interrupted_scope':ref(scope)},out)
    atomic_json(DEST/'LATEST_STATE_RECOVERED.json',{'at':utcnow(),'complete':True,
        'original_raw_and_attempt_preserved':True,'all_missing_bytes_and_ACKs_completed':True,
        'full_archive_proof':ref(out/'metrics.json'),'server_exit_one_preserved':True,'latest_GPU_restore_deferred_to_actual_next_scientific_start':True,'new_GPU_work_or_raw':False})

def main():
    p=argparse.ArgumentParser();p.add_argument('--child',action='store_true');p.add_argument('--support-only',action='store_true');a=p.parse_args()
    if a.child:collect();return
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);job=s.get('active_job')
    if not a.support_only:
        if s['active_run_id']!=RID or job['run_id']!=RID:raise ValueError('Exact stale original only')
        lockpath=ROOT/'research/autonomy/job.lock';lock=read_json(lockpath)
        execution=read_json(ROOT/'research/autonomy/activations/PB2-coverage-20261111/opponent-finite-executor-008/EXECUTION.json')
        actors=[job,lock,lock['child'],{'pid':execution['PID'],'created':execution['created']}]
        for actor in actors:
            try:
                proc=psutil.Process(actor['pid'])
                if abs(proc.create_time()-actor['created'])<.01:raise ValueError('Original local actor still exists')
            except psutil.NoSuchProcess:pass
        evidence=DEST/'READONLY_TERMINAL_AND_CLOCK.json';actual=read_json(evidence);props=actual['service_properties'];lease=read_json(RUN/'remote-job.json')
        if not actual['terminal'] or props['ControlGroup'] or props['ExecMainStatus']!='1':raise ValueError('Exact successful terminal source required')
        before=DEST/'before';before.mkdir(exist_ok=False)
        for name,source in [('state.json',sp),('latest-continuation.json',ROOT/'research/autonomy/latest-continuation.json'),('job.lock',lockpath)]:
            (before/name).write_bytes(source.read_bytes())
        terminal=RUN/'remote-terminal.json'
        if terminal.exists() or (RUN/'attempts.json').exists():raise FileExistsError('Preserve prior original receipts')
        atomic_json(terminal,{**lease,'at':utcnow(),**{k:actual[k] for k in ['host_boot_id','server_unix','service_properties']}})
        lease.update(terminal_receipt_path=terminal.relative_to(ROOT).as_posix(),terminal_receipt_sha256=sha256(terminal));atomic_json(RUN/'remote-job.json',lease)
        clock=actual['files']['active-clock-server.json']['data']
        if clock['verified_wait_seconds']:raise ValueError('Inspect nonzero waits separately')
        # Preserve the higher already-booked local job charge, including transfer.
        # The unobserved original process exit is never presented as measured.
        exit_residual=max(0.,int(props['ExecMainExitTimestampMonotonic'])/1e6-clock['observed_monotonic'])
        total=max(job['accounted_seconds'],clock['counted_execution_seconds']+exit_residual);added=total-job['accounted_seconds']
        atomic_json(RUN/'attempts.json',[{'attempt':1,'at':utcnow(),'seconds':total,'counted_execution_seconds':total,
            'status':'failed','exit_code':None,'original_local_process_exit_unknown':True,'remote_native_exit_code':1,
            'compute_kind':'gpu','verified_shared_wait_seconds':0,'original_booked_seconds_preserved':job['accounted_seconds'],
            'append_only_final_server_clock_to_exit_seconds':added,'server_clock_seconds':clock['counted_execution_seconds'],
            'server_training_checkpoint_valid':True,'reconciliation':ref(evidence)}])
        s['budget_used']['gpu_job_wall_hours']+=added/3600
        from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
        sync_remote_intent(ROOT,s,RID);validate_no_unreconciled_remote(ROOT,s)
        s.update(active_run_id=None,active_job=None,last_run_id=RID,updated_at=utcnow(),last_completed_action='PB2 source failed saving checkpoint; latest fully committed state preserved with original exit1')
        atomic_json(sp,s);lockpath.unlink()
    else:
        if s.get('active_run_id') or s.get('active_job') or (ROOT/'research/autonomy/job.lock').exists():raise ValueError('Original CPU support must be terminal')
        lockpath=ROOT/'research/autonomy/job.lock';actual={'readonly_probe_CPU_seconds_pending':0}
    from ptcg_lab.processes import KillOnCloseJob
    own={'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':RID,'compute_kind':'cpu','limit_seconds':1750,'scope':'same original raw terminal archive support'}
    with lockpath.open('x',encoding='utf-8') as f:json.dump(own,f)
    s.update(active_run_id=RID,active_job=own);atomic_json(sp,s)
    code=None;child=None;group=KillOnCloseJob()
    try:
        child=subprocess.Popen([sys.executable,'-X','utf8','-B',__file__,'--child'],cwd=ROOT,
            env={**os.environ,'CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'})
        group.assign(child.pid);code=child.wait(timeout=1750)
    finally:
        group.close()
        if child and child.poll() is None:child.wait(timeout=10)
        cost=time.monotonic()-began+actual['readonly_probe_CPU_seconds_pending']+10
        index=len(list(DEST.glob('CPU_SUPPORT_ACCOUNTING*.json')))+1
        fee=DEST/f'CPU_SUPPORT_ACCOUNTING_{index:03d}.json';atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'exit_code':code,'new_raw':0,'new_GPU_work':False,
            'includes_initial_readonly_probe':ref(DEST/'READONLY_TERMINAL_AND_CLOCK.json') if actual['readonly_probe_CPU_seconds_pending'] else None,'preserve_original_GPU_and_raw_charges':True})
        s=read_json(sp);s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph=s['forward_phases']['PB2'];ph['support_CPU_receipts'].append(ref(fee))
        ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
        s.update(active_run_id=None,active_job=None,last_run_id=RID,updated_at=utcnow(),last_completed_action='PB2 original raw latest terminal archive support '+str(code));atomic_json(sp,s)
        if lockpath.exists() and read_json(lockpath)['pid']==os.getpid():lockpath.unlink()
        print({'complete':code==0,'CPU_seconds':cost,'new_GPU_raw':0},flush=True)
    if code:raise SystemExit(code)

if __name__=='__main__':main()
