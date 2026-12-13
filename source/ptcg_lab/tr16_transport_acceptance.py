"""One finite CPU-only real-SSH/real-service transport difference acceptance."""
import base64,copy,hashlib,json,os,subprocess,time,uuid
from pathlib import Path
from .io import read_json,atomic_json,sha256,utcnow
from .server_boundary_audit import ssh_command
from .ssh_stream import open_readonly_stream
from .tr16_transport import ReconnectingStream,SPEC
from .tr16_scope import AUTH,TARGET
from .archive_outbox import receive_one
from .archive_compressed import verify_archive

REVISION={'path':'research/autonomy/authorizations/TR16-quota-storage-recovery-20261103.json','sha256':'b7baf3b34ad19ff6661e52ce1bc70e20a346a3003e4387f394dfe9bc72e7d397'}

SETUP=r'''
import os,json,base64,hashlib,sys,time,fcntl
from pathlib import Path
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert r.resolve()==r and r.stat().st_uid==os.getuid()==1005
assert json.loads((r/'.ptcg-owner.json').read_text())=={'project_id':P['project_id'],'uid':1005,'root':str(r)}
j=r/'jobs'/P['lease']['run_id'];j.mkdir(mode=0o700);control=j/'control';control.mkdir(mode=0o700)
for name,item in P['files'].items():
 f=control/name;assert f.resolve().is_relative_to(control) and '..' not in Path(name).parts
 raw=base64.b64decode(item['base64'],validate=True);assert len(raw)<256*1024 and hashlib.sha256(raw).hexdigest()==item['sha256']
 f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(raw)
sys.path.insert(0,str(control))
from ptcg_lab import systemd_job
from ptcg_lab.io import atomic_json
from ptcg_lab.server_workspace import owned_root,admit
from ptcg_lab.storage_profile import load
from ptcg_lab.archive_outbox import ArchiveOutbox
owned_root(r,P['project_id']);capacity=admit(r,16*2**20);profile=load(r);assert profile['hard_max_bytes']==240*2**30
manifest=P['manifest'];raw=json.dumps(manifest,separators=(',',':')).encode();assert hashlib.sha256(raw).hexdigest()==P['manifest_sha256']
(j/'training-manifest.raw.json').write_bytes(raw)
ticket={'kind':'training_check','project_root':str(r),'project_id':P['project_id'],'job_directory':str(j),
 'control_root':str(control),'ticket_path':str(j/'ticket.json'),'unit':P['lease']['unit'],'run_id':j.name,
 'lease_epoch':P['lease']['lease_epoch'],'deadline_unix':P['lease']['deadline_unix'],'memory_max_bytes':256*2**20,
 'workspace_hard_max_bytes':240*2**30,'storage_profile':profile,'python_kind':'venv','cpu_quota_cores':1,
 'mode':'TR16_CPU_transport_fixture','stop_grace_seconds':2,'engineering_only':True,'revision_authority':P['revision']}
atomic_json(j/'ticket.json',ticket)
worker="""import argparse,time,os,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--ticket');a=p.parse_args();t=json.loads(Path(a.ticket).read_text());j=Path(t['job_directory'])
assert os.environ['CUDA_VISIBLE_DEVICES']=='' and t['cpu_quota_cores']==1 and t['memory_max_bytes']==256*2**20
(j/'CPU-fixture.json').write_text(json.dumps({'CUDA_VISIBLE_DEVICES':os.environ['CUDA_VISIBLE_DEVICES'],'CPU_cores':1,'memory_bytes':256*2**20,'new_scientific_decisions':0,'optimizer_steps':0,'pid':os.getpid()}))
while time.time()<t['deadline_unix']:time.sleep(.2)
"""
(control/'training_check.py').write_text(worker)
(j/'CPU-sampling-reference.pt').write_bytes(os.urandom(128*1024));row=ArchiveOutbox(j,j.name,ticket['lease_epoch']).queue('CPU-sampling-reference.pt')
with (r/'control/fence.lock').open('a') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX);prior=json.loads((r/'control/lease.json').read_text())
 assert prior['lease_epoch']<ticket['lease_epoch']
 prior_props=systemd_job.inspect_service(prior['unit']);assert systemd_job.terminal(prior_props) and not prior_props.get('ControlGroup')
 atomic_json(r/'control/lease.json',{'run_id':j.name,'lease_epoch':ticket['lease_epoch'],'unit':ticket['unit']})
 handle,props=systemd_job.start_verified(ticket);atomic_json(j/'identity.json',handle)
atomic_json(j/'transport-attachment.json',{'run_id':j.name,'epoch':ticket['lease_epoch'],'identity':handle,'token':P['initial_token'],'previous_token':None})
print(json.dumps({'identity':handle,'initial_properties':props,'ticket':ticket,'outbox':row,'capacity':capacity}))
'''

def run(config,output):
    root=Path(config['project_path']);output=Path(output);package=Path(__file__).resolve().parent
    if os.environ.get('PTCG_JOB_RUN_ID')!=output.name or config.get('revision_authority')!=REVISION or sha256(root/REVISION['path'])!=REVISION['sha256']:
        raise ValueError('Confirmed controlled CPU transport case required')
    storage=root/config['storage_difference']['path']
    if sha256(storage)!=config['storage_difference']['sha256'] or not read_json(storage)['new240GiB_native_112growth_passed']:
        raise ValueError('Actual new native capacity difference missing')
    deadline=min(float(os.environ['PTCG_JOB_DEADLINE_UNIX'])-60,time.time()+480)
    epoch=read_json(output/'experiment.json')['remote_lease_epoch'];lease={'run_id':output.name,'attempt':1,'lease_epoch':epoch,
        'host':config['host'],'unit':'ptcg-hybrid-transport-'+output.name.rsplit('_',1)[1]+'-'+str(epoch)+'.service','deadline_unix':deadline,'identity':None}
    scope={'authorization':AUTH,'absolute_unique_target':TARGET,'CPU_quota_cores':4,'memory_max_bytes':48*2**30,
        'execution_limit_seconds':480,'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60}
    now=time.time();manifest={'mode':'derived_scientific','new_diagnostic_identity':'TR16','TR13_runtime_scope':scope,
        'TR16_transport_reconnect':SPEC,'active_clock_scope':{'execution_limit_seconds':480,'job_started_unix':now,
        'hard_window_seconds':deadline-now,'hard_deadline_unix':deadline},'online_archive_enabled':True,
        'engineering_only':True,'new_scientific_training':False,'revision_authority':REVISION}
    manifest_raw=json.dumps(manifest,separators=(',',':')).encode();mh=hashlib.sha256(manifest_raw).hexdigest()
    from .server_trial import trial_source_files
    # Same endpoint dependencies as the scientific package; no PPO is executed.
    basis=read_json(root/'runs'/config['source_run_id']/'config.json');files=trial_source_files(root,root,basis)
    payload={n:{'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode()} for n,raw in files.items()}
    initial=uuid.uuid4().hex;params={'project_id':config['project_id'],'lease':lease,'files':payload,'manifest':manifest,'manifest_sha256':mh,'initial_token':initial,'revision':REVISION}
    request='P='+repr(params)+'\n'+SETUP
    if len(request.encode())>2*2**20:raise ValueError('Finite CPU fixture setup envelope exceeded')
    atomic_json(output/'remote-job.json',lease);atomic_json(output/'tested-source-hashes.json',{n:v['sha256'] for n,v in payload.items()})
    x=subprocess.run(ssh_command(config),input=request,text=True,capture_output=True,timeout=60)
    if x.returncode:raise RuntimeError('CPU fixture setup failed; reconcile lease: '+x.stderr[-1500:])
    setup=json.loads(x.stdout);lease['identity']=setup['identity'];atomic_json(output/'remote-job.json',lease);atomic_json(output/'CPU-fixture-setup.json',setup)
    checkers={n:payload[n]['sha256'] for n in ('ptcg_lab/systemd_job.py','ptcg_lab/archive_outbox.py','ptcg_lab/tr16_transport.py')}
    events=[];faults={'archive_chunk':True,'archive_ack':True,'attach_live':False};ack_replays=[]
    def record(row):events.append(dict(row,at=utcnow()));atomic_json(output/'transport-events.json',events)
    class Lossy:
        def __init__(self,stream):self.stream=stream
        def __getattr__(self,name):return getattr(self.stream,name)
        def request(self,op,body=None,**kw):
            result=self.stream.request(op,body,**kw)
            if op=='archive_ack':ack_replays.append(result)
            if faults.get(op):
                faults[op]=False;record({'injected_response_loss_after_real_remote_operation':op})
                self.stream.process.kill();self.stream.process.wait(timeout=5)
                raise EOFError('Injected real channel loss after '+op+' response production')
            return result
        def close(self):return self.stream.close()
    streams=[]
    def connect():
        stream=Lossy(open_readonly_stream(config,package,output,deadline));streams.append(stream);return stream
    stream=connect();first=uuid.uuid4().hex
    stream.request('attach_live',{'lease':lease,'manifest_sha256':mh,'source_checker_hashes':checkers,'previous_tokens':[initial],'next_token':first})
    faults['attach_live']=True
    proxy=ReconnectingStream(stream,connect,lease,mh,checkers,first,deadline,record)
    error=None;grace_start=None;terminal=None
    try:
        row=proxy.request('archive_pending',{'limit':1})['objects'][0]
        ack=receive_one(proxy,output/'fixture-archive',row,storage_codec='gzip');verify_archive(output/'fixture-archive',ack)
        if not any(v.get('replayed') for v in ack_replays) or proxy.reconnects!=3:raise ValueError('Actual lost ACK/attachment/chunk paths were not demonstrated')
        observation=proxy.request('status');assert observation['identity']==lease['identity'] and not observation['terminal']
        # Fresh channels must reject wrong original identity/deadline, changed
        # manifest or an obsolete session token, without touching the live unit.
        rejects=[]
        for case in ['manifest','identity','deadline','stale_token']:
            probe=open_readonly_stream(config,package,output,deadline)
            body={'lease':copy.deepcopy(lease),'manifest_sha256':mh,'source_checker_hashes':checkers,'previous_tokens':[proxy.token],'next_token':uuid.uuid4().hex}
            if case=='manifest':body['manifest_sha256']='0'*64
            elif case=='identity':body['lease']['identity']['invocation_id']='0'*32
            elif case=='deadline':body['lease']['deadline_unix']+=1
            else:body['previous_tokens']=[initial]
            try:probe.request('attach_live',body)
            except RuntimeError:rejects.append(case)
            else:raise ValueError('Invalid attachment accepted: '+case)
            finally:probe.close()
        assert len(rejects)==4 and proxy.request('status')['identity']==lease['identity']
        atomic_json(output/'progress.json',{'at':utcnow(),'stage':'checking_actual180second_disconnect_grace','reconnects_passed':3,'invalid_attachment_rejections':rejects})
        grace_start=time.time()
        # Leave the SSH process alive to observe actual remote EOF finalization.
        # No fourth reconnect or service stop request is sent in this case.
        proxy.stream.process.stdin.close()
    except BaseException as exc:error=type(exc).__name__+': '+str(exc)
    finally:
        params={'lease':lease,'wait_for_grace':error is None,'deadline':min(deadline-10,time.time()+215)}
        finish='P='+repr(params)+r'''
import json,sys,time,os
from pathlib import Path
j=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/P['lease']['run_id'];assert j.resolve()==j and j.stat().st_uid==os.getuid()==1005
sys.path.insert(0,str(j/'control'));from ptcg_lab import systemd_job,terminal_journal
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(P['lease']['unit'])
assert systemd_job.identity(props,boot)==P['lease']['identity']
while P['wait_for_grace'] and not systemd_job.terminal(props) and time.time()<P['deadline']:
 time.sleep(1);props=systemd_job.inspect_service(P['lease']['unit'])
 if props.get('LoadState')!='not-found':assert systemd_job.identity(props,boot)==P['lease']['identity']
required_cleanup=not systemd_job.terminal(props)
if required_cleanup:props=systemd_job.stop_verified(P['lease']['identity'])
assert systemd_job.terminal(props) and not props.get('ControlGroup')
collected={}
if props.get('LoadState')=='not-found':
 events=terminal_journal.read_journal(P['lease']['identity']);proof=terminal_journal.journal_terminal(events,P['lease']['identity'],1005,time.time())
 collected={'terminal_proof_kind':'exact_invocation_systemd_journal','terminal_journal':events,'journal_terminal_proof':proof}
print(json.dumps({'identity':P['lease']['identity'],'service_properties':props,'host_boot_id':boot,'server_unix':time.time(),
 'cleanup_stop_required':required_cleanup,'worker_proof':json.loads((j/'CPU-fixture.json').read_text()),**collected}))
'''
        x=subprocess.run(ssh_command(config),input=finish,text=True,capture_output=True,timeout=230)
        if x.returncode:raise RuntimeError('Exact CPU fixture terminal reconciliation required: '+x.stderr[-1500:])
        terminal=json.loads(x.stdout);receipt=dict(lease,at=utcnow(),**{k:terminal[k] for k in ('service_properties','host_boot_id','server_unix')})
        for key in ('terminal_proof_kind','terminal_journal','journal_terminal_proof'):
            if key in terminal:receipt[key]=terminal[key]
        atomic_json(output/'remote-terminal.json',receipt);lease.update(terminal_receipt_path=(output/'remote-terminal.json').relative_to(root).as_posix(),terminal_receipt_sha256=sha256(output/'remote-terminal.json'));atomic_json(output/'remote-job.json',lease)
        atomic_json(output/'CPU-fixture-terminal.json',terminal)
        for channel in streams:
            try:channel.close()
            except OSError:pass
    if error:raise RuntimeError(error)
    elapsed=terminal['server_unix']-grace_start
    if terminal['cleanup_stop_required'] or not 175<=elapsed<=210:raise ValueError('Actual finite disconnect grace not demonstrated')
    if terminal['worker_proof']['CUDA_VISIBLE_DEVICES']!='' or terminal['worker_proof']['new_scientific_decisions']!=0:raise ValueError('CPU-only zero-science case differs')
    atomic_json(output/'metrics.json',{'at':utcnow(),'complete':True,'engineering_only':True,'CPU_only':True,'new_scientific_decisions':0,'optimizer_steps_executed':0,
        'real_SSH_chunk_response_loss_recovered':True,'real_SSH_ACK_response_loss_replayed_exactly':True,'real_SSH_attachment_response_loss_recovered':True,
        'same_kernel_invocation_all_reattachments':True,'bounded_reconnects':3,'invalid_attachments_rejected':rejects,
        'actual_disconnect_grace_seconds':elapsed,'actual_disconnect_grace_stopped_owned_service':True,'original_hard_deadline_unchanged':True,
        'complete_original_byte_ACK_verified':True,'storage_difference':config['storage_difference'],'revision_authority':REVISION,
        'latest_scientific_state_unchanged':config['source_run_id'],'pending_latest_GPU_restore_inline':True})
