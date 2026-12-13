"""Larger full-state bundles; same immutable, idempotent accepted ACK writes."""
from pathlib import Path
import json,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from pb2_remote_transport import download_archive
from hs1_prediction_recovery import deliver_ack


def callback(config,run,binding,deadline):
    seen=set()
    def receive(status,remote_job,handle,rpc):
        bundle=status.get('progress',{}).get('checkpoint_bundle')
        if not bundle or bundle['generation'] in seen:return
        generation=bundle['generation'];assert bundle['relative_path']==f'prediction-checkpoints/{generation:06}.zip'
        descriptor=bundle['descriptor'];assert descriptor['binding']==binding and 0<bundle['bytes']<64*2**20
        folder=run/'prediction-recovery'/f'{generation:06}';folder.mkdir(parents=True,exist_ok=True);package=folder/'bundle.zip'
        download_archive(config,ROOT,folder,remote_job+'/'+bundle['relative_path'],package,bundle,deadline,min(300,int(deadline-time.time()-90)))
        assert sha256(package)==bundle['sha256']
        with zipfile.ZipFile(package) as archive:
            assert set(archive.namelist())=={'state.pt','descriptor.json'} and json.loads(archive.read('descriptor.json'))==descriptor
            full=folder/'state.pt'
            if not full.exists():
                with archive.open('state.pt') as source,full.open('xb') as target:
                    while block:=source.read(262144):target.write(block)
                    target.flush();os.fsync(target.fileno())
        assert full.stat().st_size==descriptor['checkpoint_bytes'] and sha256(full)==descriptor['checkpoint_sha256']
        local={'at':utcnow(),'checkpoint_bundle':bundle,'full_state':{'path':full.relative_to(ROOT).as_posix(),'sha256':sha256(full)},'handle':handle,'all_original_bytes_retained':True}
        local_path=folder/'LOCAL_FULL_ACK.json'
        if local_path.exists():
            prior=read_json(local_path);assert prior['checkpoint_bundle']==bundle and prior['full_state']==local['full_state'] and prior['handle']==handle;local=prior
        else:atomic_json(local_path,local)
        server,attempts=deliver_ack(rpc,remote_job,generation,bundle,sha256(local_path),deadline)
        atomic_json(folder/'ACK_DELIVERY_ATTEMPTS.json',attempts);atomic_json(folder/'SERVER_FULL_ACK.json',server);atomic_json(run/'prediction-recovery/latest.json',local);seen.add(generation)
    return receive
