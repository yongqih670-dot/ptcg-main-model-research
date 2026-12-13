"""Small control messages and on-disk input transfer for finite PB2 jobs."""
from pathlib import Path
import json, re, shutil, subprocess, time
from ptcg_lab.io import atomic_json, sha256, utcnow
from ptcg_lab.server_boundary_audit import ssh_command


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
            result=invoke(ssh_command(config),input=code,text=True,capture_output=True,timeout=timeout)
            if result.returncode==0:
                if attempt>1:atomic_json(run/'RPC_RECOVERED.json',{'at':utcnow(),'attempts':attempt,'elapsed_seconds':clock()-began,'no_new_service_or_work':True})
                return json.loads(result.stdout)
            status=result.returncode;detail=result.stderr[-5000:]
        except subprocess.TimeoutExpired as exc:status=None;detail=str(exc)
        with (run/'ssh-errors.log').open('a',encoding='utf-8') as stream:stream.write(utcnow()+' '+detail+'\n')
        if not retry_safe or status not in (None,255) or clock()+timeout+10>=retry_end:
            raise RuntimeError('Original bounded RPC failed; original service, identity, outcomes and fees retained')
        delay=min([15,30,60,120,180][min(attempt-1,4)],retry_end-clock()-timeout-10)
        atomic_json(run/'RPC_RETRY_STATE.json',{'at':utcnow(),'attempt':attempt,'exit_code':status,'retry_after_seconds':delay,
            'fixed_retry_deadline_unix':retry_end,'original_job_deadline_unix':deadline,'read_only_no_new_work':True})
        pause(delay)


def download_archive(config,root,run,remote,package,expected,deadline,seconds_max):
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


def upload_inputs(config, run, archive, root, project, rpc):
    """Create only this immutable job directory, then transfer its input file."""
    job = root + '/jobs/' + run.name
    prepared = rpc(render('''import pathlib,json,os
root=pathlib.Path(ROOT_PATH)
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':PROJECT_ID,'uid':1005,'root':str(root)}
job=root/'jobs'/RUN_ID;job.mkdir(mode=0o700)
print(json.dumps({'prepared_job':str(job)}))
''', ROOT_PATH=root, PROJECT_ID=project, RUN_ID=run.name))
    assert prepared['prepared_job'] == job
    command = ssh_command(config)
    # Reuse the validated SSH target/options; scp uses upper-case -P for its port.
    options = command[2:command.index('project_user@192.0.2.1')]
    options[options.index('-p')] = '-P'
    source = archive.relative_to(run.parents[1]).as_posix()
    started = time.monotonic()
    timeout = min(600, int(float(__import__('os').environ['PTCG_PB2_DEADLINE'])-time.time()-120))
    assert timeout > 30
    process = subprocess.run([shutil.which('scp') or 'scp', *options, source,
                              'project_user@192.0.2.1:'+job+'/inputs.zip'],
                             cwd=run.parents[1], capture_output=True, text=True, timeout=timeout)
    atomic_json(run/'INPUT_TRANSFER.json', {'at':utcnow(),'seconds':time.monotonic()-started,
                'bytes':archive.stat().st_size,'sha256':sha256(archive),
                'exit_code':process.returncode,'stderr_tail':process.stderr[-3000:]})
    if process.returncode:
        raise RuntimeError('Input file transfer failed; preserve the original job and cost')
