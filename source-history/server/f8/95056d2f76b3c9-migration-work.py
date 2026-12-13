import json,os,pathlib,sys,hashlib,subprocess,zipfile
root=pathlib.Path('/srv/storage4/project_user/ptcg-hybrid-v3');job=root/'jobs'/'20261112T162824Z_pb2-hdd4_accept_633f17';control=job/'control';sys.path.insert(0,str(control));os.chdir(control)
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
