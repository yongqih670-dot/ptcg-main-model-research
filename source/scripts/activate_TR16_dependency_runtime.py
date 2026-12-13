"""Activate full dependencies/byte-exact bounded transport after CPU staging proof."""
from pathlib import Path
import ast,copy,hashlib,json,shutil,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.server_trial_agent import pack_initialization,unpack_initialization
from ptcg_lab.tr16_acceptance_reuse import scientific_sources,envelope,validate_local
D=e.DEST/'confirmed-revision-20261103/dependency-repair'
s=e.idle_state();p=s['forward_phases']['TR16'];assert len(p['training_run_ids'])==4 and p['actual_unique']==520633
proof=read_json(D/'FULL_CPU_PREPARE_ACCEPTED.json')
assert proof['complete'] and proof['CPU_only'] and not proof['CUDA_initialized'] and proof['optimizer_steps']==0
assert (proof['version'],proof['actual_unique'],proof['pending'])==(68,520633,6430)
assert proof['materialize_and_exact_prepare_completed'] and proof['actual_private_environment_native_and_source_bindings_passed']
assert proof['source_agent_sha256']==sha256(R/'ptcg_lab/server_trial_agent.py')
basis=p['acceptance_reuse'];assert scientific_sources(R)==basis['document']['scientific_sources']
old=ast.parse((R/'runs/20261103T051601Z_tr16-s004_6c279c/source/ptcg_lab/server_trial_agent.py').read_text())
new=ast.parse((R/'ptcg_lab/server_trial_agent.py').read_text())
new.body=[node for node in new.body if not (isinstance(node,ast.Import) and any(a.name=='zlib' for a in node.names))
 and not (isinstance(node,ast.FunctionDef) and node.name in ('pack_initialization','unpack_initialization'))
 and not (isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SOURCE_ENVELOPE_MAX' for t in node.targets))]
for node in ast.walk(new):
 if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='initialize' and len(node.args)==1:
  arg=node.args[0]
  if isinstance(arg,ast.Call) and isinstance(arg.func,ast.Name) and arg.func.id=='unpack_initialization':node.args=[arg.args[0]]
assert ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False)
for name in ['continuous_mainline.py','scientific_resume.py']:
 assert sha256(R/'ptcg_lab'/name)==sha256(R/'runs/20261102T234335Z_tr16-s002_45497b/source/ptcg_lab'/name)
cfg=read_json(D/'native-template.candidate.json');files=trial_source_files(R,R,cfg);sources={n:hashlib.sha256(raw).hexdigest() for n,raw in files.items()}
assert sources==read_json(D/'ACCEPTANCE_REUSE.candidate.json')['phase_runtime_sources']
payload={n:{'base64':__import__('base64').b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest()} for n,raw in files.items()}
encoded=pack_initialization({'files':payload});assert unpack_initialization(encoded)['files']==payload
review={'at':utcnow(),'complete':True,'full_CPU_prepare':e.reference(D/'FULL_CPU_PREPARE_ACCEPTED.json'),
 'original_dependency_bytes_restored':True,'reconnect_stop_identity_and_deadline_AST_unchanged':True,
 'only_RPC_initialize_source_map_encoding_changed':True,'decoded_source_bytes_exact':True,'source_JSON_decoded_bytes':encoded['files_zlib']['raw_bytes'],
 'source_JSON_encoded_bytes':len(json.dumps(encoded,separators=(',',':')).encode()),'frame_limit_bytes_unchanged':2**20,
 'local_codec_and_reconnect_tests_passed':22,'PPO_native_scientific_serialization_and_environment_unchanged':True,
 'latest_exact_GPU_restore_still_required_inline':True,'prior_import_only_scope_retracted':e.reference(D/'PACKAGE_SCOPE_RETRACTION.json')}
atomic_json(D/'DIFFERENCES_ACCEPTED.json',review)
native=read_json(D/'framework-v3-native-manifest.candidate.json');atomic_json(D/'framework-v3-native-manifest.json',native)
doc=copy.deepcopy(read_json(D/'ACCEPTANCE_REUSE.candidate.json'));doc.update(at=utcnow(),previous_certificate=basis['reference'],full_dependency_and_transport_difference=e.reference(D/'DIFFERENCES_ACCEPTED.json'))
doc['accepted_evidence']['full_CPU_prepare_and_transport']=e.reference(D/'DIFFERENCES_ACCEPTED.json')
atomic_json(D/'ACCEPTANCE_REUSE.json',doc);reuse=envelope(doc,e.reference(D/'ACCEPTANCE_REUSE.json'))
cfg.update(framework_v3_manifest=e.reference(D/'framework-v3-native-manifest.json'),acceptance_reuse=reuse)
atomic_json(D/'native-template.json',cfg)
p.update(acceptance_reuse=reuse,remote_configuration_template=e.reference(D/'native-template.json'),full_CPU_prepare=e.reference(D/'FULL_CPU_PREPARE_ACCEPTED.json'),
 dependency_and_transport_difference=e.reference(D/'DIFFERENCES_ACCEPTED.json'),package_only_difference_status='superseded_after_actual_prepare_detected_lazy_import',
 next_segment_admission='pending_one_training_raw_after_second_zero_update_failure')
s.update(updated_at=utcnow(),current_phase='TR16_full_dependency_restore_ready',next_action='Full dependency and bounded byte-exact transport fix accepted on CPU. Latest v68 unchanged. Remaining6 raw/48h below50.97h point estimate; prepare minimal train10->11/projectraw74->75 confirmation, no compute or engineering increase.')
atomic_json(R/'research/autonomy/state.json',s);validate_local(R,reuse)
c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=p,budget_snapshot=s['budget_used'],active_run_id=None);atomic_json(R/'research/autonomy/latest-continuation.json',c)
print(json.dumps({'full_dependency_and_transport_activated':True,'latest_unique':520633,'pending':6430,'GPU_exact_restore_pending':True,'source_files':len(files)}))
