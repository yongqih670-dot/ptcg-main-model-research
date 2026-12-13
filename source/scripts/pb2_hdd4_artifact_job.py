"""Finite, source-bound server CPU preparation with streamed file transport."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,time,uuid,zipfile
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from pb2_remote_transport import render,upload_inputs,bounded_rpc,download_archive


def execute(root,run,config,parameters,files,worker_relative,allowed_outputs,cache_sources=None,frozen_input_recovery=None,progress_callback=None):
    active=parameters['project_root'];job=active+'/jobs/'+run.name
    parameters.update(job=job,deadline_unix=float(os.environ['PTCG_PB2_DEADLINE']))
    s=read_json(root/'research/autonomy/state.json');accepted=s['forward_phases']['PB2']['HDD4_migration']['environment_work_run_id']
    if parameters.get('hs1_storage_profile'):
        forward_phase=parameters.get('forward_phase','HS1');assert forward_phase in ('HS1','HS2','PF1','HS3','HS3_CPLUS','AC1','HS4','DH1')
        phase=s['forward_phases'][forward_phase]
        if forward_phase in ('HS3','HS3_CPLUS','AC1'):
            assert parameters['case']=='HS3_evaluation' and parameters['compute_kind']=='cpu'
            binding=phase['evaluation_storage_profile']
        elif forward_phase=='DH1':
            assert parameters['case'] in ('DH1_GPU_fixture','DH1_train') and parameters['compute_kind']=='gpu'
            assert parameters['protocol']==phase['protocol'] and parameters['CPU_cores']==2 and parameters['gpu_uuid']
            binding=phase['server_storage_profile']
        elif forward_phase=='HS4':
            allowed=('HS4_hand_diagnostic','HS4_response_fit','HS4_response_holdout','HS4_pressure_probe',
                     'HS4_pressure_fit','HS4_pressure_source','HS4_pressure_holdout',
                     'HS4_value_fit','HS4_value_source','HS4_value_holdout','HS4_combo_source','HS4_combo_holdout',
                     'HS4_boss_development','HS4_boss_source','HS4_boss_holdout','HS4_retaliation_development','HS4_losses_development',
                     'HS4_attack_source','HS4_attack_holdout','HS4_attackfollow_development')
            assert parameters['case'] in allowed and parameters['compute_kind']=='cpu'
            assert not parameters.get('gpu_uuid') and parameters['CPU_cores']==(2 if parameters['case'].endswith('_source') else 1)
            if parameters['case']!='HS4_hand_diagnostic':
                family=parameters['case'].split('_')[1];phase=phase[family]
                assert parameters['response_protocol']==phase['protocol']
            elif parameters.get('repair_protocol'):
                phase=phase['retest']
                assert parameters['repair_protocol']==phase['protocol']
            binding=phase['diagnostic_storage_profile']
        else:
            binding=phase['prediction_storage_profile'] if forward_phase=='PF1' else (phase['data_storage_profile'] if parameters['case']=='HS2_prepare' else phase['prediction_storage_profile']) if forward_phase=='HS2' else phase['search_storage_profile'] if parameters['case'].startswith('HS1_search_') else phase['prediction_storage_profile'] if parameters['case'].startswith('HS1_prediction_') else phase['data_storage_profile']
        profile=root/binding['path']
        assert sha256(profile)==binding['sha256'] and read_json(profile)==parameters['hs1_storage_profile']
        assert parameters['case'] in parameters['hs1_storage_profile']['allowed_cases']
        assert parameters['hs1_storage_profile']['authority']==phase.get('retest_authority',phase['authority'])
    if parameters.get('offline_storage_profile'):
        binding=s['forward_phases']['PB2']['offline_CPU_capacity_profile'];profile=root/binding['path']
        assert sha256(profile)==binding['sha256'] and read_json(profile)==parameters['offline_storage_profile']
        assert parameters['case'] in parameters['offline_storage_profile']['allowed_cases']==['offline_audit','offline_teacher']
    parameters['cache_root']=active+'/jobs/'+accepted+'/control'
    prior=read_json(root/'runs'/accepted/'FROZEN_WORK_INPUTS.json')
    cache={v['sha256']:parameters['cache_root']+'/'+v['path'] for v in prior['file_map']}
    parameters['cache_roots']=[parameters['cache_root']]
    for source in cache_sources or []:
        assert source['run_id'] and all(c in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in source['run_id'])
        prefix=active+'/jobs/'+source['run_id']+'/control';parameters['cache_roots'].append(prefix)
        for row in source['file_map']:
            rel=Path(row['path']);assert not rel.is_absolute() and '..' not in rel.parts
            cache[row['sha256']]=prefix+'/'+rel.as_posix()
    resume_job=None;capsule_parameters=parameters
    if frozen_input_recovery:
        assert not files and parameters['case']=='offline_audit'
        source=root/frozen_input_recovery['path'];assert sha256(source)==frozen_input_recovery['sha256']
        original=read_json(source);archive=source.parent/'frozen-inputs.zip';assert sha256(archive)==original['zip_sha256']
        capsule_parameters=original['parameters'];mapping=original['files'];resume_job=source.parent.name
        runtime_delta={key:{'original':capsule_parameters.get(key),'current':parameters.get(key)} for key in capsule_parameters.keys()|parameters.keys() if capsule_parameters.get(key)!=parameters.get(key)}
        assert set(runtime_delta)<= {'job','deadline_unix','work_deadline_unix','offline_storage_profile'},runtime_delta
        atomic_json(run/'EXACT_INPUT_CAPSULE_RECOVERY.json',{'at':utcnow(),'source':frozen_input_recovery,
            'original_zip_sha256':original['zip_sha256'],'runtime_only_delta':runtime_delta,'all_source_and_model_bytes_unchanged':True})
    else:
        archive=run/'frozen-inputs.zip';mapping=[];seen=set()
        with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            for name,path in sorted(files.items()):
                assert path.resolve().is_relative_to(root) and not path.is_symlink()
                digest=sha256(path);row={'path':name,'bytes':path.stat().st_size,'sha256':digest}
                mutable_pf1_journal=parameters.get('forward_phase') in ('PF1','HS3','HS3_CPLUS','AC1') and Path(name).name=='series.jsonl'
                if digest in cache and not mutable_pf1_journal:row['cached_path']=cache[digest]
                elif digest not in seen:z.write(path,'blobs/'+digest);seen.add(digest)
                mapping.append(row)
            z.writestr('INPUTS.json',json.dumps({'parameters':parameters,'files':mapping}))
    atomic_json(run/'SOURCE_INPUTS.json',{'at':utcnow(),'parameters':parameters,'files':mapping,'zip_sha256':sha256(archive),
        'helper_sha256':sha256(Path(__file__)),'original_capsule_source':frozen_input_recovery})
    deadline=parameters['deadline_unix']
    def rpc(code,timeout=45,retry_safe=False):
        return bounded_rpc(config,code,run,deadline,timeout,retry_safe)
    if parameters.get('hs1_storage_profile'):
        # Reuse the accepted byte counter and physical reserve before staging
        # inputs; the forward allowance applies only to these HS1 CPU jobs.
        preflight=rpc(render(r'''import pathlib,json,sys,os,shutil,hashlib,signal
signal.alarm(55)
p=PARAMETERS;profile=p['hs1_storage_profile'];root=pathlib.Path(p['project_root'])
sys.path.insert(0,CONTROL)
from ptcg_lab.server_workspace import owned_root,observed_bytes
owned_root(root,p['project_id'])
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
base=json.loads((root/'.ptcg-storage.json').read_text())
assert hashlib.sha256(json.dumps(base,sort_keys=True,separators=(',',':')).encode()).hexdigest()==profile['base_profile_canonical_sha256']
assert profile['schema']=='ptcg_HS1_CPU_data_storage_v1' and profile['root']==str(root) and profile['project_id']==p['project_id']
assert p['case'] in profile['allowed_cases'] and profile['free_reserve_bytes']==20*2**30
assert profile['retained_roots']==base['retained_roots']
used,retained,cached=observed_bytes(root,profile);free=shutil.disk_usage(root).free;growth=p['total_staging_growth_bytes']
assert used+growth<=profile['hard_max_bytes'] and free-growth>=profile['free_reserve_bytes']
print(json.dumps({'workspace_bytes':used,'retained_old_bytes':retained,'free_bytes':free,'growth_bytes':growth,'hard_max_bytes':profile['hard_max_bytes'],'old_global_profile_unchanged':True}))
''',PARAMETERS=parameters,CONTROL=active+'/jobs/'+accepted+'/control'),65,True)
        atomic_json(run/'PREUPLOAD_CAPACITY_ADMISSION.json',preflight)
    upload_inputs(config,run,archive,active,parameters['project_id'],rpc,resume_job=resume_job)
    unit='ptcg-hybrid-prepare-cpu-'+run.name.rsplit('_',1)[-1]+'.service'
    setup=render(r'''import pathlib,json,os,hashlib,zipfile,subprocess,time,signal
signal.alarm(120)
p=PARAMETERS;job=pathlib.Path(p['job']);assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
control=job/'control';control.mkdir(mode=0o700);blobs=job/'input-blobs';blobs.mkdir(mode=0o700)
with (job/'inputs.zip').open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==ZIP_SHA
with zipfile.ZipFile(job/'inputs.zip') as z:
 inputs=json.loads(z.read('INPUTS.json'));assert inputs['parameters']==CAPSULE_PARAMETERS
 for name in z.namelist():
  if not name.startswith('blobs/'):continue
  digest=name.split('/')[1];assert len(digest)==64;raw=z.read(name);assert hashlib.sha256(raw).hexdigest()==digest
  with (blobs/digest).open('xb') as f:f.write(raw)
 checked=set()
 for row in inputs['files']:
  rel=pathlib.Path(row['path']);assert not rel.is_absolute() and '..' not in rel.parts
  source=blobs/row['sha256']
  if row.get('cached_path'):
   source=pathlib.Path(row['cached_path']);assert any(source.resolve().is_relative_to(pathlib.Path(prefix)) for prefix in p['cache_roots']) and not source.is_symlink()
   if row['sha256'] not in checked:
    with source.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==row['sha256']
    checked.add(row['sha256'])
  assert source.stat().st_size==row['bytes'];target=control/rel;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
  if p.get('forward_phase') in ('PF1','HS3','HS3_CPLUS','AC1') and target.name=='series.jsonl':
   import shutil
   shutil.copyfile(source,target)
  else:os.link(source,target)
for row in p.get('HS2_resident_inputs',[]):
 assert p.get('forward_phase')=='HS2' and p.get('gpu_uuid') and row['kind']=='latest_original_scientific_predictor_state'
 rel=pathlib.Path(row['path']);source=pathlib.Path(row['source']);root=pathlib.Path(p['project_root'])
 assert not rel.is_absolute() and '..' not in rel.parts and source.resolve()==source and source.is_relative_to(root/'jobs')
 assert source.stat().st_uid==os.getuid()==1005 and source.stat().st_size==row['bytes']
 with source.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==row['sha256']
 target=control/rel;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True);os.link(source,target)
with (job/'parameters.json').open('x') as f:json.dump(p,f)
(job/'tmp/home').mkdir(mode=0o700,parents=True)
cores=p.get('CPU_cores',1);assert cores in (1,2)
gpu=p.get('gpu_uuid','')
memory_max=8*2**30
if p.get('forward_phase') in ('PF1','HS3','HS3_CPLUS','AC1') and p['case'] in ('PF1_evaluation','HS3_evaluation'):
 assert p['compute_kind']=='cpu' and not gpu
 available=next(int(row.split()[1])*1024 for row in pathlib.Path('/proc/meminfo').read_text().splitlines() if row.startswith('MemAvailable:'))
 memory_max=12*2**30
 assert available>=memory_max+20*2**30,'Insufficient shared host memory for PF1 CPU evaluation'
 with (job/'PF1-evaluation-memory-admission.json').open('x') as f:json.dump({'available_bytes':available,'service_memory_max_bytes':memory_max,'CPU_cores':cores},f)
if gpu:
 assert (p.get('forward_phase')=='HS2' and p['case'] in ('HS2_gpu_profile','HS2_train_small','HS2_train_large')) or (p.get('forward_phase')=='PF1' and p['case'] in ('PF1_GPU_difference','PF1_train')) or (p.get('forward_phase')=='DH1' and p['case'] in ('DH1_GPU_fixture','DH1_train') and p['compute_kind']=='gpu' and cores==2)
 rows=subprocess.run(['nvidia-smi','--query-gpu=index,uuid','--format=csv,noheader,nounits'],text=True,capture_output=True,check=True,timeout=10).stdout.splitlines()
 assert any(int(row.split(',')[0].strip()) in (4,5,6,7) and row.split(',')[1].strip()==gpu for row in rows)
remaining=int(p['deadline_unix']-time.time())-60;assert 60<remaining<=p.get('job_seconds_max',1800)<=(28800 if gpu else 21600)
if p.get('reserved_future_bytes'):
 import sys
 sys.path.insert(0,str(control))
 if p.get('hs1_storage_profile'):
  from ptcg_lab.server_workspace import owned_root,observed_bytes
  profile=p['hs1_storage_profile'];root=owned_root(p['project_root'],p['project_id'])
  base=json.loads((root/'.ptcg-storage.json').read_text());assert hashlib.sha256(json.dumps(base,sort_keys=True,separators=(',',':')).encode()).hexdigest()==profile['base_profile_canonical_sha256']
  assert p['case'] in profile['allowed_cases'] and profile['free_reserve_bytes']==20*2**30 and profile['retained_roots']==base['retained_roots']
  used,retained,cached=observed_bytes(root,profile);free=__import__('shutil').disk_usage(root).free;growth=p['reserved_future_bytes']
  assert used+growth<=profile['hard_max_bytes'] and free-growth>=profile['free_reserve_bytes'],'Forward HS1 CPU capacity reached'
  with (job/'capacity-admission.json').open('x') as f:json.dump({'workspace_bytes':used,'forecast_growth_bytes':growth,'hard_max_bytes':profile['hard_max_bytes'],'free_bytes':free,'free_reserve_bytes':profile['free_reserve_bytes'],'retained_old_bytes':retained,'HS1_CPU_only':p.get('forward_phase','HS1')=='HS1','forward_phase':p.get('forward_phase','HS1'),'compute_kind':p.get('compute_kind','cpu')},f)
 elif p.get('offline_storage_profile'):
  from ptcg_lab.server_workspace import owned_root,observed_bytes
  profile=p['offline_storage_profile'];root=owned_root(p['project_root'],p['project_id']);policy=root/'.ptcg-PB2-offline-storage.json'
  assert policy.resolve()==policy and policy.stat().st_uid==os.getuid()==1005 and json.loads(policy.read_text())==profile
  assert profile['schema']=='ptcg_PB2_frozen_offline_CPU_storage_v1' and profile['root']==str(root) and profile['project_id']==p['project_id']
  assert p['case'] in profile['allowed_cases']==['offline_audit','offline_teacher'] and profile['free_reserve_bytes']==20*2**30
  base=json.loads((root/'.ptcg-storage.json').read_text());assert hashlib.sha256(json.dumps(base,sort_keys=True,separators=(',',':')).encode()).hexdigest()==profile['base_profile_canonical_sha256']
  used,retained,cached=observed_bytes(root,profile);free=__import__('shutil').disk_usage(root).free;growth=p['reserved_future_bytes']
  assert used+growth<=profile['hard_max_bytes'] and free-growth>=profile['free_reserve_bytes'],'Forward frozen-offline capacity reached'
  with (job/'capacity-admission.json').open('x') as f:json.dump({'workspace_bytes':used,'forecast_growth_bytes':growth,'hard_max_bytes':profile['hard_max_bytes'],'free_bytes':free,'free_reserve_bytes':profile['free_reserve_bytes'],'retained_old_bytes':retained,'frozen_CPU_offline_only':True},f)
 else:
  from ptcg_lab.server_workspace import admit
  admit(pathlib.Path(p['project_root']),p['reserved_future_bytes'])
if p.get('forward_phase')=='HS4':
 assert p['case'] in ('HS4_hand_diagnostic','HS4_response_fit','HS4_response_holdout','HS4_pressure_probe','HS4_pressure_fit','HS4_pressure_source','HS4_pressure_holdout','HS4_value_fit','HS4_value_source','HS4_value_holdout','HS4_combo_source','HS4_combo_holdout','HS4_boss_development','HS4_boss_source','HS4_boss_holdout','HS4_retaliation_development','HS4_losses_development','HS4_attack_source','HS4_attack_holdout','HS4_attackfollow_development') and p['compute_kind']=='cpu' and cores==(2 if p['case'].endswith('_source') else 1) and not gpu
 active=subprocess.check_output(['systemctl','--user','list-units','--type=service','--state=running,activating,deactivating','--all','--no-legend','--plain','--no-pager','ptcg-*'],text=True,timeout=10).splitlines()
 assert not active,'Another owned heavy service is still active'
if p.get('forward_phase')=='DH1':
 active=subprocess.check_output(['systemctl','--user','list-units','--type=service','--state=running,activating,deactivating','--all','--no-legend','--plain','--no-pager','ptcg-*'],text=True,timeout=10).splitlines()
 assert not active,'Another owned heavy service is still active'
command=['systemd-run','--user','--quiet','--unit='+UNIT,'--service-type=exec','--expand-environment=no','--remain-after-exit','--working-directory='+str(control),'--property=RuntimeMaxSec='+str(remaining),'--property=TimeoutStopSec=45s','--property=KillMode=control-group','--property=SendSIGKILL=yes','--property=MemoryMax='+str(memory_max),'--property=MemorySwapMax=0','--property=TasksMax=128','--property=CPUQuota='+str(cores*100)+'%','--property=CPUWeight=20','--property=Nice=10','--property=UMask=0077','--property=StandardOutput=append:'+str(job/'stdout.log'),'--property=StandardError=append:'+str(job/'stderr.log'),'--setenv=CUDA_VISIBLE_DEVICES='+gpu,'--setenv=CUBLAS_WORKSPACE_CONFIG=:4096:8','--setenv=PYTHONDONTWRITEBYTECODE=1','--setenv=PYTHONNOUSERSITE=1','--setenv=OMP_NUM_THREADS=1','--setenv=MKL_NUM_THREADS=1','--setenv=OPENBLAS_NUM_THREADS=1','--setenv=HOME='+str(job/'tmp/home'),'--setenv=TMPDIR='+str(job/'tmp'),'--setenv=XDG_CACHE_HOME='+str(job/'tmp/cache'),p['project_root']+'/.venv/bin/python','-B',str(control/WORKER),str(job/'parameters.json')]
subprocess.run(command,capture_output=True,text=True,check=True,timeout=15)
x=subprocess.run(['systemctl','--user','show',UNIT,'-p','InvocationID','-p','ExecMainStartTimestampMonotonic'],capture_output=True,text=True,check=True,timeout=10);d=dict(v.split('=',1) for v in x.stdout.splitlines() if '=' in v)
print(json.dumps({'unit':UNIT,'invocation_id':d['InvocationID'],'start_monotonic':d['ExecMainStartTimestampMonotonic']}))
''',PARAMETERS=parameters,CAPSULE_PARAMETERS=capsule_parameters,ZIP_SHA=sha256(archive),UNIT=unit,WORKER=worker_relative)
    handle=rpc(setup,130);atomic_json(run/'remote-job.json',handle)
    return collect(root,run,config,parameters,handle,allowed_outputs,progress_callback)


def inspect_existing_job(config, audit, parameters, handle):
    """Poll only the registered service and original invocation."""
    job = parameters['job']
    status=render(r'''import pathlib,json,subprocess,signal,os
signal.alarm(25)
h=HANDLE;job=pathlib.Path(JOB)
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
x=subprocess.run(['systemctl','--user','show',h['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10);d=dict(v.split('=',1) for v in x.stdout.splitlines() if '=' in v)
assert d['InvocationID']==h['invocation_id'] and d['ExecMainStartTimestampMonotonic']==h['start_monotonic']
terminal=d['ActiveState'] in ('failed','inactive') or (d['ActiveState']=='active' and d['SubState']=='exited')
if terminal and d['ControlGroup']:
 cg=pathlib.Path('/sys/fs/cgroup')/d['ControlGroup'].lstrip('/');assert not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
o={'terminal':terminal,'properties':d}
if (job/'progress.json').exists():o['progress']=json.loads((job/'progress.json').read_text())
waits=[]
for path in (job/'HS2-wait-counters').glob('*.json'):
 value=json.loads(path.read_text());assert value['invocation_id']==h['invocation_id'];waits.append(value['verified_shared_wait_seconds'])
if waits:o.setdefault('progress',{})['verified_shared_wait_seconds_this_raw']=sum(waits)
if terminal:
 o['stderr_tail']=(job/'stderr.log').read_text()[-5000:]
 if (job/'metrics.json').exists():o['metrics']=json.loads((job/'metrics.json').read_text())
print(json.dumps(o))
''',HANDLE=handle,JOB=job)
    return bounded_rpc(config,status,audit,parameters['deadline_unix'],35,True)


def collect(root,run,config,parameters,handle,allowed_outputs,progress_callback=None,*,audit=None):
    """Observe and return an existing job. Only execute() can stage or launch it."""
    job=parameters['job'];deadline=parameters['deadline_unix'];audit=audit or run

    def rpc(code,timeout=45,retry_safe=False):
        return bounded_rpc(config,code,audit,deadline,timeout,retry_safe)

    while True:
        row=inspect_existing_job(config,audit,parameters,handle);atomic_json(run/'progress.json',dict(row,at=utcnow()))
        if progress_callback is not None:progress_callback(row,job,handle,rpc)
        if row['terminal']:break
        interval=parameters.get('poll_seconds',60);assert type(interval) is int and 15<=interval<=60
        time.sleep(interval)
    terminal_path=run/'remote-terminal.json'
    if terminal_path.exists():assert read_json(terminal_path)==row
    else:atomic_json(terminal_path,row)
    if row['properties']['Result']!='success' or row['properties']['ExecMainStatus']!='0' or not row.get('metrics') or (not row['metrics'].get('complete') and not parameters.get('allow_partial_evaluation')):raise RuntimeError('Original CPU artifact preparation failed; preserve its source and cost')
    identity=rpc(render("import pathlib,hashlib,json\np=pathlib.Path(ARCHIVE)\nwith p.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()\nprint(json.dumps({'bytes':p.stat().st_size,'sha256':digest}))",ARCHIVE=job+'/artifacts.zip'),45,True)
    identity_path=run/'ARTIFACT_SOURCE_IDENTITY.json'
    if identity_path.exists():assert read_json(identity_path)==identity
    else:atomic_json(identity_path,identity)
    assert 0<identity['bytes']<parameters.get('artifact_bytes_max',256*2**20)<=4*2**30
    package=run/'artifacts.zip';timeout=min(parameters.get('download_seconds_max',900),int(deadline-time.time()-60));assert timeout>30
    transfer=download_archive(config,root,audit,job+'/artifacts.zip',package,identity,deadline,timeout)
    download_receipt=run/'ARTIFACT_DOWNLOAD.json'
    if not download_receipt.exists():
        atomic_json(download_receipt,{'at':utcnow(),**identity,'exit_code':transfer['exit_code'],'resumable_transfer_receipt_sha256':sha256(audit/'RESUMED_TRANSFER.json')})
    assert package.stat().st_size==identity['bytes'] and sha256(package)==identity['sha256']
    merge_work=run/'artifact-merge-work';merge_work.mkdir(exist_ok=True)
    with zipfile.ZipFile(package) as z:
        for item in z.infolist():
            rel=Path(item.filename);assert not rel.is_absolute() and '..' not in rel.parts
            assert any(rel.as_posix().startswith(prefix.rstrip('/')+'/') for prefix in allowed_outputs)
            dst=root/rel;dst.parent.mkdir(parents=True,exist_ok=True)
            if dst.exists():assert parameters.get('allow_existing_output_prefix')
            incoming=merge_work/(uuid.uuid4().hex+'.partial')
            with z.open(item) as source,incoming.open('xb') as out:shutil.copyfileobj(source,out,256*1024)
            if not dst.exists():os.replace(incoming,dst);continue
            if sha256(dst)==sha256(incoming):incoming.unlink();continue
            if dst.name=='series.jsonl':
                with dst.open('rb') as old,incoming.open('rb') as new:
                    while block:=old.read(256*1024):assert new.read(len(block))==block
            else:assert dst.name=='metrics.json' or dst.name in parameters.get('mutable_output_filenames',[])
            os.replace(incoming,dst)
    atomic_json(run/'metrics.json',row['metrics'])
    return row['metrics']
