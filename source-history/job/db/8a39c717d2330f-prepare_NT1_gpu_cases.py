"""Materialize zero-update arm inference bundles and source-bound CPU/GPU cases."""
import sys,copy,json,hashlib,shutil
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tensor_io import load_torch,atomic_torch_save
from ptcg_lab.nt1_scope import AUTH
from ptcg_lab.nt1_framework import SWITCHES
from ptcg_lab.active_clock import SPEC as CLOCK,AUTH as CLOCK_AUTH
from ptcg_lab.nt1_clock_health import SPEC as HEALTH
from ptcg_lab.nt1_transport import SPEC as TRANSPORT
from ptcg_lab.framework_v2_checkpoint_cadence import load_profile
from ptcg_lab.phase_timing import SPEC as TIMING
from ptcg_lab.nt1_server import trial_source_files
base=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
case_index=sys.argv[1] if len(sys.argv)>1 else '001'
if not case_index.isdigit():raise ValueError('Numeric prospective case index required')
def rel(path):return path.relative_to(root).as_posix()
def ref(path):return {'path':rel(path),'sha256':sha256(path)}
state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
if state.get('active_job') or state.get('active_run_id'):raise ValueError('Prepare new cases only between reconciled jobs')
old=read_json(root/'runs/20261103T214510Z_tr16-s007_11b9d8/config.json')
parent=read_json(base/'frozen-design/arm_D0.json')['parent_export_spec'];source=root/parent['path']
for arm in ('D0','D1'):
 folder=root/f'agents/learned/nt1-{arm.lower()}-fork-v120'
 folder.mkdir(exist_ok=True,parents=True)
 for path in source.rglob('*'):
  if path.is_file() and '__pycache__' not in path.parts and path.suffix!='.pyc' and path.name not in ('model.pt','spec.json','provenance.json'):
   dest=folder/path.relative_to(source);dest.parent.mkdir(exist_ok=True,parents=True)
   if not dest.exists():shutil.copyfile(path,dest)
   if sha256(dest)!=sha256(path):raise ValueError('Fork asset changed')
 value=load_torch(root/phase['arms'][arm]['CPU_fork_candidate']['path'],map_location='cpu',weights_only=False)
 if not (folder/'model.pt').exists():
  if arm=='D0':shutil.copyfile(source/'model.pt',folder/'model.pt')
  else:atomic_torch_save(folder/'model.pt',value['model'])
 spec=copy.deepcopy(parent);spec.update(id=f'nt1-{arm.lower()}-fork-v120',path=rel(folder),kind='zone_memory_rl' if arm=='D1' else 'transformer_rl',
  model_sha256=sha256(folder/'model.pt'),NT1_arm=arm,scientific_training_decisions=0)
 if arm=='D1':spec.update(model_extensions=value['model_extensions'],feature_schema='zone-gru-v2')
 atomic_json(folder/'spec.json',spec)
 design=read_json(base/f'frozen-design/arm_{arm}.json')
 actual_parent=read_json(root/'runs/20261103T214510Z_tr16-s007_11b9d8/remote-results/payload-config.json')
 training={'hypothesis_id':'NT1','NT1_arm':arm,'bundle_path':rel(folder),'parent_model_sha256':spec['model_sha256'],
  'seed':2026110901,'target_decisions':1039244,'ppo':design['ppo'],'model_extensions':value['model_extensions'],
  'amp':False,'sampling_device':'cpu','engine_manifest_sha256':actual_parent['engine_manifest_sha256'],
  'league':{'weights':design['league']['weights'],'fixed_opponents':[],
    'history_startup':'latest_frozen_learner',**({'history_window':8} if arm=='D1' else {})}}
 training_id=hashlib.sha256(json.dumps(training,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]
 training_path=base/f'training-{arm}-{training_id}.json'
 if training_path.exists():
  if read_json(training_path)!=training:raise ValueError('Immutable training conflict')
 else:atomic_json(training_path,training)
 phase['arms'][arm]['training_template']=ref(training_path)
 phase['arms'][arm]['start_inference_candidate']=ref(folder/'spec.json')
phase['active_clock_authorization']=CLOCK_AUTH
atomic_json(root/'research/autonomy/state.json',state)
# Native source closure is bound after the candidate modules are assembled.
probe={'forward_phase':'NT1','check_variant':'nt1_native'}
files=trial_source_files(root,root,probe)
bound={'schema':1,'authority':AUTH,'optimizations':SWITCHES,'stage':'NT1',
 'runtime_sources':{k:hashlib.sha256(v).hexdigest() for k,v in files.items()},
 'teacher_commit':'94147fb4b1f2779fdba2fb31220d14d01f023c86','status':'engineering_candidate_not_scientific_acceptance'}
source_id=hashlib.sha256(json.dumps(bound,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:20]
manifest=base/f'NT1-runtime-{source_id}.json'
if manifest.exists():
 if read_json(manifest)!=bound:raise ValueError('Immutable runtime candidate conflict')
else:atomic_json(manifest,bound)
registry=read_json(root/'research/autonomy/NT1-approved-configurations.json')
for arm in ('D0','D1'):
 keep=['project_id','host','port','user','identity_file','server_project_root','server_resource_profile',
  'audit_config_template','audit_config_template_sha256','storage_profile','HDD2_migration_acceptance',
  'HDD2_production_archive_acceptance','CPU_sampler_acceptance','ACK_lag_barrier_acceptance']
 config={k:copy.deepcopy(old[k]) for k in keep}
 gpu=read_json(base/'INITIAL_SERVER_RESOURCE_OBSERVATION.json')
 # Start can reselect an actually free authorized card; UUID is rechecked by service.
 config.update(project_path=str(root),forward_phase='NT1',hypothesis_id='NT1',budget_hypothesis_id='NT1',
  job_kind='remote_train_ppo',check_variant='nt1_native',workers=1,maximum_attempts=1,
  engineering_only=True,NT1_engineering_case='cut',NT1_arm=arm,NT1_authorization=AUTH,NT1_protocol=phase['protocol'],
  training_wall_seconds=3600,model_selection_forbidden=True,sampling_device='cpu',gpu_index=4,gpu_uuid=None,
  authorized_gpu_indices=[4,5,6,7],shared_capacity=phase['resource_profile'],
  active_clock=CLOCK,active_clock_health_publication=HEALTH,NT1_transport_reconnect=TRANSPORT,
  framework_v2_checkpoint_cadence=load_profile(root),framework_v3_manifest=ref(manifest),reserved_future_bytes=2*2**30,
  training_config_template=phase['arms'][arm]['training_template']['path'],training_config_template_sha256=phase['arms'][arm]['training_template']['sha256'],
  NT1_fork_input={**phase['arms'][arm]['CPU_fork_candidate'],'bytes':(root/phase['arms'][arm]['CPU_fork_candidate']['path']).stat().st_size},
  require_exact_restored_GPU_state=True,online_archive_enabled=True)
 config['phase_timing']=TIMING
 catalog=read_json(root/phase['parent_archive_catalog']['path'])
 needed={'0bf67e851100c2822618cc19b4c25772621fe5dd3c28fdee829e2a3b17b30110',parent['model_sha256']}
 config['local_archive_sources']=[row for row in catalog['objects'] if row['sha256'] in needed]
 if arm=='D0' and case_index=='002':
  failed=root/'runs/20261104T123024Z_nt1-a-native-cut-001_6af4ee'
  config['NT1_input_capsule']={'run_id':failed.name,'manifest_sha256':sha256(failed/'remote-training-manifest.json')}
 path=base/f'configs/nt1-{arm.lower()}-native-cut-{case_index}.json'
 if path.exists() and read_json(path)!=config:raise ValueError('Prospective case path already contains different bytes')
 atomic_json(path,config)
 digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 registry['configs'][digest]={'path':rel(path),'purpose':f'Actual {arm} zero-fork/native cut engineering, no science','registered_at':utcnow()}
cpu={'project_path':str(root),'forward_phase':'NT1','hypothesis_id':'NT1','budget_hypothesis_id':'NT1',
 'job_kind':'compact_audit','audit_variant':'nt1_cadence','workers':1,'maximum_attempts':1,'engineering_only':True,
 'NT1_authorization':AUTH,'NT1_protocol':phase['protocol'],'training_wall_seconds':1800,
 'native_candidate_config':rel(base/f'configs/nt1-a-native-cut-{case_index}.json')}
path=base/f'configs/nt1-cpu-runtime-candidate-{case_index}.json';atomic_json(path,cpu)
digest=hashlib.sha256(json.dumps(cpu,sort_keys=True,separators=(',',':')).encode()).hexdigest()
registry['configs'][digest]={'path':rel(path),'purpose':'CPU source transport, cadence, scope and shared-route regressions','registered_at':utcnow()}
atomic_json(root/'research/autonomy/NT1-approved-configurations.json',registry)
atomic_json(base/'GPU_CANDIDATES_PREPARED.json',{'at':utcnow(),'runtime_manifest':ref(manifest),
 'case_index':case_index,'source_count':len(files),'source_bytes':sum(map(len,files.values())),'GPU_or_science_started':False})
print(json.dumps({'source_count':len(files),'source_bytes':sum(map(len,files.values())),'configs_prepared':2}))
