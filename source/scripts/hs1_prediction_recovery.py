"""Complete small supervised-model recovery points in both project copies."""
from pathlib import Path
import json,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from pb2_remote_transport import download_archive,render


def deliver_ack(rpc,remote_job,generation,bundle,local_sha,deadline,*,clock=time.time,pause=time.sleep):
    """Retry one immutable ACK, including a lost reply after its commit.

    A replay returns the first stored monotonic time. It cannot refresh the
    worker's800s clock using an old checkpoint.
    """
    code=render(r'''import os,pathlib,json,time,signal
signal.alarm(25)
job=pathlib.Path(JOB);p=job/'prediction-acks'/NAME
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
assert p.parent.resolve()==p.parent and p.parent.stat().st_uid==1005
expected=ACK
def existing():
 value=json.loads(p.read_text());assert value['checkpoint_bundle']==expected['checkpoint_bundle'] and value['local_ack_sha256']==expected['local_ack_sha256']
 return value
if p.exists():value=existing()
else:
 value={**expected,'server_committed_monotonic':time.monotonic()}
 temporary=p.with_name(p.name+'.pending-'+str(os.getpid()))
 with temporary.open('x') as f:json.dump(value,f);f.flush();os.fsync(f.fileno())
 try:os.link(temporary,p)
 except FileExistsError:value=existing()
 fd=os.open(str(p.parent),os.O_DIRECTORY);os.fsync(fd);os.close(fd)
 temporary.unlink()
print(json.dumps(value))
''',JOB=remote_job,NAME=f'{generation:06}.json',ACK={'checkpoint_bundle':bundle,'local_ack_sha256':local_sha})
    end=min(deadline-90,clock()+120);attempts=[]
    for attempt in range(1,9):
        remaining=end-clock()
        if remaining<10:break
        began=clock()
        try:
            # This exact write is idempotent, so retry it here rather than
            # passing a mutation to the read-only generic RPC retry path.
            result=rpc(code,min(30,int(remaining)-5))
            assert result['checkpoint_bundle']==bundle and result['local_ack_sha256']==local_sha
            attempts.append({'attempt':attempt,'seconds':clock()-began,'success':True})
            return result,attempts
        except (RuntimeError,TimeoutError) as exc:
            attempts.append({'attempt':attempt,'seconds':clock()-began,'success':False,'error':str(exc)[:240]})
        pause(min(5*attempt,15,max(0,end-clock()-10)))
    raise RuntimeError('Bounded immutable ACK delivery failed; preserve the local complete point: '+json.dumps(attempts))


def callback(config,run,expected_binding,deadline):
    seen=set()
    def receive(status,remote_job,handle,rpc):
        bundle=status.get('progress',{}).get('checkpoint_bundle')
        if not bundle or bundle['generation'] in seen:return
        generation=bundle['generation'];assert type(generation) is int and generation>0
        assert bundle['relative_path']==f'prediction-checkpoints/{generation:06}.zip'
        descriptor=bundle['descriptor'];assert descriptor['binding']==expected_binding
        assert 0<bundle['bytes']<16*2**20
        folder=run/'prediction-recovery'/f'{generation:06}';folder.mkdir(parents=True,exist_ok=True)
        package=folder/'bundle.zip'
        download_archive(config,ROOT,folder,remote_job+'/'+bundle['relative_path'],package,bundle,deadline,min(180,int(deadline-time.time()-90)))
        assert sha256(package)==bundle['sha256']
        with zipfile.ZipFile(package) as archive:
            assert set(archive.namelist())=={'state.pt','descriptor.json'}
            assert json.loads(archive.read('descriptor.json'))==descriptor
            full=folder/'state.pt'
            if not full.exists():
                with archive.open('state.pt') as source,full.open('xb') as target:
                    while block:=source.read(256*1024):target.write(block)
                    target.flush();os.fsync(target.fileno())
        assert full.stat().st_size==descriptor['checkpoint_bytes'] and sha256(full)==descriptor['checkpoint_sha256']
        local={'at':utcnow(),'checkpoint_bundle':bundle,'full_state':{'path':full.relative_to(ROOT).as_posix(),'sha256':sha256(full)},
            'handle':handle,'all_original_bytes_retained':True}
        local_path=folder/'LOCAL_FULL_ACK.json'
        if local_path.exists():
            previous=read_json(local_path);assert previous['checkpoint_bundle']==bundle and previous['full_state']==local['full_state'] and previous['handle']==handle
            local=previous
        else:atomic_json(local_path,local)
        server,attempts=deliver_ack(rpc,remote_job,generation,bundle,sha256(local_path),deadline)
        atomic_json(folder/'ACK_DELIVERY_ATTEMPTS.json',attempts)
        atomic_json(folder/'SERVER_FULL_ACK.json',server)
        atomic_json(run/'prediction-recovery/latest.json',local)
        seen.add(generation)
    return receive
