"""One local child tree, suspended launch, Windows caps, watchdog and accounting."""
import argparse,ctypes,json,os,subprocess,sys,time,uuid,shutil
from pathlib import Path
import psutil
from ptcg_lab.processes import KillOnCloseJob
from .kernel_limits import kernel_limits
from .control import ROOT,PROJECT,SCOPE,read,sha,inside,atomic,authority,conflicts,validate_ticket,logical_bytes


def gpu():
    command=['nvidia-smi','--query-gpu=memory.total,memory.used,temperature.gpu,power.draw','--format=csv,noheader,nounits']
    text=subprocess.run(command,capture_output=True,text=True,timeout=5,creationflags=0x08000000).stdout.strip()
    parts=[p.strip() for p in text.split(',')]
    if len(parts)!=4:raise RuntimeError('GPU telemetry unavailable')
    return {'total_MiB':float(parts[0]),'used_MiB':float(parts[1]),'temperature_C':float(parts[2]),'power_W':float(parts[3]) if parts[3]!='[N/A]' else None}


def project_storage():
    path=ROOT/'control/project-storage-cache.json';own=logical_bytes(ROOT)
    main=read(PROJECT/'research/autonomy/state.json');ledger=main['budget_used']['new_workspace_artifacts_gib']*2**30
    if path.exists():
        cache=read(path)
        if time.time()-cache['at']<600:
            return cache['project_bytes']+max(0,ledger-cache['main_ledger_bytes'])+max(0,own-cache['own_bytes'])
    total=logical_bytes(PROJECT)
    atomic(path,{'at':time.time(),'project_bytes':total,'own_bytes':own,'main_ledger_bytes':ledger,
        'cached_estimate':'full baseline plus nonnegative own/main growth; refresh at most every600sec'})
    return total


def live_rss(members):
    total=0
    for member in members:
        try:
            if member.is_running():total+=member.memory_info().rss
        except psutil.NoSuchProcess:
            # A known assigned descendant may exit between enumeration and
            # sampling. Unknown-access errors still fail closed below.
            continue
    return total


def launch(ticket_path):
    admitted_start=time.monotonic()
    ticket,run=validate_ticket(ticket_path)
    if time.time()>=authority()['stop_new_unix']:raise RuntimeError('07:30 stop-new boundary')
    if os.name!='nt':raise RuntimeError('Windows Job Object required')
    conflict=conflicts([os.getpid(),os.getppid()])
    if conflict:raise RuntimeError('TR12 priority conflict: '+str(conflict))
    pre=gpu()
    if pre['temperature_C']>=80 or pre['total_MiB']-pre['used_MiB']<3072:raise RuntimeError('GPU initial safety margin')
    if psutil.virtual_memory().available<8*2**30 or shutil.disk_usage(ROOT).free<20*2**30:raise RuntimeError('Initial RAM/disk reserve')
    project_bytes=project_storage()
    if project_bytes>=100*2**30:raise RuntimeError('Project growth warning: TR12 storage priority')
    lock=ROOT/'control/local_heavy.lock'
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps({'pid':os.getpid(),'created':psutil.Process().create_time(),'run':run.name}).encode());os.close(fd)
    job=KillOnCloseJob();child=None;start=admitted_start;reason='complete';peak_rss=0;peak_temp=pre['temperature_C'];last=0;hot_since=None;stop_requested=None
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',CUDA_VISIBLE_DEVICES='0',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2',LM02_RUN_ID=run.name,LM02_JOB_TOKEN=ticket['job_token'],LM02_DEADLINE=str(ticket['deadline_unix']))
    for key in ('TEMP','TMP','TMPDIR','XDG_CACHE_HOME','TORCH_HOME','TRITON_CACHE_DIR','CUDA_CACHE_PATH','MPLCONFIGDIR'):
        env[key]=str(ROOT/'cache')
    for key in list(env):
        if key.startswith('PTCG_'):env.pop(key)
    command=[str(ROOT/'.venv/Scripts/python.exe'),'-B','-m','lm.worker','--run',str(run)]
    atomic(run/'command.json',{'argv':command,'cwd':str(ROOT/'source'),'scope':SCOPE})
    try:
        caps=kernel_limits(job,psutil.Process().cpu_affinity()[-2:],ticket['memory_max_bytes']);atomic(run/'kernel-limits.json',caps)
        with (run/'stdout.log').open('xb') as out,(run/'stderr.log').open('xb') as err:
            child=subprocess.Popen(command,cwd=ROOT/'source',env=env,stdout=out,stderr=err,creationflags=0x4|0x08000000)
            job.assign(child.pid);process=psutil.Process(child.pid)
            identity={'run_id':run.name,'pid':child.pid,'created':process.create_time(),'supervisor_pid':os.getpid(),'token':ticket['job_token']}
            atomic(run/'identity.json',identity)
            state=read(ROOT/'state.json');state['active_job']=identity;atomic(ROOT/'state.json',state)
            ntdll=ctypes.WinDLL('ntdll');ntdll.NtResumeProcess.argtypes=[ctypes.c_void_p];ntdll.NtResumeProcess.restype=ctypes.c_long
            if ntdll.NtResumeProcess(int(child._handle))!=0:raise RuntimeError('Suspended child resume failed')
            while child.poll() is None:
                now=time.monotonic();elapsed=now-start
                if time.time()>=ticket['deadline_unix'] or elapsed>=ticket['execution_limit_seconds']:
                    reason='hard_deadline';break
                if now-last>=10 or not last:
                    try:
                        authority()
                        try:members=[process]+process.children(recursive=True)
                        except psutil.NoSuchProcess:
                            if child.poll() is not None:break
                            raise
                        pids=[p.pid for p in members]
                        conflict=conflicts(pids+[os.getpid(),os.getppid()])
                        telemetry=gpu();rss=live_rss(members);peak_rss=max(peak_rss,rss);peak_temp=max(peak_temp,telemetry['temperature_C'])
                        if int(elapsed)//60>int(max(0,last-start))//60:project_bytes=project_storage()
                        sample=dict(at=time.time(),elapsed_seconds=elapsed,rss_bytes=rss,available_memory_bytes=psutil.virtual_memory().available,
                            free_bytes=shutil.disk_usage(ROOT).free,gpu=telemetry,conflicts=conflict,cpu_temperature_C=None,cpu_temperature_reason='sensor_not_available')
                        sample['project_logical_bytes']=project_bytes
                        io_totals={'read_bytes':0,'write_bytes':0,'read_count':0,'write_count':0}
                        for member in members:
                            try:
                                io=member.io_counters()
                                for key in io_totals:io_totals[key]+=getattr(io,key)
                            except (psutil.NoSuchProcess,psutil.AccessDenied):pass
                        sample['own_tree_IO_counters']=io_totals
                        with (run/'resources.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(sample)+'\n')
                        unsafe=None
                        if conflict:unsafe='TR12_local_priority'
                        if sample['available_memory_bytes']<8*2**30:unsafe='system_RAM_reserve'
                        if telemetry['total_MiB']-telemetry['used_MiB']<3072:unsafe='GPU_reserve'
                        if telemetry['temperature_C']>=80:hot_since=hot_since or now
                        else:hot_since=None
                        if telemetry['temperature_C']>=87 or (hot_since and now-hot_since>=30):unsafe='GPU_temperature'
                        if sample['free_bytes']<20*2**30:unsafe='disk_reserve'
                        progress=read(run/'progress.json') if (run/'progress.json').exists() else {}
                        if max(progress.get('own_vram_allocated_bytes',0),progress.get('own_vram_peak_bytes',0))>7.5*2**30:unsafe='own_VRAM_cap'
                        if logical_bytes(ROOT.parent)>12*2**30:unsafe='LM01_LM02_combined_storage_cap'
                        if project_bytes>=100*2**30:unsafe='TR12_project_storage_priority'
                        if unsafe:raise RuntimeError(unsafe)
                    except Exception as exc:
                        reason=str(exc);stop_requested=stop_requested or now
                        atomic(run/'stop-request.json',{'reason':reason,'at':time.time(),'token':ticket['job_token']})
                    last=now
                if stop_requested and now-stop_requested>=40:break
                time.sleep(.25)
            if child.poll() is None:
                # Closing our non-inherited job handle kills only this assigned
                # identity-bound tree, even if its Python PID has since exited.
                job.close()
            child.wait(timeout=10)
            if child.returncode and reason=='complete':reason='failed'
    finally:
        job.close()
        if child and child.poll() is None:child.wait(timeout=10)
        elapsed=time.monotonic()-start
        result={'run_id':run.name,'terminal':True,'reason':reason,'returncode':child.returncode if child else None,
            'job_seconds':elapsed,'gpu_job_seconds':elapsed if ticket['compute_kind']=='gpu' else 0,'cpu_job_seconds':elapsed if ticket['compute_kind']=='cpu' else 0,
            'peak_RSS_bytes':peak_rss,'peak_GPU_temperature_C':peak_temp,'shared_ledger_written':False,'identity':read(run/'identity.json') if (run/'identity.json').exists() else None}
        atomic(run/'terminal.json',result)
        state=read(ROOT/'state.json');state['active_job']=None;state['runs'].append(result)
        for kind in ('gpu','cpu'):state['usage'][kind+'_job_seconds']+=result[kind+'_job_seconds']
        atomic(ROOT/'state.json',state)
        if lock.exists():lock.unlink()
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--ticket',required=True);launch(parser.parse_args().ticket)
