"""Small control messages and on-disk input transfer for finite PB2 jobs."""
from pathlib import Path
import hashlib, json, os, re, shutil, subprocess, time
from ptcg_lab.io import atomic_json, sha256, utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from scripts.ptcg_ssh_transfer import approved_ssh_command, fatal_ssh_kind, LocalSSHAccessDenied, resume_archive


def render(source, **values):
    pattern = r'\b(?:' + '|'.join(map(re.escape, values)) + r')\b'
    result = re.sub(pattern, lambda match: repr(values[match.group()]), source)
    compile(result, '<remote-control>', 'exec')
    return result


def bounded_rpc(config,code,run,deadline,timeout=45,retry_safe=False,*,invoke=None,clock=None,pause=None):
    """Retry only read-only SSH queries, within the existing job deadline."""
    invoke=invoke or subprocess.run;clock=clock or time.time;pause=pause or time.sleep
    began=clock();retry_end=min(deadline,began+900);attempt=0
    while True:
        attempt+=1
        if clock()+timeout+5>deadline:raise TimeoutError('Original RPC job closing reserve')
        try:
            result=invoke(approved_ssh_command(config),input=code,text=True,capture_output=True,timeout=timeout)
            if result.returncode==0:
                if attempt>1:atomic_json(run/'RPC_RECOVERED.json',{'at':utcnow(),'attempts':attempt,'elapsed_seconds':clock()-began,'no_new_service_or_work':True})
                return json.loads(result.stdout)
            status=result.returncode;detail=result.stderr[-5000:]
        except subprocess.TimeoutExpired as exc:status=None;detail=str(exc)
        with (run/'ssh-errors.log').open('a',encoding='utf-8') as stream:stream.write(utcnow()+' '+detail+'\n')
        if fatal_ssh_kind(detail):
            raise LocalSSHAccessDenied('SSH failed: '+fatal_ssh_kind(detail)+'. Start the whole finite launcher in its approved context; do not retry permission or identity failures as network outages.')
        if not retry_safe or status not in (None,255) or clock()+timeout+10>=retry_end:
            raise RuntimeError('Original bounded RPC failed; original service, identity, outcomes and fees retained')
        # PF1 has a live740/800s recovery clock. A180s read-only backoff
        # missed a ready checkpoint's ACK by9s in the real S4 failure.
        # Keep its reconnect rate at the normal15s polling cadence instead.
        delays=[5,10,15,15,15] if config.get('PF1_live_control_retry') else [15,30,60,120,180]
        delay=min(delays[min(attempt-1,4)],retry_end-clock()-timeout-10)
        atomic_json(run/'RPC_RETRY_STATE.json',{'at':utcnow(),'attempt':attempt,'exit_code':status,'retry_after_seconds':delay,
            'fixed_retry_deadline_unix':retry_end,'original_job_deadline_unix':deadline,'read_only_no_new_work':True})
        pause(delay)


def download_archive(config,root,run,remote,package,expected,deadline,seconds_max,*,attempts_max=None):
    return resume_archive(config,root,run,remote,package,expected,deadline,seconds_max,attempts_max=attempts_max)


def download_archive_sftp(config,root,run,remote,package,expected,deadline,seconds_max):
    """Resume original immutable bytes after transient disconnects; cap4MiB/s."""
    root=Path(root);package=Path(package);began=time.monotonic();end=min(deadline-90,time.time()+seconds_max)
    options=ssh_command(config)[2:];options=options[:options.index('project_user@192.0.2.1')];options[options.index('-p')]='-P'
    batch='reget '+remote+' '+package.relative_to(root).as_posix()+'\nbye\n'
    (run/'sftp-batch.txt').write_text(batch,encoding='ascii');history=[];outage=None
    while True:
        before=package.stat().st_size if package.exists() else 0;assert before<=expected['bytes']
        if before==expected['bytes']:
            assert sha256(package)==expected['sha256']
            result={'at':utcnow(),'seconds':time.monotonic()-began,'exit_code':0,'bytes':before,'sha256':expected['sha256'],
                'attempts':history,'original_immutable_archive':remote,'new_BO3':0}
            atomic_json(run/'RESUMED_TRANSFER.json',result);return result
        if time.time()>end-30:raise TimeoutError('Bounded archive ticket ended; original byte prefix retained')
        index=len(history)+1;started=time.monotonic();timed_out=False
        command=[shutil.which('sftp') or 'sftp',*options,'-B','262144','-R','32','-l','32768','-b','-','project_user@192.0.2.1']
        with (run/('sftp-stdout-'+str(index).zfill(3)+'.log')).open('wb') as out,(run/('sftp-stderr-'+str(index).zfill(3)+'.log')).open('wb') as err:
            child=subprocess.Popen(command,cwd=root,stdin=subprocess.PIPE,stdout=out,stderr=err)
            try:
                child.stdin.write(batch.encode('ascii'));child.stdin.close()
                while child.poll() is None:
                    n=package.stat().st_size if package.exists() else 0
                    atomic_json(run/'TRANSFER_PROGRESS.json',{'at':utcnow(),'received_bytes':n,'target_bytes':expected['bytes'],
                        'attempt':index,'resumed_original_prefix_bytes':before,'elapsed_seconds':time.monotonic()-began,'new_BO3':0})
                    if time.time()>end-30:timed_out=True;break
                    time.sleep(5)
            finally:
                if child.poll() is None:child.kill();child.wait(timeout=10)
        after=package.stat().st_size if package.exists() else 0
        history.append({'attempt':index,'seconds':time.monotonic()-started,'exit_code':child.returncode,'before_bytes':before,'after_bytes':after,'timed_out':timed_out})
        atomic_json(run/'ARCHIVE_TRANSFER_ATTEMPTS.json',history)
        if child.returncode==0 and after==expected['bytes']:continue
        detail=(run/('sftp-stderr-'+str(index).zfill(3)+'.log')).read_text(encoding='utf-8',errors='replace').lower()
        transient=child.returncode==255 or child.returncode==1 and any(token in detail for token in ['connection closed','connection reset','broken pipe','timed out','no route to host'])
        if timed_out or not transient:raise RuntimeError('Original archive transfer failed; all original bytes and fees retained')
        if outage is None or after>before:outage=time.time()
        if time.time()+45>min(end,outage+900):raise RuntimeError('Archive reconnection bound reached; original prefix retained')
        time.sleep(min([15,30,60,120,180][min(index-1,4)],max(0,end-time.time()-45)))


def prefix_sha256(path, length):
    digest=hashlib.sha256()
    with Path(path).open('rb') as source:
        while length:
            block=source.read(min(length,2**20));assert block
            digest.update(block);length-=len(block)
    return digest.hexdigest()


def upload_inputs(config, run, archive, root, project, rpc, resume_job=None):
    """Resume SHA-bound input bytes within this job's existing finite ticket."""
    job = root + '/jobs/' + run.name
    prepared = rpc(render('''import pathlib,json,os
root=pathlib.Path(ROOT_PATH)
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':PROJECT_ID,'uid':1005,'root':str(root)}
job=root/'jobs'/RUN_ID;job.mkdir(mode=0o700)
print(json.dumps({'prepared_job':str(job)}))
''', ROOT_PATH=root, PROJECT_ID=project, RUN_ID=run.name))
    assert prepared['prepared_job'] == job
    if resume_job:assert re.fullmatch(r'[A-Za-z0-9_-]+',resume_job) and resume_job!=run.name
    destination=root+'/jobs/'+(resume_job or run.name)+'/inputs.zip'
    inspect=render('''import pathlib,json,os,hashlib
p=pathlib.Path(DESTINATION);assert p.parent.resolve()==p.parent and p.parent.stat().st_uid==os.getuid()==1005
assert p.parent.parent==pathlib.Path(ROOT_PATH)/'jobs' and not p.is_symlink()
if p.exists():
 assert p.is_file() and p.stat().st_uid==1005
 with p.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
 print(json.dumps({'bytes':p.stat().st_size,'sha256':digest}))
else:print(json.dumps({'bytes':0,'sha256':hashlib.sha256(b'').hexdigest()}))
''',DESTINATION=destination,ROOT_PATH=root)
    command=ssh_command(config);options=command[2:command.index('project_user@192.0.2.1')];options[options.index('-p')]='-P'
    workspace=run.parents[1];source=archive.relative_to(workspace).as_posix()
    expected={'bytes':archive.stat().st_size,'sha256':sha256(archive)}
    began=time.monotonic();end=float(os.environ['PTCG_PB2_DEADLINE'])-120;history=[];outage=None
    while True:
        current=rpc(inspect,60,True);before=current['bytes'];assert 0<=before<=expected['bytes']
        assert prefix_sha256(archive,before)==current['sha256'],'Remote input prefix differs from original frozen bytes'
        if before==expected['bytes']:
            assert current==expected
            if resume_job:
                rpc(render('''import pathlib,os,json
source=pathlib.Path(SOURCE);target=pathlib.Path(TARGET)
assert source.resolve()==source and target.parent.resolve()==target.parent and source.stat().st_uid==target.parent.stat().st_uid==os.getuid()==1005
os.link(source,target);print(json.dumps({'linked_verified_original_bytes':True}))
''',SOURCE=destination,TARGET=job+'/inputs.zip'))
            atomic_json(run/'INPUT_TRANSFER.json',{'at':utcnow(),'seconds':time.monotonic()-began,**expected,
                'exit_code':0,'original_capsule_source_job':resume_job,'attempts':history,'full_remote_hash_verified':True})
            return
        if time.time()>end-60:raise TimeoutError('Input upload ticket ended; original prefix retained')
        batch=('reput ' if before else 'put ')+source+' '+destination+'\nbye\n'
        (run/'sftp-upload-batch.txt').write_text(batch,encoding='ascii')
        index=len(history)+1;started=time.monotonic();timed_out=False;next_progress=0
        command=[shutil.which('sftp') or 'sftp',*options,'-B','262144','-R','32','-l','32768','-b','-','project_user@192.0.2.1']
        with (run/f'upload-stdout-{index:03}.log').open('wb') as out,(run/f'upload-stderr-{index:03}.log').open('wb') as err:
            child=subprocess.Popen(command,cwd=workspace,stdin=subprocess.PIPE,stdout=out,stderr=err)
            try:
                child.stdin.write(batch.encode('ascii'));child.stdin.close()
                while child.poll() is None:
                    if time.time()>=next_progress:
                        atomic_json(run/'INPUT_UPLOAD_PROGRESS.json',{'at':utcnow(),'attempt':index,'resumed_original_prefix_bytes':before,
                            'target_bytes':expected['bytes'],'elapsed_seconds':time.monotonic()-began,'deadline_unix':end,'destination':destination})
                        next_progress=time.time()+30
                    if time.time()>end-30:timed_out=True;break
                    time.sleep(5)
            finally:
                if child.poll() is None:child.kill();child.wait(timeout=10)
        history.append({'attempt':index,'seconds':time.monotonic()-started,'exit_code':child.returncode,'before_bytes':before,'timed_out':timed_out})
        atomic_json(run/'INPUT_UPLOAD_ATTEMPTS.json',history)
        if child.returncode==0:continue
        detail=(run/f'upload-stderr-{index:03}.log').read_text(encoding='utf-8',errors='replace').lower()
        transient=child.returncode==255 or child.returncode==1 and any(token in detail for token in ['connection closed','connection reset','broken pipe','timed out','no route to host'])
        if timed_out or not transient:raise RuntimeError('Input upload failed; original prefix and fees retained')
        if outage is None:outage=time.time()
        if time.time()+75>min(end,outage+900):raise RuntimeError('Input upload reconnection bound reached')
        time.sleep(min([15,30,60,120,180][min(index-1,4)],max(0,end-time.time()-75)))
