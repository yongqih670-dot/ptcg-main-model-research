"""Use the new environment for exact CPU recovery and one frozen native BO3."""
from pathlib import Path
import argparse,base64,hashlib,io,json,os,subprocess,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.storage_profile import OLD,NEW,ACTIVE,PROJECT,validate
FOLDER=ROOT/'research/autonomy/activations/PB2-HDD4-migration-20261112'


def profile(overlap):
    authority={'path':'research/autonomy/authorizations/PB2-HDD4-migration-20261112.json','sha256':sha256(ROOT/'research/autonomy/authorizations/PB2-HDD4-migration-20261112.json')}
    result={'schema':'ptcg_HDD4_PB2_storage_v1','project_id':PROJECT,'root':ACTIVE,'hard_max_bytes':(700 if overlap else 304)*2**30,'warning_bytes':(600 if overlap else 264)*2**30,'free_reserve_bytes':20*2**30,'retained_roots':[OLD,NEW],'authority':authority,'authority_canonical_sha256':hashlib.sha256(json.dumps(authority,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'temporary_full_copy_overlap':overlap}
    return validate(result,ACTIVE)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
    run=ROOT/'runs'/args.run;assert os.environ['PTCG_PB2_RUN']==args.run and run.parent==ROOT/'runs'
    state=read_json(ROOT/'research/autonomy/state.json');phase=state['forward_phases']['PB2'];arm=phase['arms']['OPPONENT_BC']
    migration=phase['HDD4_migration'];copyrun=ROOT/'runs'/migration['copy_run_id'];copy=read_json(copyrun/'metrics.json')
    assert copy['complete'] and copy['original_source_retained'] and arm['training_finished']
    assert sha256(copyrun/'full-copy-manifest.json.gz')==copy['manifest_sha256']
    native_binary='.venv/lib/python3.12/site-packages/kaggle_environments/envs/cabt/cg/libcg.so'
    original_metrics=read_json(ROOT/'runs'/arm['latest_scientific_source']/'metrics.json')
    binary=original_metrics['engine']['files']['libcg.so']
    assert binary['path']==NEW+'/'+native_binary
    native=ROOT/'research/autonomy/activations/PB2-coverage-20261111/native-development-v1'
    plan=read_json(ROOT/'research/autonomy/activations/PB2-coverage-20261111/FROZEN_NATIVE_DEVELOPMENT_PLAN.json')
    schedule=read_json(native/'FROZEN_BOUND_SCHEDULE.json')
    done={int(p.stem) for p in (native/'results').glob('*.json')}
    sid=next(i for i in range(schedule['series_count']) if i not in done)
    policy=plan['policies'][sid//plan['BO3_per_policy']];bound=next(x for x in schedule['policies'] if x['policy_id']==policy['policy_id'])
    spec=read_json(ROOT/bound['spec_ref']['path']);assert sha256(ROOT/bound['spec_ref']['path'])==bound['spec_ref']['sha256']
    anchor=read_json(ROOT/'agents/learned/pb2-shared-support-v1/spec.json')
    record={**policy,'spec':spec,'series_id':sid,'local_series':sid%plan['BO3_per_policy']}
    evaluation={'candidate':anchor,'policy_seed':2026111110,'workers':1,'save_all_replays':True,'environment_seed_exposed':False,'paired_environment_replay_claimed':False}
    lease=read_json(ROOT/'runs'/arm['latest_scientific_source']/'remote-job.json')
    parameters={'run_id':args.run,'deadline_unix':float(os.environ['PTCG_PB2_DEADLINE']),'root':ACTIVE,'source_root':NEW,'profile':profile(True),'source_run_id':arm['latest_scientific_source'],'source_epoch':lease['lease_epoch'],'source_index_sha256':arm['latest_source_v2']['index_sha256'],'source_point':arm['latest_source_v2']['point'],'evaluation':evaluation,'record':record,'expected_git':read_json(FOLDER/'READONLY_PREFLIGHT.json')['observed'],'native_binary':native_binary,'native_binary_sha256':binary['sha256']}
    # Deliver current Python source and just the two exact, already frozen policies.
    files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    files['scripts/pb2_native_coverage.py']=ROOT/'scripts/pb2_native_coverage.py'
    files['ptcg_lab/public_cg/metadata.json']=ROOT/'ptcg_lab/public_cg/metadata.json'
    for folder in {ROOT/anchor['path'],ROOT/spec['path']}:
        for p in folder.rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc':files[p.relative_to(ROOT).as_posix()]=p
    data=io.BytesIO();mapping=[]
    with zipfile.ZipFile(data,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for name,path in sorted(files.items()):
            assert not path.is_symlink() and path.resolve().is_relative_to(ROOT)
            raw=path.read_bytes();archive.writestr(name,raw);mapping.append({'path':name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
    packed=data.getvalue();atomic_json(run/'FROZEN_WORK_INPUTS.json',{'at':utcnow(),'source_copy_manifest_sha256':copy['manifest_sha256'],'source_seal':arm['latest_state_seal'],'one_original_development_series_id':sid,'record':record,'file_map':mapping,'zip_sha256':hashlib.sha256(packed).hexdigest(),'source_models_and_math_not_retrained':True})
    worker=r'''import json,os,pathlib,sys,hashlib,subprocess,zipfile
root=pathlib.Path(ROOT_PATH);job=root/'jobs'/RUN_ID;control=job/'control';sys.path.insert(0,str(control));os.chdir(control)
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
p=read_json(job/'probe-inputs.json')
assert os.getuid()==1005 and sys.prefix==str(root/'.venv') and sys.executable.startswith(str(root/'.venv/bin/'))
assert not any(x.startswith(p['source_root']) for x in sys.path)
import torch
torch.set_num_threads(1)
assert os.environ.get('CUDA_VISIBLE_DEVICES')==''
assert pathlib.Path(torch.__file__).is_relative_to(root/'.venv')
from ptcg_lab.server_workspace import owned_root,admit
owned_root(root,p['profile']['project_id']);capacity=admit(root,128*2**20)
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*a):return subprocess.run(['git','-C',str(root/'code'),*a],capture_output=True,text=True,check=True,timeout=15,env=env).stdout
assert git('rev-parse','HEAD').strip()==p['expected_git']['git_head'] and git('show-ref')==p['expected_git']['git_refs'] and git('status','--porcelain=v1')==''
assert git('rev-parse','--show-toplevel').strip()==str(root/'code')
assert not (root/'code/.git/objects/info/alternates').exists()
assert sha256(root/p['native_binary'])==p['native_binary_sha256']
from ptcg_lab.tr16_source import read_full
value,point,refs=read_full(root/'jobs'/p['source_run_id'],p['source_run_id'],p['source_epoch'],p['source_index_sha256'])
assert point==p['source_point'] and value['model_state_revision']==869
s=value['supervised_state'];assert s['positive_optimizer_steps']==869 and s['complete_training_BO3']==993 and s['nonforced_exposures']==267724 and s['finished']
recovery={'complete':True,'CPU_only':True,'source_run_id':p['source_run_id'],'point':point,'complete_state_semantic_sha256':value['state_semantic_sha256'],'model_Adam_all_serialized_RNG_cursor_preserved':True,'GPU_RNG_application_not_repeated_for_storage_only_change':True,'optimizer_steps_executed':0,'BC_complete_BO3':s['complete_training_BO3'],'BC_positive_steps':s['positive_optimizer_steps']}
atomic_json(job/'LATEST_CPU_RECOVERY.json',recovery);del value
from scripts.pb2_native_coverage import worker
native=job/'native-series';native.mkdir(mode=0o700);row=worker(p['evaluation'],p['record'],str(native))
row['actual_host_scope']='Linux HDD4 migrated project environment; one original frozen development BO3';atomic_json(native/'results'/('%05d.json'%row['series_id']),row)
loaded_old={name:str(module.__file__) for name,module in sys.modules.items() if getattr(module,'__file__',None) and '/ptcg-hybrid-v3/' in str(module.__file__) and not str(module.__file__).startswith(str(root)+'/')}
assert not loaded_old,loaded_old
old_mappings=[line for line in pathlib.Path('/proc/self/maps').read_text().splitlines() if '/ptcg-hybrid-v3/' in line and str(root)+'/' not in line]
assert not old_mappings,old_mappings
good=row['result']!='error' and not row['policy_invalid_count'] and not row['internal_random_fallback_count']
result={'at':utcnow(),'complete':good,'root':str(root),'python_prefix':sys.prefix,'torch_version':torch.__version__,'CPU_recovery':recovery,'no_imported_project_modules_or_mapped_libraries_from_old_disks':True,'runtime_package_locations':{name:str(sys.modules[name].__file__) for name in ['torch','kaggle_environments','ptcg_lab']},'Git_HEAD_and_all_refs_and_clean_worktree_preserved':True,'native_binary_SHA256_preserved':True,'actual_frozen_development_BO3_id':row['series_id'],'actual_BO3_result':row['result'],'invalid_actions':row['policy_invalid_count'],'random_fallbacks':row['internal_random_fallback_count'],'original_math_native_model_unchanged':True,'new_GPU_work':0,'capacity':capacity}
atomic_json(job/'metrics.json',result)
with zipfile.ZipFile(job/'native-series.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
 for f in native.rglob('*'):
  if f.is_file():z.write(f,f.relative_to(native).as_posix())
if not good:raise RuntimeError('Actual new-location BO3 was not reliable; retain failure and source copy')
'''.replace('ROOT_PATH',repr(ACTIVE)).replace('RUN_ID',repr(args.run)).encode()
    config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json');unit='ptcg-hybrid-hdd4-work-'+args.run.rsplit('_',1)[-1]+'.service';job=ACTIVE+'/jobs/'+args.run
    def rpc(code,timeout=60,*,retry_safe=False):
        for attempt in range(3 if retry_safe else 1):
            try:
                x=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=timeout)
                if x.returncode==0:return json.loads(x.stdout)
                detail=x.stderr[-5000:];status=x.returncode
            except subprocess.TimeoutExpired as exc:detail=str(exc);status=None
            with (run/'ssh-errors.log').open('a',encoding='utf-8') as f:f.write(utcnow()+' attempt='+str(attempt+1)+' '+detail+'\n')
            if not retry_safe or status not in (None,255) or attempt==2 or time.time()+timeout+10>float(os.environ['PTCG_PB2_DEADLINE']):
                raise RuntimeError('Original bounded RPC failed; preserve existing service, rows and fees; never reinitialize the case')
            time.sleep(3)
    # Only copied active environment entry points and current root metadata change.
    setup=r'''import pathlib,json,os,base64,zipfile,io,hashlib,subprocess,signal,time
signal.alarm(150)
p=PARAMETERS;root=pathlib.Path(p['root']);source=pathlib.Path(p['source_root']);assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':p['profile']['project_id'],'uid':1005,'root':str(root)}
job=root/'jobs'/p['run_id'];job.mkdir(mode=0o700);control=job/'control';control.mkdir(mode=0o700);before=job/'before-activation';before.mkdir(mode=0o700)
def write(f,raw):
 f.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with f.open('xb') as s:s.write(raw);s.flush();os.fsync(s.fileno())
def replace(f,raw):
 t=f.with_name(f.name+'.hdd4-incoming');write(t,raw);os.chmod(t,f.stat().st_mode&0o777);os.replace(t,f)
packed=base64.b64decode(PACKED,validate=True);assert hashlib.sha256(packed).hexdigest()==ZIP_SHA
with zipfile.ZipFile(io.BytesIO(packed)) as z:
 for info in z.infolist():
  rel=pathlib.Path(info.filename);assert not rel.is_absolute() and '..' not in rel.parts
  write(control/rel,z.read(info))
changes=[];candidates=[root/'.venv/pyvenv.cfg',*[f for f in (root/'.venv/bin').iterdir() if f.is_file() and not f.is_symlink()]]
for pattern in ['*.pth','*.egg-link','__editable__*_finder.py','sitecustomize.py','usercustomize.py']:candidates+=list((root/'.venv/lib/python3.12/site-packages').glob(pattern))
for f in candidates:
 assert f.resolve().is_relative_to(root/'.venv') and not f.is_symlink()
 if f.stat().st_size>2*2**20:continue
 old=f.read_bytes()
 if str(source).encode() not in old:continue
 new=old.replace(str(source).encode(),str(root).encode());rel=f.relative_to(root)
 write(before/'environment-originals'/rel,old);replace(f,new);changes.append({'path':str(rel),'before_sha256':hashlib.sha256(old).hexdigest(),'after_sha256':hashlib.sha256(new).hexdigest()})
for f,new in [(root/'.ptcg-storage.json',(json.dumps(p['profile'],indent=2)+'\n').encode()),(root/'control/ptcg_lab/storage_profile.py',(control/'ptcg_lab/storage_profile.py').read_bytes())]:
 write(before/f.name,f.read_bytes());replace(f,new)
write(job/'ENVIRONMENT_ADAPTATION.json',json.dumps({'changes':changes,'historical_job_receipts_and_Git_not_modified':True}).encode())
write(job/'probe-inputs.json',json.dumps(p).encode());write(control/'migration-work.py',base64.b64decode(WORKER));(job/'tmp/home').mkdir(mode=0o700,parents=True)
remaining=int(p['deadline_unix']-time.time())-30;assert 60<remaining<=1800
command=['systemd-run','--user','--quiet','--unit='+UNIT,'--service-type=exec','--expand-environment=no','--remain-after-exit','--working-directory='+str(control),'--property=RuntimeMaxSec='+str(remaining),'--property=TimeoutStopSec=45s','--property=KillMode=control-group','--property=SendSIGKILL=yes','--property=MemoryMax='+str(8*2**30),'--property=MemorySwapMax=0','--property=TasksMax=64','--property=CPUQuota=100%','--property=CPUWeight=20','--property=Nice=10','--property=UMask=0077','--property=StandardOutput=append:'+str(job/'stdout.log'),'--property=StandardError=append:'+str(job/'stderr.log'),'--setenv=CUDA_VISIBLE_DEVICES=','--setenv=PYTHONDONTWRITEBYTECODE=1','--setenv=OMP_NUM_THREADS=1','--setenv=MKL_NUM_THREADS=1','--setenv=PTCG_JOB_RUN_ID='+p['run_id'],'--setenv=PYTHONNOUSERSITE=1','--setenv=HOME='+str(job/'tmp/home'),'--setenv=TMPDIR='+str(job/'tmp'),'--setenv=XDG_CACHE_HOME='+str(job/'tmp/cache'),str(root/'.venv/bin/python'),'-B',str(control/'migration-work.py')]
subprocess.run(command,capture_output=True,text=True,check=True,timeout=15)
s=subprocess.run(['systemctl','--user','show',UNIT,'-p','InvocationID','-p','ExecMainStartTimestampMonotonic'],capture_output=True,text=True,check=True,timeout=10);props=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
print(json.dumps({'unit':UNIT,'invocation_id':props['InvocationID'],'start_monotonic':props['ExecMainStartTimestampMonotonic'],'environment_changes':changes}))
'''.replace('PARAMETERS',repr(parameters)).replace('PACKED',repr(base64.b64encode(packed).decode())).replace('ZIP_SHA',repr(hashlib.sha256(packed).hexdigest())).replace('WORKER',repr(base64.b64encode(worker).decode())).replace('UNIT',repr(unit))
    started=rpc(setup,180);atomic_json(run/'remote-job.json',started)
    status=r'''import pathlib,json,subprocess,signal
signal.alarm(20)
h=HANDLE;job=pathlib.Path(JOB)
s=subprocess.run(['systemctl','--user','show',h['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10);d=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
assert d['InvocationID']==h['invocation_id'] and d['ExecMainStartTimestampMonotonic']==h['start_monotonic']
terminal=d['ActiveState'] in ('failed','inactive') or d['ActiveState']=='active' and d['SubState']=='exited'
if terminal and d['ControlGroup']:
 cg=pathlib.Path('/sys/fs/cgroup')/d['ControlGroup'].lstrip('/');assert not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
o={'terminal':terminal,'properties':d}
for name in ['metrics.json','LATEST_CPU_RECOVERY.json']:
 f=job/name
 if f.exists():o[name]=json.loads(f.read_text())
if terminal:o['stderr_tail']=(job/'stderr.log').read_text()[-5000:]
print(json.dumps(o))
'''.replace('HANDLE',repr(started)).replace('JOB',repr(job))
    while True:
        row=rpc(status,30,retry_safe=True);atomic_json(run/'progress.json',dict(row,at=utcnow()))
        if row['terminal']:break
        time.sleep(10)
    atomic_json(run/'remote-terminal.json',row)
    if row['properties']['Result']!='success' or row['properties']['ExecMainStatus']!='0' or not row.get('metrics.json',{}).get('complete'):raise RuntimeError('Actual migration recovery/work failed; source copy retained')
    response=rpc("import pathlib,json,base64,hashlib\np=pathlib.Path("+repr(job+'/native-series.zip')+")\nb=p.read_bytes();assert len(b)<16*2**20\nprint(json.dumps({'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()}))",60,retry_safe=True)
    packed=base64.b64decode(response['base64'],validate=True);assert hashlib.sha256(packed).hexdigest()==response['sha256'];(run/'native-series.zip').write_bytes(packed)
    with zipfile.ZipFile(io.BytesIO(packed)) as z:
        for item in z.infolist():
            rel=Path(item.filename);assert not rel.is_absolute() and '..' not in rel.parts
            dst=native/rel;assert not dst.exists();dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(z.read(item))
    result={**row['metrics.json'],'actual_original_development_BO3_retained_locally':True,'new_location_environment_adaptations':started['environment_changes'],'copy_manifest_sha256':copy['manifest_sha256'],'old_source_release_now_eligible_but_not_yet_done':True}
    atomic_json(run/'metrics.json',result);print({'complete':True,'new_root':ACTIVE,'exact_CPU_recovery_revision':869,'actual_development_BO3':sid,'Git_preserved':True},flush=True)

if __name__=='__main__':main()
