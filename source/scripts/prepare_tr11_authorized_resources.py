"""After exact archival completes, bind3CPU and the explicit runtime ceiling."""
import copy
from pathlib import Path
import shutil
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.continuous_mainline import validate_local
from ptcg_lab.stage_control import validate_stage_job

sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s)
archive=s['research_stage']['engineering_tasks']['TR03_CLOSED_FIFTH_256_TRAJECTORY_LOSSLESS_ARCHIVE']
assert len(archive['run_ids'])==1
ar=ROOT/'runs'/archive['run_ids'][0];m=read_json(ar/'metrics.json')
assert m['complete'] and m['archived_original_files']==256 and m['actual_production_read_through_all_files_passed']
assert m['all_model_checkpoint_league_summary_and_old_cost_evidence_unchanged']
archive.update(status='completed',completed_at=utcnow(),result_evidence={'path':(ar/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(ar/'metrics.json')})
assert s['budget_used']['new_workspace_artifacts_gib']+1.5<60 and shutil.disk_usage(ROOT).free>20*2**30
row=s['research_stage']['hypotheses']['TR11'];assert row['status']=='registered' and row['run_ids']==[]
pr=ROOT/row['preregistration_path'];old=read_json(pr);assert sha256(pr)==row['preregistration_sha256']
backup=pr.with_name('TR11.before-3CPU-500min-authorization.json');assert not backup.exists();shutil.copy2(pr,backup)
approval=ROOT/'research/autonomy/authorizations/TR03-fifth256-TR11-3CPU-500min-20261027.json'
auth={'path':approval.relative_to(ROOT).as_posix(),'sha256':sha256(approval)}
base=ROOT/'configs/tr11-continuous-basic-learning.json';config=copy.deepcopy(read_json(base))
config['server_resource_profile']['cpu_quota_cores']=3
config.update(training_wall_seconds=30000,TR11_runtime_authorization=auth,
    prelaunch_capacity_evidence={'archive_run':ar.name,'archive_metrics_sha256':sha256(ar/'metrics.json'),
        'artifact_GiB':s['budget_used']['new_workspace_artifacts_gib'],'growth_upper_GiB':1.5,'hard_GiB':60},
    execution_scope_note='One original scientific attempt,3CPU/32GiB/one idle authorizedGPU; up to500min requested, original8h cumulative hypothesis/global budget tightens actual deadline; target16384 additionalactual unique PPO decisions unchanged.')
gpu_ref=read_json(ROOT/'research/autonomy/engineering/latest-gpu-probe-reference.json')
gpu=read_json(ROOT/gpu_ref['path'])['selected'];assert gpu is not None
config.update(gpu_index=gpu['index'],gpu_uuid=gpu['uuid'],
    gpu_preflight_evidence={'path':gpu_ref['path'],'sha256':sha256(ROOT/gpu_ref['path'])})
cp=ROOT/'configs/tr11-basic-learning-3CPU-authorized-window.json';assert not cp.exists();atomic_json(cp,config)
validate_local(ROOT,config,time.time()+28799)
old['config_hashes']=[canonical_hash(config)]
old.update(updated_at=utcnow(),training_wall_seconds_max=30000,
    runtime_resource_amendment={'authorization':auth,'prior_preregistration':{'path':backup.relative_to(ROOT).as_posix(),'sha256':sha256(backup)},
        'prior_config':{'path':base.relative_to(ROOT).as_posix(),'sha256':sha256(base)},'CPU_quota_cores':3,
        'requested_job_seconds_max':30000,'unchanged_hypothesis_cumulative_seconds_max':28800,
        'no_scientific_parameter_target_seed_sample_size_or_attempt_change':True},
    config_binding_amendments='Latest explicit human authorization prospectively changes CPU quota and training runtime ceiling before any TR11 scientific launch. All prior scientific target/settings/evaluation/attempts and cumulative/final reserves remain frozen.')
atomic_json(pr,old);row['preregistration_sha256']=sha256(pr)
review=ROOT/'research/autonomy/engineering/continuous-mainline-route-review-20261027.json'
history=review.with_name('continuous-mainline-route-review-before-TR11-3CPU-runtime-20261027.json');assert not history.exists();shutil.copy2(review,history)
rv=read_json(review);rv.update(at=utcnow(),sources={f.relative_to(ROOT).as_posix():sha256(f) for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts},
    TR11_forward_runtime_review={'authorization':auth,'CPU_quota_cores':3,'memory_GiB':32,
        'requested_seconds':30000,'effective_hypothesis_max_seconds':28800,'legacy_job_limits_unchanged':True,
        'journal':'Scoped32MiB for<=30000s; default8MiB and7200s preserved; encoding/record/sample bounds unchanged.',
        'numeric_training_and_archive_core_unchanged':True})
atomic_json(review,rv);s['shared_server_safety']['continuous_mainline_entrypoint_review']['sha256']=sha256(review)
validate_stage_job(ROOT,config,read_json(ROOT/'research/autonomy/policy.json'),s,True,False)
s.update(updated_at=utcnow(),current_phase='TR11_3CPU_AUTHORIZED_RUNTIME_READY',
    next_action='Launch soleTR11 newscientific training with3CPU, verified full parent and archive reuse. Request30000s but original28800s cumulativehypothesis and global reserves remain tighter. Stop at actualnew16384 target; then local materialization/reliability and800BO3 diagnostic.')
atomic_json(sp,s)
lp=ROOT/'research/autonomy/latest-continuation.json';x=read_json(lp)
x.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],budget_snapshot=s['budget_used'],
    TR11_latest_authorization=auth,TR11_science_config={'path':cp.relative_to(ROOT).as_posix(),'sha256':sha256(cp)},
    TR11_preregistration={'path':pr.relative_to(ROOT).as_posix(),'sha256':sha256(pr)},
    fifth_TR03_lossless_archive=archive['result_evidence'])
atomic_json(lp,x)
print({'config':cp.relative_to(ROOT).as_posix(),'CPU_quota_cores':3,'requested_seconds':30000,
    'effective_hypothesis_seconds_max':28800,'net_archival_GiB':m['logical_bytes_released']/2**30,
    'artifacts_GiB_after_archive':s['budget_used']['new_workspace_artifacts_gib']})
