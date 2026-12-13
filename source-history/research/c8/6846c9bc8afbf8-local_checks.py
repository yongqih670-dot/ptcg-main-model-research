"""One synthetic worker, actual process/resource watchdog. No main-job probes."""
import argparse
import ctypes
from ctypes import wintypes as w
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid
import psutil

ROOT=Path(__file__).resolve().parents[1]
PROJECT=ROOT.parents[4]
V1=ROOT
SPEC_SHA='d565348c8e34693129b9d2f42c63b883801e529fab1a8ae874f3baf5b96911cc'
START='2026-11-06T15:14:20+00:00'
ACTIVE_FIXTURE=None

def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def artifacts():
    # The256MiB lightweight envelope applies to THIS fixture, while complete
    # GPU archives use their separately admitted240GiB project envelope.
    target=ACTIVE_FIXTURE or V1
    if os.name=='nt':target=Path('\\\\?\\'+str(target.resolve()))
    return sum(p.stat().st_size for p in target.rglob('*') if p.is_file())
def resource_guard():
    value={'available_RAM_bytes':psutil.virtual_memory().available,'disk_free_bytes':shutil.disk_usage(ROOT).free,'artifact_bytes':artifacts()}
    if value['available_RAM_bytes']<8*2**30:raise RuntimeError('NOT_RUN: available RAM below 8 GiB')
    if value['disk_free_bytes']<20*2**30:raise RuntimeError('NOT_RUN: physical disk reserve')
    if value['artifact_bytes']>256*2**20:raise RuntimeError('Artifact envelope exceeded')
    return value

def admission():
    state=read(PROJECT/'research/autonomy/state.json');budget=read(PROJECT/'research/autonomy/policy.json')['budget']
    used=state['budget_used']['cpu_job_wall_hours']+1.6655555555555555
    for p in (ROOT/'reports').glob('job-*/receipt.json'):
        d=read(p)
        if d['kind']=='CPU':used+=d['charged_seconds']/3600
    if budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final']-used<1:raise RuntimeError('CPU ordinary reserve insufficient')
    # Metadata-only exact logical census; no reliance on an old state snapshot.
    logical=0
    census_root=Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT
    for directory,dirs,files in os.walk(census_root,followlinks=False):
        for name in dirs+files:
            p=Path(directory)/name
            try:
                if p.is_symlink() or p.is_file():logical+=p.lstat().st_size
            except FileNotFoundError:pass
    if logical+256*2**20>budget['new_workspace_artifacts_gib_max']*2**30:raise RuntimeError('Local project capacity reserve')
    return {'prior_expenses_preserved':True,'actual_project_logical_bytes':logical,'resource_probe':resource_guard(),'no_scientific_execution':True}


class WindowsJob:
    """Hard committed-memory/process-count limit plus kill-on-guard-exit."""
    def __init__(self):
        if os.name!='nt':raise RuntimeError('This local guard requires Windows; use future controlled server adapter')
        class Basic(ctypes.Structure):
            _fields_=[('PerProcessUserTimeLimit',ctypes.c_int64),('PerJobUserTimeLimit',ctypes.c_int64),
                ('LimitFlags',w.DWORD),('MinimumWorkingSetSize',ctypes.c_size_t),('MaximumWorkingSetSize',ctypes.c_size_t),
                ('ActiveProcessLimit',w.DWORD),('Affinity',ctypes.c_size_t),('PriorityClass',w.DWORD),('SchedulingClass',w.DWORD)]
        class IOCounters(ctypes.Structure):
            _fields_=[(n,ctypes.c_uint64) for n in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
        class Extended(ctypes.Structure):
            _fields_=[('BasicLimitInformation',Basic),('IoInfo',IOCounters),('ProcessMemoryLimit',ctypes.c_size_t),
                ('JobMemoryLimit',ctypes.c_size_t),('PeakProcessMemoryUsed',ctypes.c_size_t),('PeakJobMemoryUsed',ctypes.c_size_t)]
        self.k=ctypes.WinDLL('kernel32',use_last_error=True)
        self.k.CreateJobObjectW.argtypes=[ctypes.c_void_p,w.LPCWSTR];self.k.CreateJobObjectW.restype=w.HANDLE
        self.k.SetInformationJobObject.argtypes=[w.HANDLE,ctypes.c_int,ctypes.c_void_p,w.DWORD]
        self.k.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE]
        self.k.CloseHandle.argtypes=[w.HANDLE]
        self.handle=self.k.CreateJobObjectW(None,None)
        if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
        limits=Extended();limits.BasicLimitInformation.LimitFlags=0x2000|0x200|0x8
        limits.BasicLimitInformation.ActiveProcessLimit=1;limits.JobMemoryLimit=2*2**30
        if not self.k.SetInformationJobObject(self.handle,9,ctypes.byref(limits),ctypes.sizeof(limits)):
            self.close();raise ctypes.WinError(ctypes.get_last_error())
    def assign(self,p):
        if not self.k.AssignProcessToJobObject(self.handle,w.HANDLE(int(p._handle))):raise ctypes.WinError(ctypes.get_last_error())
    def close(self):
        if self.handle:self.k.CloseHandle(self.handle);self.handle=None


def main():
    global ACTIVE_FIXTURE
    parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true');args=parser.parse_args()
    if not args.run:
        print(json.dumps({'mode':'PLAN_ONLY','checks':'tiny synthetic A/B and local fault fixtures','group_seconds':300,'check_seconds':60,'cumulative_seconds':1800,'GPU':0}));return
    identifier='local-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
    out=ROOT/'reports'/identifier;out.mkdir(parents=True);ACTIVE_FIXTURE=out
    receipt={'aggregation_id':identifier,'scope':'synthetic_only','started_at':now(),'GPU_seconds':0,'scientific_credit':0,'status':'NOT_RUN'}
    began=time.monotonic();worker_start=None;p=None;job=None;guard_failure=None;peak=0;samples=0;min_available=None
    try:
        receipt['admission']=admission()
        parent=psutil.Process();core=parent.cpu_affinity()[0];parent.cpu_affinity([core])
        env=os.environ.copy();env.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',
            NUMEXPR_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',CANDIDATE_LOCAL_WORKER='synthetic-only-v1',
            CANDIDATE_CPU_CORE=str(core),CANDIDATE_FIXTURE_ROOT=str(out))
        for key in list(env):
            if key.startswith('PTCG_'):env.pop(key)
        sources={p.relative_to(ROOT).as_posix():digest(p) for folder in ('candidate','baseline','tests','benchmarks','interfaces') for p in (ROOT/folder).rglob('*.py')}
        receipt['source_and_input_sha256']=sources;receipt['synthetic_seed']=27;receipt['fixture_model_seed']=913
        interpreter=Path(sys._base_executable).with_name('pythonw.exe')
        command=[str(interpreter),'-B','-I','-S',str(ROOT/'tests/worker.py')];receipt['command']=command
        receipt['environment']={'base_interpreter_sha256':digest(interpreter),
            'venv_cfg_sha256':digest(PROJECT/'.venv/pyvenv.cfg'),'dependencies':str(PROJECT/'.venv/Lib/site-packages'),
            'site_auto_import':False,'global_user_site':False}
        job=WindowsJob()
        with (out/'stdout.log').open('w',encoding='utf-8') as stdout,(out/'stderr.log').open('w',encoding='utf-8') as stderr:
            worker_start=time.monotonic();p=subprocess.Popen(command,cwd=ROOT,env=env,stdout=stdout,stderr=stderr,
                creationflags=subprocess.CREATE_NO_WINDOW)
            child=psutil.Process(p.pid);born=child.create_time();child.cpu_affinity([core]);job.assign(p)
            receipt['owned_process']={'pid':p.pid,'create_time':born,'cpu_affinity':[core]};(out/'GO').write_text('guard-assigned')
            last_storage=0
            while p.poll() is None:
                current=time.monotonic()
                if child.create_time()!=born:raise RuntimeError('Owned worker identity changed')
                children=child.children(recursive=True)
                if children:
                    receipt['unexpected_owned_children']=[{'pid':c.pid,'name':c.name()} for c in children]
                    raise RuntimeError('Single-worker process limit violated')
                rss=child.memory_info().rss+parent.memory_info().rss;peak=max(peak,rss);samples+=1
                if rss>2*2**30:raise RuntimeError('Process-tree RSS cap')
                available=psutil.virtual_memory().available;min_available=available if min_available is None else min(available,min_available)
                if available<8*2**30:raise RuntimeError('Host RAM reserve breached during fixture')
                if child.cpu_affinity()!=[core]:raise RuntimeError('CPU affinity changed')
                if current-worker_start>300:raise TimeoutError('300s group limit')
                progress=out/'progress.json';last_start=worker_start
                if progress.exists():last_start=read(progress)['monotonic_start']
                if current-last_start>60:raise TimeoutError('60s single-check/import limit')
                if current-last_storage>.5:resource_guard();last_storage=current
                time.sleep(.02)
            receipt['exit_code']=p.returncode
            receipt['status']='PASS' if p.returncode==0 else 'FAIL'
    except psutil.NoSuchProcess as exc:
        if p is not None and p.poll() is not None:
            receipt['exit_code']=p.returncode;receipt['status']='PASS' if p.returncode==0 else 'FAIL'
            receipt['guard_terminal_race_reconciled']=True
        else:
            receipt['failure']=str(exc);receipt['status']='FAIL_GUARD'
    except Exception as exc:
        guard_failure=type(exc).__name__+': '+str(exc);receipt['failure']=guard_failure
        receipt['status']='NOT_RUN' if worker_start is None else 'FAIL_GUARD'
    finally:
        if job:job.close()
        if p:
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                # Only our exact child from this Popen handle.
                p.kill();p.wait(timeout=5)
            receipt['actual_exit_code']=p.returncode
        receipt.update(ended_at=now(),worker_wall_seconds=0 if worker_start is None else time.monotonic()-worker_start,
            launcher_wall_seconds=time.monotonic()-began,peak_process_tree_RSS_bytes=peak,resource_samples=samples,
            minimum_observed_available_RAM_bytes=min_available,hard_job_memory_bytes=2*2**30,
            hard_worker_process_limit=1,completed_without_background_worker=p is None or p.poll() is not None,
            artifacts_bytes_at_close=artifacts(),cost_aggregation='Local only; sole research controller must aggregate once by aggregation_id')
        save(out/'receipt.json',receipt)
        tests=[]
        if (out/'results.jsonl').exists():tests=[json.loads(s) for s in (out/'results.jsonl').read_text('utf-8').splitlines()]
        summary={'status':receipt['status'],'latest_receipt':str((out/'receipt.json').relative_to(ROOT)),
            'tests':tests,'all_previous_receipts':[str(p.relative_to(ROOT)) for p in sorted((ROOT/'reports').glob('local-*/receipt.json'))],
            'scope':'Synthetic CPU fixtures only; no native/CUDA/full scientific payload/performance acceptance'}
        save(out/'LOCAL_CHECKS.json',summary)
        if not (ROOT/'DELIVERY.json').exists():save(ROOT/'reports/LOCAL_CHECKS.json',summary)
        print(json.dumps({k:receipt.get(k) for k in ('aggregation_id','status','failure','worker_wall_seconds','peak_process_tree_RSS_bytes','minimum_observed_available_RAM_bytes')},ensure_ascii=False))
    if receipt['status']!='PASS':raise SystemExit(2)

if __name__=='__main__':main()
