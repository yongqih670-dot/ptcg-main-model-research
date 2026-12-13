"""Complete small supervised-model recovery points in both project copies."""
from pathlib import Path
import json,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from pb2_remote_transport import download_archive,render


def callback(config,run,expected_binding,deadline):
    seen=set()
    def receive(status,remote_job,handle,rpc):
        bundle=status.get('progress',{}).get('checkpoint_bundle')
        if not bundle or bundle['generation'] in seen:return
        generation=bundle['generation'];assert type(generation) is int and generation>0
        assert bundle['relative_path']==f'prediction-checkpoints/{generation:06}.zip'
        descriptor=bundle['descriptor'];assert descriptor['binding']==expected_binding
        assert 0<bundle['bytes']<16*2**20
        folder=run/'prediction-recovery'/f'{generation:06}';folder.mkdir(parents=True)
        package=folder/'bundle.zip'
        download_archive(config,ROOT,folder,remote_job+'/'+bundle['relative_path'],package,bundle,deadline,min(180,int(deadline-time.time()-90)))
        assert sha256(package)==bundle['sha256']
        with zipfile.ZipFile(package) as archive:
            assert set(archive.namelist())=={'state.pt','descriptor.json'}
            assert json.loads(archive.read('descriptor.json'))==descriptor
            full=folder/'state.pt'
            with archive.open('state.pt') as source,full.open('xb') as target:
                while block:=source.read(256*1024):target.write(block)
                target.flush();os.fsync(target.fileno())
        assert full.stat().st_size==descriptor['checkpoint_bytes'] and sha256(full)==descriptor['checkpoint_sha256']
        local={'at':utcnow(),'checkpoint_bundle':bundle,'full_state':{'path':full.relative_to(ROOT).as_posix(),'sha256':sha256(full)},
            'handle':handle,'all_original_bytes_retained':True}
        atomic_json(folder/'LOCAL_FULL_ACK.json',local)
        server=rpc(render(r'''import os,pathlib,json,time
job=pathlib.Path(JOB);p=job/'prediction-acks'/NAME
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
assert p.parent.resolve()==p.parent and p.parent.stat().st_uid==1005
ack=ACK;ack['server_committed_monotonic']=time.monotonic()
temporary=p.with_name(p.name+'.partial')
with temporary.open('x') as f:json.dump(ack,f);f.flush();os.fsync(f.fileno())
os.replace(temporary,p);fd=os.open(str(p.parent),os.O_DIRECTORY);os.fsync(fd);os.close(fd)
print(json.dumps(ack))
''',JOB=remote_job,NAME=f'{generation:06}.json',ACK={'checkpoint_bundle':bundle,'local_ack_sha256':sha256(folder/'LOCAL_FULL_ACK.json')}),35)
        atomic_json(folder/'SERVER_FULL_ACK.json',server)
        atomic_json(run/'prediction-recovery/latest.json',local)
        seen.add(generation)
    return receive
