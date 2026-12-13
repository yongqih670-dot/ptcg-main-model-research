"""Collect the same original live copy after a failed read-only SSH connection."""
from pathlib import Path
import base64,json,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
RID='20261112T122236Z_pb2-migrate_hdd4_3ca7fa'
NEW='/srv/storage4/project_user/ptcg-hybrid-v3'


def main():
    run=ROOT/'runs'/RID;original=read_json(run/'remote-job.json');handle=original['identity'];deadline=original['ticket']['deadline_unix']
    config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');sp=ROOT/'research/autonomy/state.json';state=read_json(sp);phase=state['forward_phases']['PB2'];policy=read_json(ROOT/'research/autonomy/policy.json')
    assert not state.get('active_job') and not state.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
    assert phase['HDD4_migration']['copy_run_id']==RID and RID in phase['data_job_ids']
    assert handle['invocation_id']=='94ec81924ec24ad580fd3e3d4756e828' and 60<deadline-time.time()<21600
    attempts=read_json(run/'attempts.json');assert len(attempts)==1 and attempts[0]['result']=='failed'
    prior=attempts[0]['counted_execution_seconds']+sum(read_json(p)['additional_CPU_seconds'] for p in (run/'continuations').glob('control-*/CPU_ACCOUNTING.json'))
    origin=__import__('datetime').datetime.fromisoformat(read_json(run/'config.json')['at']).timestamp()
    number=1
    while (run/f'continuations/control-{number:03d}').exists():number+=1
    folder=run/f'continuations/control-{number:03d}';folder.mkdir(parents=True,exist_ok=False)
    (folder/'ATTACH_CONTROLLER_ORIGINAL.py').write_bytes(Path(__file__).read_bytes())
    atomic_json(folder/'CONTROLLER_SOURCE.json',{'at':utcnow(),'script_sha256':sha256(folder/'ATTACH_CONTROLLER_ORIGINAL.py'),'new_raw':0})
    remaining=(deadline-time.time())/3600
    assert state['budget_used']['cpu_job_wall_hours']+remaining+1/60<policy['budget']['cpu_job_wall_hours_max']-12
    assert state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours']+remaining+1/60<phase['CPU_hours_max']
    def rpc(script,timeout=35):
        tries=[]
        for attempt in range(3):
            try:
                response=subprocess.run(ssh_command(config),input=script,text=True,capture_output=True,timeout=min(timeout,max(1,deadline-time.time()-10)))
                if response.returncode==0:return json.loads(response.stdout)
                detail=response.stderr[-2500:];code=response.returncode
            except subprocess.TimeoutExpired as exc:detail=str(exc);code=None
            tries.append({'at':utcnow(),'attempt':attempt+1,'exit_code':code,'error':detail})
            atomic_json(folder/'LAST_READONLY_CONNECTION_RETRIES.json',tries)
            if code not in (None,255) or attempt==2 or time.time()>deadline-60:raise RuntimeError('Same original copy status/collection unavailable; do not initialize another copy')
            time.sleep(3)
    status=r'''import pathlib,json,subprocess,os,signal
signal.alarm(20)
h=HANDLE;root=pathlib.Path(ROOT_PATH);job=root/'jobs'/RID_VALUE
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005 and json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
x=subprocess.run(['systemctl','--user','show',h['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10);p=dict(a.split('=',1) for a in x.stdout.splitlines() if '=' in a)
assert p['InvocationID']==h['invocation_id'] and p['ExecMainStartTimestampMonotonic']==h['start_monotonic']
assert pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()==h['host_boot_id']
terminal=p['ActiveState'] in ('failed','inactive') or p['ActiveState']=='active' and p['SubState']=='exited'
if terminal and p['ControlGroup']:
 cg=pathlib.Path('/sys/fs/cgroup')/p['ControlGroup'].lstrip('/');assert not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
o={'terminal':terminal,'identity':h,'properties':p}
for name in ['copy-progress.json','copy-failure.json']:
 f=job/name
 if f.exists():o[name]=json.loads(f.read_text())
if terminal:o['stderr_tail']=(job/'stderr.log').read_text()[-5000:]
print(json.dumps(o))
'''.replace('HANDLE',repr(handle)).replace('ROOT_PATH',repr(NEW)).replace('RID_VALUE',repr(RID))
    live=rpc(status);atomic_json(folder/'EXACT_ORIGINAL_ATTACH.json',dict(live,at=utcnow(),original_attempt_untouched=True,new_raw=0,new_remote_service=0,deadline_unix=deadline))
    identity={'run_id':RID,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','job_kind':'PB2_same_original_HDD4_copy_control','limit_seconds':max(1,int(deadline-time.time())),'original_deadline_unix':deadline,'original_attempt_preserved':True,'new_raw':0}
    lock=ROOT/'research/autonomy/job.lock'
    with lock.open('x',encoding='utf-8') as f:json.dump(identity,f)
    state.update(active_run_id=RID,active_job=identity,updated_at=utcnow());atomic_json(sp,state)
    lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp);latest.update(at=utcnow(),active_run_id=RID,active_job_identity=identity,active_cost_not_finalized=True,current_phase='PB2_HDD4_COPY_SAME_ORIGINAL_CONTROL_REATTACHED');atomic_json(lp,latest)
    succeeded=False
    try:
        while True:
            row=rpc(status);atomic_json(run/'progress.json',dict(row,at=utcnow()))
            if row['terminal']:break
            if time.time()>deadline-30:raise TimeoutError('Original six-hour copy ticket was not extended')
            time.sleep(15)
        terminal=folder/'REMOTE_TERMINAL.json';atomic_json(terminal,dict(row,at=utcnow()))
        progress=row.get('copy-progress.json',{})
        if row['properties']['Result']!='success' or row['properties']['ExecMainStatus']!='0' or not progress.get('complete'):raise RuntimeError('Original server copy did not complete; retain original source and partial new target')
        for name in ['full-copy-manifest.json.gz','actual-resource-limits.json']:
            target=run/name
            offset=target.stat().st_size if target.exists() else 0
            while True:
                script="import pathlib,json,base64,hashlib\np=pathlib.Path("+repr(NEW+'/jobs/'+RID+'/'+name)+")\nwith p.open('rb') as f:f.seek("+str(offset)+");b=f.read(512*1024)\nprint(json.dumps({'offset':"+str(offset)+",'bytes':p.stat().st_size,'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()}))"
                frame=rpc(script,30);data=base64.b64decode(frame['base64'],validate=True)
                assert frame['offset']==offset and __import__('hashlib').sha256(data).hexdigest()==frame['sha256']
                assert offset<=frame['bytes'],'Existing partial evidence exceeds the exact original server file'
                with target.open('ab' if target.exists() else 'xb') as f:f.write(data)
                offset+=len(data)
                if offset==frame['bytes']:break
                assert data
        assert sha256(run/'full-copy-manifest.json.gz')==progress['manifest_sha256']
        # Keep the potentially large manifest decode on the server, not the gaming PC.
        script="import pathlib,gzip,json,hashlib,signal,resource,os\nsignal.alarm(45);resource.setrlimit(resource.RLIMIT_AS,(4*2**30,4*2**30));os.nice(10)\np=pathlib.Path("+repr(NEW+'/jobs/'+RID+'/full-copy-manifest.json.gz')+")\nb=p.read_bytes();assert hashlib.sha256(b).hexdigest()=="+repr(progress['manifest_sha256'])+"\nm=json.loads(gzip.decompress(b));print(json.dumps({k:m[k] for k in ['source_root','target_root','source_unchanged','symlinks_preserved_without_following','hardlink_groups_preserved']}))"
        summary=rpc(script,50)
        assert summary['source_unchanged'] and summary['symlinks_preserved_without_following'] and summary['hardlink_groups_preserved'] and progress['hardlinks_preserved']==50660
        atomic_json(run/'metrics.json',{'at':utcnow(),'complete':True,'copy_only':True,'activated':False,'source_root':summary['source_root'],'target_root':NEW,'progress':progress,'manifest_sha256':progress['manifest_sha256'],'original_source_retained':True,'all_old_fees_raws_and_receipt_bytes_retained':True,'original_controller_attempt_still_failed':True,'original_remote_copy_service_not_restarted':True,'terminal_receipt':{'path':terminal.relative_to(ROOT).as_posix(),'sha256':sha256(terminal)},'next_action':'Same original copy complete; minimum new-root environment/recovery/Git and actual native work, then verified duplicate release and continued training.'})
        succeeded=True
        print({'complete':True,'same_original_run':RID,'hardlinks':progress['hardlinks_preserved'],'no_copy_restart':True},flush=True)
    finally:
        # Append the unbooked original wall span, including the brief receiver gap.
        total=max(prior,time.time()-origin+2);additional=total-prior
        fee=folder/'CPU_ACCOUNTING.json';atomic_json(fee,{'at':utcnow(),'same_original_run_id':RID,'original_attempt_seconds_retained':prior,'total_original_case_seconds_including_control_gap_and_collection':total,'additional_CPU_seconds':additional,'verified_wait_exemption_seconds':0,'new_raw':0,'new_attempt':0,'server_copy_not_restarted':True,'copy_complete':succeeded})
        state=read_json(sp);assert state['active_run_id']==RID;phase=state['forward_phases']['PB2'];state['budget_used']['cpu_job_wall_hours']+=additional/3600
        phase['support_CPU_receipts'].append({'path':fee.relative_to(ROOT).as_posix(),'sha256':sha256(fee)});phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
        state.update(active_run_id=None,active_job=None,updated_at=utcnow(),last_completed_action='Original HDD4 copy '+('completed after same-service control reattach' if succeeded else 'control support stopped; reconcile original bounded service'))
        atomic_json(sp,state);latest=read_json(lp);latest.update(at=utcnow(),active_run_id=None,active_job_identity=None,active_cost_not_finalized=False,PB2=phase,budget_snapshot=state['budget_used']);atomic_json(lp,latest)
        if lock.exists() and read_json(lock).get('run_id')==RID:lock.unlink()

if __name__=='__main__':main()
