"""Finite local PPO worker. A primary-coordinator ticket is mandatory.

Writes only its own experiment directory; the coordinator alone writes shared
policy, state and budget. This worker never launches a remote service.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import time


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def digest(path):
    result=hashlib.sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda:source.read(1024*1024),b''):result.update(block)
    return result.hexdigest()


def inside(root,path):
    root=Path(root).resolve();path=Path(path)
    if not path.is_absolute():path=root/path
    if '..' in path.parts:raise ValueError('Unsafe local experiment path')
    if root not in path.resolve().parents:raise ValueError('Write outside local experiment')
    current=root
    for part in path.relative_to(root).parts:
        current=current/part
        if current.exists() and (current.is_symlink() or getattr(current.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError('Local write traverses a link or junction')
    return path


def atomic(path,value):
    temporary=path.with_suffix(path.suffix+'.tmp')
    with temporary.open('w',encoding='utf-8') as output:
        json.dump(value,output,ensure_ascii=False,indent=2);output.write('\n');output.flush();os.fsync(output.fileno())
    temporary.replace(path)


def validate_ticket(ticket_path):
    workspace=Path(__file__).resolve().parent;project=workspace.parents[1]
    path=inside(workspace,ticket_path);ticket=read(path)
    state=read(project/'research/autonomy/state.json');policy=read(project/'research/autonomy/policy.json')
    if state.get('status')!='running':raise RuntimeError('Project stop/pause state forbids new work')
    if (policy['execution'].get('max_concurrent_heavy_jobs')!=2
            or policy['execution']['hybrid'].get('no_local_ppo_training') is not False):
        raise RuntimeError('Parallel local PPO has not been activated by the primary controller')
    owner=state.get('controller_thread_id')
    authority=project/ticket['activation_receipt']['path']
    if project.resolve() not in authority.resolve().parents or digest(authority)!=ticket['activation_receipt']['sha256']:
        raise RuntimeError('Parallel authority receipt differs')
    activation=read(authority)
    if (activation.get('status')!='complete' or activation.get('controller_thread_id')!=owner
            or activation.get('policy_sha256')!=digest(project/'research/autonomy/policy.json')):
        raise RuntimeError('Parallel authority is not complete/current')
    if ticket.get('host')!='local' or ticket.get('controller_thread_id')!=owner:
        raise RuntimeError('Local ticket has another host or controller')
    run=inside(workspace,ticket['run_directory'])
    if run.parent!=workspace/'runs' or run.name!=ticket['run_id'] or path!=run/'ticket.json':
        raise ValueError('Ticket must live in its unique local run')
    lease_path=(project/ticket['coordinator_lease_path']).resolve()
    lease_root=project/'research/autonomy/parallel/leases'
    if lease_path.parent!=lease_root.resolve():raise ValueError('Lease is outside the primary coordinator registry')
    lease=read(lease_path)
    if (lease.get('status')!='reserved' or lease.get('host')!='local' or lease.get('run_id')!=run.name
            or lease.get('ticket_sha256')!=digest(path) or lease.get('controller_thread_id')!=owner):
        raise RuntimeError('Missing matching live primary budget reservation')
    if not 0<ticket['execution_limit_seconds']<=600 or lease.get('execution_limit_seconds')!=ticket['execution_limit_seconds']:
        raise RuntimeError('Initial local difference trial exceeds the bounded 600-second allowance')
    if not 60<ticket['deadline_unix']-time.time()<=ticket['execution_limit_seconds']+.5:
        raise RuntimeError('Local trial deadline is stale or excessive')
    if not 0<ticket['cpu_threads']<=2 or not 0<ticket['memory_max_bytes']<=8*2**30:
        raise RuntimeError('Local trial profile exceeds its initial conservative limits')
    if not 0<ticket['workspace_max_bytes']<=8*2**30 or ticket.get('gpu_physical_index')!=0:
        raise RuntimeError('Local workspace/GPU profile differs')
    source=inside(workspace,ticket['source_directory'])
    if source!=run/'source':raise ValueError('Each job requires its own frozen source')
    source_manifest=inside(workspace,run/'source-manifest.json')
    if digest(source_manifest)!=ticket['source_manifest_sha256']:raise ValueError('Frozen source manifest changed')
    expected=read(source_manifest)
    actual={p.relative_to(source).as_posix():digest(p) for p in source.rglob('*') if p.is_file()}
    if actual!=expected:raise ValueError('Private frozen sources changed')
    config=inside(workspace,run/'config.json')
    if digest(config)!=ticket['config_sha256'] or read(config).get('job_kind')!='train_ppo':
        raise ValueError('Local training config differs')
    if ticket.get('role')!='engineering_difference_trial' or ticket.get('promotion_eligible') is not False:
        raise RuntimeError('This worker only admits the initial nonselecting difference trial')
    if ticket.get('inherited_full_state_verified') is not True:
        raise RuntimeError('Full independent model/optimizer/RNG/league recovery must be verified first')
    return project,workspace,run,source,config,ticket,lease_path


def logical_bytes(directory):
    return sum(p.stat().st_size for p in directory.rglob('*') if p.is_file() and not p.is_symlink())


def kernel_limits(job,cpus,memory_max_bytes):
    """Set and read back caps on this job object, before assigning its child."""
    import ctypes
    from ctypes import wintypes
    class Basic(ctypes.Structure):
        _fields_=[('process_time',ctypes.c_int64),('job_time',ctypes.c_int64),('flags',wintypes.DWORD),
                  ('min_ws',ctypes.c_size_t),('max_ws',ctypes.c_size_t),('active_limit',wintypes.DWORD),
                  ('affinity',ctypes.c_size_t),('priority',wintypes.DWORD),('scheduling',wintypes.DWORD)]
    class IO(ctypes.Structure):
        _fields_=[(n,ctypes.c_uint64) for n in ('ro','wo','oo','rb','wb','ob')]
    class Extended(ctypes.Structure):
        _fields_=[('basic',Basic),('io',IO),('process_memory',ctypes.c_size_t),('job_memory',ctypes.c_size_t),
                  ('peak_process',ctypes.c_size_t),('peak_job',ctypes.c_size_t)]
    if not cpus or len(cpus)>2 or any(type(x) is not int or not 0<=x<64 for x in cpus):
        raise ValueError('Local CPU affinity must contain one or two authorized available CPUs')
    mask=sum(1<<cpu for cpu in set(cpus));kernel=job.kernel
    kernel.QueryInformationJobObject.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.c_void_p]
    info=Extended()
    if not kernel.QueryInformationJobObject(job.handle,9,ctypes.byref(info),ctypes.sizeof(info),None):
        raise ctypes.WinError(ctypes.get_last_error())
    info.basic.flags |= 0x2000|0x200|0x10  # Kill on close, total job memory, affinity.
    info.basic.affinity=mask;info.job_memory=memory_max_bytes
    if not kernel.SetInformationJobObject(job.handle,9,ctypes.byref(info),ctypes.sizeof(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    verified=Extended()
    if not kernel.QueryInformationJobObject(job.handle,9,ctypes.byref(verified),ctypes.sizeof(verified),None):
        raise ctypes.WinError(ctypes.get_last_error())
    if (verified.basic.flags & 0x2210)!=0x2210 or verified.basic.affinity!=mask or verified.job_memory!=memory_max_bytes:
        raise RuntimeError('Actual local kernel CPU/memory/lifetime caps differ')
    return {'cpu_affinity':list(cpus),'memory_max_bytes':verified.job_memory,'kill_on_close':True}


def run_job(ticket_path):
    project,workspace,run,source,config,ticket,lease_path=validate_ticket(ticket_path)
    if os.name!='nt':raise RuntimeError('This local worker requires verified Windows job-object protection')
    import psutil
    module_path=source/'ptcg_lab/processes.py'
    spec=importlib.util.spec_from_file_location('local_job_objects',module_path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    cache=inside(workspace,run/'cache');cache.mkdir(exist_ok=True)
    env=dict(os.environ,CUDA_VISIBLE_DEVICES='0',PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',
        PTCG_JOB_RUN_ID=run.name,PTCG_JOB_DEADLINE_UNIX=str(ticket['deadline_unix']),
        PTCG_JOB_LEASE_EPOCH=str(ticket['lease_epoch']),OMP_NUM_THREADS=str(ticket['cpu_threads']),
        MKL_NUM_THREADS=str(ticket['cpu_threads']),OPENBLAS_NUM_THREADS=str(ticket['cpu_threads']))
    # All mutable package/runtime caches belong to this local job.
    for name in ['TEMP','TMP','TMPDIR','XDG_CACHE_HOME','TORCH_HOME','TRITON_CACHE_DIR','CUDA_CACHE_PATH','MPLCONFIGDIR']:
        env[name]=str(cache)
    for name in ['PTCG_PROJECT_ROOT','PTCG_PROJECT_ID']:env.pop(name,None)
    command=[str(project/'.venv-gpu/Scripts/python.exe'),'-B','-m','ptcg_lab.train_ppo','--config',str(config),'--output',str(run)]
    started=time.monotonic();job=module.KillOnCloseJob();child=None;reason='checkpointed';last_sample=0
    try:
        caps=kernel_limits(job,psutil.Process().cpu_affinity()[:ticket['cpu_threads']],ticket['memory_max_bytes'])
        atomic(run/'local-kernel-limits.json',caps)
        with (run/'stdout.log').open('xb') as stdout,(run/'stderr.log').open('xb') as stderr:
            child=subprocess.Popen(command,cwd=source,env=env,stdout=stdout,stderr=stderr)
            job.assign(child.pid);process=psutil.Process(child.pid)
            identity={'pid':child.pid,'created':process.create_time(),'run_id':run.name}
            atomic(run/'local-job-identity.json',identity)
            while child.poll() is None:
                now=time.monotonic();elapsed=now-started
                lease=read(lease_path);state=read(project/'research/autonomy/state.json')
                if lease.get('status') not in ('reserved','running') or lease.get('run_id')!=run.name:
                    reason='lease_revoked';break
                if state.get('status')!='running':reason='project_stopped';break
                if time.time()>=ticket['deadline_unix'] or elapsed>=ticket['execution_limit_seconds']:
                    reason='hard_time_limit';break
                if now-last_sample>=2:
                    members=[process]+process.children(recursive=True)
                    rss=sum(p.memory_info().rss for p in members if p.is_running())
                    size=logical_bytes(run);free=shutil.disk_usage(workspace).free
                    atomic(run/'resource-progress.json',{'gross_seconds':elapsed,'charged_seconds':elapsed,
                        'verified_wait_seconds':0,'rss_bytes':rss,'workspace_bytes':size,'free_bytes':free,
                        'identity':identity,'promotion_eligible':False})
                    if rss>ticket['memory_max_bytes']:reason='memory_limit';break
                    if size>ticket['workspace_max_bytes'] or free<20*2**30:reason='storage_limit';break
                    last_sample=now
                time.sleep(.25)
            if child.poll() is None:job.close()
            child.wait(timeout=10)
            if child.returncode and reason=='checkpointed':reason='failed'
    finally:
        job.close()
        if child and child.poll() is None:child.kill();child.wait(timeout=10)
    elapsed=time.monotonic()-started
    result={'run_id':run.name,'host':'local','terminal':True,'reason':reason,'returncode':child.returncode,
            'gross_seconds':elapsed,'charged_seconds':elapsed,'verified_wait_seconds':0,
            'checkpoint_present':(run/'checkpoint.pt').is_file(),'shared_ledger_written':False,
            'promotion_eligible':False,'coordinator_must_verify_identity_checkpoint_and_charge':True}
    atomic(run/'worker-result.json',result)
    print(json.dumps(result))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--ticket',required=True)
    run_job(parser.parse_args().ticket)
