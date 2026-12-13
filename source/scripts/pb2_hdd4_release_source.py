"""Release only verified duplicate paths after real work on HDD4; keep rollback."""
from pathlib import Path
import argparse,base64,gzip,hashlib,json,os,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from pb2_remote_transport import render
OLD='/srv/storage2/project_user/ptcg-hybrid-v3';NEW='/srv/storage4/project_user/ptcg-hybrid-v3'


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();run=ROOT/'runs'/a.run
    assert os.environ['PTCG_PB2_RUN']==a.run and run.parent==ROOT/'runs'
    s=read_json(ROOT/'research/autonomy/state.json');ph=s['forward_phases']['PB2'];m=ph['HDD4_migration']
    copyrun=ROOT/'runs'/m['copy_run_id'];acceptrun=ROOT/'runs'/m['environment_work_run_id']
    copied=read_json(copyrun/'metrics.json');accepted=read_json(acceptrun/'metrics.json')
    assert copied['complete'] and accepted['complete'] and accepted['actual_original_development_BO3_retained_locally']
    assert accepted['Git_HEAD_and_all_refs_and_clean_worktree_preserved'] and accepted['CPU_recovery']['BC_positive_steps']==869
    assert sha256(copyrun/'full-copy-manifest.json.gz')==copied['manifest_sha256']
    endpoint=ph['arms']['OPPONENT_BC']['latest_scientific_source'];capsule='20261111T120021Z_pb2-opponent-bc-science-003_54168f'
    keep=['.venv/','code/','control/','jobs/'+endpoint+'/','jobs/'+capsule+'/']
    config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');deadline=float(os.environ['PTCG_PB2_DEADLINE']);job=NEW+'/jobs/'+a.run;unit='ptcg-hybrid-hdd4-release-'+a.run.rsplit('_',1)[-1]+'.service'
    p={'run_id':a.run,'deadline_unix':deadline,'source_root':OLD,'target_root':NEW,'job_directory':job,'copy_run_id':m['copy_run_id'],'environment_run_id':m['environment_work_run_id'],'copy_manifest_sha256':copied['manifest_sha256'],'environment_metrics_sha256':sha256(acceptrun/'remote-terminal.json'),'keep':keep,'latest_source':endpoint,'input_capsule':capsule}
    worker=r'''import pathlib,json,os,time,hashlib,gzip,signal,subprocess,stat,shutil
root=pathlib.Path(NEW_ROOT);job=root/'jobs'/RUN_ID;p=json.loads((job/'ticket.json').read_text());old=pathlib.Path(p['source_root'])
assert root.resolve()==root and old.resolve()==old and not old.is_symlink() and os.getuid()==1005
for folder in [old,root]:assert json.loads((folder/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(folder)}
signal.alarm(max(1,int(p['deadline_unix']-time.time())))
def digest(f):
 h=hashlib.sha256()
 with f.open('rb') as s:
  while b:=s.read(1024*1024):h.update(b)
 return h.hexdigest()
def write(f,d):
 raw=json.dumps(d,sort_keys=True).encode();t=f.with_name(f.name+'.partial')
 with t.open('wb') as s:s.write(raw);s.flush();os.fsync(s.fileno())
 os.replace(t,f)
def props():
 x=subprocess.run(['systemctl','--user','list-units','--type=service','--state=running','--all','--plain','--no-pager','--no-legend','ptcg-hybrid-*'],capture_output=True,text=True,check=True,timeout=10)
 assert all(UNIT in line for line in x.stdout.splitlines()),x.stdout
props()
accept=json.loads((root/'jobs'/p['environment_run_id']/'metrics.json').read_text());assert accept['complete'] and accept['Git_HEAD_and_all_refs_and_clean_worktree_preserved'] and accept['CPU_recovery']['BC_positive_steps']==869 and accept['invalid_actions']==accept['random_fallbacks']==0
f=root/'jobs'/p['copy_run_id']/'full-copy-manifest.json.gz';assert digest(f)==p['copy_manifest_sha256'];manifest=json.loads(gzip.decompress(f.read_bytes()))
rows=[r for r in manifest['files'] if r['type']!='directory' and '/' in r['path'] and not any(r['path'].startswith(prefix) for prefix in p['keep'])]
header={'source_root':p['source_root'],'target_root':p['target_root'],'copy_manifest_sha256':p['copy_manifest_sha256'],'kept_prefixes':p['keep'],'rollback_latest_source':p['latest_source'],'rollback_input_capsule':p['input_capsule'],'planned_paths':len(rows)}
raw=(json.dumps(header,sort_keys=True,separators=(',',':'))+'\n'+''.join(json.dumps(r['path'])+'\n' for r in rows)).encode();plan_sha=hashlib.sha256(raw).hexdigest()
for row in rows:
 src=old/row['path'];dst=root/row['path'];assert src.parent.resolve().is_relative_to(old) and dst.parent.resolve().is_relative_to(root)
 a=src.lstat();assert a.st_uid==1005 and [a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns]==row['identity']
 b=dst.lstat();assert b.st_uid==1005
 if row['type']=='file':assert stat.S_ISREG(a.st_mode) and stat.S_ISREG(b.st_mode) and [b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns]==row['destination_identity'] and len(row['sha256'])==64
 else:assert stat.S_ISLNK(a.st_mode) and stat.S_ISLNK(b.st_mode) and os.readlink(src)==os.readlink(dst)==row['link']
with (job/'RELEASE_PLAN.jsonl.gz').open('xb') as s:s.write(gzip.compress(raw,compresslevel=1,mtime=0));s.flush();os.fsync(s.fileno())
progress={'at_unix':time.time(),'stage':'prepared_waiting_local_ACK','plan_sha256':plan_sha,'copy_manifest_sha256':p['copy_manifest_sha256'],'planned_paths':len(rows),'deleted_paths':0,'source_free_before':shutil.disk_usage(old).free,'all_delete_paths_match_full_hash_copy_manifest':True,'complete':False};write(job/'progress.json',progress)
while not (job/'ACK.json').exists():
 assert time.time()<p['deadline_unix']-120;time.sleep(1)
ack=json.loads((job/'ACK.json').read_text());assert ack['plan_sha256']==plan_sha and ack['copy_manifest_sha256']==p['copy_manifest_sha256'] and ack['new_location_actual_work_complete'] and ack['no_current_recovery_requires_deleted_HDD2_paths']
props();start=time.monotonic()
for index,row in enumerate(rows):
 assert time.time()<p['deadline_unix']-60
 src=old/row['path'];a=src.lstat();assert src.parent.resolve().is_relative_to(old) and [a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns]==row['identity'] and a.st_uid==1005
 src.unlink()
 if (index+1)%250==0:
  progress.update(at_unix=time.time(),stage='releasing_verified_duplicates',deleted_paths=index+1);write(job/'progress.json',progress)
  delay=(index+1)/500-(time.monotonic()-start)
  if delay>0:time.sleep(delay)
for directory in reversed([r for r in manifest['files'] if r['type']=='directory']):
 path=old/directory['path'];relative=directory['path']+'/'
 if any(relative.startswith(prefix) or prefix.startswith(relative) for prefix in p['keep']):continue
 if not path.exists():continue
 a=path.lstat();assert path.resolve().is_relative_to(old) and not path.is_symlink() and (a.st_dev,a.st_ino)==tuple(directory['identity'][:2]) and a.st_uid==1005
 try:path.rmdir()
 except OSError:pass
assert (old/'code/.git').is_dir() and (old/'.venv/bin/python').is_symlink() and (old/'jobs'/p['latest_source']/'recovery-v2.json').is_file()
progress.update(at_unix=time.time(),stage='complete',complete=True,deleted_paths=len(rows),source_free_after=shutil.disk_usage(old).free,new_free_bytes=shutil.disk_usage(root).free,rollback_prefixes_retained=p['keep'],all_original_full_data_retained_on_HDD4=True,old_receipts_not_rewritten=True)
write(job/'progress.json',progress);write(job/'metrics.json',progress)
'''.replace('NEW_ROOT',repr(NEW)).replace('RUN_ID',repr(a.run)).replace('UNIT',repr(unit)).encode()
    def rpc(code,timeout=60,*,retry_safe=False):
        for attempt in range(3 if retry_safe else 1):
            try:
                x=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=timeout)
                if x.returncode==0:return json.loads(x.stdout)
                detail=x.stderr[-5000:];status=x.returncode
            except subprocess.TimeoutExpired as exc:detail=str(exc);status=None
            with (run/'ssh-errors.log').open('a',encoding='utf-8') as f:f.write(utcnow()+' attempt='+str(attempt+1)+' '+detail+'\n')
            if not retry_safe or status not in (None,255) or attempt==2 or time.time()+timeout+10>float(os.environ['PTCG_PB2_DEADLINE']):
                raise RuntimeError('Original bounded RPC failed; preserve existing service, rows and fees; never reinitialize the case')
            time.sleep(3)
    setup=render(r'''import pathlib,json,base64,os,subprocess,time,signal
signal.alarm(45)
p=PARAMETERS;root=pathlib.Path(p['target_root']);job=pathlib.Path(p['job_directory']);assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005 and job.is_relative_to(root/'jobs')
job.mkdir(mode=0o700)
for name,data in [('ticket.json',json.dumps(p).encode()),('worker.py',base64.b64decode(WORKER))]:
 with (job/name).open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
remaining=int(p['deadline_unix']-time.time())-30;assert 60<remaining<=1800
subprocess.run(['systemd-run','--user','--quiet','--unit='+UNIT,'--service-type=exec','--expand-environment=no','--remain-after-exit','--working-directory='+str(job),'--property=RuntimeMaxSec='+str(remaining),'--property=TimeoutStopSec=45s','--property=KillMode=control-group','--property=SendSIGKILL=yes','--property=MemoryMax='+str(4*2**30),'--property=MemorySwapMax=0','--property=TasksMax=64','--property=CPUQuota=100%','--property=CPUWeight=20','--property=Nice=10','--property=UMask=0077','--property=StandardOutput=append:'+str(job/'stdout.log'),'--property=StandardError=append:'+str(job/'stderr.log'),'--setenv=CUDA_VISIBLE_DEVICES=','/usr/bin/python3','-B',str(job/'worker.py')],capture_output=True,text=True,check=True,timeout=15)
s=subprocess.run(['systemctl','--user','show',UNIT,'-p','InvocationID','-p','ExecMainStartTimestampMonotonic'],capture_output=True,text=True,check=True,timeout=10);d=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
print(json.dumps({'unit':UNIT,'invocation_id':d['InvocationID'],'start_monotonic':d['ExecMainStartTimestampMonotonic']}))
''',PARAMETERS=p,WORKER=base64.b64encode(worker).decode(),UNIT=unit)
    handle=rpc(setup);atomic_json(run/'remote-job.json',handle);acked=False;plan_sha=None
    status=r'''import pathlib,json,subprocess,signal
signal.alarm(20)
h=HANDLE;job=pathlib.Path(JOB)
x=subprocess.run(['systemctl','--user','show',h['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10);d=dict(r.split('=',1) for r in x.stdout.splitlines() if '=' in r);assert d['InvocationID']==h['invocation_id'] and d['ExecMainStartTimestampMonotonic']==h['start_monotonic']
terminal=d['ActiveState'] in ('inactive','failed') or d['ActiveState']=='active' and d['SubState']=='exited'
if terminal and d['ControlGroup']:
 cg=pathlib.Path('/sys/fs/cgroup')/d['ControlGroup'].lstrip('/');assert not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
o={'terminal':terminal,'properties':d}
for n in ['progress.json','metrics.json']:
 f=job/n
 if f.exists():o[n]=json.loads(f.read_text())
if terminal:o['stderr_tail']=(job/'stderr.log').read_text()[-5000:]
print(json.dumps(o))
'''.replace('HANDLE',repr(handle)).replace('JOB',repr(job))
    while True:
        row=rpc(status,30,retry_safe=True);atomic_json(run/'progress.json',dict(row,at=utcnow()));progress=row.get('progress.json',{})
        if progress.get('stage')=='prepared_waiting_local_ACK' and not acked:
            assert progress['copy_manifest_sha256']==copied['manifest_sha256']
            frame=rpc("import pathlib,json,base64,hashlib\np=pathlib.Path("+repr(job+'/RELEASE_PLAN.jsonl.gz')+")\nb=p.read_bytes();assert len(b)<32*2**20\nprint(json.dumps({'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()}))",60,retry_safe=True)
            data=base64.b64decode(frame['base64'],validate=True);assert hashlib.sha256(data).hexdigest()==frame['sha256'];local=run/'RELEASE_PLAN.jsonl.gz';local.write_bytes(data);del data,frame
            digest=hashlib.sha256();count=0
            with gzip.open(local,'rb') as stream:
                line=stream.readline(16385);assert len(line)<=16384;digest.update(line);header=json.loads(line)
                assert header['source_root']==OLD and header['target_root']==NEW and header['copy_manifest_sha256']==copied['manifest_sha256'] and header['kept_prefixes']==keep
                for line in stream:
                    assert len(line)<=16384;digest.update(line);name=json.loads(line)
                    from pathlib import PurePosixPath
                    assert isinstance(name,str) and not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts and '/' in name and not any(name.startswith(prefix) for prefix in keep);count+=1
            plan_sha=digest.hexdigest();assert plan_sha==progress['plan_sha256'] and count==header['planned_paths']==progress['planned_paths']
            ack={'at':utcnow(),'plan_sha256':plan_sha,'copy_manifest_sha256':copied['manifest_sha256'],'all_release_paths_stream_checked_with_bounded_local_memory':True,'planned_paths':count,'new_location_actual_work_complete':True,'actual_new_location_work':{'path':(acceptrun/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(acceptrun/'metrics.json')},'no_current_recovery_requires_deleted_HDD2_paths':True,'current_recovery_and_original_input_capsule_kept_for_rollback':keep,'original_full_copies_and_immutable_receipts_preserved_on_HDD4':True}
            atomic_json(run/'RELEASE_ACK.json',ack)
            rpc("import pathlib,json,os\np=pathlib.Path("+repr(job+'/ACK.json')+")\nassert p.parent.resolve()==p.parent\nexpected="+repr(ack)+"\nif p.exists():assert json.loads(p.read_text())==expected\nelse:\n with p.open('x') as f:json.dump(expected,f);f.flush();os.fsync(f.fileno())\nprint(json.dumps({'ACK_saved':True}))",retry_safe=True)
            acked=True
        if row['terminal']:break
        time.sleep(10)
    atomic_json(run/'remote-terminal.json',row)
    if row['properties']['Result']!='success' or row['properties']['ExecMainStatus']!='0' or not row.get('metrics.json',{}).get('complete'):raise RuntimeError('Original bounded release did not complete; keep original accounting and all retained rollback data')
    atomic_json(run/'metrics.json',dict(row['metrics.json'],at=utcnow(),source_root=OLD,target_root=NEW,release_plan_sha256=plan_sha,all_original_failed_costs_and_raws_retained=True))
    print({'complete':True,'released_paths':row['metrics.json']['deleted_paths'],'old_disk_free_GiB':row['metrics.json']['source_free_after']/2**30,'rollback_kept':keep},flush=True)

if __name__=='__main__':main()
