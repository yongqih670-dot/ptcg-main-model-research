"""Measured single-card capacity and pacing for the DM4 owned service."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import time

from .dm4_io import atomic_json
from .io import utcnow
from .shared_capacity import PROFILE, decide, host_snapshot


def nvidia(*args):
    return subprocess.run(['nvidia-smi',*args],check=True,capture_output=True,text=True,timeout=10).stdout.splitlines()


def idle_gpu():
    apps=nvidia('--query-compute-apps=gpu_uuid,pid','--format=csv,noheader,nounits')
    busy={line.split(',')[0].strip() for line in apps if ',' in line}
    rows=nvidia('--query-gpu=index,uuid,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits')
    by_index={int(row[0]):row for line in rows for row in ([x.strip() for x in line.split(',')],)}
    for i in (6,7,4,5):
        row=by_index[i]
        if row[1] not in busy and int(row[2])<=64 and int(row[3])>=6144 and int(row[4])<=1:
            if not re.fullmatch(r'GPU-[0-9a-f-]{36}',row[1]):
                raise ValueError('Cannot bind an authorized GPU UUID')
            return {'index':i,'uuid':row[1],'used_MiB':int(row[2]),'free_MiB':int(row[3]),'utilization':int(row[4])}
    return None


class ResourceGuard:
    def __init__(self,config):
        self.config=config
        self.root=Path(config['root'])
        self.job=Path(config['job'])
        self.service=config['unit']
        group=Path('/proc/self/cgroup').read_text().strip().split(':',2)[-1]
        if group.rsplit('/',1)[-1]!=self.service or '..' in group.split('/'):
            raise RuntimeError('DM4 worker is outside its exact owned service cgroup')
        self.cg=Path('/sys/fs/cgroup')/group.lstrip('/')
        if (self.cg/'cpu.max').read_text().split()!=['400000','100000'] or int((self.cg/'memory.max').read_text())!=48*2**30:
            raise RuntimeError('Original 4 CPU / 48 GiB service quota differs')
        self.next=0.
        self.next_GPU=0.
        self.decision=None
        self.shared_wait_seconds=0.
        self.shared_wait_samples=0
        self.wait_receipt_due=0.
        self.idle_callback=None
        self.check(0)

    def _observe(self):
        own_pids={int(s) for s in (self.cg/'cgroup.procs').read_text().split()}
        uuid=self.config['gpu']['uuid']
        [board]=nvidia('-i',uuid,'--query-gpu=uuid,memory.total,memory.free','--format=csv,noheader,nounits')
        actual,total,free=[v.strip() for v in board.split(',')]
        if actual!=uuid:
            raise ValueError('The admitted GPU UUID changed')
        apps=nvidia('-i',uuid,'--query-compute-apps=gpu_uuid,pid,used_memory','--format=csv,noheader,nounits')
        own=0
        foreign=[]
        for line in apps:
            if not line.strip():
                continue
            device,pid,memory=[x.strip() for x in line.split(',')]
            if device!=uuid or not memory.isdigit():
                raise RuntimeError('GPU allocation monitoring is unavailable')
            if int(pid) in own_pids:
                own+=int(memory)
            else:
                foreign.append(int(pid))
        resource={'memory_free_MiB':int(free),'memory_total_MiB':int(total),'own_service_process_gpu_memory_mib':own,
                  'foreign_compute_pids_observed':foreign}
        self.decision=decide(resource,host_snapshot(),PROFILE,maximum_CPU=4)
        if own>PROFILE['GPU_target_MiB']:
            raise RuntimeError('DM4 exceeded the shared GPU memory target')
        if self.decision['command']=='run' and own>self.decision['GPU_budget_MiB']:
            raise RuntimeError('DM4 current allocation exceeds the measured shared capacity')
        atomic_json(self.job/'DM4_RESOURCE_STATUS.json',{'at':utcnow(),'run_id':self.config['run_id'],
            'command':self.decision['command'],'GPU_free_MiB':int(free),'GPU_own_MiB':own,
            'foreign_compute_count':len(foreign),'allowed_CPU_quota':self.decision['CPU_quota_cores'],
            'host_RAM_available':self.decision['capacity_evidence']['available_RAM_bytes']},durable=False)
        self.next=time.monotonic()+6

    def _write_wait_receipt(self):
        atomic_json(self.job/'DM4_SHARED_WAIT_ACCOUNTING.json',{'at':utcnow(),'run_id':self.config['run_id'],
                    'unit':self.service,'started_unix':self.config['started_unix'],
                    'shared_capacity_only_wait_seconds':self.shared_wait_seconds,'blocked_observations':self.shared_wait_samples,
                    'only_idle_sleep_exempt':True,'checkpoint_and_observation_time_excluded_from_wait':True})
        self.wait_receipt_due=time.monotonic()+60

    def check(self,following=0):
        if time.time()+following+60>=self.config['deadline_unix']:
            raise TimeoutError('DM4 finite resource deadline reached')
        if shutil.disk_usage(self.root).free<20*2**30+256*2**20:
            raise OSError('DM4 would cross the protected server physical free space')
        if time.monotonic()>=self.next:
            self._observe()
        waiting=False
        while self.decision['command']!='run' or self.decision['CPU_quota_cores']!=4:
            if time.time()+following+90>=self.config['deadline_unix']:
                raise TimeoutError('Shared capacity is unavailable before the original hard deadline')
            if self.idle_callback:
                self.idle_callback()
            waiting=True
            began=time.monotonic()
            time.sleep(2)
            self.shared_wait_seconds+=time.monotonic()-began
            self.shared_wait_samples+=1
            self._observe()
            if time.monotonic()>=self.wait_receipt_due:
                self._write_wait_receipt()
        if waiting:
            self._write_wait_receipt()

    def gpu_work_done(self,elapsed):
        if not self.decision['GPU_co_tenant_mode']:
            return
        end=time.monotonic()+3*elapsed
        while time.monotonic()<end:
            self.check()
            if not self.decision['GPU_co_tenant_mode']:
                return
            time.sleep(min(1,max(0,end-time.monotonic())))
