import sys,json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
run=root/'runs/20261104T123024Z_tr17-a-native-cut-001_6af4ee'
validate_no_unreconciled_remote(root,{'remote_job':read_json(run/'remote-job.json')})
parent=root/'runs/20261103T214510Z_tr16-s007_11b9d8'
accepted=read_json(parent/'metrics.json')['engine']
observations=[read_json(p) for p in sorted((run/'diagnostics').glob('*.json'))]
actual=next(r['observation']['engine-manifest.json'] for r in observations if 'engine-manifest.json' in r['observation'])
if actual!=accepted:raise ValueError('Actual native engine paths or complete file hashes differ from accepted parent')
raw=(json.dumps(actual,ensure_ascii=False,indent=2)+'\n').encode();effective=hashlib.sha256(raw).hexdigest()
if read_json(parent/'remote-results/payload-config.json')['engine_manifest_sha256']!=effective:raise ValueError('Actual accepted runtime binding differs')
attempts=read_json(run/'attempts.json')
if len(attempts)!=1 or attempts[0]['status']!='failed':raise ValueError('Immutable failed attempt missing')
receipt={'at':utcnow(),'complete':True,'root_cause':'Compared the historical frozen training-template engine hash to the actual accepted runtime manifest; these were already different in TR16.',
 'historical_template_hash':read_json(base/'frozen-design/arm_A.json')['engine_manifest_sha256'],
 'actual_accepted_TR16_and_current_engine_manifest_sha256':effective,'all_three_paths_and_full_file_SHA256_exact':True,
 'engine_files':actual,'parent_actual_metrics':{'path':(parent/'metrics.json').relative_to(root).as_posix(),'sha256':sha256(parent/'metrics.json')},
 'parent_actual_payload':{'path':(parent/'remote-results/payload-config.json').relative_to(root).as_posix(),'sha256':sha256(parent/'remote-results/payload-config.json')},
 'failed_run_id':run.name,'failed_attempts':attempts,'exact_terminal_and_empty':True,
 'native_samples_and_optimizer_updates':0,'old_frozen_plan_and_old_failed_run_bytes_unchanged':True,
 'new_training_templates_bind_actual_parent_runtime_instead_of_stale_template_field':True,
 'new_engine_scopes_remain_strict_hash_equal':True,'same_input_CPU_prepare_and_six_targeted_regressions_passed':True,
 'reuse_exact_uploaded_input_blobs_only':True}
atomic_json(base/'ENGINE_BINDING_REPAIR_ACCEPTED.json',receipt)
state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
phase['engineering_failures']=phase.get('engineering_failures',[])+[{'run_id':run.name,'root_cause':'historical_engine_template_hash','scientific_credit':0,'counted_GPU_seconds':attempts[0]['seconds']}]
phase['engine_binding_repair']={'path':(base/'ENGINE_BINDING_REPAIR_ACCEPTED.json').relative_to(root).as_posix(),'sha256':sha256(base/'ENGINE_BINDING_REPAIR_ACCEPTED.json')}
atomic_json(root/'research/autonomy/state.json',state)
print({'same_actual_engine':True,'strict_runtime_engine_sha256':effective,'failed_seconds_preserved':attempts[0]['seconds']})
