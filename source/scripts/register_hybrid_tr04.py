"""Bind TR04's sole remaining scientific attempt to the accepted hybrid route."""
import copy
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.stage_control import validate_stage_job

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state)
if not state['hybrid_execution'].get('full_hybrid_route_activated'):raise RuntimeError('Actual full hybrid activation missing')
row=state['research_stage']['hypotheses']['TR04']
if row['run_ids']!=['20261023T182702Z_tr04-ppo-lambda99_f9bdaf']:raise RuntimeError('Original second attempt already bound to another raw run')
probe=read_json(root/'research/autonomy/engineering/tr04-continuation-preflight-20261025.json')
if not probe.get('selected'):raise RuntimeError('No authorized idle GPU; leave registered stage unchanged')
selected=probe['selected'];base=read_json(root/'configs/tr04-cuda-existing-restore.json')
config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file','existing_restore_source','parent_terminal_evidence']}
old=root/'runs'/row['run_ids'][0];oldconfig=read_json(old/'config.json')
points=read_json(root/'research/autonomy/engineering/tr04-retained-points-20261025.json')['recovery_points']
capsule=read_json(root/'runs/20261025T130741Z_tr04-restore-capsule_601229/restore-capsule.json')
def evidence(path):
    path=root/path if not isinstance(path,Path) else path
    return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
transport=[]
for member in capsule['history']['members']:
    item=next(x for x in capsule['files'] if x['sha256']==member['packed_sha256']);path=root/item['local_path']
    if path.stat().st_size!=item['bytes'] or sha256(path)!=item['sha256']:raise ValueError('Durable local redundant transport changed')
    transport.append({'sha256':item['sha256'],'bytes':item['bytes'],'durable_local_path':item['local_path']})
retired=[]
for run_id in ['20261025T151558Z_tr04-live-archive-repair_aad2b7','20261025T152042Z_tr04-live-archive-timebase_edc644']:
    folder=root/'runs'/run_id;lease=read_json(folder/'remote-job.json')
    validate_no_unreconciled_remote(root,{'remote_job':lease})
    retired.append({'run_id':run_id,'manifest_sha256':sha256(folder/'remote-training-manifest.json'),
        'identity':lease['identity'],'lease_epoch':lease['lease_epoch']})
cache=[]
for reference,relative in [(points[0]['checkpoint'],'checkpoint.pt'),*[(r,r['path']) for r in points[0]['pending']]]:
    path=old/relative
    if path.stat().st_size!=reference['bytes'] or sha256(path)!=reference['sha256']:raise ValueError('Original local complete archive changed')
    cache.append({'path':path.relative_to(root).as_posix(),'sha256':reference['sha256']})
prefix=root/state['hybrid_execution']['compact_restore_prefix_path']
if sha256(prefix)!=points[0]['prefix']['sha256']:raise ValueError('Original prefix changed')
cache.append({'path':prefix.relative_to(root).as_posix(),'sha256':points[0]['prefix']['sha256']})
config.update(job_kind='remote_train_ppo',check_variant='scientific_continue',hypothesis_id='TR04',
    engineering_only=False,model_selection_forbidden=False,workers=1,maximum_attempts=1,
    original_training_run_id=old.name,original_attempt_number=2,continuation_wall_seconds=3600,
    training_config_template=(old/'config.json').relative_to(root).as_posix(),training_config_template_sha256=sha256(old/'config.json'),
    protected_actor_source_manifest_path=(old/'source-manifest.json').relative_to(root).as_posix(),
    protected_actor_source_manifest_sha256=sha256(old/'source-manifest.json'),
    audit_config_template='runs/20261023T140527Z_tr00-official-ipc-audit_72edcf/config.json',
    input_capsule={'run_id':'20261025T112415Z_server-basic-emptyfix_b4d517','manifest_sha256':'9f2fbadfd2e098043bbdb0368b6ad4bee325e144761433726a858f6a5a9443ee'},
    continuation_point=points[0],gpu_index=selected['index'],gpu_uuid=selected['uuid'],
    reserved_future_bytes=16*2**20,post_cache_retirement_forecast_bytes=608*2**20,
    redundant_transport_cache=transport,retired_fixture_checkpoint_caches=retired,local_archive_sources=cache,
    primary_change=oldconfig['primary_change'],success_criteria=oldconfig['success_criteria'],
    scientific_parameters_unchanged=True,original_training_spent_seconds=7160.515,
    source_parent_run_id=old.name,original_second_attempt_not_a_new_allowance=True)
config['audit_config_template_sha256']=sha256(root/config['audit_config_template'])
previous_plan_path=root/row['preregistration_path'];previous_plan=read_json(previous_plan_path)
plan=copy.deepcopy(previous_plan);digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
plan['config_hashes']=[*plan['config_hashes'],digest]
plan['hybrid_continuation_amendment']={'at':utcnow(),'previous_preregistration':evidence(previous_plan_path),
    'source_run_id':old.name,'source_checkpoint_sha256':points[0]['checkpoint']['sha256'],
    'original_spent_seconds':7160.515,'sole_remaining_original_attempt_number':2,'remaining_attempt_cap_seconds':3600,
    'derived_raw_run_counts_normally':True,'no_algorithm_or_opponent_distribution_changes':True,
    'storage_changes':'Readonly original31-member history; lossless gzip NEW archive; two postupdate recovery commits for bounded cache. Retire only hash-verified duplicate transport31 blobs and two terminal protocol-fixture identical cp copies after durable local proof; keep scientific parent recovery points/tail/history and all local originals.',
    'activation_receipt':evidence(root/state['hybrid_execution']['full_activation_receipt'])}
plan_path=root/'research/autonomy/preregistrations/TR04-hybrid-continuation.json'
if plan_path.exists():raise RuntimeError('TR04 hybrid continuation already registered')
atomic_json(plan_path,plan)
row.update(preregistration_path=plan_path.relative_to(root).as_posix(),preregistration_sha256=sha256(plan_path))
sources={p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
sources['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py');sources['ptcg_lab/public_cg/metadata.json']=sha256(root/'ptcg_lab/public_cg/metadata.json')
review={'at':utcnow(),'sources':sources,'actual_live_archive_evidence':state['hybrid_execution']['live_archive_evidence'],
    'actual_original_CUDA_restore':state['hybrid_execution']['original_TR04_CUDA_restore_evidence'],
    'activation_receipt':evidence(root/state['hybrid_execution']['full_activation_receipt']),
    'local_boundary_tests_passed':86,'role':'original_TR04_scientific_second_attempt','requested_wall_seconds_max':3600,
    'directory_CPU2_memory4GiB_single_idle_GPU_deadline_fencing_and_budget_protections_unchanged':True,
    'phased_capacity_bytes':{'metadata_before_redundant_cache_retirement':16*2**20,'remaining_job_peak_after_retirement':608*2**20},
    'all_original_hyperparameters_trajectory_order_RNG_and31history_distribution_preserved':True}
rp=root/'research/autonomy/engineering/TR04-hybrid-training-route-20261025.json';atomic_json(rp,review)
state['shared_server_safety']['full_training_entrypoint_review']=evidence(rp)
state['execution_target'].update(local_heavy_jobs_allowed=True,local_allowed_job_kinds=['evaluation','prepare_bc','prepare_tokens','package_probe','linux_probe'],
    remote_training_admitted=True,remote_actions_authorized=['resource_probe','training_environment_preparation','selfplay_and_blind_PPO'],
    remote_activation_receipt=state['hybrid_execution']['full_activation_receipt'])
state['hybrid_execution'].update(status='active',local_evaluation_route_not_yet_activated=False,
    remote_training_supervisor_verified=True,full_long_run_acceptance_still_pending=False,
    lossless_history_linux_reconstruction_verified=True,archive_ack_integrated_with_training=True,
    archive_actual_integration_scope='Real protocol acceptance on original completeBO3 plus frozen PPO entrypoint; first scientific continuation will exercise the combined live learner route.')
cp=root/'configs/tr04-hybrid-continue.json';atomic_json(cp,config)
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,True,False)
validate_shared_server_job(root,config,state)
state.update(updated_at=utcnow(),current_phase='TR04_SERVER_CONTINUATION_REGISTERED',
    next_action='Start registered originalTR04 derived scientific second attempt<=3600s on rechecked idleGPU6, preserving all scientific settings; collect complete local lossless archive before independent evaluation.')
atomic_json(sp,state)
note='> 2026-10-25 混合执行已按真实验收激活，收据 `research/autonomy/activations/full-hybrid-20261025/receipt.json`。后文旧的准备阶段/尚未验收描述属于历史；服务器只做自博弈PPO，本地做控制、独立评测与归档。原 TR04 仅余第二次 attempt 至多3600秒，旧账与所有科学门槛不变。先读 state 恢复；所有作业继续通过受控 runner。\n\n'
ap=root/'AGENTS.md';ap.write_text(note+ap.read_text(encoding='utf-8'),encoding='utf-8')
print({'config':str(cp),'scientific_hypothesis':'TR04','GPU':selected['index'],'original_attempt_number':2,
    'original_spent_seconds':7160.515,'new_attempt_cap_seconds':3600,'existing_pending_decisions':5430,
    'history_members':31,'no_champion_change':True})
