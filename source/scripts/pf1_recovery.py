"""PF1 full-state receive and immutable ACK; original accepted transport."""
from pathlib import Path
import gzip,hashlib,json,os,sys,time,zipfile
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from pb2_remote_transport import download_archive,render
from hs1_prediction_recovery import deliver_ack
from ptcg_ssh_transfer import LocalSSHAccessDenied


def deliver_rollout_acks(rpc,remote_job,batches,deadline,*,clock=time.time,pause=time.sleep):
    """Retry only the same immutable full-byte ACK packet after link loss."""
    packet_sha=hashlib.sha256(json.dumps(batches,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    code=render('''import os,pathlib,json,hashlib,uuid
# PF1_IMMUTABLE_ROLLOUT_ACK_PACKET_v2
job=pathlib.Path(JOB);assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
folder=job/'rollout-acks';folder.mkdir(exist_ok=True);assert folder.resolve()==folder
for ack in ACKS:
 path=folder/(ack['rollout_object']['encoded_sha256']+'.json')
 if path.exists():assert json.loads(path.read_text())==ack
 else:
  temporary=folder/(path.name+'.pending-'+uuid.uuid4().hex)
  with temporary.open('x') as stream:json.dump(ack,stream);stream.flush();os.fsync(stream.fileno())
  try:os.link(temporary,path)
  except FileExistsError:assert json.loads(path.read_text())==ack
  temporary.unlink()
fd=os.open(str(folder),os.O_DIRECTORY);os.fsync(fd);os.close(fd)
digest=hashlib.sha256(json.dumps(ACKS,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
print(json.dumps({'committed':len(ACKS),'packet_sha256':digest}))
''',JOB=remote_job,ACKS=batches)
    end=min(deadline-90,clock()+120);attempts=[]
    for attempt in range(1,9):
        remaining=end-clock()
        if remaining<10:break
        began=clock()
        try:
            result=rpc(code,min(35,int(remaining)-5));assert result=={'committed':len(batches),'packet_sha256':packet_sha}
            attempts.append({'attempt':attempt,'seconds':clock()-began,'success':True});return result,attempts
        except LocalSSHAccessDenied:raise
        except (RuntimeError,TimeoutError) as exc:attempts.append({'attempt':attempt,'seconds':clock()-began,'success':False,'error':str(exc)[:240]})
        pause(min(5*attempt,15,max(0,end-clock()-10)))
    raise RuntimeError('Bounded immutable rollout ACK delivery failed; all complete bytes retained: '+json.dumps(attempts))

def transfer_folder(folder,binding):
    if binding['arm']!='DH1':return folder
    attempt=folder/f'dh1-return-{uuid4().hex[:8]}'
    attempt.mkdir()
    return attempt


def checkpoint_callback(config,run,binding,deadline):
    seen=set()
    def receive(status,remote_job,handle,rpc):
        bundle=status.get('progress',{}).get('checkpoint_bundle')
        if not bundle and status.get('metrics'):bundle=status['metrics'].get('checkpoint_bundle')
        if not bundle or bundle['generation'] in seen:return
        generation=bundle['generation'];descriptor=bundle['descriptor'];assert descriptor['binding']==binding and bundle['relative_path']==f'prediction-checkpoints/{generation:06}.zip' and 0<bundle['bytes']<96*2**20
        folder=run/'prediction-recovery'/f'{generation:06}';folder.mkdir(parents=True,exist_ok=True);package=folder/'bundle.zip'
        try:
            needs_bytes=not package.exists() or package.stat().st_size!=bundle['bytes']
            attempt=transfer_folder(folder,binding) if needs_bytes else folder
            download_archive(config,ROOT,attempt,remote_job+'/'+bundle['relative_path'],package,bundle,deadline,min(450,int(deadline-time.time()-90)))
        except TimeoutError:
            if binding['arm']!='DH1' or status.get('terminal'):raise
            return False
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


def verify_original(path,row):
    assert path.stat().st_size==row['encoded_bytes'] and sha256(path)==row['encoded_sha256']
    digest=hashlib.sha256();size=0
    with gzip.open(path,'rb') as stream:
        while block:=stream.read(262144):digest.update(block);size+=len(block)
    assert size==row['original_bytes'] and digest.hexdigest()==row['original_sha256']


def callback(config,run,binding,deadline):
    checkpoint=checkpoint_callback(config,run,binding,deadline);seen=set()
    def receive(status,remote_job,handle,rpc):
        # ACK the recovery state before streaming independent original BO3s.
        if checkpoint(status,remote_job,handle,rpc) is False:return
        progress=status.get('metrics') or status.get('progress') or {};rows=progress.get('rollout_objects',[])
        if not rows:return
        batches=[];began=time.monotonic()
        for row in rows:
            digest=row['encoded_sha256']
            if digest in seen:continue
            assert row['arm']==binding['arm'] and type(row['series_id']) is int and 0<row['encoded_bytes']<96*2**20
            path=ROOT/row['canonical_path'];assert ROOT in path.resolve().parents and path.name==f"{row['series_id']:06}.pt.gz"
            folder=run/'rollout-archive'/f"{row['series_id']:06}";folder.mkdir(parents=True,exist_ok=True);path.parent.mkdir(parents=True,exist_ok=True)
            if not path.exists() or (binding['arm']=='DH1' and path.stat().st_size<row['encoded_bytes']):
                try:
                    download_archive(config,ROOT,transfer_folder(folder,binding),remote_job+'/'+row['relative_path'],path,{'bytes':row['encoded_bytes'],'sha256':digest},deadline,min(90,int(deadline-time.time()-90)))
                except TimeoutError:
                    if binding['arm']!='DH1' or status.get('terminal'):raise
                    # A loose sample is independent of the recovery ACK. Give
                    # the next polling window back to the current checkpoint.
                    break
            verify_original(path,row)
            local={'at':utcnow(),'schema':'PF1_ORIGINAL_BO3_FULL_ARCHIVE_v1','rollout_object':row,'handle':handle,'encoded_and_original_bytes_verified':True};receipt=folder/'LOCAL_FULL_ACK.json'
            if receipt.exists():
                previous=read_json(receipt);assert previous['rollout_object']==row and previous['handle']==handle
            else:atomic_json(receipt,local)
            batches.append({'rollout_object':row,'local_ack_sha256':sha256(receipt)})
            if len(batches)>=128 or time.monotonic()-began>45:break
        if batches:
            result,attempts=deliver_rollout_acks(rpc,remote_job,batches,deadline)
            atomic_json(run/'ROLLOUT_ACK_DELIVERY_LATEST.json',{'at':utcnow(),'result':result,'attempts':attempts})
            seen.update(x['rollout_object']['encoded_sha256'] for x in batches)
        verified=[row for row in rows if row['encoded_sha256'] in seen]
        assert verified==rows[:len(verified)]
        output=ROOT/Path(rows[0]['canonical_path']).parent.parent
        manifest=output/'ROLLOUT_MANIFEST.json';old=read_json(manifest)['objects'] if manifest.exists() else []
        common=min(len(old),len(verified));assert old[:common]==verified[:common]
        if len(verified)>=len(old):atomic_json(manifest,{'objects':verified})
        atomic_json(run/'ROLLOUT_ARCHIVE_PROGRESS.json',{'at':utcnow(),'verified_BO3':len(verified),'known_BO3':len(rows),'encoded_bytes':sum(x['encoded_bytes'] for x in verified),'original_bytes':sum(x['original_bytes'] for x in verified)})
    return receive
