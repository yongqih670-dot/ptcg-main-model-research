"""PF1 full-state receive and immutable ACK; original accepted transport."""
from pathlib import Path
import json,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from pb2_remote_transport import download_archive
from hs1_prediction_recovery import deliver_ack

def callback(config,run,binding,deadline):
    seen=set()
    def receive(status,remote_job,handle,rpc):
        bundle=status.get('progress',{}).get('checkpoint_bundle')
        if not bundle and status.get('metrics'):bundle=status['metrics'].get('checkpoint_bundle')
        if not bundle or bundle['generation'] in seen:return
        generation=bundle['generation'];descriptor=bundle['descriptor'];assert descriptor['binding']==binding and bundle['relative_path']==f'prediction-checkpoints/{generation:06}.zip' and 0<bundle['bytes']<96*2**20
        folder=run/'prediction-recovery'/f'{generation:06}';folder.mkdir(parents=True,exist_ok=True);package=folder/'bundle.zip'
        download_archive(config,ROOT,folder,remote_job+'/'+bundle['relative_path'],package,bundle,deadline,min(450,int(deadline-time.time()-90)))
        with zipfile.ZipFile(package) as z:
            assert set(z.namelist())=={'state.pt','descriptor.json'} and json.loads(z.read('descriptor.json'))==descriptor
            full=folder/'state.pt'
            if not full.exists():
                with z.open('state.pt') as source,full.open('xb') as target:
                    import shutil;shutil.copyfileobj(source,target);target.flush();os.fsync(target.fileno())
        assert full.stat().st_size==descriptor['checkpoint_bytes'] and sha256(full)==descriptor['checkpoint_sha256']
        local={'at':utcnow(),'checkpoint_bundle':bundle,'full_state':{'path':full.relative_to(ROOT).as_posix(),'sha256':sha256(full)},'handle':handle,'all_model_Adam_RNG_pending_and_partial_bytes_verified':True};path=folder/'LOCAL_FULL_ACK.json'
        if path.exists():
            previous=read_json(path);assert all(previous[k]==local[k] for k in ('checkpoint_bundle','full_state','handle'));local=previous
        else:atomic_json(path,local)
        server,attempts=deliver_ack(rpc,remote_job,generation,bundle,sha256(path),deadline);atomic_json(folder/'SERVER_FULL_ACK.json',server);atomic_json(folder/'ACK_DELIVERY_ATTEMPTS.json',attempts);atomic_json(run/'prediction-recovery/latest.json',local);seen.add(generation)
    return receive
