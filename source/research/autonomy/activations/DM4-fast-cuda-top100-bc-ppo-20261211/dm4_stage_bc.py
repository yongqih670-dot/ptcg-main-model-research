"""Deliver the frozen whole-BO3 actor arrays through the authorized SSH context."""
import base64
import gzip
import hashlib
import os
import shutil
import subprocess
import tarfile
import time

from dm4_activate import AUTONOMY, PARENT_RUN, ROOT, STAGE, exclusive, idle, load, ref, save, utcnow, verify
from dm4_engineering_controller import publish, rpc


OUT=STAGE/'supervision'
GIB=2**30


def bundle(compiled):
    destination=OUT/'BC_DATASET.tar.gz'
    dataset=verify(compiled['dataset'])
    sources=verify(compiled['sources'])
    actual=load(sources)
    expected={'DATASET.json':compiled['dataset'], 'SOURCES.json':compiled['sources']}
    expected.update({item['remote_path']:{'path':item['local_path'],'sha256':item['sha256']} for item in actual})
    unpacked=sum((ROOT/item['path']).stat().st_size for item in expected.values())
    if not destination.exists():
        if unpacked+20*GIB+64*2**20>shutil.disk_usage(ROOT).free:
            raise OSError('Local transfer staging would cross the protected physical reserve')
        temp=destination.with_suffix('.partial')
        with temp.open('xb') as raw:
            with gzip.GzipFile(fileobj=raw,filename='',mode='wb',compresslevel=3,mtime=0) as compressed:
                with tarfile.open(fileobj=compressed,mode='w') as archive:
                    for name,source in expected.items():
                        path=verify(source)
                        item=tarfile.TarInfo(name)
                        item.size=path.stat().st_size
                        item.mode=0o600
                        with path.open('rb') as stream:
                            archive.addfile(item,stream)
        temp.replace(destination)
    observed={}
    with tarfile.open(destination,'r:gz') as archive:
        for member in archive:
            if not member.isfile() or member.name in observed:
                raise ValueError('DM4 compiled transport archive member differs')
            with archive.extractfile(member) as stream:
                observed[member.name]=hashlib.file_digest(stream,'sha256').hexdigest()
    if observed!={name:item['sha256'] for name,item in expected.items()}:
        raise ValueError('Compiled transfer bundle does not bind the entire frozen dataset')
    return destination,unpacked


def export():
    state=idle()
    phase=state['forward_phases']['DM4']
    if phase['status']!='BC_data_ready':
        raise ValueError('Only the completed immutable DM4 BC dataset can be staged')
    started=time.monotonic()
    compiled=load(verify(phase['BC_compilation']))
    local,unpacked=bundle(compiled)
    parent=load(ROOT/'runs'/PARENT_RUN/'config.json')
    phase_engineering=phase['accepted_engineering_run']
    target=load(ROOT/'runs'/phase_engineering/'DM4_ENGINEERING_PLAN.json')
    spec={'root':parent['server_project_root'],'project_id':parent['project_id'],
          'parent_source':target['parent_source'],'accepted_engineering_run':phase_engineering,
          'dataset_SHA256':compiled['dataset']['sha256'],'source_map_SHA256':compiled['sources']['sha256'],
          'bundle_bytes':local.stat().st_size,'unpacked_bytes':unpacked,'bundle_sha256':ref(local)['sha256']}
    result=rpc(spec,'data_status',timeout=60)
    if not result.get('all_file_SHA256_verified'):
        digest=hashlib.sha256()
        with local.open('rb') as stream:
            prefix=result['offset']
            if not 0<=prefix<=spec['bundle_bytes']:
                raise ValueError('Server offset outside exact dataset archive')
            while stream.tell()<prefix:
                digest.update(stream.read(min(2**20,prefix-stream.tell())))
            if digest.hexdigest()!=result['prefix_sha256']:
                raise ValueError('DM4 remote staging prefix diverges from the exact local archive')
            while chunk:=stream.read(8*2**20):
                if time.monotonic()-started>3500:
                    raise TimeoutError('Finite DM4 data staging exceeded the original CPU allowance')
                offset=stream.tell()-len(chunk)
                for attempt in range(3):
                    try:
                        result=rpc(spec,'data_chunk',timeout=75,offset=offset,chunk=base64.b64encode(chunk).decode(),
                                   chunk_sha256=hashlib.sha256(chunk).hexdigest())
                        break
                    except subprocess.TimeoutExpired:
                        result=rpc(spec,'data_status',timeout=60)
                        if result['offset']==stream.tell():
                            break
                        if result['offset']!=offset or result['prefix_sha256']!=digest.hexdigest() or attempt==2:
                            raise RuntimeError('DM4 input transport has an unresolved original prefix')
                digest.update(chunk)
                if result['offset']!=stream.tell() or result['prefix_sha256']!=digest.hexdigest():
                    raise ValueError('Incremental transfer hash receipt differs')
        result=rpc(spec,'data_finalize',timeout=160)
    if not result['all_file_SHA256_verified']:
        raise RuntimeError('Frozen server dataset did not receive a full exact ACK')
    elapsed=time.monotonic()-started
    receipt=OUT/'DM4_BC_SERVER_DATA_ACK.json'
    save(receipt,{**result,'at':utcnow(),'local_transport':ref(local),'CPU_seconds_charged':elapsed})
    state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    state['budget_used']['new_workspace_artifacts_gib']+=local.stat().st_size/GIB
    phase['BC_server_data_ack']=ref(receipt)
    phase['status']='BC_server_data_ready'
    publish(state,'Launch the phase-registered two-pass DM4 BC from the exact DM3 endpoint.')
    print(load(receipt),flush=True)


if __name__=='__main__':
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        export()
