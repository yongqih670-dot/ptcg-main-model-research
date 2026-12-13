"""Single finite terminal audit. Reads the owned remote tree and hashes retained evidence."""
from dm5_local import *
from dm5_freeze import locked
from dm5_models import bind,checkdeck,tensors
from collections import Counter
REMOTE_AUDIT=r"""
import os,sys,time,json,hashlib,subprocess,shutil,fcntl
from pathlib import Path
root=Path(inp['root'])
if root.resolve()!=root or root.stat().st_uid!=os.getuid():raise RuntimeError('Remote root changed')
sys.path.insert(0,str(root/'jobs'/inp['DM4']/'control'))
from ptcg_lab.server_workspace import owned_root,inside,observed_bytes
from ptcg_lab.storage_profile import load as profile
from ptcg_lab import systemd_job as sd
root=owned_root(root,inp['project_id'])
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
def services():
 return subprocess.check_output(['systemctl','--user','list-units','--type=service','--state=running,activating,deactivating','--plain','--no-legend','ptcg-hybrid-*'],env=sd.user_manager_environment(),timeout=15,text=True).strip()
def processes():
 project=[]
 for p in Path('/proc').iterdir():
  if not p.name.isdigit() or int(p.name)==os.getpid():continue
  try:
   if p.stat().st_uid!=os.getuid():continue
   cwd=(p/'cwd').resolve(strict=True)
   if cwd==root or root in cwd.parents:
    if (p/'comm').read_text().strip() in ['bash','sh','sshd','zsh','dash']:continue
    project.append({'pid':p.name,'command':(p/'comm').read_text().strip(),'cwd':str(cwd)})
  except (ProcessLookupError,FileNotFoundError,PermissionError):continue
 return project
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def released(d):
 names=[]
 for loc in [d,d/'locks']:
  if not loc.is_dir():continue
  for file in loc.glob('*.lock'):
   if not file.is_file() or file.is_symlink():continue
   with file.open('rb') as stream:
    fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    fcntl.flock(stream.fileno(),fcntl.LOCK_UN)
   names.append(str(file.relative_to(root)))
 return names
assert not services()
start=time.time()
observed={};locks=released(root)
for name,item in inp['runs'].items():
 job=inside(root,root/'jobs'/name)
 assert job.name==name and job.stat().st_uid==os.getuid()
 props=sd.inspect_service(item['unit'])
 locks+=released(job)
 if item.get('zero_start'):
  assert props.get('LoadState')=='not-found' and not (job/'DM4_CONFIG.json').exists() and not (job/'DM4_SERVICE_IDENTITY.json').exists()
  observed[name]=dict(no_service_started=True,empty_cgroup=True)
  continue
 identity=item['identity']
 assert read(job/'DM4_SERVICE_IDENTITY.json')==identity and identity['unit']==item['unit']
 if props.get('LoadState')=='loaded':
  assert sd.terminal(props) and sd.identity(props,boot)==identity
 else:assert props.get('LoadState')=='not-found' and item['terminal_verified']
 group=props.get('ControlGroup') or item['group']
 assert group and group.split('/')[-1]==item['unit'] and '..' not in group
 loc=Path('/sys/fs/cgroup')/group.lstrip('/')
 events=(loc/'cgroup.events').read_text().splitlines() if loc.exists() else []
 assert not loc.exists() or 'populated 0' in events
 ack=read(job/'DM4_RETAINED_ARCHIVE.json');index=read(job/'DM4_OBJECT_INDEX.json')
 assert ack==item['ack'] and ack['identity']==identity and ack['file_and_full_SHA256_verified'] and ack['original_objects_retained']
 assert ack['objects']==index['objects'] and index['recovery_points']==item['points'] and len(item['points'])==2
 for entry in ack['objects']:
  path=inside(job,job/entry['path']);assert path.is_file() and path.stat().st_uid==os.getuid() and path.stat().st_size==entry['bytes']
  assert sha(path)==entry['sha256'],str(path)
 for path,val in item['files'].items():assert sha(inside(job,job/'control'/'ptcg_lab'/path))==val
 observed[name]=dict(identity=identity,group=group,events=events,empty_cgroup=True,terminal=True,load=props.get('LoadState'),
      directory=str(job),entries=len(ack['objects']),logical_bytes=sum(x['bytes'] for x in ack['objects']),
      file_and_full_SHA256_rechecked=True,ACK_verified=True,remote_originals=True,recovery_points=item['points'])
 assert shutil.disk_usage(root).free>=20*2**30
datasets={}
for key,receipt in inp['datasets'].items():
 folder=inside(root,Path(receipt['dataset_root']))
 assert read(folder/'DM4_DATA_READY.json')==receipt and sha(folder/'DATASET.json')==receipt['dataset_SHA256'] and sha(folder/'SOURCES.json')==receipt['source_map_SHA256']
 for obj in read(folder/'SOURCES.json'):
  assert sha(inside(folder,folder/obj['remote_path']))==obj['sha256']
 datasets[key]=dict(data_sha=receipt['dataset_SHA256'],files=receipt['files'],verified=True)
used,retained,_=observed_bytes(root,profile(root),completion_cache=True,dm3_census=True)
procs=processes();running=services()
assert not running and not procs and used<=inp['logical_limit'] and shutil.disk_usage(root).free>=20*2**30,(running,procs,used)
print(json.dumps(dict(at_unix=time.time(),seconds=time.time()-start,root=str(root),boot=boot,owned_free_bytes=shutil.disk_usage(root).free,owned_logical_bytes=used,
 retained_bytes=retained,own_running_services=running,active_project_processes=procs,all_cgroups_empty=True,all_project_locks_released=True,
 observed_lock_paths=locks,rechecked=observed,staged_datasets=datasets,archive_objects=sum(v.get('entries',0) for v in observed.values()))))
"""
def collect(s,h):
    check(h['status']=='release_validated' and not h['uploads'] and not h['upload_allowed'],'audit after release')
    activation=load(verify(h['activation']));check(activation['controller_chat']==s['controller_thread_id']==OWNER,'owner')
    for v in activation['protected_original_files'].values():verify(v)
    for name in ('parent','frozen_C','cohort','compiled_receipt','protocol','original_AB','schedule','BC_report','admission','engineering_acceptance','baseline_parity','stats','diagnosis','selection','release','promotion'):verify(h[name])
    for name in ('indices','exports','leagues','datasets','charts'):
        for v in h[name].values():verify(v)
    cfg=load(R/'DM4_CONFIG.json')
    from dm5_charts import report
    import torch
    torch.set_num_threads(1)
    for key,spec in h['exports'].items():
        exported=bind(load(verify(spec)));folder=ROOT/exported['path']
        check(checkdeck(folder)==exported['exact_deck_sha256'] and tensors(folder/'model.pt')==exported['model_semantic_sha256'],'endpoint semantic recheck')
    acks={};runtime={};deploy={};ppo={};starts={}
    for link in h['receipts']:
        charge=load(verify(link))
        if 'zero_start' not in charge:continue
        name=charge['run_id'];folder=ROOT/'runs'/name;results=folder/'remote-results';plan=load(folder/'PLAN_BEFORE_START.json')
        acks[name]=dict(unit=plan['unit'],zero_start=charge['zero_start'])
        if charge['zero_start']:
            check(load(folder/'START.json')['no_service_started'],'zero start')
            continue
        terminal=load(verify(charge['terminal']));ack=load(results/'DM4_RETAINED_ARCHIVE.json')
        check(terminal['empty_cgroup'] and terminal['identity']==ack['identity'] and terminal['unit']==plan['unit'] and charge['max_gap']<=800 and ack['objects']==load(results/'DM4_OBJECT_INDEX.json')['objects'],'source identity')
        for k,v in plan['runtime_files'].items():check(digest(folder/'sources'/k)==v,'runtime source')
        check(digest(folder/'sources/capsule.py')==plan['capsule_sha256'],'capsule')
        acks[name].update(identity=terminal['identity'],group=terminal['accepted_control_group'],ack=ack,points=charge['points'],terminal_verified=True,files=plan['runtime_files'])
        runtime[name]=dict(terminal=charge['terminal'],plan=ref(folder/'PLAN.json'),index=ref(results/'DM4_OBJECT_INDEX.json'),ACK=ref(results/'DM4_RETAINED_ARCHIVE.json'),accounting=link,code=plan['runtime_files'],capsule=plan['capsule_sha256'])
        for v in ack['objects']:
            if v['kind'] in ('scientific_endpoint','BC_endpoint'):
                path=folder/'archive'/v['path'];check(digest(path)==v['sha256'] and path.stat().st_size==v['bytes'],'local return')
                deploy[name+'/'+v['path']]=ref(path)
        branch=charge['branch']
        if branch in ('A','B'):
            start=load(results/'DM4_PPO_START_RESTORE.json')
            if not start['resumed_from']:starts[branch]=start
            actual=load(results/'DM4_CONFIG.json')
            check(actual['protocol']['fixed_opponents']==load(verify(h['leagues'][branch]))['fixed_opponents'] and actual['protocol']['PPO_settings']==load(verify(h['protocol']))['PPO_settings'],'league or settings')
            if charge['accepted']:
                output=load(verify(h['finished'][branch]['result']))
                check(output==load(M/f'PPO_RESULT_{branch}.json') and output['complete'] and output['branch']==branch and output['latest_recovery_point']==charge['points'][-1],'final result')
                cold=load(results/'DM5_FINAL_COLD.json')
                check(cold['passed'] and cold['first_joint_threshold_verified'] and cold['all_model_Adam_rng_sampler_exact'] and cold['points']==charge['points'],'cold')
                ppo[branch]=dict(report=report(h,branch,output),PPO=ref(M/f'PPO_RESULT_{branch}.json'),archive=runtime[name],cold=ref(results/'DM5_FINAL_COLD.json'))
    check({k for k in starts['A'] if starts['A'][k]!=starts['B'][k]}<={'at','branch','run_id'} and starts['A']['version']==110 and not starts['A']['complete_BO3'] and not starts['A']['unique'] and starts['A']['history_count']==91,'equal start')
    check(ppo['A']['archive']['code']==ppo['B']['archive']['code'] and ppo['A']['archive']['capsule']==ppo['B']['archive']['capsule'],'different learner')
    check(all(ppo['A']['archive']['code'][k]==v for k,v in runtime[h['finished']['eng']['run']]['code'].items()),'science/engineering delta')
    refs={k:{n:v for n,v in load(verify(item)).items() if n!='local'} for k,item in h['datasets'].items()}
    validation=load(verify(h['release']));verify(validation['archive']);parity=load(verify(validation['exact_parity']))
    check(parity['exact'] and len(parity['full_replays'])>=30 and validation['passed'] and validation['complete_official_BO3']>=10 and not validation['Kaggle_uploads'],'release')
    for item in parity['full_replays']:verify(item['replay'])
    for item in validation['full_series']:verify(item['replay']);verify(item['series'])
    from dm5_release import module
    files,mf=module(NEW/'package.py').verified_member_map(verify(validation['archive']))
    check(files['package-manifest.json']==verify(validation['manifest']).read_bytes() and mf['model_sha256']==validation['model_sha256'],'package manifest')
    inp=dict(root=REMOTE,DM4=RUN,runs=acks,project_id=cfg['project_id'],logical_limit=h['last_server_cap'],datasets=refs)
    server=ssh('inp='+repr(inp)+'\n'+REMOTE_AUDIT,timeout=1250)
    check(server['all_cgroups_empty'] and server['all_project_locks_released'] and server['owned_free_bytes']>=20*GIB and not server['own_running_services'] and not server['active_project_processes'],'server busy')
    h['server_idle']=put(M/'SERVER_FINAL_IDLE.json',server)
    h['audit']=put(M/'SCIENTIFIC_ARCHIVE_AUDIT.json',dict(at=utcnow(),starts=starts,original_files_verified=len(activation['protected_original_files']),server=h['server_idle'],
        PPO=ppo,runtimes=runtime,local_models=deploy,all_original_bytes_preserved=True,verified_dataset_count=len(refs),Kaggle_uploads=0))
    h['status']='verified_shutdown'
    print(h['audit'],server['archive_objects'],server['owned_free_bytes']/GIB)
if __name__=='__main__':controlled('end-audit','engineering',1800,.3,collect)
