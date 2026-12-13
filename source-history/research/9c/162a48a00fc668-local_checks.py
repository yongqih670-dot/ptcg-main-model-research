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
V1=ROOT.parents[1]
SPEC_SHA='d565348c8e34693129b9d2f42c63b883801e529fab1a8ae874f3baf5b96911cc'
START='2026-11-06T15:14:20+00:00'

def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def artifacts():return sum(p.stat().st_size for p in V1.rglob('*') if p.is_file())
def resource_guard():
    value={'available_RAM_bytes':psutil.virtual_memory().available,'disk_free_bytes':shutil.disk_usage(ROOT).free,'artifact_bytes':artifacts()}
    if value['available_RAM_bytes']<8*2**30:raise RuntimeError('NOT_RUN: available RAM below 8 GiB')
    if value['disk_free_bytes']<20*2**30:raise RuntimeError('NOT_RUN: physical disk reserve')
    if value['artifact_bytes']>256*2**20:raise RuntimeError('Artifact envelope exceeded')
    return value

def admission():
    if digest(V1/'TASK_SPEC.json')!=SPEC_SHA:raise RuntimeError('Task authority changed')
    state=read(PROJECT/'research/autonomy/state.json');policy=read(PROJECT/'research/autonomy/policy.json')
    phase=state['forward_phases']['TR17'];used=state['budget_used'];b=policy['budget']
    ordinary=b['cpu_job_wall_hours_max']-b['cpu_job_wall_hours_reserved_final']-used['cpu_job_wall_hours']
    # Closed phase maxima are not live reservations. Preserve actual pending
    # CPU tickets and all unaggregated earlier task costs, plus final12h.
    active=state.get('active_job') or {}
    protected_phase=max(0,active.get('limit_seconds',0)-active.get('accounted_seconds',0))/3600 if active.get('compute_kind')=='cpu' else 0
    sealed_cost=ROOT/'reports/COST_LEDGER.json'
    preserved=2741
    if sealed_cost.exists():
        # A completed version has a bounded sealed cost. Dormant time is not
        # an active job; a later explicit invocation reserves only its own
        # launcher elapsed time plus the already preserved receipts.
        preserved+=read(sealed_cost)['CPU_seconds']
        preparation=max(0,time.time()-psutil.Process().create_time())
    else:preparation=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(START)).total_seconds()
    available=(ordinary-protected_phase)*3600-preserved-preparation
    receipts=list(V1.rglob('local-*/receipt.json'))
    elapsed=sum(read(p).get('worker_wall_seconds',0) for p in receipts)
    usage=ROOT/'reports/CUMULATIVE_TEST_USAGE.json'
    if usage.exists():elapsed=max(elapsed,read(usage)['cumulative_counted_test_seconds'])
    if available<300:raise RuntimeError('NOT_RUN: cannot protect final reserve and pending CPU costs plus this300s group')
    if elapsed+300>1800:raise RuntimeError('NOT_RUN: cumulative 1800s synthetic-job envelope')
    capacity=state['local_capacity_status']
    age=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(state['updated_at'])).total_seconds()
    # Preserve the accepted8MiB/s two-writer envelope in a conservative upper
    # bound; don't pretend an idle controller refreshes state every5minutes.
    capacity_bound=capacity['actual_working_set_GiB']+max(0,age)*8/1024+256/1024
    if not 0<=age<=3600 or capacity_bound>b['new_workspace_artifacts_gib_max']:raise RuntimeError('NOT_RUN: conservative capacity envelope unavailable')
    return {'state_updated_at':state['updated_at'],'state_sha256':digest(PROJECT/'research/autonomy/state.json'),
            'policy_sha256':digest(PROJECT/'research/autonomy/policy.json'),'ordinary_CPU_remaining_seconds':ordinary*3600,
            'protected_live_CPU_ticket_seconds':protected_phase*3600,'preparation_seconds_conservatively_reserved':preparation,'preserved_CPU_seconds':preserved,
            'closed_TR17_status':phase['status'],'capacity_upper_bound_GiB':capacity_bound,
            'available_after_main_and_final_reserves_seconds':available,'previous_test_job_seconds':elapsed,
            'resource_probe':resource_guard(),'main_process_not_probed':True}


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
    parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true');args=parser.parse_args()
    if not args.run:
        print(json.dumps({'mode':'PLAN_ONLY','checks':'tiny synthetic A/B and local fault fixtures','group_seconds':300,'check_seconds':60,'cumulative_seconds':1800,'GPU':0}));return
    identifier='local-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
    out=ROOT/'reports'/identifier;out.mkdir(parents=True)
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
