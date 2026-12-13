"""One finite CPU archive-support batch; every original path and byte retained."""
from pathlib import Path
import argparse,hashlib,inspect,json,os,shlex,subprocess,sys,threading,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
from ptcg_lab.server_boundary_audit import ssh_command
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    began=time.monotonic();parser=argparse.ArgumentParser();parser.add_argument('--batch',type=int,required=True);a=parser.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB1']
    if s.get('active_job') or s.get('active_run_id') or (ROOT/'research/autonomy/job.lock').exists():raise ValueError('Idle sole controller only')
    pref=ph['same_byte_archive_maintenance_plan'];pp=ROOT/pref['path']
    if sha256(pp)!=pref['sha256']:raise ValueError('Frozen archive maintenance plan changed')
    plan=read_json(pp)
    if not 1<=a.batch<=len(plan['bins']):raise ValueError('One predeclared batch only')
    helper=ROOT/plan['helper']['path']
    if sha256(helper)!=plan['helper']['sha256']:raise ValueError('Actual tested same-byte helper changed')
    from ptcg_lab.pb1_framework import validate_manifest_local
    validate_manifest_local(ROOT,{'framework_v3_manifest':plan['protected_current_runtime']})
    if plan['protected_current_runtime']!=ph['current_runtime_candidate']:raise ValueError('No runtime changes in archive support')
    from ptcg_lab.remote_lease import validate_no_unreconciled_remote
    validate_no_unreconciled_remote(ROOT,s)
    remainder=(ph['CPU_hours_max']-s['budget_used']['cpu_job_wall_hours']+ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    forecast=read_json(ROOT/'research/autonomy/activations/PB1-public-replay-20261109/MAIN_ROUTE_MEASURED_FORECAST_002.json')
    if remainder<1500+forecast['planned_CPU_seconds_with_margin']:raise ValueError('Protect all remaining route CPU and final reserves')
    batch=plan['bins'][a.batch-1]
    all_aliases=[n for g in batch['groups'] for r in g['inodes'] for n in r['aliases']]
    if len(all_aliases)!=len(set(all_aliases)):raise ValueError('A pathname belongs to conflicting hash groups')
    run=ROOT/'runs'/plan['original_source_run_id'];folder=run/f'CPU-immutable-archive-support-{a.batch:03d}';folder.mkdir(exist_ok=False)
    prior=sum(x.get('counted_execution_seconds',x['seconds']) for x in read_json(run/'attempts.json'))+read_json(run/'controller-preparation-CPU.json')['CPU_seconds']
    prior+=sum(read_json(p)['CPU_seconds'] for p in run.glob('CPU-immutable-archive-support-*/CPU_ACCOUNTING.json'))
    original_clock=read_json(run/'remote-training-manifest.json')['active_clock_scope']
    policy=read_json(ROOT/'research/autonomy/policy.json')
    if (prior+1500>28800 or time.time()+1500>original_clock['hard_deadline_unix']
            or s['budget_used']['cpu_job_wall_hours']+1500/3600>policy['budget']['cpu_job_wall_hours_max']-12):
        raise ValueError('Original8h/24h and protected project CPU budget must cover support')
    (folder/'helper-source.py').write_bytes(helper.read_bytes());(folder/'controller-source.py').write_bytes(Path(__file__).read_bytes())
    atomic_json(folder/'INPUT.json',{'plan':pref,'batch':a.batch,'batch_body':batch,'maximum_CPU_wall_seconds':1500,
        'source_failed_raw_preserved':run.name,'no_new_raw_or_attempt':True})
    # Source identity, original bytes and graph references remain unchanged.
    # Only new rollback links are unlinked after complete postflight.
    remote='import os,json,sys,time,signal,hashlib,shutil,subprocess\nfrom pathlib import Path\n'
    remote+='exec('+repr(helper.read_text(encoding='utf-8'))+')\n'
    from ptcg_lab.server_workspace import logical_bytes
    remote+=inspect.getsource(logical_bytes)+'\n'
    remote+='batch='+repr(batch)+'\nplan_sha='+repr(pref['sha256'])+'\nbatch_number='+str(a.batch)+'\n'
    remote+=r'''
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');uid=1005
assert root.resolve()==root and root.stat().st_uid==os.getuid()==uid and root.stat().st_mode&0o077==0
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':uid,'root':str(root)}
allowed=[root/'jobs',root/'engineering',root/'tmp/tr16-full-CPU-prepare-k__gpf9w']
def running():
 p=subprocess.run(['systemctl','--user','list-units','--type=service','--state=running','--all','--plain','--no-pager','--no-legend','ptcg-*'],text=True,capture_output=True,timeout=10,check=True)
 return p.stdout.strip()
assert not running(),'A project service is running'
old=Path('/srv/storage1/project_user/ptcg-hybrid-v3');assert old.resolve()==old and old.stat().st_uid==uid
used_before=logical_bytes(root)+logical_bytes(old)+256*2**20
assert used_before+2*2**30<=271213448550
assert shutil.disk_usage(root).free>=20*2**30+16*2**20
base=root/'jobs/20261110T072338Z_pb1-main-bc-science-001_128771'/('CPU-immutable-archive-support-%03d'%batch_number)
assert not base.exists();base.mkdir(mode=0o700)
started=time.monotonic();deadline=started+1420;read_bytes=0;last_progress=started;last_service_check=started
free_before=shutil.disk_usage(root).free
identity={'pid':os.getpid(),'start_ticks':Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19],
 'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'plan_sha256':plan_sha,'batch':batch_number}
def durable(name,value):
 path=base/name;temp=path.with_name('.'+path.name+'.tmp')
 with temp.open('w') as stream:json.dump(value,stream,separators=(',',':'));stream.flush();os.fsync(stream.fileno())
 os.replace(temp,path);fsync_dir(base)
def event(kind,value):
 row={'kind':kind,'at_unix':time.time(),'elapsed_seconds':time.monotonic()-started,**value}
 with (base/'events.jsonl').open('a') as stream:stream.write(json.dumps(row,separators=(',',':'))+'\n');stream.flush();os.fsync(stream.fileno())
 print(json.dumps(row,separators=(',',':')),flush=True)
def interrupted(signum,frame):raise TimeoutError('Finite archive support stop signal')
signal.signal(signal.SIGALRM,interrupted);signal.signal(signal.SIGHUP,interrupted);signal.signal(signal.SIGTERM,interrupted);signal.alarm(1440)
def pacing(amount):
 global read_bytes,last_progress
 read_bytes+=amount
 while True:
  now=time.monotonic()
  if now>deadline-60:raise TimeoutError('Archive hash closing reserve')
  delay=read_bytes/(4*2**20)-(now-started)
  if delay<=0:break
  time.sleep(min(.25,delay))
 if time.monotonic()-last_progress>=30:
  last_progress=time.monotonic();event('full_hash_progress',{'bytes_hashed':read_bytes,'physical_free_bytes':shutil.disk_usage(root).free})
def guard():
 global last_service_check
 if time.monotonic()>deadline-60:raise TimeoutError('Archive mutation closing reserve')
 if shutil.disk_usage(root).free<20*2**30+16*2**20:raise OSError('Original20GiB physical reserve reached')
 if time.monotonic()-last_service_check>=10:
  assert not running(),'A project service appeared';last_service_check=time.monotonic()
durable('IDENTITY.json',identity);event('identity',identity);results=[];complete=False;error=None
try:
 for index,group in enumerate(batch['groups']):
  guard();event('group_begin',{'group_index':index,'group_count':len(batch['groups']),'sha256':group['sha256']})
  def journal(kind,value):event(kind,{'group_index':index,**value})
  result=merge_group(root,group,base/('transaction-%04d'%index),allowed,uid,pacing,guard,journal)
  results.append(result);durable('PROGRESS.json',{'identity':identity,'completed_groups':len(results),'results':results})
 complete=True
except BaseException as exc:error=type(exc).__name__+': '+str(exc)
finally:
 signal.alarm(0)
 final={'kind':'terminal','terminal':True,'complete':complete,'error':error,'identity':identity,
   'groups':len(results),'results':results,'bytes_hashed':read_bytes,'elapsed_seconds':time.monotonic()-started,
   'physical_free_before_bytes':free_before,'physical_free_after_bytes':shutil.disk_usage(root).free,
   'verified_duplicate_physical_allocations_released':sum(r.get('physical_duplicate_allocations_released',0) for r in results),
   'all_original_paths_and_bytes_preserved':True,'runtime_and_archive_encoding_unchanged':True,'new_scientific_credit':0,'new_raw':0,
   'workspace_bytes_before_with256MiB_headroom':used_before}
 durable('TERMINAL.json',final);print(json.dumps(final,separators=(',',':')),flush=True)
if not complete:sys.exit(1)
'''
    (folder/'remote-source.py').write_text(remote,encoding='utf-8')
    lock=ROOT/'research/autonomy/job.lock';identity={'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':run.name,
        'scope':'Same-original-raw finite CPU immutable archive capacity support','at':utcnow()}
    with lock.open('x',encoding='utf-8') as f:json.dump(identity,f)
    s.update(active_run_id=run.name,active_job={**identity,'compute_kind':'cpu','job_kind':'PB1_archive_capacity_support','limit_seconds':1500})
    atomic_json(sp,s);lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    latest.update(at=utcnow(),active_run_id=run.name,active_job_identity=s['active_job'],active_cost_not_finalized=True)
    atomic_json(lp,latest)
    code=None;final=None;needs_reconciliation=False;source_sent=False
    try:
        bootstrap="import sys,json,hashlib;print('PB1_CPU_SUPPORT_READY',flush=True);p=json.loads(sys.stdin.readline());assert hashlib.sha256(p['source'].encode()).hexdigest()==p['sha256'];exec(compile(p['source'],'<PB1_immutable_archive_support>','exec'))"
        config=read_json(run/'config.json');command=ssh_command(config)[:-3]+['/usr/bin/python3 -B -c '+shlex.quote(bootstrap)]
        connections=[]
        for connection in range(3):
            job=KillOnCloseJob();ready=threading.Event();reader=None
            try:
                with (folder/'stdout.log').open('ab') as out,(folder/'stderr.log').open('ab') as err:
                    child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
                    job.assign(child.pid)
                    def read_stdout():
                        try:
                            for line in iter(child.stdout.readline,b''):
                                out.write(line);out.flush()
                                if line.strip()==b'PB1_CPU_SUPPORT_READY':ready.set()
                        except (OSError,ValueError):pass
                    reader=threading.Thread(target=read_stdout,daemon=True);reader.start()
                    handshaken=ready.wait(15)
                    connections.append({'readonly_connection':connection+1,'ready_before_source_sent':handshaken})
                    atomic_json(folder/'connections.json',connections)
                    if handshaken:
                        source_sent=True
                        atomic_json(folder/'process.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time(),
                            'remote_source_sha256':sha256(folder/'remote-source.py'),'payload_sent_only_after_readonly_READY':True})
                        child.stdin.write((json.dumps({'source':remote,'sha256':hashlib.sha256(remote.encode()).hexdigest()})+'\n').encode());child.stdin.flush();child.stdin.close()
                        try:child.wait(timeout=max(1,1500-(time.monotonic()-began)))
                        except subprocess.TimeoutExpired:needs_reconciliation=True
                        code=child.poll()
                    else:code=255
                    if not handshaken or code is None:job.close()
                    if child.poll() is None:child.kill();child.wait(timeout=10)
                    reader.join(timeout=5)
            finally:job.close()
            if source_sent:break
            if connection<2:time.sleep(5)
        rows=[json.loads(line) for line in (folder/'stdout.log').read_text(encoding='utf-8').splitlines() if line.startswith('{')]
        terminals=[r for r in rows if r.get('kind')=='terminal']
        final=terminals[-1] if terminals else None
        if final is None and source_sent:needs_reconciliation=True
        elif final is None:
            atomic_json(folder/'READONLY_HANDSHAKES_FAILED.json',{'at':utcnow(),'no_project_source_payload_sent':True,'no_server_project_mutation':True})
        else:atomic_json(folder/'ORIGINAL_REMOTE_TERMINAL.json',final)
    finally:
        elapsed=time.monotonic()-began;fee=folder/'CPU_ACCOUNTING.json'
        atomic_json(fee,{'at':utcnow(),'CPU_seconds':elapsed,'GPU_seconds':0,'same_original_failed_raw':run.name,
            'new_raw_or_attempt':0,'original_failed_attempt_and_fees_unchanged':True,'exit_code':code,
            'remote_terminal_received':final is not None,'needs_reconciliation':needs_reconciliation,
            'all_pacing_and_hash_and_archive_work_counted_no_shared_wait_exemption':True})
        s=read_json(sp);ph=s['forward_phases']['PB1'];s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
        ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
        ph['support_CPU_receipts'].append(ref(fee));ph.setdefault('same_byte_archive_support_batches',[]).append(ref(fee))
        if not needs_reconciliation:s.update(active_run_id=None,active_job=None)
        else:
            s['active_job']['local_process_ended_remote_terminal_requires_identity_check']=True
            atomic_json(folder/'RECONCILIATION_REQUIRED.json',{'at':utcnow(),'no_relaunch':True,'source_run_id':run.name})
        s.update(updated_at=utcnow(),last_completed_action='Immutable archive CPU batch '+str(a.batch)+(' completed' if final and final['complete'] else ' requires inspection'))
        atomic_json(sp,s);latest=read_json(lp);latest.update(at=utcnow(),PB1=ph,budget_snapshot=s['budget_used'],active_run_id=s['active_run_id'],
            active_job_identity=s.get('active_job'),active_cost_not_finalized=needs_reconciliation)
        atomic_json(lp,latest)
        if not needs_reconciliation and lock.exists() and read_json(lock)['pid']==os.getpid():lock.unlink()
        print({'batch':a.batch,'CPU_seconds':elapsed,'exit_code':code,'complete':bool(final and final['complete']),
            'released_GiB':final.get('verified_duplicate_physical_allocations_released',0)/2**30 if final else None,
            'needs_reconciliation':needs_reconciliation,'new_raw':0},flush=True)
    if needs_reconciliation or code or not final or not final['complete']:raise SystemExit(code or 1)
if __name__=='__main__':main()
