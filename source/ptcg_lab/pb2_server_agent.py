"""Versioned short training/check endpoint; only owned job files and services."""
import base64
import hashlib
import json
import lzma
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import zlib

SOURCE_ENVELOPE_MAX=2*1024**2
MANIFEST_ENVELOPE_MAX=4*1024**2
PB2_AUTH={'path':'research/autonomy/authorizations/PB2-coverage-and-automatic-budget-20261111.json',
          'sha256':'aaef094ad9c3e3a554bb966c80b197beec8988b319c0f2cdc69756a0d9b27997'}
PB2_PHASE_HARD_BYTES=304*2**30
AC1_AUTH={'path':'research/autonomy/authorizations/AC1-A-coverage-20261122.json',
          'sha256':'7cc3f46a6c22d978e9bca0a77d34dfb1b2c5809ce75df09960792d1f60abb42a'}
DM2_AUTH={'path':'research/autonomy/authorizations/DM2-D1-top10-ppo-20261210.json',
          'sha256':'dd54ea05f9b0bc944667d0aece76ee36509611f37c10c25d639d0a50b9f36d7e'}
DM2_DECK='888f4a92d8942b18a7d601f4cd587caf312f3a9771eda925da575fc97ad17489'
DM2_BUNDLE='agents/learned/dm2-D1-bundle'
DM2_TARGET=98346
DM3_AUTH={'path':'research/autonomy/authorizations/DM3-top100-bc-and-league-ppo-20261210.json',
          'sha256':'c82ae856887e5b49954662937c9efe26d0e099f70e10b074d6c6e4792b24b939'}
DM3_BC_BUNDLE='agents/learned/pb2-shared-support-v1'
DM3_BC_MODEL='719132b13c568557f4df032b1a0d3349b6cf95d07228c67621de0ac888cdbcf0'
DM3_PPO_BUNDLE='agents/learned/dm2-D1-top10-ppo-endpoint'
DM3_PPO_MODEL='ac8b2d6b5d238cc5f53c757d217d505e42fdba98160142889efd6d326c3feda2'
DM3_TARGET=163925
MEASURED_STORAGE_AUTHORITIES=(AC1_AUTH,DM2_AUTH,DM3_AUTH)


def phase_capacity(scope):
    capacity=scope.get('AC1_capacity')
    if scope.get('authorization') not in MEASURED_STORAGE_AUTHORITIES:
        if capacity is not None:
            raise ValueError('AC1 capacity is specific to its own run')
        return PB2_PHASE_HARD_BYTES
    if not isinstance(capacity,dict) or set(capacity)!={'observed_bytes','physical_free_bytes','hard_max_bytes','receipt_sha256'}:
        raise ValueError('AC1 requires a measured capacity receipt')
    used,free,maximum=(capacity[k] for k in ('observed_bytes','physical_free_bytes','hard_max_bytes'))
    if (any(type(n) is not int for n in (used,free,maximum))
            or not PB2_PHASE_HARD_BYTES <= used < maximum <= used+min(32*2**30,free-20*2**30)
            or not re.fullmatch('[0-9a-f]{64}',capacity['receipt_sha256'])):
        raise ValueError('AC1 bounded capacity or physical reserve differs')
    return maximum


def clock_status_without_capacity(agent):
    import json
    import os
    import time
    from pathlib import Path
    from ptcg_lab.pb2_server_agent import validate_PB2_preview_scope
    from ptcg_lab.systemd_job import identity, terminal
    from ptcg_lab.pb2_live_clock import read_live_record, ClockNotReady

    ticket=agent.ticket
    validate_PB2_preview_scope(ticket['TR13_runtime_scope'],ticket['mode'],ticket['new_diagnostic_identity'])
    if not agent.started or not agent.handle:
        raise ValueError('A clock read cannot initialize or start a job')
    job=Path(agent.job)
    if job.is_symlink() or job.resolve()!=job or ticket['job_directory']!=str(job):
        raise ValueError('Clock job binding changed')
    if hasattr(os,'getuid') and job.stat().st_uid!=os.getuid():
        raise ValueError('Clock job ownership changed')
    def observe():
        props=agent.systemd.inspect_service(ticket['unit'])
        boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        if identity(props,boot)!=agent.handle:
            raise ValueError('Clock service invocation changed')
        return {'identity':agent.handle,'host_boot_id':boot,'server_unix':time.time(),
                'service_properties':props,'terminal':terminal(props)}
    observed=observe()
    record=None
    if not observed['terminal']:
        try:
            record=read_live_record(job,ticket['run_id'],ticket['lease_epoch'])
        except ClockNotReady:
            pass
        except (FileNotFoundError,ProcessLookupError):
            observed=observe()
            if not observed['terminal'] or observed['service_properties'].get('ControlGroup'):
                raise ValueError('Vanished clock producer lacks same-invocation empty terminal proof')
    if observed['terminal']:
        if observed['service_properties'].get('ControlGroup'):
            raise ValueError('Terminal clock read requires an empty owned service')
        path=job/'active-clock-server.json'
        if path.exists():
            if path.is_symlink() or path.stat().st_size>16384:
                raise ValueError('Final clock record exceeds its original fixed bound')
            record=json.loads(path.read_text())
    if record is not None:
        if (record.get('run_id'),record.get('lease_epoch'))!=(ticket['run_id'],ticket['lease_epoch']):
            raise ValueError('Foreign clock record')
        observed['active-clock-server.json']=record
    return observed


def terminal_status_after_clock_exit(observed,refresh):
    """A producer may exit between systemd inspection and opening its memfd."""
    from ptcg_lab.systemd_job import identity,terminal
    latest=refresh()
    before=identity(observed['service_properties'],observed['host_boot_id'])
    after=identity(latest['service_properties'],latest['host_boot_id'])
    if (before!=after or not terminal(latest['service_properties'])
            or latest['service_properties'].get('ControlGroup')):
        raise ValueError('Missing live clock producer has no exact terminal empty-service proof')
    return latest


def validate_PB2_preview_scope(scope,mode,identity):
    # This endpoint is bootstrapped before the reviewed package is delivered.
    # Keep this stdlib-only preview bound identical to pb2_scope.validate_remote;
    # the delivered scope validates again before a service can start.
    if mode!='derived_scientific' or identity!='PB2' or scope.get('authorization') not in (PB2_AUTH,*MEASURED_STORAGE_AUTHORITIES):
        raise ValueError('PB2 preview authority differs')
    role=scope.get('learning_role');engineering=scope.get('engineering_only');target=scope.get('absolute_unique_target')
    if role not in ('BC','OPPONENT_BC','C','D') or type(engineering) is not bool or type(target) is not int or (target!=0 if role in ('BC','OPPONENT_BC') else target<=0):
        raise ValueError('PB2 preview learning role/endpoint differs')
    if scope['authorization']==AC1_AUTH and (role,scope.get('arm'),engineering,target)!=('D','D',False,65578):
        raise ValueError('AC1 is a fixed native continuation of original A')
    if scope['authorization']==DM2_AUTH and (
            (role,scope.get('arm'),target)!=('D','D',DM2_TARGET)
            or scope.get('DM2_own_deck_bindings')!={'D':DM2_DECK}
            or scope.get('DM2_bundle_path')!=DM2_BUNDLE):
        raise ValueError('DM2 is a fixed D1 exact-deck continuation of original D')
    if scope['authorization']==DM3_AUTH:
        own=scope.get('DM3_own_deck_bindings')
        bundle=scope.get('DM3_bundle_path')
        model=scope.get('DM3_parent_model_sha256')
        identity_tuple=(role,scope.get('arm'),target,bundle,model)
        if identity_tuple==('D','D',DM3_TARGET,DM3_PPO_BUNDLE,DM3_PPO_MODEL):
            if own!={'D':DM2_DECK}:
                raise ValueError('DM3 PPO requires the original exact DM2 D1 deck')
        elif (identity_tuple!=('OPPONENT_BC','OPPONENT_BC',0,DM3_BC_BUNDLE,DM3_BC_MODEL) or engineering
              or not isinstance(own,dict) or set(own)!={'OPPONENT_BC'}
              or not re.fullmatch('[0-9a-f]{64}',own['OPPONENT_BC'])):
            raise ValueError('DM3 BC requires the exact TR17-B public model and separate zero PPO credit')
    phase_capacity(scope)
    if (scope.get('CPU_quota_cores')!=4 or scope.get('memory_max_bytes')!=48*2**30
            or scope.get('maximum_reliable_commit_gap_seconds')!=800 or scope.get('commit_reserve_seconds')!=60
            or scope.get('total_new_server_growth_ceiling_bytes')!=32*2**30):
        raise ValueError('PB2 preview resource/checkpoint protection differs')
    growth=scope.get('reserved_future_growth_bytes');limit=scope.get('execution_limit_seconds')
    if type(growth) is not int or not 0<growth<=(2 if engineering else 4)*2**30:
        raise ValueError('PB2 preview growth exceeds its measured envelope')
    if not re.fullmatch('[0-9a-f]{64}',scope.get('frozen_input_manifest_sha256','')):
        raise ValueError('PB2 preview input binding missing')
    if type(limit) not in (int,float) or not math.isfinite(limit) or not 0<limit<=(3000 if engineering else 28800):
        raise ValueError('PB2 preview execution window differs')
    return limit

def runtime_checker_hashes(manifest):
    """The complete admitted PB2 source map, not an arbitrary guard subset."""
    raw=base64.b64decode(manifest['framework_v3_manifest_base64'],validate=True)
    if hashlib.sha256(raw).hexdigest()!=manifest['framework_v3_manifest_sha256']:
        raise ValueError('Native source-map binding changed')
    return json.loads(raw)['runtime_sources']

def pack_initialization(p):
    """Lossless metadata encoding only; individual source SHA checks stay intact."""
    if 'files_zlib' in p or not isinstance(p.get('files'),dict):raise ValueError('Ambiguous initialization files')
    raw=json.dumps(p['files'],sort_keys=True,separators=(',',':')).encode()
    if not 0<len(raw)<=SOURCE_ENVELOPE_MAX:raise ValueError('Initialization source envelope exceeded')
    value=dict(p);value.pop('files')
    value['files_zlib']={'schema':1,'raw_bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                         'base64':base64.b64encode(zlib.compress(raw,1)).decode()}
    if 'manifest_xz' in value or 'manifest_zlib' in value:
        raise ValueError('Ambiguous initialization manifest')
    manifest=base64.b64decode(value.pop('manifest_base64'),validate=True)
    if (not 0<len(manifest)<=MANIFEST_ENVELOPE_MAX
            or hashlib.sha256(manifest).hexdigest()!=value['manifest_sha256']):
        raise ValueError('Initialization manifest exceeds its exact-byte envelope')
    value['manifest_xz']={'schema':2,'raw_bytes':len(manifest),'sha256':value['manifest_sha256'],
                          'base64':base64.b64encode(lzma.compress(manifest,preset=6)).decode()}
    return value

def unpack_initialization(p):
    if 'manifest_xz' in p:
        if 'manifest_base64' in p:raise ValueError('Ambiguous initialization manifest')
        row=p['manifest_xz']
        if (not isinstance(row,dict) or set(row)!={'schema','raw_bytes','sha256','base64'} or row['schema']!=2
                or type(row['raw_bytes']) is not int or not 0<row['raw_bytes']<=MANIFEST_ENVELOPE_MAX
                or not isinstance(row['base64'],str) or len(row['base64'])>MANIFEST_ENVELOPE_MAX):
            raise ValueError('Initialization manifest codec/envelope differs')
        decoder=lzma.LZMADecompressor(memlimit=64*1024**2)
        raw=decoder.decompress(base64.b64decode(row['base64'],validate=True),max_length=MANIFEST_ENVELOPE_MAX+1)
        if (len(raw)!=row['raw_bytes'] or len(raw)>MANIFEST_ENVELOPE_MAX or not decoder.eof
                or decoder.unused_data or hashlib.sha256(raw).hexdigest()!=row['sha256']
                or row['sha256']!=p['manifest_sha256']):
            raise ValueError('Initialization manifest original bytes differ')
        p=dict(p);p.pop('manifest_xz');p['manifest_base64']=base64.b64encode(raw).decode()
    if 'files_zlib' not in p:return p
    if 'files' in p:raise ValueError('Ambiguous initialization files')
    row=p['files_zlib']
    if not isinstance(row,dict) or set(row)!={'schema','raw_bytes','sha256','base64'} or row['schema']!=1:
        raise ValueError('Initialization source codec differs')
    if type(row['raw_bytes']) is not int or not 0<row['raw_bytes']<=SOURCE_ENVELOPE_MAX:
        raise ValueError('Initialization decoded source bound exceeded')
    if not isinstance(row['base64'],str) or len(row['base64'])>SOURCE_ENVELOPE_MAX:
        raise ValueError('Initialization encoded source bound exceeded')
    packed=base64.b64decode(row['base64'],validate=True);decoder=zlib.decompressobj()
    raw=decoder.decompress(packed,SOURCE_ENVELOPE_MAX+1)
    if (len(raw)!=row['raw_bytes'] or len(raw)>SOURCE_ENVELOPE_MAX or not decoder.eof
            or decoder.unused_data or decoder.unconsumed_tail or hashlib.sha256(raw).hexdigest()!=row['sha256']):
        raise ValueError('Initialization original source bytes differ')
    files=json.loads(raw)
    if not isinstance(files,dict):raise ValueError('Initialization source map differs')
    value=dict(p);value.pop('files_zlib');value['files']=files;return value


def validate_blob(item):
    if (item['file']!=item['sha256']+'.blob' or not re.fullmatch('[0-9a-f]{64}',item['sha256'])
            or type(item['bytes']) is not int or not 0<=item['bytes']<128*2**20
            or item['bytes']==0 and item['sha256']!=hashlib.sha256(b'').hexdigest()):
        raise ValueError('Invalid input blob')


def choose_idle_gpu(rows,apps):
    parsed={}
    for line in rows:
        row=[x.strip() for x in line.split(',')]
        if len(row)!=4:raise ValueError('Malformed GPU observation')
        index=int(row[0])
        if index in (4,5,6,7) and int(row[2])<=64 and int(row[3])<=1 and row[1] not in apps:
            if not re.fullmatch(r'GPU-[0-9a-f-]{36}',row[1]):raise ValueError('GPU UUID differs')
            parsed[index]=row
    return next((parsed[i] for i in [6,7,4,5] if i in parsed),None)


def trial_seconds_maximum(mode, authorized_numeric=False, authorized_training=False, authorized_TR12=False):
    if authorized_TR12:
        if mode!='derived_scientific' or authorized_numeric or authorized_training:raise ValueError('TR12 runtime cannot borrow another scope')
        return 28800
    if authorized_training:
        if mode!='derived_scientific' or authorized_numeric:raise ValueError('Extended scientific window cannot change another role')
        return 30000
    if authorized_numeric:
        if mode!='gpu_existing_restore':raise ValueError('Authorized numerical window cannot change another role')
        return 600
    return 7200 if mode in ('fresh_scientific','derived_scientific') else 300 if mode=='gpu_existing_restore' else 1200 if mode=='compact_cpu_existing' else 900 if mode in ('journal_io_check','cpu_sampler_check') else 3600 if mode in ('compact_cpu_restore','scientific_continue') else 1800


def derived_capacity_reserve(manifest):
    reserve=manifest.get('reserved_future_bytes',0)
    if manifest.get('new_diagnostic_identity')=='PB2':
        scope=manifest.get('TR13_runtime_scope',{})
        validate_PB2_preview_scope(scope,manifest.get('mode'),manifest['new_diagnostic_identity'])
        if reserve!=scope['reserved_future_growth_bytes']:raise ValueError('PB2 forecast differs')
    elif manifest.get('new_diagnostic_identity')=='TR15':
        authority={'path':'research/autonomy/authorizations/TR15-selfplay-v3-100000-20261101.json',
                   'sha256':'b1ea7ea33285743ff27c4e499a9c36e869047fb15106b5b7661ca305683a5e47'}
        engineering=manifest.get('TR15_native_acceptance') is True
        if manifest.get('TR13_runtime_scope',{}).get('authorization')!=authority or manifest.get('engineering_only') is not engineering:
            raise ValueError('TR15 reservation role/authority differs')
        if reserve!=(2 if engineering else 16)*2**30:raise ValueError('TR15 explicit forecast reservation differs')
    elif not 512*2**20<=reserve<=1024*2**20:raise ValueError('Derived training capacity forecast differs')
    return reserve


def make_agent(space):
    root=space['ROOT'];write_path=space['write_path'];atomic=space['atomic'];digest=space['digest']
    class TrialAgent(space['Agent']):
        def DM3_stage_lock(self):
            import fcntl
            lock=write_path(self.job/'DM3-input-transport.lock').open('a')
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError:
                lock.close()
                raise
            self.DM3_input_lock=lock

        def DM3_unstarted(self,job,ticket):
            if any((job/name).exists() for name in ('identity.json','DM3-service-start-intent.json',
                    'gpu-start-probe.json','progress.json','checkpoint.pt','recovery-v2.json')):
                raise ValueError('DM3 input attachment cannot touch a previously started service')
            if not re.fullmatch(r'ptcg-hybrid-trial-[0-9a-f]{6}-[0-9]+\.service',ticket['unit']):
                raise ValueError('DM3 staged unit name differs')
            result=subprocess.run(['systemctl','--user','show',ticket['unit'],'--no-pager','-p',
                'LoadState,MainPID,ControlGroup,InvocationID'],capture_output=True,text=True,timeout=10)
            props=dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
            if (props.get('LoadState')!='not-found' or props.get('ControlGroup')
                    or props.get('MainPID')!='0' or props.get('InvocationID','').strip('0')):
                raise ValueError('DM3 input staging has a service identity')

        def DM3_seed_inputs(self,spec):
            if not isinstance(spec,dict) or set(spec)!={'run_id','manifest_sha256','rows'}:
                raise ValueError('DM3 input seed receipt fields differ')
            if not re.fullmatch(r'[A-Za-z0-9_-]{12,100}',spec['run_id']) or spec['run_id']==self.job.name:
                raise ValueError('DM3 seed is not an earlier owned staged input directory')
            prior=write_path(root/'jobs'/spec['run_id'])
            if prior.resolve()!=prior or prior.is_symlink() or prior.stat().st_uid!=os.getuid():
                raise ValueError('DM3 input seed owner differs')
            raw=write_path(prior/'training-manifest.raw.json')
            old_manifest=json.loads(raw.read_text());old_ticket=json.loads((prior/'ticket.json').read_text())
            if (digest(raw)!=spec['manifest_sha256'] or old_ticket['manifest_sha256']!=spec['manifest_sha256']
                    or old_ticket['run_id']!=spec['run_id'] or old_ticket['project_id']!=self.ticket['project_id']
                    or old_manifest['TR13_runtime_scope']['authorization']!=DM3_AUTH
                    or old_manifest['files']!=self.manifest['files']):
                raise ValueError('DM3 earlier staged source does not bind this same exact input set')
            self.DM3_unstarted(prior,old_ticket)
            if len(spec['rows'])>len(self.manifest['files']):
                raise ValueError('DM3 earlier staged source has duplicate or surplus input rows')
            import shutil
            seen=set()
            for row in spec['rows']:
                index=row['index'];item=self.manifest['files'][index]
                if type(index) is not int or index<0 or index in seen or type(row['complete']) is not bool:
                    raise ValueError('DM3 seed input row identity differs')
                seen.add(index)
                name=item['file']+('' if row['complete'] else '.partial')
                source=write_path(prior/'stage'/name);target=write_path(self.job/'stage'/name)
                if (source.is_symlink() or source.stat().st_uid!=os.getuid()
                        or not 0<row['bytes']<=item['bytes'] or source.stat().st_size!=row['bytes']
                        or digest(source)!=row['sha256']
                        or row['complete'] and (row['sha256']!=item['sha256'] or row['bytes']!=item['bytes'])):
                    raise ValueError('DM3 prior staged bytes changed after the reconciliation')
                if row['complete']:
                    os.link(source,target)
                else:
                    with source.open('rb') as copied,target.open('xb') as written:
                        shutil.copyfileobj(copied,written,1024**2);written.flush();os.fsync(written.fileno())
                    if digest(target)!=row['sha256']:
                        raise ValueError('DM3 staged prefix copy failed the original hash')
            atomic(self.job/'DM3-input-seed-receipt.json',spec)

        def DM3_attach_staging(self,p):
            if self.job is not None or self.clock_checked_at is None or time.time()-self.clock_checked_at>60:
                raise ValueError('DM3 staged reattachment requires a fresh independently clocked connection')
            run=p['run_id']
            if not re.fullmatch(r'[A-Za-z0-9_-]{12,100}',run):
                raise ValueError('DM3 staged reattachment run ID differs')
            job=write_path(root/'jobs'/run)
            if job.resolve()!=job or job.is_symlink() or job.stat().st_uid!=os.getuid():
                raise ValueError('DM3 staged reattachment ownership differs')
            ticket=json.loads((job/'ticket.json').read_text())
            raw=write_path(job/'training-manifest.raw.json')
            manifest=json.loads(raw.read_text())
            scope=manifest['TR13_runtime_scope']
            validate_PB2_preview_scope(scope,manifest['mode'],manifest['new_diagnostic_identity'])
            if (scope['authorization']!=DM3_AUTH or ticket['TR13_runtime_scope']!=scope
                    or ticket['manifest_sha256']!=p['manifest_sha256'] or digest(raw)!=p['manifest_sha256']
                    or (ticket['run_id'],ticket['lease_epoch'],ticket['unit'])!=(run,p['lease_epoch'],p['unit'])
                    or not re.fullmatch('[0-9a-f]{32}',p['stage_nonce'])
                    or ticket['DM3_stage_nonce']!=p['stage_nonce']
                    or not 20<ticket['deadline_unix']-time.time()<=86400):
                raise ValueError('DM3 staged nonce, deadline or immutable ticket differs')
            self.job=job
            self.DM3_stage_lock()
            sys.path.insert(0,str(job/'control'))
            from ptcg_lab import systemd_job
            from ptcg_lab.server_workspace import admit_pb2
            self.DM3_unstarted(job,ticket)
            self.ticket=ticket;self.manifest=manifest;self.systemd=systemd_job
            self.admit=lambda path,growth:admit_pb2(path,growth,scope)
            self.reserved_future=derived_capacity_reserve(manifest)
            self.clock_wait_started=None;self.clock_wait_seconds=0.
            signal.alarm(max(1,int(ticket['deadline_unix']-time.time())))
            return {'attached_unstarted_staging':True,'same_run_id':run,'lease_epoch':ticket['lease_epoch']}

        def close(self):
            if not self.started and hasattr(self,'DM3_input_lock'):
                try:
                    return super().close()
                finally:
                    self.DM3_input_lock.close()
            # Explicit close preserves the existing immediate owned-stop path.
            # Unexpected EOF earns only a finite reattachment grace, charged as
            # execution. Independent service hard limits/resource guards stay on.
            eligible=(self.started and self.handle and not getattr(self,'explicit_close',False)
                      and self.manifest.get('PB2_transport_reconnect') is not None)
            if eligible:
                from ptcg_lab.pb2_transport import admitted,SPEC
                if not admitted(self.manifest):return super().close()
                from ptcg_lab.pb2_finite_BC import admitted as finish_current_BC
                if finish_current_BC(self.manifest):
                    atomic(self.job/'receiver-disconnected-finite-BC.json',
                        {'run_id':self.ticket['run_id'],'lease_epoch':self.ticket['lease_epoch'],
                         'identity':self.handle,'at_unix':time.time(),
                         'action':'Finish only this already-admitted finite BC job; no new service or ticket',
                         'independent_service_time_resource_storage_and_checkpoint_limits_unchanged':True})
                    return
                end=min(time.monotonic()+SPEC['disconnect_grace_seconds'],
                        time.monotonic()+max(0,self.ticket['deadline_unix']-time.time()-10))
                marker=write_path(self.job/'transport-attachment.json')
                while time.monotonic()<end:
                    row=json.loads(marker.read_text())
                    if (row['identity']!=self.handle or row['run_id']!=self.ticket['run_id']
                            or row['epoch']!=self.ticket['lease_epoch']):raise ValueError('Disconnect attachment identity differs')
                    if row['token']!=self.connection_nonce:return
                    if self.systemd.terminal(self.systemd.inspect_service(self.ticket['unit'])):return
                    time.sleep(1)
            return super().close()
        def initialize(self,p):
            if self.job is not None:raise RuntimeError('Already prepared')
            if self.clock_checked_at is None or time.time()-self.clock_checked_at>60:raise ValueError('Clock handshake required')
            marker=root/'.ptcg-owner.json'
            if (root.is_symlink() or root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077
                    or marker.is_symlink() or marker.stat().st_uid!=os.getuid()
                    or json.loads(marker.read_text())!={'project_id':p['project_id'],'uid':os.getuid(),'root':str(root)}):
                raise ValueError('Project ownership differs')
            if not re.fullmatch(r'[A-Za-z0-9_-]{12,100}',p['run_id']):raise ValueError('Invalid run ID')
            if p['mode'] not in ('basic_cpu_check','short_gpu_trial','compact_cpu_restore','compact_cpu_existing','gpu_existing_restore','live_archive_check','scientific_continue','fresh_scientific','derived_scientific','journal_io_check','cpu_sampler_check'):raise ValueError('Unknown trial role')
            authorized_numeric=p.get('prepared_numeric_window_seconds')==600
            authorized_training=p.get('TR11_authorized_training_seconds')==30000
            authorized_TR12=p.get('TR12_authorized_training_seconds')==28800
            authorized_TR13=p.get('TR13_authorized_training_seconds')
            if authorized_TR13:
                preview_raw=base64.b64decode(p['manifest_base64'],validate=True)
                if hashlib.sha256(preview_raw).hexdigest()!=p['manifest_sha256']:raise ValueError('TR13 manifest changed')
                preview=json.loads(preview_raw);scope=preview.get('TR13_runtime_scope',{})
                authority={'path':'research/autonomy/authorizations/TR13-volume-100000-20261030.json',
                           'sha256':'66f917024fafd9771fce733878620c6a45c8d4b7abb6cb04435ac67ccc8fe601'}
                stage='TR13';target=206935
                if preview.get('new_diagnostic_identity')=='TR14':
                    stage='TR14';target=306957
                    authority={'path':'research/autonomy/authorizations/TR14-volume-100000-local200-20261031.json',
                               'sha256':'b944ae19f40e22a0261268c3df37e60bff14f03e5bf002b70c826ccbc8b0a4f9'}
                if preview.get('new_diagnostic_identity')=='TR15':
                    stage='TR15';target=407037
                    authority={'path':'research/autonomy/authorizations/TR15-selfplay-v3-100000-20261101.json',
                               'sha256':'b1ea7ea33285743ff27c4e499a9c36e869047fb15106b5b7661ca305683a5e47'}
                if preview.get('new_diagnostic_identity')=='PB2':
                    stage='PB2';target=scope.get('absolute_unique_target');authority=scope.get('authorization')
                    validate_PB2_preview_scope(scope,p['mode'],stage)
                if (p['mode']!='derived_scientific' or preview.get('new_diagnostic_identity')!=stage
                        or scope.get('authorization')!=authority or scope.get('absolute_unique_target')!=target
                        or scope.get('execution_limit_seconds')!=authorized_TR13
                        or not 100<authorized_TR13<=(5400 if preview.get('engineering_only') else 28800)
                        or scope.get('CPU_quota_cores')!=4 or scope.get('memory_max_bytes')!=48*2**30
                        or preview['training_config']['target_decisions']!=target):
                    raise ValueError('TR13 forward runtime scope differs')
            TR12_acceptance=False
            if authorized_TR12:
                preview_raw=base64.b64decode(p['manifest_base64'],validate=True)
                if hashlib.sha256(preview_raw).hexdigest()!=p['manifest_sha256']:raise ValueError('TR12 runtime manifest changed')
                preview=json.loads(preview_raw);scope=preview.get('TR12_runtime_scope',{})
                TR12_acceptance=preview.get('parent_acceptance_only') is True
                if (p['mode']!='derived_scientific' or preview.get('new_diagnostic_identity')!='TR12'
                        or preview.get('engineering_only') is not TR12_acceptance or scope.get('seconds_max')!=28800
                        or scope.get('authorization_sha256')!='971709f6510a8c83527dd42175a9459e12861c00544f489067765dc6d2412ff4'
                        or scope.get('CPU_quota_cores')!=3 or preview['server_resource_profile']['cpu_quota_cores']!=3
                        or preview['training_config']['target_decisions']!=369941):
                    raise ValueError('Only exact TR12 full-state segment scope is admitted')
            if authorized_training:
                raw_preview=base64.b64decode(p['manifest_base64'],validate=True)
                if hashlib.sha256(raw_preview).hexdigest()!=p['manifest_sha256']:raise ValueError('TR11 runtime manifest changed')
                preview=json.loads(raw_preview);scope=preview.get('TR11_runtime_scope',{})
                if (p['mode']!='derived_scientific' or preview.get('new_diagnostic_identity')!='TR11'
                        or preview.get('engineering_only') is not False or scope.get('seconds_max')!=30000
                        or scope.get('CPU_quota_cores')!=3 or preview['server_resource_profile']['cpu_quota_cores']!=3
                        or preview['training_config']['target_decisions']!=49166
                        or not re.fullmatch('[0-9a-f]{64}',scope.get('authorization_sha256',''))):
                    raise ValueError('Only exact forward TR11 runtime/resource allowance is admitted')
            if authorized_numeric:
                preview_raw=base64.b64decode(p['manifest_base64'],validate=True)
                if hashlib.sha256(preview_raw).hexdigest()!=p['manifest_sha256']:raise ValueError('Authorized window manifest changed')
                preview=json.loads(preview_raw);scope=preview.get('authorized_numeric_window',{})
                if (not preview.get('prepared_parent_verify') or not preview.get('engineering_only')
                        or scope.get('seconds_max')!=600 or scope.get('maximum_new_launches')!=1
                        or not re.fullmatch('[0-9a-f]{64}',scope.get('authorization_sha256',''))):
                    raise ValueError('New numerical window has no exact scoped authorization')
            maximum=trial_seconds_maximum(p['mode'],authorized_numeric,authorized_training,authorized_TR12)
            if TR12_acceptance:maximum=1800
            if authorized_TR13:maximum=authorized_TR13
            if p['mode']=='journal_io_check':
                raw_preview=base64.b64decode(p['manifest_base64'],validate=True)
                if hashlib.sha256(raw_preview).hexdigest()!=p['manifest_sha256']:raise ValueError('Engineering preview changed')
                engineering_preview=json.loads(raw_preview);spec=engineering_preview.get('framework_v2_acceptance')
                if spec:
                    if (engineering_preview.get('framework_v2_approved') is not True
                            or engineering_preview.get('engineering_only') is not True
                            or spec.get('kind') not in ('checkpoint_difference','fixed_replay_comparison')
                            or (spec['kind']=='checkpoint_difference' and engineering_preview.get('no_training_updates') is not True)
                            or (spec['kind']=='fixed_replay_comparison' and engineering_preview.get('new_scientific_training') is not False)
                            or spec.get('write_read_MiB_per_second')!=4
                            or type(spec.get('engineering_window_seconds')) is not int or spec['engineering_window_seconds']<=100
                            or p.get('gpu_index') is not None or p.get('gpu_uuid') is not None):
                        raise ValueError('Exact controller engineering window absent')
                    maximum=spec['engineering_window_seconds']
            active_scope=preview.get('active_clock_scope') if authorized_TR12 or authorized_TR13 else None
            if active_scope:
                active_spec={'schema':1,'authorization':{'path':'research/autonomy/authorizations/TR12-shared-wait-exemption-20261028.json',
                    'sha256':'1f4a7e4c79782ec850000035588b31d29b1033564339cddc5ad17047dd8627a4'},
                    'hard_safety_window_seconds':86400,'basis':'gross_wall_minus_verified_shared_resource_wait'}
                if (active_scope.get('spec')!=active_spec or type(active_scope.get('execution_limit_seconds')) not in (int,float)
                        or not 0<active_scope['execution_limit_seconds']<=maximum
                        or active_scope.get('hard_deadline_unix')!=p['deadline_unix']
                        or not active_scope['execution_limit_seconds']<=active_scope.get('hard_window_seconds',0)<=86400
                        or abs(p['deadline_unix']-active_scope['job_started_unix']-active_scope['hard_window_seconds'])>.01
                        or active_scope.get('startup_wait_seconds')!=0):
                    raise ValueError('Active-clock scope changed')
                maximum=active_scope['hard_window_seconds']
            if not 100<p['deadline_unix']-time.time()<=maximum:raise ValueError('Trial deadline outside scope')
            if globals().get('PTCG_AGENT_SHA256')!=p['agent_sha256']:raise ValueError('Endpoint source differs')
            if preview.get('new_diagnostic_identity')=='PB2':
                def logical_bytes(path):
                    total=0
                    for directory,dirs,names in os.walk(path,followlinks=False):
                        for name in names+dirs:
                            item=Path(directory)/name
                            if item.is_symlink() or item.is_file():total+=item.lstat().st_size
                    return total
                before=logical_bytes(root)+logical_bytes(Path('/srv/storage1/project_user/ptcg-hybrid-v3'))+logical_bytes(Path('/srv/storage2/project_user/ptcg-hybrid-v3'))
                import shutil
                if before+16*2**20>phase_capacity(scope) or shutil.disk_usage(root).free<20*2**30+16*2**20:
                    raise OSError('PB2 prospective phase growth exhausted before source delivery')
            self.job=write_path(root/'jobs'/p['run_id']);self.job.mkdir(mode=0o700)
            for name in ['control','control/ptcg_lab','control/ptcg_lab/public_cg','stage','requests','acks','evictions','receipts','logs']:
                write_path(self.job/name).mkdir(mode=0o700,exist_ok=True)
            hashes={}
            for name,item in p['files'].items():
                if not (name in ('training_check.py','training_worker.py') or name.startswith('ptcg_lab/') and name.endswith('.py')):
                    raise ValueError('Unreviewed control source')
                data=base64.b64decode(item['base64'],validate=True)
                if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('Control source hash differs')
                target=write_path(self.job/'control'/name);target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                with target.open('xb') as output:output.write(data);output.flush();os.fsync(output.fileno())
                hashes[name]=item['sha256']
            raw=base64.b64decode(p['manifest_base64'],validate=True)
            if hashlib.sha256(raw).hexdigest()!=p['manifest_sha256']:raise ValueError('Trial manifest changed')
            self.manifest=json.loads(raw)
            if self.manifest['mode']!=p['mode']:raise ValueError('Manifest role differs')
            for item in self.manifest['files']:
                validate_blob(item)
            atomic(self.job/'training-manifest.json',self.manifest)
            # Atomic uses a pretty representation; preserve original manifest bytes too.
            with write_path(self.job/'training-manifest.raw.json').open('xb') as output:
                output.write(raw);output.flush();os.fsync(output.fileno())
            atomic(self.job/'source-hashes.json',hashes)
            sys.path.insert(0,str(self.job/'control'))
            from ptcg_lab import systemd_job
            from ptcg_lab.server_workspace import admit,admit_pb2
            self.systemd=systemd_job;self.admit=admit;self.reserved_future=512*2**20
            if self.manifest.get('new_diagnostic_identity')=='PB2':
                self.admit=lambda path,growth:admit_pb2(path,growth,self.manifest['TR13_runtime_scope'])
            if p['mode']=='gpu_existing_restore':self.reserved_future=256*2**20
            if p['mode']=='live_archive_check':self.reserved_future=192*2**20
            if p['mode']=='live_archive_check' and self.manifest.get('ack_lag_barrier_check'):
                if (self.manifest.get('reserved_future_bytes'),self.manifest.get('post_retirement_forecast_bytes'))!=(16*2**20,384*2**20) or not self.manifest.get('no_training_updates'):
                    raise ValueError('ACK barrier staged capacity scope differs')
                if p.get('gpu_index') is not None or p.get('gpu_uuid') is not None:raise ValueError('ACK barrier acceptance must hide GPU')
                self.reserved_future=16*2**20
            if p['mode']=='journal_io_check' and not self.manifest.get('framework_v2_acceptance'):
                if self.manifest.get('reserved_future_bytes')!=256*2**20 or not self.manifest.get('no_training_updates'):raise ValueError('CPU journal/IO check scope differs')
                self.reserved_future=256*2**20
            if p['mode']=='cpu_sampler_check':
                if self.manifest.get('reserved_future_bytes')!=16*2**20 or self.manifest.get('post_retirement_forecast_bytes')!=256*2**20 or not self.manifest.get('no_training_updates') or p.get('gpu_index') is not None or p.get('gpu_uuid') is not None:
                    raise ValueError('CPU sampler acceptance resource role differs')
                self.reserved_future=16*2**20
            if p['mode']=='scientific_continue':
                if self.manifest.get('reserved_future_bytes')!=16*2**20 or not 384*2**20<=self.manifest.get('post_cache_retirement_forecast_bytes',0)<=768*2**20:raise ValueError('Scientific phased capacity forecast outside reviewed scope')
                self.reserved_future=self.manifest['reserved_future_bytes']
            if p['mode']=='fresh_scientific':
                if self.manifest.get('reserved_future_bytes')!=16*2**20 or not 768*2**20<=self.manifest.get('post_retirement_forecast_bytes',0)<=1024*2**20:
                    raise ValueError('Fresh scientific phased capacity forecast differs')
                self.reserved_future=16*2**20
            if p['mode']=='derived_scientific':
                self.reserved_future=derived_capacity_reserve(self.manifest)
            if p['mode']=='compact_cpu_restore':
                capsule=self.manifest['restore_capsule']
                # The endpoint uses system Python; this validation does not import Torch.
                expanded=sum(x['raw_bytes'] for x in capsule['components'])+sum(x['raw_bytes'] for x in capsule['history']['members'])
                if expanded!=capsule['expanded_bytes'] or len(capsule['history']['members'])!=31 or capsule['expected_update_input']['decisions']!=5430:
                    raise ValueError('Full expanded original TR04 scope differs')
                expected=expanded+384*2**20
                if self.manifest.get('reserved_future_bytes')!=expected:raise ValueError('Expanded restore capacity forecast differs')
                self.reserved_future=expected
            self.admit(root,sum(x['bytes'] for x in self.manifest['files'])+self.reserved_future)
            self.ticket={'kind':'train_ppo' if p['mode'] in ('short_gpu_trial','gpu_existing_restore','scientific_continue','fresh_scientific','derived_scientific') else 'training_check',
                'project_root':str(root),'project_id':p['project_id'],'job_directory':str(self.job),
                'control_root':str(self.job/'control'),'ticket_path':str(self.job/'ticket.json'),
                'unit':p['unit'],'run_id':p['run_id'],'lease_epoch':p['lease_epoch'],
                'deadline_unix':p['deadline_unix'],'memory_max_bytes':4*2**30,'workspace_hard_max_bytes':10*2**30,
                'python_kind':'venv','cpu_quota_cores':2,'mode':p['mode'],'manifest_sha256':p['manifest_sha256'],
                'gpu_index':p.get('gpu_index'),'gpu_uuid':p.get('gpu_uuid')}
            if str(root)=='/srv/storage4/project_user/ptcg-hybrid-v3':
                from ptcg_lab.storage_profile import load
                profile=load(root)
                if profile is None:raise ValueError('Authorized HDD2 storage profile required')
                self.ticket.update(storage_profile=profile,workspace_hard_max_bytes=profile['hard_max_bytes'])
            if self.manifest.get('new_diagnostic_identity')=='PB2':
                self.ticket['workspace_hard_max_bytes']=phase_capacity(self.manifest['TR13_runtime_scope'])
            if self.manifest.get('server_resource_profile') is not None:
                from ptcg_lab.resource_profile import limits,verify_actual_machine
                profile=self.manifest['server_resource_profile'];cpu,memory=limits(profile)
                actual=verify_actual_machine(profile)
                self.ticket.update(cpu_quota_cores=cpu,memory_max_bytes=memory,server_resource_profile=profile)
                atomic(self.job/'actual-resource-share.json',actual)
            if authorized_training:
                self.ticket.update(TR11_runtime_scope=self.manifest['TR11_runtime_scope'],new_diagnostic_identity='TR11')
            if authorized_TR12:
                self.ticket.update(TR12_runtime_scope=self.manifest['TR12_runtime_scope'],new_diagnostic_identity='TR12')
            if authorized_TR13:
                self.ticket.update(TR13_runtime_scope=self.manifest['TR13_runtime_scope'],new_diagnostic_identity=self.manifest['new_diagnostic_identity'])
                if self.manifest.get('shared_capacity'):
                    from ptcg_lab.shared_capacity import validate,AUTH
                    if self.manifest['TR13_runtime_scope'].get('resource_authorization')!=AUTH:
                        raise ValueError('TR13 capacity resource authority differs')
                    self.ticket['shared_capacity']=validate(self.manifest['shared_capacity'])
            self.clock_wait_started=None;self.clock_wait_seconds=0.
            if active_scope:self.ticket['active_clock_scope']=dict(active_scope)
            if self.manifest.get('framework_v2_acceptance'):
                spec=self.manifest['framework_v2_acceptance']
                if (p['mode']!='journal_io_check' or self.manifest.get('framework_v2_approved') is not True
                        or spec.get('engineering_only') is not True or spec.get('kind') not in ('checkpoint_difference','fixed_replay_comparison')
                        or spec.get('write_read_MiB_per_second')!=4):raise ValueError('V2 engineering role differs')
                expected=spec['expected_minimum_growth_bytes'] if spec['kind']=='fixed_replay_comparison' else 2*sum(r['bytes'] for r in spec['required_references'])+spec['full_parent_bytes']+386*2**20
                if type(spec.get('forecast_growth_bytes')) is not int or spec['forecast_growth_bytes']<expected:raise ValueError('V2 full transaction/canonical-path reserve missing')
                self.admit(root,spec['forecast_growth_bytes']);self.reserved_future=spec['forecast_growth_bytes']
                self.ticket['framework_v2_approved']=True
            if self.manifest.get('new_diagnostic_identity')=='PB2':
                from ptcg_lab.pb2_framework import admit_ticket
                admit_ticket(root,self.job,self.ticket,self.manifest)
            elif self.manifest.get('new_diagnostic_identity')=='TR15':
                from ptcg_lab.tr15_framework import admit_ticket
                admit_ticket(root,self.job,self.ticket,self.manifest)
            atomic(self.job/'ticket.json',self.ticket)
            if self.manifest.get('TR13_runtime_scope',{}).get('authorization')==DM3_AUTH and p.get('DM3_stage_nonce'):
                if not re.fullmatch('[0-9a-f]{32}',p['DM3_stage_nonce']):
                    raise ValueError('DM3 staging nonce differs')
                self.DM3_stage_lock()
                self.ticket['DM3_stage_nonce']=p['DM3_stage_nonce']
                atomic(self.job/'ticket.json',self.ticket)
                if self.manifest.get('DM3_prior_input_stage'):
                    self.DM3_seed_inputs(self.manifest['DM3_prior_input_stage'])
            signal.alarm(max(1,int(p['deadline_unix']-time.time())))
            return {'prepared':True,'root':str(root),'capacity':self.admit(root,0),
                    'host_boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
        def begin(self,index):
            if self.started or self.staged is not None:raise RuntimeError('Inputs must precede service start')
            if type(index) is not int or not 0<=index<len(self.manifest['files']):
                raise ValueError('Input index outside manifest')
            item=self.manifest['files'][index]
            path=write_path(self.job/'stage'/(item['file']+'.partial'))
            if self.ticket.get('DM3_stage_nonce'):
                committed=write_path(self.job/'stage'/item['file'])
                if committed.exists():
                    if committed.stat().st_size!=item['bytes'] or digest(committed)!=item['sha256']:
                        raise ValueError('Committed DM3 input is not byte exact')
                    return {'index':index,'offset':item['bytes'],'committed':True,'prefix_sha256':item['sha256']}
                if path.exists():
                    size=path.stat().st_size
                    if size>item['bytes']:
                        raise ValueError('DM3 partial input exceeds the exact file size')
                    self.admit(root,item['bytes']-size+self.reserved_future)
                    check=hashlib.sha256()
                    with path.open('rb') as source:
                        while block:=source.read(1024**2):check.update(block)
                    self.staged={'index':index,'path':path,'stream':path.open('ab'),'bytes':size,'hash':check}
                    return {'index':index,'offset':size,'committed':False,'prefix_sha256':check.hexdigest()}
            self.admit(root,item['bytes']+self.reserved_future)
            stream=path.open('xb')
            self.staged={'index':index,'path':path,'stream':stream,'bytes':0,'hash':hashlib.sha256()}
            return {'index':index,'offset':0}
        def start(self):
            if self.staged is not None:raise RuntimeError('Uncommitted input remains')
            for item in self.manifest['files']:
                path=write_path(self.job/'stage'/item['file'])
                if not path.is_file() or path.stat().st_size!=item['bytes']:raise ValueError('Input missing')
            if self.manifest.get('PB2_input_bundles'):
                if self.manifest.get('new_diagnostic_identity')!='PB2':raise ValueError('Input bundle is PB2-only')
                spec=self.manifest['PB2_input_bundles'];marker=self.job/'PB2-input-bundle-materialization.json'
                if not marker.exists():self.admit(root,sum(row['bytes'] for row in spec['original_files'])+self.reserved_future)
                from ptcg_lab.pb2_input_bundle import install
                install(self.job/'stage',spec,marker)
            if self.ticket['mode'] in ('short_gpu_trial','gpu_existing_restore','scientific_continue','fresh_scientific','derived_scientific'):
                rows=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout.splitlines()
                apps=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader'],capture_output=True,text=True,check=True,timeout=10).stdout
                require_idle = self.ticket.get('TR13_runtime_scope', {}).get('authorization') == DM3_AUTH
                if self.ticket['mode'] in ('fresh_scientific','derived_scientific'):
                    row=choose_idle_gpu(rows,apps)
                    if row is None and self.ticket.get('shared_capacity') and not require_idle:
                        from ptcg_lab.shared_capacity import choose_capacity_gpu
                        capacity_rows=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.used,memory.free,utilization.gpu',
                            '--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout.splitlines()
                        row=choose_capacity_gpu(capacity_rows,self.ticket['shared_capacity'])
                    if row is None:
                        if self.ticket.get('active_clock_scope') and self.clock_wait_started is None:self.clock_wait_started=time.monotonic()
                        elapsed=self.clock_wait_seconds+(time.monotonic()-self.clock_wait_started if self.clock_wait_started is not None else 0)
                        return {'waiting_for_authorized_idle_gpu':True,'no_service_started':True,'startup_wait_seconds':elapsed}
                    if self.ticket.get('active_clock_scope'):
                        if self.clock_wait_started is not None:
                            self.clock_wait_seconds+=time.monotonic()-self.clock_wait_started;self.clock_wait_started=None
                        self.ticket['active_clock_scope']['startup_wait_seconds']=self.clock_wait_seconds
                    self.ticket.update(gpu_index=int(row[0]),gpu_uuid=row[1])
                    atomic(self.job/'ticket.json',self.ticket)
                selected=[line.split(',') for line in rows if int(line.split(',')[0])==self.ticket['gpu_index']]
                if self.ticket['gpu_index'] not in (4,5,6,7) or len(selected)!=1:raise ValueError('Unauthorized GPU')
                row=[x.strip() for x in selected[0]]
                if row[1]!=self.ticket['gpu_uuid']:
                    raise RuntimeError('Selected GPU identity changed')
                idle=int(row[2])<=64 and int(row[3])<=1 and row[1] not in apps
                capacity=None
                if require_idle and not idle:
                    return {'waiting_for_authorized_idle_gpu':True,'no_service_started':True}
                if self.ticket.get('shared_capacity'):
                    from ptcg_lab.shared_capacity import host_snapshot
                    profile=self.ticket['shared_capacity'];host=host_snapshot()
                    free=int(subprocess.run(['nvidia-smi','-i',row[1],'--query-gpu=memory.free','--format=csv,noheader,nounits'],
                        capture_output=True,text=True,check=True,timeout=10).stdout.strip())
                    capacity={'GPU_free_MiB':free,**host}
                    if free<profile['GPU_minimum_budget_MiB']+profile['GPU_free_reserve_MiB'] or host['available_RAM_bytes']<profile['host_available_RAM_minimum_bytes']:
                        return {'waiting_for_authorized_idle_gpu':True,'waiting_for_measured_capacity':True,'no_service_started':True}
                elif not idle:
                    raise RuntimeError('Authorized GPU ceased to be idle; no launch')
                atomic(self.job/'gpu-start-probe.json',{'selected_row':row,'no_existing_compute_users':idle,'capacity_evidence':capacity,'at_unix':time.time(),
                    'selection_once_before_service_start':True,'authorized_indices':[4,5,6,7]})
            if self.manifest.get('PB2_transport_reconnect') is not None:
                from ptcg_lab.pb2_transport import admitted
                if not admitted(self.manifest):raise ValueError('Unadmitted disconnect recovery')
            if self.ticket.get('DM3_stage_nonce'):
                atomic(self.job/'DM3-service-start-intent.json',{'run_id':self.job.name,'at_unix':time.time()})
            result=super().start()
            if self.manifest.get('PB2_transport_reconnect') is not None:
                import secrets
                self.connection_nonce=secrets.token_hex(16)
                atomic(self.job/'transport-attachment.json',{'run_id':self.ticket['run_id'],'epoch':self.ticket['lease_epoch'],
                    'identity':self.handle,'token':self.connection_nonce,'previous_token':None})
                result['transport_connection_token']=self.connection_nonce
            if self.ticket.get('active_clock_scope'):result['startup_wait_seconds']=self.clock_wait_seconds
            return result
        def attach_live(self,p):
            if self.job is not None:raise ValueError('Endpoint already attached')
            spec=p['lease'];run=spec['run_id']
            if not re.fullmatch(r'[A-Za-z0-9_-]{12,100}',run):raise ValueError('Live run identity differs')
            job=write_path(root/'jobs'/run)
            if job.resolve()!=job or job.stat().st_uid!=os.getuid():raise ValueError('Live source ownership differs')
            if digest(job/'training-manifest.raw.json')!=p['manifest_sha256'] or json.loads((job/'identity.json').read_text())!=spec['identity']:
                raise ValueError('Live manifest/identity differs')
            ticket=json.loads((job/'ticket.json').read_text());manifest=json.loads((job/'training-manifest.raw.json').read_text())
            bound_checkers=runtime_checker_hashes(manifest)
            expected_checkers=set(bound_checkers)
            if set(p['source_checker_hashes'])!=expected_checkers:raise ValueError('Missing live checker')
            for name,wanted in p['source_checker_hashes'].items():
                if wanted!=bound_checkers[name] or digest(write_path(job/'control'/name))!=wanted:raise ValueError('Live checker differs')
            sys.path.insert(0,str(job/'control'))
            from ptcg_lab.pb2_transport import admitted
            if not admitted(manifest) or not 0<ticket['deadline_unix']-time.time()<=86400:
                raise ValueError('Live attachment finite PB2 scope differs')
            if ticket['deadline_unix']!=spec['deadline_unix'] or ticket['deadline_unix']!=manifest['active_clock_scope']['hard_deadline_unix']:
                raise ValueError('Live attachment cannot change original hard deadline')
            if (ticket['run_id'],ticket['lease_epoch'],ticket['unit'])!=(run,spec['lease_epoch'],spec['unit']):raise ValueError('Live lease differs')
            if json.loads((root/'control/lease.json').read_text())!={'run_id':run,'lease_epoch':spec['lease_epoch'],'unit':spec['unit']}:
                raise ValueError('Live lease has been superseded')
            from ptcg_lab import systemd_job
            boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(spec['unit'])
            if systemd_job.identity(props,boot)!=spec['identity']:raise ValueError('Live invocation changed')
            tokens=p['previous_tokens']
            if (not isinstance(tokens,list) or not 1<=len(tokens)<=4 or len(set(tokens))!=len(tokens)
                    or any(not isinstance(v,str) or not re.fullmatch('[0-9a-f]{32}',v) for v in [*tokens,p['next_token']])
                    or p['next_token'] in tokens):
                raise ValueError('Live attachment token differs')
            import fcntl
            with write_path(job/'transport-attachment.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                marker=write_path(job/'transport-attachment.json');row=json.loads(marker.read_text())
                if row['identity']!=spec['identity'] or (row['run_id'],row['epoch'])!=(run,spec['lease_epoch']):raise ValueError('Live session identity differs')
                if row['token'] not in tokens:
                    raise ValueError('Live session changed; no takeover')
                atomic(marker,dict(row,token=p['next_token'],previous_token=row['token']))
            from ptcg_lab.server_workspace import admit,admit_pb2
            self.job=job;self.ticket=ticket;self.manifest=manifest;self.systemd=systemd_job;self.admit=admit;self.handle=spec['identity']
            if manifest.get('new_diagnostic_identity')=='PB2':
                self.admit=lambda path,growth:admit_pb2(path,growth,manifest['TR13_runtime_scope'])
            self.started=True;self.reattached_live=True;self.connection_nonce=p['next_token']
            signal.alarm(max(1,int(ticket['deadline_unix']-time.time())))
            return {'identity':self.handle,'terminal':systemd_job.terminal(props),'transport_connection_token':self.connection_nonce}
        def clock_status(self):
            return clock_status_without_capacity(self)
        def status(self,index=None):
            result=super().status()
            for name in ['trial-metrics.json','audit.json','gpu-start-probe.json','active-clock-server.json','progress.json','resources.json']:
                path=self.job/name
                if name=='active-clock-server.json' and (self.job/'active-clock-live-source.json').exists():
                    from ptcg_lab import systemd_job
                    if not systemd_job.terminal(result['service_properties']):
                        from ptcg_lab.pb2_live_clock import read_live_record,ClockNotReady
                        try:result[name]=read_live_record(self.job,self.ticket['run_id'],self.ticket['lease_epoch'])
                        except ClockNotReady:pass
                        except (FileNotFoundError,ProcessLookupError):
                            result=terminal_status_after_clock_exit(result,super().status)
                            if path.exists():result[name]=json.loads(path.read_text())
                        continue
                if path.exists():result[name]=json.loads(path.read_text())
            return result
        def read_file(self,p):
            relative=Path(p['path'])
            if relative.is_absolute() or '..' in relative.parts:raise ValueError('Artifact read escaped this job')
            path=write_path(self.job/relative)
            if p.get('optional') is True and not path.exists():return {'exists':False}
            size=path.stat().st_size
            if not 0<=p['offset']<=size or not 0<p['count']<=256*1024:raise ValueError('Artifact read envelope')
            with path.open('rb') as stream:stream.seek(p['offset']);data=stream.read(min(p['count'],size-p['offset']))
            return {'path':p['path'],'offset':p['offset'],'size':size,'base64':base64.b64encode(data).decode(),
                    'sha256':hashlib.sha256(data).hexdigest()}
        def attach_terminal(self,p):
            if self.job is not None:raise ValueError('Endpoint already attached')
            spec=p['lease'];run=spec['run_id']
            if not re.fullmatch(r'[A-Za-z0-9_-]{12,100}',run):raise ValueError('Terminal run ID differs')
            job=write_path(root/'jobs'/run)
            if job.resolve()!=job or job.stat().st_uid!=os.getuid():raise ValueError('Terminal source ownership differs')
            if digest(job/'training-manifest.raw.json')!=p['manifest_sha256'] or json.loads((job/'identity.json').read_text())!=spec['identity']:
                raise ValueError('Terminal source manifest/identity differs')
            ticket=json.loads((job/'ticket.json').read_text())
            bound_checkers=runtime_checker_hashes(json.loads((job/'training-manifest.raw.json').read_text()))
            if set(p['source_checker_hashes'])!=set(bound_checkers):raise ValueError('Missing terminal checker')
            if (ticket['run_id'],ticket['lease_epoch'],ticket['unit'])!=(run,spec['lease_epoch'],spec['unit']):raise ValueError('Terminal source lease differs')
            for name,wanted in p['source_checker_hashes'].items():
                if wanted!=bound_checkers[name] or digest(write_path(job/'control'/name))!=wanted:raise ValueError('Terminal checker code differs')
            sys.path.insert(0,str(job/'control'))
            from ptcg_lab import systemd_job
            boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();properties=systemd_job.inspect_service(spec['unit'])
            if systemd_job.identity(properties,boot)!=spec['identity'] or not systemd_job.terminal(properties) or properties.get('ControlGroup'):
                raise ValueError('Exact source is not terminal and empty')
            if not 30<p['deadline_unix']-time.time()<=1800:raise ValueError('Terminal read/ACK window differs')
            self.job=job;self.ticket=ticket;self.manifest=json.loads((job/'training-manifest.raw.json').read_text())
            self.started=False # Never starts, stops or signals a service in this attachment.
            signal.alarm(max(1,int(p['deadline_unix']-time.time())))
            return {'attached_terminal_only':True,'identity':spec['identity'],'service_properties':properties}
        def training_archive(self,operation,p):
            if self.manifest.get('online_archive_enabled') is not True:raise ValueError('Live archive was not explicitly admitted for this job')
            from ptcg_lab.archive_outbox import ArchiveOutbox
            if self.manifest.get('TR13_runtime_scope',{}).get('authorization')==DM3_AUTH:
                outbox=getattr(self,'_dm3_archive',None)
                if outbox is None:
                    outbox=ArchiveOutbox(self.job,self.ticket['run_id'],self.ticket['lease_epoch'],
                        optimizations={'outbox_cache':True})
                    self._dm3_archive=outbox
            else:
                outbox=ArchiveOutbox(self.job,self.ticket['run_id'],self.ticket['lease_epoch'])
            if operation=='archive_pending':return outbox.pending(p.get('limit',16))
            if operation=='archive_chunk':return outbox.chunk(p['object_sequence'],p['offset'],p['count'])
            if operation=='archive_ack':return outbox.accept_ack(p['ack'])
            raise ValueError('Unknown training archive operation')
    return TrialAgent()


def main():
    os.umask(0o077);agent=None;space=None
    try:
        while True:
            line=sys.stdin.buffer.readline(2*1024**2+1)
            if not line:break
            if len(line)>2*1024**2:raise ValueError('Oversized control frame')
            p=json.loads(line);op=p['operation'];data=None
            if p.get('binary_bytes') is not None:
                if op!='chunk' or not 0<p['binary_bytes']<=4*2**20:raise ValueError('Binary frame envelope')
                data=space['exact'](sys.stdin.buffer,p['binary_bytes'])
            try:
                if agent is not None and getattr(agent,'reattached_live',False) and op not in ('status','clock_status','read_file','archive_pending','archive_chunk','archive_ack','archive_final','close'):
                    raise ValueError('Reattached channel cannot initialize/start/mutate inputs')
                if op=='load_base':
                    if agent is not None:raise RuntimeError('Base already loaded')
                    code=base64.b64decode(p['base_source'],validate=True)
                    if hashlib.sha256(code).hexdigest()!=p['base_sha256']:raise ValueError('Endpoint library changed')
                    space={'__name__':'ptcg_trial_endpoint_library'};exec(compile(code,'reviewed_endpoint_library','exec'),space)
                    if p.get('project_root'):
                        target=Path(p['project_root'])
                        if str(target)!='/srv/storage4/project_user/ptcg-hybrid-v3' or target.is_symlink() or target.resolve()!=target:
                            raise ValueError('Unapproved relocated project root')
                        marker=target/'.ptcg-storage.json'
                        if marker.is_symlink() or marker.stat().st_uid!=os.getuid() or json.loads(marker.read_text())!=p['storage_profile']:
                            raise ValueError('Relocated storage authority differs')
                        space['ROOT']=target
                    agent=make_agent(space);result={'loaded':True,'base_sha256':p['base_sha256']}
                elif op=='clock':result=agent.check_clock(p)
                elif op=='initialize':result=agent.initialize(unpack_initialization(p))
                elif op=='attach_terminal':result=agent.attach_terminal(p)
                elif op=='attach_live':result=agent.attach_live(p)
                elif op=='DM3_attach_staging':result=agent.DM3_attach_staging(p)
                elif op=='begin':result=agent.begin(p['index'])
                elif op=='chunk':result=agent.chunk(p,data)
                elif op=='commit':result=agent.commit(p['index'])
                elif op=='start':result=agent.start()
                elif op=='status':result=agent.status()
                elif op=='clock_status':result=agent.clock_status()
                elif op=='read_file':result=agent.read_file(p)
                elif op in ('archive_pending','archive_chunk','archive_ack'):result=agent.training_archive(op,p)
                elif op=='archive_final':result=agent.archive_final()
                elif op=='close':agent.explicit_close=True;result={'closing':True}
                else:raise ValueError('Unreviewed operation')
                print(json.dumps({'sequence':p['sequence'],'ok':True,'result':result}),flush=True)
                if op=='close':break
            except Exception as exc:
                print(json.dumps({'sequence':p['sequence'],'ok':False,'error':type(exc).__name__+': '+str(exc)}),flush=True)
                if isinstance(exc,ValueError) and op in ('archive_pending','archive_chunk','archive_ack'):continue
                raise
    finally:
        if agent is not None:agent.close()


if __name__=='__main__':main()
