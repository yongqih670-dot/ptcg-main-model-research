"""Continue receiving from the already launched finite PPO invocation."""
import base64
import json
import os
import subprocess
import sys
import time
import uuid

from dm3_common import AUTONOMY, KEY, ROOT, exclusive, idle, load, ref, save, utcnow
from ptcg_lab.archive_outbox import drain_available
from ptcg_lab.pb2_ssh_stream import open_readonly_stream
from ptcg_lab.pb2_transport import ReconnectingStream
from ptcg_lab.server_environment import durable_bytes


TOKEN = r'''
import hashlib,json,os,signal
from pathlib import Path
signal.alarm(15)
root=Path('/srv/storage4/project_user/ptcg-hybrid-v3')
job=root/'jobs'/lease['run_id']
assert root.resolve()==root and job.resolve()==job and job.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text()) == {'uid':1005,'root':str(root),'project_id':project}
assert hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()==manifest
assert json.loads((job/'identity.json').read_text())==lease['identity']
source=job/'transport-attachment.json'
assert source.resolve()==source and source.stat().st_uid==1005
marker=json.loads(source.read_text())
assert (marker['run_id'],marker['epoch'],marker['identity'])==(lease['run_id'],lease['lease_epoch'],lease['identity'])
print(marker['token'])
'''


def receive():
    state=idle()
    run=state['forward_phases'][KEY]['training_run_ids'][-1]
    folder=ROOT/'runs'/run
    config=load(folder/'config.json')
    lease=load(folder/'remote-job.json')
    inspection=load(folder/'DM3_START_TIMEOUT_FOLLOWUP.json')['remote']
    observed=inspection['status_metadata']['identity.json']['body']
    if (state['last_run_id']!=run or lease!=state['remote_job'] or inspection['run_id']!=run
            or inspection['root_lease_run_id']!=run or inspection['nonterminal_owned_units']!=[lease['unit']]
            or observed['unit']!=lease['unit'] or config['PB2_learning_role']!='D'
            or lease['identity'] is not None or load(folder/'attempts.json')[0]['status']!='failed'):
        raise ValueError('Require the original lost-response DM3 invocation')
    lease={**lease,'identity':observed}
    manifest=ref(folder/'remote-training-manifest.json')['sha256']
    if inspection['manifest_sha256']!=manifest:
        raise ValueError('Original server manifest hash differs')
    sys.path.insert(0,str(ROOT/'scripts'))
    from ac1_register import approved_ssh_command
    preamble=f'lease={lease!r}\nproject={config["project_id"]!r}\nmanifest={manifest!r}\n'
    token_result=subprocess.run(approved_ssh_command(config),input=preamble+TOKEN,text=True,
                                capture_output=True,timeout=20,check=True)
    previous=token_result.stdout.strip()
    if len(previous)!=32 or any(char not in '0123456789abcdef' for char in previous):
        raise ValueError('Original transport token is unavailable')
    bound=json.loads(base64.b64decode(load(folder/'remote-training-manifest.json')['framework_v3_manifest_base64']))
    checkers=bound['runtime_sources']
    support=folder/'same-invocation-receiver'
    support.mkdir(exist_ok=False)
    deadline=lease['deadline_unix']+20
    connect=lambda:open_readonly_stream(config,folder/'source/ptcg_lab',support,deadline)
    stream=connect()
    token=uuid.uuid4().hex
    attached=stream.request('attach_live',{'lease':lease,'manifest_sha256':manifest,'source_checker_hashes':checkers,
                                          'previous_tokens':[previous],'next_token':token})
    if attached['identity']!=observed or attached['transport_connection_token']!=token:
        raise ValueError('Same invocation reattachment differs')
    save(support/'ATTACHMENT.json',{'at':utcnow(),'identity':observed,'lease':lease,'already_terminal':attached['terminal'],
                                   'original_attempt':ref(folder/'attempts.json'),'receiver_pid':os.getpid()})
    reconnects=[]
    def record(row):
        reconnects.append(dict(row,at=utcnow()))
        save(support/'RECONNECTS.json',reconnects)
    stream=ReconnectingStream(stream,connect,lease,manifest,checkers,token,deadline,record)
    sources={}
    for item in config.get('local_archive_sources',[]):
        location=(ROOT/item.get('archive_root',item.get('path',''))).resolve()
        if not location.is_relative_to(ROOT):
            raise ValueError('Prior source escaped the workspace')
        sources[item['sha256']]={'archive_root':location,'ack':item['ack']} if item.get('storage')=='gzip_ack' else location
    try:
        while time.time()+25<deadline:
            current=stream.request('status')
            if current['identity']!=observed:
                raise ValueError('Original service identity changed')
            save(support/'STATUS.json',current)
            end=drain_available(stream,folder/'online-archive',run,lease['lease_epoch'],sources,storage_codec='gzip')
            if current['terminal'] and not end['pending_objects']:
                for name,record in stream.request('archive_final').items():
                    durable_bytes(folder/'remote-final-logs'/name,base64.b64decode(record['base64'],validate=True),record['sha256'])
                save(support/'TERMINAL_AND_DRAINED.json',{'at':utcnow(),'lease':lease,'status':current})
                stream.request('close')
                return
            time.sleep(3)
        raise TimeoutError('Original hard deadline requires independent terminal reconciliation')
    finally:
        stream.close()


if __name__=='__main__':
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        receive()
