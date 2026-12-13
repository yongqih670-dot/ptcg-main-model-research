"""Read-only bounded binary return of one terminal owned training job."""
import argparse
import gzip
import hashlib
import io
import inspect
import json
import os
from pathlib import Path
import subprocess
import time

from .io import atomic_json,read_json,sha256,utcnow
from .remote_lease import validate_no_unreconciled_remote
from .server_boundary_audit import ssh_command



def terminal_proven(properties,handle,ticket_deadline,prior,now):
    def terminal(props):
        return props.get('ActiveState') in ('failed','inactive') or props.get('ActiveState')=='active' and props.get('SubState')=='exited'
    def matches(props):
        return props.get('InvocationID')==handle['invocation_id'] and props.get('ExecMainStartTimestampMonotonic')==handle['start_monotonic']
    if properties.get('LoadState')=='not-found':
        return now>=ticket_deadline+60 and matches(prior) and terminal(prior)
    return matches(properties) and terminal(properties)


REMOTE=inspect.getsource(terminal_proven)+r'''
import os,pathlib,json,sys,subprocess,signal,time,hashlib,re
if sys.flags.optimize:raise RuntimeError('Archive validation requires enabled checks')
p=PARAMETERS;root=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3');uid=os.getuid()
assert not root.is_symlink() and root.resolve()==root and root.stat().st_uid==uid and not root.stat().st_mode&0o077
marker=root/'.ptcg-owner.json';assert not marker.is_symlink() and marker.stat().st_uid==uid
assert json.loads(marker.read_text())=={'project_id':p['project_id'],'uid':uid,'root':str(root)}
assert re.fullmatch(r'[A-Za-z0-9_-]{12,100}',p['source_run_id'])
job=root/'jobs'/p['source_run_id'];assert not (root/'jobs').is_symlink() and not job.is_symlink() and job.resolve()==job and job.stat().st_uid==uid
ticket=json.loads((job/'ticket.json').read_text());assert ticket['run_id']==p['source_run_id'] and ticket['project_id']==p['project_id']
handle=p['identity'];assert ticket['unit']==handle['unit'] and json.loads((job/'identity.json').read_text())==handle
assert re.fullmatch(r'ptcg-hybrid-[a-z0-9-]{8,80}\.service',handle['unit'])
assert pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()==handle['host_boot_id']
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(uid),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
r=subprocess.run(['systemctl','--user','show',handle['unit'],'--property=LoadState','--property=InvocationID','--property=ExecMainStartTimestampMonotonic','--property=ActiveState','--property=SubState'],env=env,text=True,capture_output=True,timeout=10,check=True)
props=dict(x.split('=',1) for x in r.stdout.splitlines())
assert terminal_proven(props,handle,ticket['deadline_unix'],p['prior_terminal_properties'],time.time())
assert abs(time.time()-p['client_unix'])<5 and 30<p['deadline_unix']-time.time()<=1800
def timed_out(*_):raise TimeoutError('Finite read-only archive deadline')
signal.signal(signal.SIGALRM,timed_out);signal.alarm(max(1,int(p['deadline_unix']-time.time())))
paths=[]
for path in job.rglob('*'):
 rel=path.relative_to(job)
 if rel.parts[0] in ('control','stage','requests','acks','evictions','receipts') or not path.is_file():continue
 assert not path.is_symlink() and path.stat().st_uid==uid and root in path.resolve().parents
 assert path.stat().st_size<=128*2**20
 paths.append(path)
paths.sort(key=lambda x:(x.name!='checkpoint.pt',str(x)))
assert len(paths)<=512 and sum(x.stat().st_size for x in paths)<=2*2**30
print(json.dumps({'run_id':p['source_run_id'],'file_count':len(paths),'bytes':sum(x.stat().st_size for x in paths),'read_only':True,'identity':handle,'current_service_properties':props,'prior_terminal_proof_used':props.get('LoadState')=='not-found'}),flush=True)
next_io=time.monotonic()
for path in paths:
 st=path.stat();before=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns);rel=path.relative_to(job).as_posix()
 print(json.dumps({'path':rel,'bytes':st.st_size,'file_identity':before}),flush=True)
 digest=hashlib.sha256();count=0
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
 with os.fdopen(fd,'rb',buffering=0) as source:
  actual=os.fstat(source.fileno());assert (actual.st_dev,actual.st_ino,actual.st_size,actual.st_mtime_ns)==before
  while count<st.st_size:
   n=min(256*1024,st.st_size-count);next_io=max(next_io,time.monotonic())+n/(4*2**20)
   while True:
    delay=next_io-time.monotonic()
    if delay<=0:break
    if time.time()>p['deadline_unix']:raise TimeoutError('Archive pacing deadline')
    time.sleep(min(.05,delay))
   data=source.read(n)
   if not data:raise EOFError('Immutable archive file truncated')
   sys.stdout.buffer.write(data);sys.stdout.buffer.flush();digest.update(data);count+=len(data)
 st=path.stat();assert (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)==before
 print(json.dumps({'path':rel,'bytes':count,'sha256':digest.hexdigest()}),flush=True)
print(json.dumps({'complete':True,'source_files_untouched':True}),flush=True)
'''


def frame(stream):
    line=stream.readline(16385)
    if not line or len(line)>16384 or not line.endswith(b'\n'):raise ValueError('Invalid archive frame')
    return json.loads(line)


def destination(directory,relative):
    rel=Path(relative)
    if rel.is_absolute() or '..' in rel.parts:raise ValueError('Archive path escaped destination')
    target=directory/rel
    if directory.resolve() not in target.resolve().parents:raise ValueError('Archive realpath escaped destination')
    return target


def run(config,output):
    output=Path(output).resolve();project=Path(config['project_path'])
    if os.environ.get('PTCG_JOB_RUN_ID')!=output.name:raise RuntimeError('Archive requires controlled runner')
    deadline=float(os.environ['PTCG_JOB_DEADLINE_UNIX'])
    if sha256(Path(__file__))!=config['archive_source_sha256']:raise ValueError('Archive program changed')
    if config.get('archive_repair_parent_run_ids'):
        spent=sum(a['seconds'] for run_id in config['archive_repair_parent_run_ids'] for a in read_json(project/'runs'/run_id/'attempts.json'))
        if spent+deadline-time.time()>1800.5:raise RuntimeError('Archive repair cannot regain spent scope')
    state=read_json(project/'research/autonomy/state.json');validate_no_unreconciled_remote(project,state)
    source=project/'runs'/config['source_run_id'];terminal=read_json(source/'remote-terminal.json')
    if source.resolve().parent!=(project/'runs').resolve():raise ValueError('Archive source run escaped project')
    parameters={'project_id':config['project_id'],'source_run_id':source.name,'identity':terminal['identity'],
                'client_unix':time.time(),'deadline_unix':deadline-20,'prior_terminal_properties':terminal.get('service_properties',{})}
    payload=('PARAMETERS='+repr(parameters)+'\n'+REMOTE).encode()
    target_root=output/'archive';target_root.mkdir()
    receipts=[];start=time.monotonic();last=0;child=None
    with (output/'remote-read-errors.log').open('wb') as errors:
        child=subprocess.Popen(ssh_command(config),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors,bufsize=0)
        try:
            view=memoryview(payload)
            while view:
                written=child.stdin.write(view)
                if not written:raise EOFError('Archive control stdin closed')
                view=view[written:]
            child.stdin.close();stream=io.BufferedReader(child.stdout,buffer_size=256*1024)
            inventory=frame(stream);atomic_json(output/'inventory.json',inventory)
            if inventory['run_id']!=source.name or inventory['identity']!=terminal['identity'] or not 0<=inventory['file_count']<=512 or inventory['bytes']>2*2**30:
                raise ValueError('Archive source inventory identity differs')
            for _ in range(inventory['file_count']):
                item=frame(stream);path=destination(target_root,item['path']);path.parent.mkdir(parents=True,exist_ok=True)
                temporary=path.with_name(path.name+'.incoming');digest=hashlib.sha256();left=item['bytes']
                if path.exists() or not 0<=left<=128*2**20:raise ValueError('Archive file envelope or duplicate')
                with temporary.open('xb') as local:
                    while left:
                        if time.time()>deadline-25:raise TimeoutError('Archive receive deadline')
                        data=stream.read(min(left,256*1024))
                        if not data:raise EOFError('Archive binary stream ended early')
                        local.write(data);digest.update(data);left-=len(data)
                        if time.monotonic()-last>=5:
                            atomic_json(output/'progress.json',{'at':utcnow(),'stage':'receiving','path':item['path'],
                                'file_bytes_done':item['bytes']-left,'file_bytes':item['bytes'],'archived_files':len(receipts)})
                            last=time.monotonic()
                    local.flush();os.fsync(local.fileno())
                footer=frame(stream)
                if footer['path']!=item['path'] or footer['bytes']!=item['bytes'] or footer['sha256']!=digest.hexdigest():
                    raise ValueError('Archive full file hash differs')
                expected=config.get('required_hashes',{}).get(item['path'])
                if expected and expected!=digest.hexdigest():raise ValueError('Archive differs from prior verified checkpoint')
                temporary.replace(path);receipts.append({**item,'sha256':digest.hexdigest()})
                atomic_json(output/'file-receipts.json',receipts)
            tail=frame(stream)
            if not tail.get('complete') or child.wait(timeout=20)!=0:raise RuntimeError('Read-only archive did not finish')
        finally:
            if child.poll() is None:child.terminate();child.wait(timeout=10)
    if sum(x['bytes'] for x in receipts)!=inventory['bytes']:raise ValueError('Archive byte total differs')
    required=config.get('required_hashes',{})
    if any(not any(row['path']==name and row['sha256']==digest for row in receipts) for name,digest in required.items()):
        raise ValueError('Required verified artifact missing')
    compression=None
    sample=next((x for x in receipts if x['path'].startswith('rollouts/') and x['path'].endswith('.pt')),None)
    if sample:
        raw=target_root/sample['path'];compressed=output/'lossless-rollout-sample.pt.gz'
        with raw.open('rb') as src,compressed.open('xb') as dst:
            with gzip.GzipFile(fileobj=dst,mode='wb',filename='',mtime=0,compresslevel=1) as packed:
                while data:=src.read(256*1024):packed.write(data)
            dst.flush();os.fsync(dst.fileno())
        h=hashlib.sha256()
        with gzip.open(compressed,'rb') as unpacked:
            while data:=unpacked.read(256*1024):h.update(data)
        if h.hexdigest()!=sample['sha256']:raise ValueError('Lossless rollout reconstruction differs')
        compression={'source_path':sample['path'],'source_bytes':sample['bytes'],'compressed_bytes':compressed.stat().st_size,
                     'ratio':compressed.stat().st_size/sample['bytes'],'exact_reconstruction_sha256':h.hexdigest()}
    atomic_json(output/'metrics.json',{'at':utcnow(),'complete':True,'engineering_only':True,'source_run_id':source.name,
        'archived_files':len(receipts),'archived_bytes':inventory['bytes'],'source_files_untouched':True,
        'all_files_hash_verified_and_fsynced_locally':True,'required_prior_hashes_verified':required,
        'archive_receipts_sha256':sha256(output/'file-receipts.json'),'seconds':time.monotonic()-start,
        'lossless_rollout_sample':compression,'promotion_eligible':False})


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();run(read_json(args.config),args.output)
