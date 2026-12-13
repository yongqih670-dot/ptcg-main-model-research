"""Declare one300s read-only original-TR04 GPU restore, without PPO updates."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job

root=Path(__file__).resolve().parents[1];state_path=root/'research/autonomy/state.json';state=read_json(state_path)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state)
identity='TR04_CUDA_EXISTING_RESTORE'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('CUDA restore task already registered; recover it')
probe=read_json(root/'research/autonomy/engineering/cuda-restore-gpu-preflight-20261025.json');selected=probe['selected']
if not selected or selected['index'] not in [4,5,6,7]:raise RuntimeError('Authorized idle GPU unavailable')
base=read_json(root/'runs/20261025T141941Z_tr04-existing-proof_def36f/config.json')
source=read_json(root/'research/autonomy/engineering/tr04-retained-points-20261025.json');point=source['recovery_points'][-1]
config={key:base[key] for key in ['project_path','project_id','host','port','user','identity_file','parent_terminal_evidence']}
config.update(job_kind='remote_train_ppo',check_variant='gpu_existing',hypothesis_id=identity,
    workers=1,maximum_attempts=1,engineering_only=True,model_selection_forbidden=True,
    restore_wall_seconds=300,gpu_index=selected['index'],gpu_uuid=selected['uuid'],no_training_updates=True,
    original_checkpoint_sha256='34f2a4db2602ccf041ba274c44c286af689aff362bfb79780709af1acddef1f4',
    existing_restore_source={**base['existing_restore_source'],'checkpoint_reference':point['checkpoint'],'cursor':point['cursor']},
    success_criteria='Two fresh same-GPU processes load published originalTR04 full127model97optimizer; exact checkpoint and authoritative last-pending CPU/CUDA RNG draws, finite48logp within original1e-4, exact fresh outputs and no model update/source edits. Old scientific attempt untouched.')
def evidence(relative):return {'path':relative,'sha256':sha256(root/relative)}
sources={p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
sources['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py');sources['ptcg_lab/public_cg/metadata.json']=sha256(root/'ptcg_lab/public_cg/metadata.json')
review={'at':utcnow(),'authorization_sha256':state['shared_server_safety']['staged_authorization']['sha256'],
    'actual_environment_evidence':state['hybrid_execution']['remote_environment_evidence'],
    'actual_linux_restore_evidence':state['hybrid_execution']['compact_linux_restore_evidence'],
    'sources':sources,'role':'gpu_existing_restore_no_updates','long_unattended_training_admitted':False,
    'requested_wall_seconds_max':300,'checkpoint_and_tail_rng_applied_without_reseeding':True,
    'numerical_logp_tolerance_predeclared':1e-4,'fresh_same_GPU_outputs_and_rng_must_be_exact':True,
    'reserved_future_bytes':256*2**20,'resource_profile':'one authorized idle GPU,CPU2,RAM4GiB,swap0,project10GiB/free20GiB,ownIO4MiB/s',
    'local_checks_passed':61,'local_check_command':'unittest tests.test_restore_capsule tests.test_archive_outbox tests.test_archive_state tests.test_archive_protocol tests.test_checkpoint_refs tests.test_training_checkpoint tests.test_server_trial tests.test_shared_server_safety tests.test_systemd_job -q'}
review_path='research/autonomy/engineering/tr04-cuda-restore-route-20261025.json';atomic_json(root/review_path,review)
state['shared_server_safety']['cuda_restore_entrypoint_review']=evidence(review_path)
config_path=root/'configs/tr04-cuda-existing-restore.json';atomic_json(config_path,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'maximum_attempts':1,'allowed_job_kinds':['remote_train_ppo'],'requested_wall_seconds_max':300,
    'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
    'model_selection_forbidden':True,'old_attempts_costs_and_stops_preserved':True,'TR04_scientific_attempt_consumed':False,
    'success_criteria':config['success_criteria']}
plan_path=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(plan_path,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':plan_path.relative_to(root).as_posix(),'preregistration_sha256':sha256(plan_path)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False);validate_shared_server_job(root,config,state)
state['updated_at']=utcnow();state['current_phase']='TR04_CUDA_RESTORE_REGISTERED';state['next_action']='Run registered300s GPU restore proof with immediate idle UUID recheck; no PPO updates or scientific attempt. Then actual live archive/fault acceptance before long training.'
atomic_json(state_path,state)
print({'config':str(config_path),'wall_seconds_max':300,'gpu_index':selected['index'],'gpu_uuid':selected['uuid'],'no_training_updates':True})
