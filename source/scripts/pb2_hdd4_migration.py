"""One bounded, lossless cold copy; reuse the accepted copy functions."""
from pathlib import Path
import argparse,ast,base64,gzip,json,os,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

OLD='/srv/storage2/project_user/ptcg-hybrid-v3'
NEW='/srv/storage4/project_user/ptcg-hybrid-v3'
PROJECT='00000000-0000-0000-0000-4000ec5b6d9f'
AUTH=ROOT/'research/autonomy/authorizations/PB2-HDD4-migration-20261112.json'


def accepted_worker():
    source=(ROOT/'ptcg_lab/storage_copy_worker.py').read_text(encoding='utf-8-sig')
    tree=ast.parse(source)
    names=['utcnow','sha256','atomic_json','inventory','sync_dir','copy']
    functions='\n\n'.join(ast.get_source_segment(source,next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)) for name in names)
    boundary=(ROOT/'ptcg_lab/server_workspace.py').read_text(encoding='utf-8-sig');btree=ast.parse(boundary)
    inside=ast.get_source_segment(boundary,next(n for n in btree.body if isinstance(n,ast.FunctionDef) and n.name=='inside'))
    return '''import argparse,gzip,hashlib,json,os,shutil,signal,stat,time,subprocess
from pathlib import Path
from datetime import datetime,timezone
OLD=SOURCE_ROOT
NEW=TARGET_ROOT
GIB=2**30
PROJECT=PROJECT_ID
'''.replace('SOURCE_ROOT',repr(OLD)).replace('TARGET_ROOT',repr(NEW)).replace('PROJECT_ID',repr(PROJECT))+inside+'\n'+functions+r'''

def logical(folder):
    return sum((Path(d)/n).lstat().st_size for d,ds,fs in os.walk(folder,followlinks=False) for n in ds+fs if (Path(d)/n).is_file() or (Path(d)/n).is_symlink())

def admit(root,growth):
    assert str(root)==NEW and root.resolve()==root and not root.is_symlink()
    assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':PROJECT,'uid':1005,'root':NEW}
    used=logical(root)+logical(Path(OLD))+logical(Path('/srv/storage1/project_user/ptcg-hybrid-v3'))
    free=shutil.disk_usage(root).free
    assert used+growth<=700*GIB,'Temporary double-copy project ceiling'
    assert free-growth>=20*GIB,'Physical free reserve'
    return {'workspace_bytes_all_three_roots':used,'forecast_bytes':growth,'temporary_hard_bytes':700*GIB,'free_bytes':free,'free_reserve_bytes':20*GIB}

def main():
    a=argparse.ArgumentParser();a.add_argument('--ticket',required=True);args=a.parse_args()
    ticket=json.loads(Path(args.ticket).read_text());root=Path(NEW);source=Path(OLD);job=Path(ticket['job_directory'])
    assert ticket['source_root']==OLD and ticket['target_root']==NEW and ticket['io_bytes_per_second']==16*2**20
    assert ticket['run_id']==os.environ['PTCG_JOB_RUN_ID'] and os.getuid()==1005
    assert job.resolve()==job and job.is_relative_to(root/'jobs')
    assert json.loads((source/'.ptcg-owner.json').read_text())=={'project_id':PROJECT,'uid':1005,'root':OLD}
    signal.alarm(max(1,int(ticket['deadline_unix']-time.time())))
    group=Path('/proc/self/cgroup').read_text().strip().split('::',1)[1];cg=Path('/sys/fs/cgroup')/group.lstrip('/')
    cpu=(cg/'cpu.max').read_text().split();memory=(cg/'memory.max').read_text().strip()
    assert int(cpu[0])==int(cpu[1]) and int(memory)==4*GIB
    atomic_json(job/'actual-resource-limits.json',{'at':utcnow(),'cpu.max':cpu,'memory.max':memory,'cgroup':group,'CUDA_VISIBLE_DEVICES':os.environ.get('CUDA_VISIBLE_DEVICES')})
    try:copy(root,source,job,ticket)
    except BaseException as exc:
        atomic_json(job/'copy-failure.json',{'at':utcnow(),'error':type(exc).__name__,'message':str(exc),'source_not_modified':True,'partial_target_retained':True});raise

if __name__=='__main__':main()
'''


def main():
    a=argparse.ArgumentParser();a.add_argument('--run',required=True);args=a.parse_args()
    run=ROOT/'runs'/args.run
    assert run.parent==ROOT/'runs' and os.environ['PTCG_PB2_RUN']==args.run
    config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json')
    authority={'path':AUTH.relative_to(ROOT).as_posix(),'sha256':sha256(AUTH)}
    pre=read_json(ROOT/'research/autonomy/activations/PB2-HDD4-migration-20261112/READONLY_PREFLIGHT.json')['observed']
    assert pre['source_root']==OLD and pre['target_root']==NEW and not pre['live_owned_services'] and not pre['git_status']
    assert time.time()-pre['at_server_unix']<1800
    worker=accepted_worker().encode();unit='ptcg-hybrid-migrate-hdd4-'+args.run.rsplit('_',1)[-1]+'.service'
    job=NEW+'/jobs/'+args.run;deadline=float(os.environ['PTCG_PB2_DEADLINE'])
    ticket={'run_id':args.run,'source_root':OLD,'target_root':NEW,'job_directory':job,'deadline_unix':deadline,'io_bytes_per_second':16*2**20,'authority':authority,'source_initial_preflight':pre,'unit':unit}
    atomic_json(run/'REUSED_COPY_PRIMITIVE.json',{'at':utcnow(),'source_module':{'path':'ptcg_lab/storage_copy_worker.py','sha256':sha256(ROOT/'ptcg_lab/storage_copy_worker.py')},'extracted_unchanged_functions':['copy','inventory','sha256','sync_dir','atomic_json','utcnow'],'only_new_scope':'HDD2 to HDD4; one CPU/4GiB/16MiBps/6h; temporary700GiB counts all copies; original bytes retained','worker_sha256':__import__('hashlib').sha256(worker).hexdigest(),'authority':authority})
    (run/'migration-worker.py').write_bytes(worker)
    def rpc(script,timeout=60):
        result=subprocess.run(ssh_command(config),input=script,text=True,capture_output=True,timeout=timeout)
        if result.returncode:
            with (run/'ssh-errors.log').open('a',encoding='utf-8') as f:f.write(result.stderr[-6000:])
            raise RuntimeError('Migration RPC failed; inspect exact existing service, never relaunch the same case')
        return json.loads(result.stdout)
    initialize=r'''import os,json,pathlib,base64,subprocess,time,signal
signal.alarm(50)
p=PARAMETERS
source=pathlib.Path(p['source_root']);root=pathlib.Path(p['target_root']);parent=root.parent
assert os.getuid()==1005 and parent.resolve()==parent and parent.stat().st_uid==1005 and not root.exists() and not root.is_symlink()
assert source.resolve()==source and json.loads((source/'.ptcg-owner.json').read_text())=={'project_id':PROJECT_ID,'uid':1005,'root':str(source)}
u=subprocess.run(['systemctl','--user','list-units','--type=service','--state=running','--all','--plain','--no-pager','--no-legend','ptcg-hybrid-*'],capture_output=True,text=True,check=True,timeout=10);assert not u.stdout.strip(),u.stdout
root.mkdir(mode=0o700)
def write(path,data):
 with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
write(root/'.ptcg-owner.json',json.dumps({'project_id':PROJECT_ID,'uid':1005,'root':str(root)}).encode())
(root/'jobs').mkdir(mode=(source/'jobs').stat().st_mode&0o777)
job=pathlib.Path(p['job_directory']);job.mkdir(mode=0o700);control=job/'control';control.mkdir(mode=0o700)
write(control/'migration-worker.py',base64.b64decode(WORKER));write(job/'ticket.json',json.dumps(p).encode())
remaining=int(p['deadline_unix']-time.time())-30;assert 60<remaining<=21600
command=['systemd-run','--user','--quiet','--unit='+p['unit'],'--service-type=exec','--expand-environment=no','--remain-after-exit','--working-directory='+str(root),'--property=RuntimeMaxSec='+str(remaining),'--property=TimeoutStopSec=45s','--property=KillMode=control-group','--property=SendSIGKILL=yes','--property=MemoryMax='+str(4*2**30),'--property=MemorySwapMax=0','--property=TasksMax=64','--property=CPUQuota=100%','--property=CPUWeight=20','--property=Nice=10','--property=UMask=0077','--property=StandardOutput=append:'+str(job/'stdout.log'),'--property=StandardError=append:'+str(job/'stderr.log'),'--setenv=CUDA_VISIBLE_DEVICES=','--setenv=PYTHONDONTWRITEBYTECODE=1','--setenv=PTCG_JOB_RUN_ID='+p['run_id'],'/usr/bin/python3','-B',str(control/'migration-worker.py'),'--ticket',str(job/'ticket.json')]
subprocess.run(command,capture_output=True,text=True,check=True,timeout=15)
s=subprocess.run(['systemctl','--user','show',p['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState'],capture_output=True,text=True,check=True,timeout=10)
d=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x);assert len(d['InvocationID'])==32
identity={'unit':p['unit'],'invocation_id':d['InvocationID'],'start_monotonic':d['ExecMainStartTimestampMonotonic'],'host_boot_id':pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
write(job/'identity.json',json.dumps(identity).encode())
print(json.dumps({'identity':identity,'ticket':p,'properties':d,'root':str(root)}))
'''.replace('PARAMETERS',repr(ticket)).replace('PROJECT_ID',repr(PROJECT)).replace('WORKER',repr(base64.b64encode(worker).decode()))
    started=rpc(initialize);atomic_json(run/'remote-job.json',started)
    print(json.dumps({'started':True,'run_id':args.run,'unit':unit,'source_root':OLD,'target_root':NEW}),flush=True)
    status=r'''import os,json,pathlib,subprocess,signal
signal.alarm(20)
root=pathlib.Path(TARGET);job=root/'jobs'/RUN_ID;handle=HANDLE
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
s=subprocess.run(['systemctl','--user','show',handle['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10)
d=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
assert d['InvocationID']==handle['invocation_id'] and d['ExecMainStartTimestampMonotonic']==handle['start_monotonic']
terminal=d['ActiveState'] in ('failed','inactive') or d['ActiveState']=='active' and d['SubState']=='exited'
if terminal and d['ControlGroup']:
 cg=pathlib.Path('/sys/fs/cgroup')/d['ControlGroup'].lstrip('/');assert not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
o={'terminal':terminal,'identity':handle,'properties':d}
for name in ['copy-progress.json','copy-failure.json']:
 f=job/name
 if f.exists():o[name]=json.loads(f.read_text())
if terminal:
 f=job/'stderr.log'
 if f.exists():o['stderr_tail']=f.read_text()[-6000:]
print(json.dumps(o))
'''.replace('TARGET',repr(NEW)).replace('RUN_ID',repr(args.run)).replace('HANDLE',repr(started['identity']))
    while True:
        row=rpc(status,35);atomic_json(run/'progress.json',dict(row,at=utcnow()))
        if row['terminal']:break
        if time.time()>deadline-60:raise TimeoutError('Original migration deadline reached; preserve and reconcile exact owned service')
        time.sleep(15)
    atomic_json(run/'remote-terminal.json',dict(row,at=utcnow()))
    progress=row.get('copy-progress.json',{})
    good=row['properties']['Result']=='success' and row['properties']['ExecMainStatus']=='0' and progress.get('complete') is True
    if not good:raise RuntimeError('Cold copy failed; source unchanged and partial target retained; inspect original case')
    for name in ['full-copy-manifest.json.gz','actual-resource-limits.json']:
        target=run/name;offset=0
        while True:
            script=r'''import pathlib,json,base64,hashlib,signal
signal.alarm(20)
p=pathlib.Path(FILE);offset=OFFSET
with p.open('rb') as f:f.seek(offset);data=f.read(512*1024)
print(json.dumps({'offset':offset,'bytes':p.stat().st_size,'base64':base64.b64encode(data).decode(),'chunk_sha256':hashlib.sha256(data).hexdigest()}))
'''.replace('FILE',repr(job+'/'+name)).replace('OFFSET',str(offset))
            frame=rpc(script,30);data=base64.b64decode(frame['base64'],validate=True)
            assert frame['offset']==offset and __import__('hashlib').sha256(data).hexdigest()==frame['chunk_sha256']
            with target.open('xb' if offset==0 else 'ab') as f:f.write(data)
            offset+=len(data)
            if offset==frame['bytes']:break
            assert data
    assert sha256(run/'full-copy-manifest.json.gz')==progress['manifest_sha256']
    manifest=json.loads(gzip.decompress((run/'full-copy-manifest.json.gz').read_bytes()))
    assert manifest['source_unchanged'] and manifest['hardlink_groups_preserved'] and manifest['symlinks_preserved_without_following']
    metrics={'at':utcnow(),'complete':True,'copy_only':True,'activated':False,'source_root':OLD,'target_root':NEW,'progress':progress,'manifest_sha256':sha256(run/'full-copy-manifest.json.gz'),'original_source_retained':True,'all_old_fees_raws_and_receipt_bytes_retained':True,'next_action':'Adapt only new environment/root bindings, verify exact latest restore/Git, perform actual work before releasing old duplicate.'}
    atomic_json(run/'metrics.json',metrics);print({'complete':True,'run_id':args.run,'hardlinks_preserved':progress['hardlinks_preserved'],'copied_unique_GiB':progress['copied_unique_bytes']/2**30},flush=True)

if __name__=='__main__':main()
