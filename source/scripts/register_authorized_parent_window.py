"""Record the human's one additional 600s zero-update acceptance window."""
import copy
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.prepared_parent_verify import validate_local
from ptcg_lab.stage_control import validate_stage_job

sp=ROOT/'research/autonomy/state.json';state=read_json(sp)
assert not state.get('active_job') and not state.get('active_run_id')
assert not (ROOT/'research/autonomy/job.lock').exists()
assert state['controller_thread_id']=='00000000-0000-0000-0000-eae5e339ca7f'
name='CONTINUOUS_PREPARED_PARENT_NUMERIC_VERIFY_AUTHORIZED_WINDOW'
assert name not in state['research_stage']['engineering_tasks']
request=ROOT/'research/proposals/continuous_mainline_v1/ENGINEERING_WINDOW_REQUEST.json'
assert sha256(request)=='7777e8c5744b167da4d53f9ffb56aa63cf90524df2007c19792c36f72b143768'
approval=ROOT/'research/autonomy/authorizations/continuous-parent-extra-600s-20261027.json'
assert not approval.exists()
atomic_json(approval,{'at':utcnow(),'source':'Direct human reply in current chat to the exact engineering-window request',
    'controller_thread_id':state['controller_thread_id'],'user_text':'允许',
    'request_path':request.relative_to(ROOT).as_posix(),'request_sha256':sha256(request),
    'GPU_job_seconds_max':600,'maximum_new_engineering_launches':1,
    'new_games':0,'optimizer_steps':0,'research_raw_increment':0,'diagnostic_hypothesis_increment':0,
    'new_scientific_training_attempt_increment':0,'old_failures_and_costs_preserved':True,
    'all_resource_directory_scientific_and_final_reserve_limits_unchanged':True,
    'on_success':'Bind actual acceptance then existing single TR11 training/evaluation authorization.',
    'on_failure':'Preserve evidence and stop; no additional acceptance launch authorized.'})
gpu_ref=read_json(ROOT/'research/autonomy/engineering/latest-gpu-probe-reference.json')
gpu=read_json(ROOT/gpu_ref['path'])['selected'];assert gpu is not None
cp=ROOT/'configs/continuous-prepared-parent-authorized-600s.json'
config=copy.deepcopy(read_json(ROOT/'configs/continuous-prepared-parent-numeric-verify-repair.proposed.json'))
for k in ['requires_new_explicit_user_authorization','authorization_evidence','not_executable_proposal']:config.pop(k,None)
config.update(engineering_window_authorization={'path':approval.relative_to(ROOT).as_posix(),'sha256':sha256(approval)},
    gpu_index=gpu['index'],gpu_uuid=gpu['uuid'],
    gpu_preflight_evidence={'path':gpu_ref['path'],'sha256':sha256(ROOT/gpu_ref['path'])})
validate_local(ROOT,config)
pr=ROOT/'research/autonomy/preregistrations'/f'{name}.json'
assert not cp.exists() and not pr.exists();atomic_json(cp,config)
atomic_json(pr,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':['remote_train_ppo'],
    'requested_wall_seconds_max':600,'config_hashes':[canonical_hash(config)],
    'explicit_authorization':config['engineering_window_authorization'],
    'zero_new_games_and_optimizer_steps':True,'new_engineering_jobs_after_this_max':0,
    'old_jobs_costs_deadlines_and_scientific_attempts_unchanged':True})
state['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
review=ROOT/'research/autonomy/engineering/continuous-mainline-route-review-20261027.json'
history=review.with_name('continuous-mainline-route-review-before-authorized-600s-20261027.json')
assert not history.exists();atomic_json(history,read_json(review))
new_review=read_json(review)
new_review.update(at=utcnow(),sources={f.relative_to(ROOT).as_posix():sha256(f) for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts},
    authorized_window={'seconds_max':600,'maximum_new_launches':1,'authorization':config['engineering_window_authorization'],
        'legacy_300s_limit_unchanged':True,'numeric_role_only':True,'zero_optimizer_and_games':True},
    metadata_repair='Exact hash/size bound public catalogue hardlink before actor load.',
    latest_targeted_unit_tests={'count':30,'passed':True,'modules':['continuous_mainline','server_trial','shared_server_safety','ppo_accounting','idle_gpu_selection']})
atomic_json(review,new_review)
state['shared_server_safety']['continuous_mainline_entrypoint_review']['sha256']=sha256(review)
validate_stage_job(ROOT,config,read_json(ROOT/'research/autonomy/policy.json'),state,False,False)
state.update(updated_at=utcnow(),current_phase='TR11_AUTHORIZED_PARENT_600S_REGISTERED',
    next_action='One explicitly authorized<=600s zero-update prepared-parent numerical/archive acceptance; on success existing TR11 training/evaluation, on failure preserve and stop.')
atomic_json(sp,state)
lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
latest.update(at=utcnow(),current_phase=state['current_phase'],next_action=state['next_action'],
    engineering_window_authorization=config['engineering_window_authorization'])
atomic_json(lp,latest)
print({'registered':True,'config':cp.relative_to(ROOT).as_posix(),'GPU':gpu['index'],
    'research_raw_unchanged':state['budget_used']['executed_research_experiments'],'max_launches':1,'max_seconds':600})
