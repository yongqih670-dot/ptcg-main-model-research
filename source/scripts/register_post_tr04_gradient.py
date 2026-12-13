"""One server-only, no-update mechanism diagnostic after invalid TR04."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state)
if state['research_stage']['hypotheses']['TR04']['status']!='invalid':raise RuntimeError('Finish TR04 closure first')
identity='POST_TR04_GRADIENT_DIAGNOSTIC'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Recover registered gradient diagnostic')
ref=read_json(root/'research/autonomy/engineering/latest-gpu-probe-reference.json');probe=read_json(root/ref['path']);selected=probe['selected']
if not selected:raise RuntimeError('No authorized idle GPU; do not register/start new server work')
base=read_json(root/'configs/tr04-cuda-existing-restore.json')
config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file','parent_terminal_evidence','existing_restore_source','original_checkpoint_sha256']}
config.update(job_kind='remote_train_ppo',check_variant='gpu_existing',hypothesis_id=identity,workers=1,
    maximum_attempts=1,engineering_only=True,model_selection_forbidden=True,no_training_updates=True,
    restore_wall_seconds=300,gradient_diagnostic=True,cooperative_resource_control=True,
    gpu_index=selected['index'],gpu_uuid=selected['uuid'],gpu_preflight_evidence={'path':ref['path'],'sha256':sha256(root/ref['path'])},
    success_criteria='No optimizer step, sampling, TR04 restart or promotion. Measure policy/entropy/weighted-value gradient components on first+last complete pendingBO3 with64-decision weighted accumulation; full127model97optimizer and original RNG/inference fresh-process proof remain exact. Cooperative pause only; unknown telemetry yields, no cgroup freeze.')
def evidence(path):
    path=root/path if not isinstance(path,Path) else path
    return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
sources={p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
sources['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py');sources['ptcg_lab/public_cg/metadata.json']=sha256(root/'ptcg_lab/public_cg/metadata.json')
review={'at':utcnow(),'authorization_sha256':state['shared_server_safety']['staged_authorization']['sha256'],
    'actual_environment_evidence':state['hybrid_execution']['remote_environment_evidence'],
    'actual_linux_restore_evidence':state['hybrid_execution']['compact_linux_restore_evidence'],
    'sources':sources,'role':'GPU_no_update_gradient_diagnostic_after_invalid_TR04',
    'requested_wall_seconds_max':300,'TR04_attempts_remain_exhausted':True,'local_targeted_tests_passed':73,
    'server_cooperative_pause_not_yet_accepted_by_runtime':True,'no_relaxation_of_model_information_or_final_criteria':True}
rp=root/'research/autonomy/engineering/post-tr04-gradient-route-20261026.json';atomic_json(rp,review)
state['shared_server_safety']['cuda_restore_entrypoint_review']=evidence(rp)
cp=root/'configs/post-tr04-gradient-diagnostic.json';atomic_json(cp,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['remote_train_ppo'],'maximum_attempts':1,'requested_wall_seconds_max':300,
    'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
    'no_optimizer_steps_or_new_scientific_attempts':True,'old_counts_costs_attempts_and_stops_preserved':True,
    'sample_rule':'First+last of35 immutable complete pending BO3, no selection based on gradient result.',
    'interpretation':'Only descriptive preclip shared gradient ratios/cosines; not competitive strength or Adam-step causality. Use real result to choose one distinct next hypothesis; no TR04 restart.',
    'success_criteria':config['success_criteria']}
pr=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(pr,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False);validate_shared_server_job(root,config,state)
state.update(updated_at=utcnow(),current_phase='POST_TR04_GRADIENT_DIAGNOSTIC_REGISTERED',
    next_action='Run bounded300s server-only no-update gradient diagnostic on one rechecked idle authorized GPU. Monitor cooperative resource control, never cgroup-freeze this new manifest. Retain TR04 invalid/attempts0; choose distinct new hypothesis only from actual diagnostic evidence.')
atomic_json(sp,state)
c=read_json(root/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=state['current_phase'],
    next_action=state['next_action'],original_TR04_next_attempt_cap_seconds=0,original_TR04_remaining_training_attempts=0,
    future_control_repair='Cooperative TrainingControl between collector operations/minibatches; worker telemetry timeout or foreign GPU writes pause request without freezing OS timers. Manual helper chooses cooperative request for admitted new manifests. Local73tests passed, runtime acceptance stillpending.',
    budget_used_snapshot=state['budget_used']);atomic_json(root/'research/autonomy/latest-continuation.json',c)
print({'config':str(cp),'wall_seconds_max':300,'GPU':selected['index'],'optimizer_steps':0,'TR04_restarted':False,'research_run_counter_will_not_change':True})
