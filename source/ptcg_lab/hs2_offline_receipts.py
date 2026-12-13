"""Explicit six-hour SERVER-only durable receipts, never local ACKs."""
from pathlib import Path
import json,os,signal,time,zipfile
from .io import atomic_json,read_json,sha256,utcnow


def durable_json(path,value):
    atomic_json(path,value)
    fd=os.open(str(Path(path).parent),os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


def lease_value(binding):
    path=Path(binding['path']);assert path.resolve()==path and path.stat().st_uid==os.getuid()==1005
    assert sha256(path)==binding['sha256'];lease=read_json(path)
    assert lease['schema']=='HS2_authorized_offline_window_v1' and lease['principal_thread_id']=='00000000-0000-0000-0000-30dcab3ff823'
    assert lease['deadline_unix']-lease['activated_unix']==21600 and lease['local_archive_exception_only_forward']
    if not lease['activated_unix']<=time.time()<lease['deadline_unix']:raise TimeoutError('Authorized six-hour offline window is not active')
    return lease


def receive_server_point(job,bundle,binding,handle):
    lease=lease_value(binding);job=Path(job);generation=bundle['generation'];assert type(generation) is int and generation>0
    assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
    assert bundle['relative_path']==f'prediction-checkpoints/{generation:06}.zip'
    folder=job/'prediction-server-receipts';folder.mkdir(exist_ok=True);receipt=folder/f'{generation:06}.json'
    if receipt.exists():
        value=read_json(receipt);assert value['checkpoint_bundle']==bundle and value['handle']==handle and value['offline_lease']==binding;return value
    package=job/bundle['relative_path'];full=package.with_suffix('.pt');descriptor=bundle['descriptor']
    assert package.stat().st_size==bundle['bytes'] and sha256(package)==bundle['sha256']
    assert full.stat().st_size==descriptor['checkpoint_bytes'] and sha256(full)==descriptor['checkpoint_sha256']
    with zipfile.ZipFile(package) as archive:
        assert set(archive.namelist())=={'state.pt','descriptor.json'} and json.loads(archive.read('descriptor.json'))==descriptor
        import hashlib
        with archive.open('state.pt') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==descriptor['checkpoint_sha256']
    for path in (package,full):
        with path.open('rb') as stream:os.fsync(stream.fileno())
    fd=os.open(str(package.parent),os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    lease_value(binding)
    value={'schema':'HS2_SERVER_DURABLE_OFFLINE_v1','at':utcnow(),'checkpoint_bundle':bundle,'handle':handle,
        'offline_lease':binding,'window_id':lease['window_id'],'server_committed_monotonic':time.monotonic(),
        'local_archive_pending':True,'local_ACK_created':False,'full_state_sha256':descriptor['checkpoint_sha256'],
        'full_state_bytes':descriptor['checkpoint_bytes'],'full_state_and_package_fsynced':True}
    durable_json(receipt,value);return value


def install_worker(worker,binding):
    from scripts.hs1_prediction_worker import Publications as Base
    lease_value(binding)
    def check(self):
        lease_value(binding)
        if self.latest:
            path=self.job/'prediction-server-receipts'/f'{self.generation:06}.json'
            if path.exists():
                value=read_json(path);assert value['schema']=='HS2_SERVER_DURABLE_OFFLINE_v1' and value['checkpoint_bundle']==self.latest
                assert value['offline_lease']==binding and value['local_archive_pending'] and value['local_ACK_created'] is False
                if self.last_acked!=self.generation:
                    self.last_ack=value['server_committed_monotonic'];self.last_acked=self.generation;assert self.last_ack<=time.monotonic()
                    signal.setitimer(signal.ITIMER_REAL,max(.001,800-(time.monotonic()-self.last_ack)))
                    self.timeline.append({'generation':self.generation,'SERVER_DURABLE_monotonic':self.last_ack,'local_archive_pending':True})
                    durable_json(self.output/'recovery-timeline.json',{'records':self.timeline,'hard_gap_seconds':800,'mode':'AUTHORIZED_SERVER_ONLY_OFFLINE'})
        if time.monotonic()-self.last_ack>740:raise TimeoutError('No complete server-durable offline point within original740s reserve')
    Base.check=check
    original_publish=worker.Publications.publish
    def publish(self,state,model,opt,force=False):
        if not hasattr(self,'_offline_initial_steps'):self._offline_initial_steps=state['optimizer_steps']
        first=state['optimizer_steps']>self._offline_initial_steps and not getattr(self,'_offline_positive_point',False)
        if first:self._offline_positive_point=True
        original_publish(self,state,model,opt,force=force or first)
        if first:self.await_current_ack(state)
    worker.Publications.publish=publish
