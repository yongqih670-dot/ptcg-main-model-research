"""Reuse shared-capacity decisions inside the exact HS2 predictor service."""
from pathlib import Path
import json,os,subprocess,time,shutil
import torch
from .io import atomic_json,read_json,utcnow
from .shared_capacity import PROFILE,decide,host_snapshot
from .server_workspace import observed_bytes,owned_root


class CapacityStop(RuntimeError):pass


class GPUControl:
    def __init__(self,job,gpu_uuid,deadline):
        self.job=Path(job);self.gpu=gpu_uuid;self.deadline=deadline;self.last_probe=0.;self.decision=None;self.wait_seconds=0.;self.sequence=0;self.quota=2;self.allocator=None
        self.group=next(line[3:] for line in Path('/proc/self/cgroup').read_text().splitlines() if line.startswith('0::'))
        self.unit=self.group.split('/')[-1];assert self.unit=='ptcg-hybrid-prepare-cpu-'+self.job.name.rsplit('_',1)[-1]+'.service'
        self.invocation=os.environ['INVOCATION_ID'];assert os.environ['CUDA_VISIBLE_DEVICES']==gpu_uuid
        ticks=Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19];self.component=str(os.getpid())+'-'+ticks;self.last_wait_report=0.;self.last_wait_value=None
        (self.job/'HS2-wait-counters').mkdir(exist_ok=True)
        parameters=read_json(self.job/'parameters.json');self.root=owned_root(parameters['project_root'],parameters['project_id']);self.storage=parameters['hs1_storage_profile'];self.last_storage=0.

    def probe(self,force=False):
        if not force and self.decision and time.monotonic()-self.last_probe<5:return self.decision
        if shutil.disk_usage(self.root).free<20*2**30+256*2**20:raise CapacityStop('Physical reserve reached final checkpoint margin')
        if time.monotonic()-self.last_storage>=60:
            used,_,_=observed_bytes(self.root,self.storage,completion_cache=bool(os.environ.get('PTCG_PF1_PARAMETERS')));self.last_storage=time.monotonic()
            if used+128*2**20>self.storage['hard_max_bytes']:raise CapacityStop('Owned workspace reached final checkpoint margin')
        try:
            memory=subprocess.run(['nvidia-smi','-i',self.gpu,'--query-gpu=memory.free,memory.total','--format=csv,noheader,nounits'],text=True,capture_output=True,check=True,timeout=10).stdout.strip().split(',');free,total=map(lambda x:int(x.strip()),memory)
            app=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_memory','--format=csv,noheader,nounits'],text=True,capture_output=True,check=True,timeout=10).stdout.splitlines()
            cg=Path('/sys/fs/cgroup')/self.group.lstrip('/');owned={int(v) for file in cg.rglob('cgroup.procs') for v in file.read_text().split()};assert os.getpid() in owned
            ours=0;self_memory=0;foreign=[]
            for line in app:
                uuid,pid,memory=[x.strip() for x in line.split(',')]
                if uuid!=self.gpu:continue
                pid,memory=int(pid),int(memory)
                if pid in owned:ours+=memory;self_memory+=memory if pid==os.getpid() else 0
                else:foreign.append(pid)
            gpu={'foreign_compute_pids_observed':foreign,'memory_free_MiB':free,'memory_total_MiB':total,'own_service_process_gpu_memory_mib':ours}
            choice=decide(gpu,host_snapshot(),PROFILE,maximum_CPU=2);choice['telemetry_verified']=True;choice['other_owned_GPU_MiB']=ours-self_memory
        except Exception as exc:choice={'command':'pause','reason':'GPU/host telemetry unavailable: '+type(exc).__name__,'CPU_quota_cores':1,'telemetry_verified':False}
        self.last_probe=time.monotonic();self.sequence+=1;choice.update(at=utcnow(),sequence=self.sequence,unit=self.unit,invocation_id=self.invocation,gpu_uuid=self.gpu);self.decision=choice;atomic_json(self.job/'HS2-shared-capacity.json',choice)
        cores=choice['CPU_quota_cores']
        if cores!=self.quota:
            properties=subprocess.run(['systemctl','--user','show',self.unit,'--property=InvocationID'],text=True,capture_output=True,check=True,timeout=10).stdout.strip();assert properties=='InvocationID='+self.invocation
            subprocess.run(['systemctl','--user','set-property','--runtime',self.unit,f'CPUQuota={cores*100}%'],capture_output=True,check=True,timeout=10);self.quota=cores
        if torch.get_num_threads()!=min(2,cores):torch.set_num_threads(min(2,cores))
        if choice['command']=='run':
            budget=max(1024,choice['GPU_budget_MiB']-choice['other_owned_GPU_MiB']-512)
            if budget!=self.allocator:
                if self.allocator is not None and budget<self.allocator:torch.cuda.empty_cache()
                torch.cuda.set_per_process_memory_fraction(min(1,budget/choice['GPU_total_MiB']),device=0);self.allocator=budget
        return choice

    def wait(self,checkpoint=None):
        try:
            while True:
                if time.time()>self.deadline-300:raise CapacityStop('Original bounded GPU job reached final checkpoint reserve')
                choice=self.probe()
                if choice['command']=='run':return
                if checkpoint:checkpoint()
                began=time.monotonic();time.sleep(.25);elapsed=time.monotonic()-began
                if choice.get('telemetry_verified'):self._record_wait(began,elapsed,choice,'insufficient_measured_capacity')
        finally:self.flush_wait(force=True)

    def flush_wait(self,force=False):
        if self.last_wait_value==self.wait_seconds:return
        if force or time.monotonic()-self.last_wait_report>=5:
            atomic_json(self.job/'HS2-wait-counters'/(self.component+'.json'),{'component':self.component,'invocation_id':self.invocation,'gpu_uuid':self.gpu,'verified_shared_wait_seconds':self.wait_seconds,'at':utcnow()});self.last_wait_report=time.monotonic();self.last_wait_value=self.wait_seconds

    def _record_wait(self,began,elapsed,choice,reason):
        self.wait_seconds+=elapsed
        with (self.job/'HS2-verified-shared-wait.jsonl').open('a') as stream:
            stream.write(json.dumps({'start_monotonic':began,'seconds':elapsed,'decision_sequence':choice['sequence'],'component':self.component,'gpu_uuid':self.gpu,'invocation_id':self.invocation,'reason':reason})+'\n')
        self.flush_wait()

    def yield_after(self,seconds,checkpoint=None):
        choice=self.probe()
        if not choice.get('GPU_co_tenant_mode'):return
        until=time.monotonic()+seconds*(1/choice['foreign_GPU_compute_duty_fraction_target']-1)
        began=time.monotonic()
        while time.monotonic()<until:
            self.wait(checkpoint);choice=self.probe()
            if not choice.get('GPU_co_tenant_mode'):break
            if checkpoint:checkpoint()
            start=time.monotonic();time.sleep(min(.25,max(0,until-time.monotonic())));self._record_wait(start,time.monotonic()-start,choice,'verified_foreign_GPU_quarter_duty_yield')
        self.flush_wait(force=True)
