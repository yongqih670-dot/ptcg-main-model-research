"""Finite SSH RPC for one isolated DM4 service and its retained objects."""
import base64
from pathlib import Path
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time


def main(p):
    root=Path(p['root'])
    parent=root/'jobs'/p['parent_source']['run_id']
    sys.path.insert(0,str(parent/'control'))
    from ptcg_lab import systemd_job as manager
    from ptcg_lab.server_workspace import inside, owned_root, observed_bytes
    from ptcg_lab.storage_profile import load as storage_profile
    from ptcg_lab.retained_source import resolve
    from ptcg_lab.resource_profile import verify_actual_machine
    import hashlib

    def sha(path):
        with path.open('rb') as stream:
            return hashlib.file_digest(stream,'sha256').hexdigest()

    def save(path,value):
        temp=path.with_suffix('.tmp')
        with temp.open('x',encoding='utf-8') as stream:
            json.dump(value,stream,ensure_ascii=True,allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp,path)
        fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def read(path):
        return json.loads(path.read_text(encoding='utf-8'))

    def running_jobs():
        command=['systemctl','--user','list-units','--type=service','--state=running,activating,deactivating',
                 '--plain','--no-legend','ptcg-hybrid-*']
        return subprocess.run(command,check=True,text=True,capture_output=True,timeout=12,
                              env=manager.user_manager_environment()).stdout.strip()

    os.umask(0o077)
    root=owned_root(root,p['project_id'])
    action=p['action']
    if action=='idle_probe':
        from ptcg_lab.shared_capacity import host_snapshot
        host=host_snapshot()
        gpu_command=['nvidia-smi','--query-gpu=index,uuid,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits']
        apps_command=['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader,nounits']
        gpu_lines=subprocess.run(gpu_command,text=True,capture_output=True,timeout=10,check=True).stdout.splitlines()
        app_lines=subprocess.run(apps_command,text=True,capture_output=True,timeout=10,check=True).stdout.splitlines()
        busy={line.split(',')[0].strip() for line in app_lines if ',' in line}
        eligible=[]
        for line in gpu_lines:
            index,uid,used,free,util=(v.strip() for v in line.split(','))
            if int(index) in (6,7,4,5) and uid not in busy and int(used)<=64 and int(free)>=6144 and int(util)<=1:
                eligible.append(int(index))
        running=running_jobs()
        print(json.dumps({'ready':bool(eligible) and host['logical_CPU']-host['load_average_1m']>=6
                         and host['available_RAM_bytes']>=8*2**30 and not running,'idle_authorized_GPU_indices':eligible,
                         'host':host,'owned_running_jobs':running,'at_unix':time.time()}))
        return

    def accepted_engineering():
        authority=inside(root,root/'jobs'/p['accepted_engineering_run'])
        report=read(authority/'DM4_ENGINEERING_RESULT.json')
        saved_identity=read(authority/'DM4_SERVICE_IDENTITY.json')
        service=manager.inspect_service(saved_identity['unit'])
        host_boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        if (not report['passed'] or report['BO3_per_hour']<250 or report['measured_interval_seconds']!=900
                or report['scientific_unique_credit']!=0 or not report['cold_recovery']['passed']
                or not any((authority/name).is_file() for name in ('DM4_ARCHIVE_ACK.json','DM4_RETAINED_ARCHIVE.json')) or not manager.terminal(service)
                or manager.identity(service,host_boot)!=saved_identity):
            raise ValueError('The exact disposable engineering job has not passed and been sealed')

    if action in ('data_status','data_chunk','data_finalize'):
        accepted_engineering()
        if not re.fullmatch(r'[0-9a-f]{64}',p['dataset_SHA256']) or not 0<p['bundle_bytes']<p['unpacked_bytes']<2*2**30:
            raise ValueError('Expected exact bounded DM4 dataset delivery')
        dataset=inside(root,root/'inputs'/'dm5'/p['dataset_SHA256'])
        payload=dataset/'BC_DATASET.tar.gz.partial'
        ready=dataset/'DM4_DATA_READY.json'
        if ready.exists():
            existing=read(ready)
            if any(existing[name]!=p[name] for name in ('dataset_SHA256','bundle_bytes','bundle_sha256')):
                raise ValueError('Sealed DM4 data path has a different manifest')
            print(json.dumps(existing))
            return
        if shutil.disk_usage(root).free<20*2**30+p['bundle_bytes']+p['unpacked_bytes']+64*2**20:
            raise OSError('Dataset staging would approach the protected physical reserve')
        if running_jobs():
            raise RuntimeError('Stage BC inputs only while the sole owned server is idle')
        if action=='data_chunk':
            data=base64.b64decode(p['chunk'],validate=True)
            offset=payload.stat().st_size if payload.exists() else 0
            if (offset!=p['offset'] or not 0<len(data)<=16*2**20 or offset+len(data)>p['bundle_bytes']
                    or hashlib.sha256(data).hexdigest()!=p['chunk_sha256']):
                raise ValueError('DM4 dataset staging range or SHA changed')
            dataset.mkdir(parents=True,exist_ok=True)
            started=time.monotonic()
            with payload.open('ab') as stream:
                for pos in range(0,len(data),64*1024):
                    piece=data[pos:pos+64*1024]
                    target=started+(pos+len(piece))/(4*2**20)
                    time.sleep(max(0,target-time.monotonic()))
                    stream.write(piece)
                stream.flush()
                os.fsync(stream.fileno())
        if action=='data_finalize':
            if payload.stat().st_size!=p['bundle_bytes'] or sha(payload)!=p['bundle_sha256']:
                raise ValueError('Full DM4 staging archive SHA-256 differs')
            total_bytes=0
            with tarfile.open(payload,'r:gz') as archive:
                details={}
                for member in archive:
                    name=member.name
                    array=re.fullmatch(r'inputs/dm4-supervision/([0-9a-f]{64})\.npz',name)
                    total_bytes+=member.size
                    if ((name not in ('DATASET.json','SOURCES.json') and not array) or not member.isfile()
                            or name in details or total_bytes>p['unpacked_bytes']):
                        raise ValueError('BC delivery contains an unapproved or duplicate archive member')
                    destination=inside(dataset,dataset/name)
                    input_file=archive.extractfile(member)
                    digest=hashlib.sha256()
                    if not destination.exists():
                        destination.parent.mkdir(parents=True,exist_ok=True)
                        with destination.open('xb') as output:
                            while chunk:=input_file.read(2**20):
                                digest.update(chunk)
                                output.write(chunk)
                            output.flush()
                            os.fsync(output.fileno())
                        actual=digest.hexdigest()
                    else:
                        actual=sha(destination)
                    if destination.stat().st_size!=member.size or (array and actual!=array.group(1)):
                        raise ValueError('BC dataset replay array bytes or SHA-256 differ')
                    details[name]=(actual,member.size)
            if (details['DATASET.json'][0]!=p['dataset_SHA256'] or details['SOURCES.json'][0]!=p['source_map_SHA256']
                    or total_bytes!=p['unpacked_bytes']):
                raise ValueError('BC dataset and exact source map manifest differ')
            source=read(dataset/'SOURCES.json')
            if len(details)!=len(source)+2 or any(details[row['remote_path']]!=(row['sha256'],row['bytes']) for row in source):
                raise ValueError('BC staged source catalog incomplete')
            output={'dataset_root':str(dataset),'bundle_bytes':p['bundle_bytes'],'bundle_sha256':p['bundle_sha256'],
                    'dataset_SHA256':p['dataset_SHA256'],'source_map_SHA256':p['source_map_SHA256'],
                    'all_file_SHA256_verified':True,'files':len(source),'at_unix':time.time()}
            save(ready,output)
            print(json.dumps(output))
            return
        offset=payload.stat().st_size if payload.exists() else 0
        print(json.dumps({'offset':offset,'prefix_sha256':sha(payload) if offset else hashlib.sha256(b'').hexdigest()}))
        return

    run=p['run_id'];unit=p['unit'];manager._unit(unit)
    if not re.fullmatch(r'\d{8}T\d{6}Z_dm5-(engineering|bc|ppo)-\d\d_[0-9a-f]{6}',run):
        raise ValueError('Invalid DM4 job identity')
    job=inside(root,root/'jobs'/run)
    control=inside(job,job/'control')
    boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    kind=p.get('job_kind','engineering')
    if action in ('prepare','start') and (kind not in ('engineering','BC','PPO') or f'_dm5-{kind.lower()}-' not in run):
        raise ValueError('DM4 ticket role and registered identity differ')
    max_seconds=5400 if kind=='engineering' else 28800
    module={'engineering':'ptcg_lab.dm4_fast_train','BC':'ptcg_lab.dm4_fast_bc','PPO':'ptcg_lab.dm4_science_ppo'}[kind]

    def prepare_capsule():
        if running_jobs() or manager.inspect_service(unit).get('LoadState')!='not-found' or job.exists():
            raise RuntimeError('Another owned job exists or this exact ticket was already dispatched')
        source,_=resolve(root,p['project_id'],p['parent_source'])
        verify_actual_machine(p['hardware'])
        source_files=source/'control'
        if kind!='engineering':
            accepted_engineering()
        if sha(source/'recovery-v2.json')!=p['parent_index_SHA256']:
            raise ValueError('Original DM3 v2 index changed')
        engine=inside(source,source/'engine-manifest.json')
        if sha(engine)!=p['engine_manifest_sha256']:
            raise ValueError('Original official engine manifest changed')
        used,retained,_=observed_bytes(root,storage_profile(root),completion_cache=True,dm3_census=True)
        origin=inside(root,root/'jobs'/p['science_parent_run'])
        if not (origin/'DM4_RETAINED_ARCHIVE.json').is_file():raise ValueError('No original retained DM4 ACK')
        model=(inside(source_files,source_files/p['bundle_path']/'model.pt') if kind=='BC'
               else inside(origin,origin/'dm4-objects/model.pt'))
        if sha(model)!=p['parent_model_sha256']:
            raise ValueError('Original DM3 endpoint bytes changed')
        for path in [source_files/'ptcg_lab',source_files/'agents']:
            inside(source_files,path)
        original_files=[]
        for folder in ('ptcg_lab','agents'):
            original_files.extend(path for path in (source_files/folder).rglob('*') if not path.is_dir())
        fixed_logical=sum(inside(source_files,path).stat().st_size for path in original_files)
        projected=sum(sum(30000000 if k=='model.pt' else 3000000 for k in m['files']) for m in p.get('new_fixed_mounts',[]))+p['new_artifacts_max_bytes']+fixed_logical+model.stat().st_size+64*2**20
        hard=max(p['previous_storage_max_bytes'],used+int(projected*1.30))
        free=shutil.disk_usage(root).free
        if free<20*2**30+projected:
            raise OSError('Projected DM4 capsule would cross the protected physical reserve')
        job.mkdir();control.mkdir()
        for path in original_files:
            before=inside(source_files,path)
            if not stat.S_ISREG(before.stat().st_mode):
                raise ValueError('No special files in the sealed runtime')
            dest=control/path.relative_to(source_files)
            dest.parent.mkdir(parents=True,exist_ok=True)
            os.link(before,dest)
        os.link(engine,control/'environment-manifest.json')
        bundle=inside(control,control/p['bundle_path'])
        if kind!='BC':
            bundle.mkdir()
            baseline=source_files/'agents/learned/dm2-D1-top10-ppo-endpoint'
            for name,digest in p['bundle_dependencies'].items():
                before=inside(source_files,baseline/name)
                if sha(before)!=digest:raise ValueError('D1 dependencies changed: '+name)
                dst=inside(control,bundle/name);dst.parent.mkdir(parents=True,exist_ok=True)
                os.link(before,dst)
            os.link(model,bundle/'model.pt')
            for mount in p['new_fixed_mounts']:
                src=inside(control,control/mount['dependencies'])
                target=inside(control,control/mount['path'])
                target.mkdir(parents=True,exist_ok=False)
                for name,v in mount['files'].items():
                    if name=='model.pt':
                        r=mount['remote_object'];origin_job=inside(root,root/'jobs'/r['run_id'])
                        before=inside(origin_job,origin_job/r['path'])
                        if r['run_id']!=p['parent_source']['run_id']:
                            retained=read(origin_job/'DM4_RETAINED_ARCHIVE.json')
                            if not any(q['path']==r['path'] and q['sha256']==v for q in retained['objects']):
                                raise ValueError('Unsigned fixed model')
                    else:before=inside(control,src/name)
                    if sha(before)!=v:raise ValueError('Wrong new fixed input: '+name)
                    dst=inside(target,target/name);dst.parent.mkdir(parents=True,exist_ok=True)
                    os.link(before,dst)
            if not p.get('PPO_resume'):
                catalog=read(origin/'DM4_RETAINED_ARCHIVE.json')
                for r in p['initial_snapshots']:
                    before=inside(origin,origin/r['path'])
                    if r not in catalog['objects'] or sha(before)!=r['sha256']:raise ValueError('Lost DM4 snapshot')
                    dst=inside(job,job/r['path']);dst.parent.mkdir(parents=True,exist_ok=True)
                    os.link(before,dst);os.link(bundle/'deck.csv',dst.parent/'deck.csv')
        if kind=='BC':
            dataset=inside(root,p['dataset_root'])
            ready=read(dataset/'DM4_DATA_READY.json')
            if (not ready['all_file_SHA256_verified'] or ready['dataset_SHA256']!=p['dataset_SHA256']
                    or sha(dataset/'DATASET.json')!=p['dataset_SHA256'] or p['passes']!=2):
                raise ValueError('BC needs the complete independently staged original dataset')
        if kind=='PPO' and p['scientific_start_model_SHA256']!=p['parent_model_sha256'] and not p.get('PPO_resume'):
            start_spec=p['scientific_start_model']
            prior=inside(root,root/'jobs'/start_spec['run_id'])
            point=inside(prior,prior/start_spec['path'])
            if sha(point)!=p['scientific_start_model_SHA256'] or not any(
                    (prior/name).is_file() for name in ('DM4_ARCHIVE_ACK.json','DM4_RETAINED_ARCHIVE.json')):
                raise ValueError('PPO cannot seed from an unsigned scientific BC endpoint')
            os.link(point,control/'dm4-scientific-start.pt')
        if kind!='engineering':
            resume=p.get('BC_resume') or p.get('PPO_resume')
            if resume:
                prior=inside(root,root/'jobs'/resume['source'])
                receipt_path=prior/'DM4_ARCHIVE_ACK.json'
                receipt=read(receipt_path if receipt_path.is_file() else prior/'DM4_RETAINED_ARCHIVE.json')
                ready=read(prior/'DM4_OBJECT_INDEX.json')['recovery_points']
                previous=receipt['identity']
                observation=manager.inspect_service(previous['unit'])
                if (read(prior/'DM4_CONFIG.json').get('dm5_branch')!=p['dm5_branch'] or resume['point']!=ready[-1] or resume['point'] not in receipt['objects'] or len(ready)!=2
                        or not manager.terminal(observation) or manager.identity(observation,boot)!=previous):
                    raise ValueError('DM4 continuation requires the latest ACKed full state of the exact preceding job')
                for entry in p.get('inherited_objects',[]):
                    if entry not in receipt['objects']:
                        raise ValueError('Inherited DM4 snapshot or pending rollout lacks an exact ACK')
                    before=inside(prior,prior/entry['path'])
                    if before.stat().st_size!=entry['bytes'] or sha(before)!=entry['sha256']:
                        raise ValueError('Inherited exact DM4 snapshot or rollout bytes differ')
                    dest=inside(job,job/entry['path'])
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    os.link(before,dest)
                    if entry['kind']=='snapshot':
                        os.link(bundle/'deck.csv',dest.parent/'deck.csv')
        for name,content in p['new_sources'].items():
            if not re.fullmatch(r'dm4_[a-z_]+\.py',name):
                raise ValueError('Only the new, isolated DM4 modules can be delivered')
            data=base64.b64decode(content['bytes'],validate=True)
            if hashlib.sha256(data).hexdigest()!=content['sha256']:
                raise ValueError('Incoming isolated DM4 module changed')
            with (control/'ptcg_lab'/name).open('xb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        sys.path.insert(0,str(control));sys.modules['ptcg_lab'].__path__.insert(0,str(control/'ptcg_lab'))
        from ptcg_lab.dm4_sampler import verify_frozen_files
        verify_frozen_files(control,p['protocol'],p['endpoint_model'])
        return {'server_logical_before':used,'server_retained_logical':retained,'logical_capsule_forecast':projected,
                'server_logical_hard_max_bytes':hard,'physical_free_at_preparation':free}

    if action in ('prepare','start'):
        delivery={name:values['sha256'] for name,values in p['new_sources'].items()}
        bound={k:v for k,v in p.items() if k not in ('action','deadline_unix','new_sources')}
        fingerprint=hashlib.sha256(json.dumps([bound,delivery],sort_keys=True,separators=(',',':')).encode()).hexdigest()
        preparation=job/'DM4_PREPARED_CAPSULE.json'
        if preparation.exists():
            prepared=read(preparation)
            if prepared['input_sha256']!=fingerprint or prepared['host_boot_id']!=boot:
                raise ValueError('Prepared capsule exact inputs or terminal-host boot differ')
            for name,digest in delivery.items():
                if sha(inside(control,control/'ptcg_lab'/name))!=digest:
                    raise ValueError('A prepared DM4 runtime file changed')
        else:
            prepared={'run_id':run,'host_boot_id':boot,'input_sha256':fingerprint,'capacity':prepare_capsule(),
                      'full_initial_inputs_verified':True,'at_unix':time.time()}
            save(preparation,prepared)
        if action=='prepare':
            print(json.dumps(prepared))
            return
        if running_jobs():
            raise RuntimeError('An owned heavy job appeared before DM4 dispatch')
        if manager.inspect_service(unit).get('LoadState')!='not-found' or (job/'DM4_CONFIG.json').exists():
            raise RuntimeError('This exact DM4 service already has a recorded launch intent')
        if not 1000 <= p['deadline_unix']-time.time() <= max_seconds:
            raise ValueError('DM4 ticket has insufficient remaining time or exceeds its finite ceiling')
        sys.path.insert(0,str(control));sys.modules['ptcg_lab'].__path__.insert(0,str(control/'ptcg_lab'))
        from ptcg_lab.dm4_server_runtime import idle_gpu
        from ptcg_lab.shared_capacity import host_snapshot
        gpu=idle_gpu()
        host=host_snapshot()
        if gpu is None or host['logical_CPU']-host['load_average_1m']<6 or host['available_RAM_bytes']<8*2**30:
            print(json.dumps({'deferred_start':True,'run_id':run,'no_service_started':True,'at_unix':time.time()}))
            return
        free=shutil.disk_usage(root).free
        if free<20*2**30+p['new_artifacts_max_bytes']:
            raise OSError('Prepared launch would cross the protected physical reserve')
        now=time.time();runtime=int(p['deadline_unix']-now)-48
        if runtime<900:
            raise TimeoutError('DM4 finite ticket has no safe measurement window')
        tmp=job/'tmp';tmp.mkdir()
        record={k:v for k,v in p.items() if k not in ('action','new_sources','bundle_dependencies')}
        record.update(prepared['capacity'],started_unix=now,gpu=gpu,job=str(job),control=str(control),
                      path=str(job/'DM4_CONFIG.json'),physical_free_at_start=free,delivery_SHA256=delivery)
        save(job/'DM4_CONFIG.json',record)
        executable=root/'.venv/bin/python'
        environment={'CUDA_VISIBLE_DEVICES':gpu['uuid'],'CUBLAS_WORKSPACE_CONFIG':':4096:8',
                     'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','PYTHONNOUSERSITE':'1',
                     'PYTHONDONTWRITEBYTECODE':'1','TMPDIR':str(tmp),'PTCG_PROJECT_ROOT':str(root),
                     'PTCG_PROJECT_ID':p['project_id'],'PTCG_JOB_DEADLINE_UNIX':str(p['deadline_unix']),
                     'PTCG_ENGINE_MANIFEST_PATH':str(control/'environment-manifest.json')}
        properties={'RuntimeMaxSec':f'{runtime}s','TimeoutStopSec':'45s','KillMode':'control-group','SendSIGKILL':'yes',
                    'MemoryMax':str(48*2**30),'MemorySwapMax':'0','TasksMax':'512','CPUQuota':'400%',
                    'CPUWeight':'20','Nice':'10','UMask':'0077','StandardOutput':'append:'+str(job/'stdout.log'),
                    'StandardError':'append:'+str(job/'stderr.log')}
        command=['systemd-run','--user','--quiet','--unit='+unit,'--service-type=exec','--expand-environment=no',
                 '--remain-after-exit','--working-directory='+str(control),
                 *[f'--property={k}={v}' for k,v in properties.items()],*[f'--setenv={k}={v}' for k,v in environment.items()],
                 str(executable),'-B','-m',module,'--config',record['path']]
        subprocess.run(command,check=True,text=True,capture_output=True,timeout=20,env=manager.user_manager_environment())

    original=manager.inspect_service(unit)
    identity_file=job/'DM4_SERVICE_IDENTITY.json'
    if original.get('LoadState')=='not-found' and not identity_file.exists():
        print(json.dumps({'no_service_started':True,'server_unix':time.time(),'own_running_services':running_jobs()}))
        return
    identity=manager.identity(original,boot)
    if not identity_file.exists():
        if not (job/'DM4_CONFIG.json').is_file():
            raise ValueError('No launch intent for this owned service')
        save(identity_file,identity)
    if read(identity_file)!=identity or p.get('identity') not in (None,identity):
        raise ValueError('DM4 service identity changed')
    final=manager.terminal(original)
    group=original.get('ControlGroup') or p.get('control_group','')
    empty=False
    if final:
        if group and (not group.startswith('/user.slice/') or '..' in group.split('/') or not group.endswith('/'+unit)):
            raise ValueError('Invalid owned cgroup')
        group_path=Path('/sys/fs/cgroup')/group.lstrip('/') if group else None
        empty=not group_path or not group_path.exists() or 'populated 0' in (group_path/'cgroup.events').read_text().splitlines()
    if action=='object':
        if not final or not empty:
            raise RuntimeError('Return only sealed engineering objects')
        entry=p['entry']
        known=read(job/'DM4_OBJECT_INDEX.json')['objects']
        if entry not in known:
            raise ValueError('The requested bytes are not in the original sealed engineering catalog')
        path=inside(job,job/entry['path'])
        if path.stat().st_size!=entry['bytes']:
            raise ValueError('Sealed engineering object byte count differs')
        if not 0<=p['offset']<entry['bytes'] or not 0<p['length']<=32*2**20:
            raise ValueError('Invalid sealed object byte range')
        count=min(p['length'],entry['bytes']-p['offset'])
        started=time.monotonic()
        with path.open('rb') as stream:
            stream.seek(p['offset'])
            for offset in range(0,count,64*1024):
                piece=stream.read(min(count-offset,64*1024))
                target=started+(offset+len(piece))/(4*2**20)
                time.sleep(max(0,target-time.monotonic()))
                sys.stdout.buffer.write(piece)
        return
    names=('progress.json','DM4_RESOURCE_STATUS.json','DM4_ORIGINAL_RESTORE.json','DM4_COLD_INPUT.json',
           'DM4_COLD_RECOVERY.json','DM4_SAMPLER_LEARNER_DIVERGENCE.json','DM4_ENGINEERING_RESULT.json',
           'DM4_BC_RESULT.json','DM4_PPO_RESULT.json','DM4_SCIENCE_FAILURE.json','DM4_SHARED_WAIT_ACCOUNTING.json',
           'DM4_PPO_START_RESTORE.json','DM5_BINDINGS.json','DM5_FINAL_COLD.json','DM5_RUNTIME_FAILURE.json')
    if final:
        names+=('DM4_OBJECT_INDEX.json','DM4_CONFIG.json')
    reports={name:read(job/name) for name in names if (job/name).is_file()}
    if action in ('ack','retain'):
        if not final or not empty:raise ValueError('Not terminal')
        # The controller supplies full local file hashes after archive return.
        # Retain the remote originals even after acceptance.
        if not final or not empty or p['entries']!=reports['DM4_OBJECT_INDEX.json']['objects']:
            raise ValueError('ACK must match every sealed engineering object')
        if any(sha(inside(job,job/e['path']))!=e['sha256'] for e in p['entries']):
            raise ValueError('Remote full bytes changed before ACK')
        name='DM4_ARCHIVE_ACK.json' if action=='ack' else 'DM4_RETAINED_ARCHIVE.json'
        acknowledged=job/name
        if not acknowledged.exists():
            save(acknowledged,{'run_id':run,'identity':identity,'objects':p['entries'],'at_unix':time.time(),
                               'file_and_full_SHA256_verified':True,'original_objects_retained':True,
                               'full_local_archive_ACK':action=='ack','physical_archive_path':str(job)})
        reports[name]=read(acknowledged)
    stderr=job/'stderr.log'
    tail=''
    if final and stderr.exists():
        with stderr.open('rb') as stream:
            stream.seek(max(0,stderr.stat().st_size-12000))
            tail=stream.read().decode(errors='replace')
    print(json.dumps({'identity':identity,'service_properties':original,'host_boot_id':boot,
                      'server_unix':time.time(),'terminal':final,'empty_cgroup':empty,'control_group':group,
                      'reports':reports,'owned_free_bytes':shutil.disk_usage(root).free,
                      'own_running_services':running_jobs() if final else None,'stderr_tail':tail},ensure_ascii=True))
