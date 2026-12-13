"""Fixed-size, preadmitted TR17 clock mailbox independent of bulk tree scans.

Only this tiny service-owned mailbox uses the reserved metadata allowance.
Bulk/model writes retain their existing admission, pacing and full-hash gates.
"""
import json,os,shutil,threading,time
from pathlib import Path
from .io import read_json,atomic_json
from .io_pacing import BytePacer
from .server_workspace import owned_root,inside,admit

SPEC={'schema':1,'maximum_record_bytes':16384,'reservation_bytes':65536,
      'bytes_per_second':16384,'maximum_age_seconds':30}

class ReservedHealthPublisher:
    def __init__(self,job,run_id,epoch,deadline,spec):
        if spec!=SPEC:raise ValueError('Unreviewed clock health publication')
        self.job=Path(job).resolve();self.run=run_id;self.epoch=epoch;self.deadline=deadline
        ticket=read_json(self.job/'ticket.json')
        from .tr17_scope import validate_remote
        from .storage_profile import ticket_ceiling
        validate_remote(ticket['TR13_runtime_scope'],ticket['mode'],ticket['new_diagnostic_identity'])
        if (ticket['run_id'],ticket['lease_epoch'],ticket['job_directory'])!=(run_id,epoch,str(self.job)):
            raise ValueError('Clock mailbox ticket identity differs')
        if (os.environ.get('PTCG_JOB_RUN_ID'),os.environ.get('PTCG_JOB_LEASE_EPOCH'))!=(run_id,str(epoch)):
            raise ValueError('Clock mailbox process identity differs')
        self.root=owned_root(ticket['project_root'],ticket['project_id'])
        if inside(self.root,self.job)!=self.job or ticket_ceiling(ticket) not in (192*2**30,240*2**30):
            raise ValueError('Clock mailbox project/capacity differs')
        self.path=inside(self.root,self.job/'active-clock-server.json')
        self.temporary=inside(self.root,self.job/'.active-clock-health.partial')
        if self.temporary.exists():raise ValueError('Prior uncommitted health record retained; refuse overwrite')
        # Native writes preserve16MiB metadata plus256MiB external headroom;
        # ordinary control writes admit64MiB log headroom. The complete mailbox
        # (published16KiB, temporary16KiB, reservation/settings) is <=64KiB.
        proof=admit(self.root,SPEC['reservation_bytes'],hard_max=ticket_ceiling(ticket))
        atomic_json(self.job/'clock-health-publication-reservation.json',{
            'run_id':run_id,'lease_epoch':epoch,'spec':SPEC,'initial_admission':proof,
            'covered_by_unchanged_native_metadata_reserve_bytes':16*2**20,
            'maximum_simultaneous_record_bytes':2*SPEC['maximum_record_bytes']})
        self.pacer=BytePacer(SPEC['bytes_per_second'],deadline)
        self.lock=threading.Lock();self.maximum_seconds=0.;self.previous_seconds=0.

    def __call__(self,row):
        if (row.get('run_id'),row.get('lease_epoch'))!=(self.run,self.epoch):raise ValueError('Foreign clock mailbox record')
        data=(json.dumps(row,allow_nan=False,separators=(',',':'))+'\n').encode()
        if len(data)>SPEC['maximum_record_bytes']:raise ValueError('Clock mailbox exceeds preadmitted size')
        with self.lock:
            began=time.monotonic()
            if time.time()>=self.deadline:raise TimeoutError('Clock mailbox hard deadline')
            inside(self.root,self.path);inside(self.root,self.temporary)
            if self.path.exists() and (self.path.stat().st_size>SPEC['maximum_record_bytes'] or not self.path.is_file()):
                raise ValueError('Clock mailbox existing envelope differs')
            if shutil.disk_usage(self.root).free-SPEC['reservation_bytes']<20*2**30:
                raise OSError('Clock mailbox physical20GiB reserve')
            self.pacer.consume(len(data))
            # Fixed single-producer slot: no accumulating UUID temporary files.
            with self.temporary.open('xb') as stream:
                stream.write(data);stream.flush();os.fsync(stream.fileno())
            if time.time()>=self.deadline:raise TimeoutError('Clock mailbox publication deadline')
            os.replace(self.temporary,self.path)
            if os.name=='posix':
                fd=os.open(self.job,os.O_RDONLY|os.O_DIRECTORY)
                try:os.fsync(fd)
                finally:os.close(fd)
            self.previous_seconds=time.monotonic()-began
            self.maximum_seconds=max(self.maximum_seconds,self.previous_seconds)
