"""Bind the next approved TR11 attempt without resetting any previous charge."""
import argparse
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

p=argparse.ArgumentParser();p.add_argument('--attempt',type=int,required=True);a=p.parse_args();assert a.attempt in (2,3)
sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s)
row=s['research_stage']['hypotheses']['TR11'];prior=[];spent=0.
for rid in row['run_ids']:
    d=ROOT/'runs'/rid;c=read_json(d/'config.json')
    if c['job_kind']=='remote_train_ppo':
        prior.append(rid);spent+=sum(x['seconds'] for x in read_json(d/'attempts.json'))
assert len(prior)==a.attempt-1
auth=s['latest_TR11_attempt_raw_authority'];assert sha256(ROOT/auth['path'])==auth['sha256']
authority=read_json(ROOT/auth['path'])
check=ROOT/'research/autonomy/engineering/TR11-cold-League-data-root-readonly-check-20261027.json'
passed=read_json(check);assert passed['actual_League_constructed'] and passed['actual_PublicRuleAgent_constructed']
audits=[]
for rid in prior:
    if rid=='20261027T151831Z_tr11-fixed-opponent-3CPU-basic-learning_a4c4b7':
        path=ROOT/'research/autonomy/engineering/TR11-zero-update-Linux-path-repair-audit-20261027.json'
    else:path=ROOT/'runs'/rid/'verified-zero-update-recovery.json'
    proof=read_json(path);assert proof['new_actual_unique_PPO_decisions']==0
    audits.append({'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)})
cfg=copy.deepcopy(read_json(ROOT/'configs/tr11-basic-learning-3CPU-authorized-window.json'))
cfg.update(training_attempt_index=a.attempt,hypothesis_max_training_attempts=3,
    TR11_attempt_authorization=auth,TR11_prior_training_runs=prior,TR11_prior_zero_update_audits=audits,
    TR11_original_remote_deadline_unix=authority['original_absolute_remote_deadline_unix'],prior_training_seconds=spent,
    cold_League_readiness={'path':check.relative_to(ROOT).as_posix(),'sha256':sha256(check)})
gpu_ref=read_json(ROOT/'research/autonomy/engineering/latest-gpu-probe-reference.json')
gpu=read_json(ROOT/gpu_ref['path'])['selected'];assert gpu is not None
cfg.update(gpu_index=gpu['index'],gpu_uuid=gpu['uuid'],
    gpu_preflight_evidence={'path':gpu_ref['path'],'sha256':sha256(ROOT/gpu_ref['path'])})
validate_local(ROOT,cfg,min(time.time()+28000,cfg['TR11_original_remote_deadline_unix']-1))
cp=ROOT/'configs'/f'tr11-authorized-attempt{a.attempt}.json';assert not cp.exists();atomic_json(cp,cfg)
pr=ROOT/row['preregistration_path'];oldsha=sha256(pr)
assert oldsha==row['preregistration_sha256']
backup=pr.with_name(f'TR11.before-attempt{a.attempt}-binding.json');assert not backup.exists();shutil.copy2(pr,backup)
plan=read_json(pr);assert plan['training_attempts_max']==3 and plan['max_raw_runs']==4
plan['config_hashes'].append(canonical_hash(cfg));plan.setdefault('bindings',[]).append({'at':utcnow(),
    'config_path':cp.relative_to(ROOT).as_posix(),'config_sha256':sha256(cp),'training_attempt_index':a.attempt,
    'prior_attempts':prior,'prior_charged_seconds':spent,'authority':auth})
atomic_json(pr,plan);row['preregistration_sha256']=sha256(pr)
tasks=s['research_stage']['engineering_tasks'];cold=tasks['TR11_LOCAL_COLD_LEAGUE_CHECK']
cold.update(status='failed',remaining_original_attempts=0,
    classification='local_probe_data_root_error_after_full_parent_and_League_hash_checks',
    repair_and_actual_readonly_constructor_validation={'path':check.relative_to(ROOT).as_posix(),'sha256':sha256(check)})
review=ROOT/'research/autonomy/engineering/continuous-mainline-route-review-20261027.json'
history=review.with_name(f'continuous-mainline-review-before-attempt{a.attempt}-20261027.json');assert not history.exists();shutil.copy2(review,history)
rv=read_json(review);rv.update(at=utcnow(),sources={f.relative_to(ROOT).as_posix():sha256(f) for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts},
    TR11_attempt_scope={'authority':auth,'attempt_index':a.attempt,'attempts_max':3,'research_raw_max':4,
        'prior_failures_and_seconds_preserved':True,'no_parent_restart_after_positive_updates':True,
        'source_path_repair':'Match established scientific_resume POSIX file-key conversion; all byte hashes retained.',
        'actual_League_and_PublicRuleAgent_constructor_check':cfg['cold_League_readiness']})
atomic_json(review,rv);s['shared_server_safety']['continuous_mainline_entrypoint_review']['sha256']=sha256(review)
validate_stage_job(ROOT,cfg,read_json(ROOT/'research/autonomy/policy.json'),s,True,False)
s.update(updated_at=utcnow(),current_phase=f'TR11_AUTHORIZED_ATTEMPT{a.attempt}_READY',
    next_action=f'Launch approved TR11attempt{a.attempt}/3 within originalabsolute and cumulativetime, then planned800BO3 after complete target/model. No old fees/attempts reset.')
atomic_json(sp,s)
latest=read_json(ROOT/'research/autonomy/latest-continuation.json')
latest.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],
    TR11_science_config={'path':cp.relative_to(ROOT).as_posix(),'sha256':sha256(cp)},
    TR11_preregistration={'path':pr.relative_to(ROOT).as_posix(),'sha256':sha256(pr)},budget_snapshot=s['budget_used'])
atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
print({'config':cp.relative_to(ROOT).as_posix(),'attempt_index':a.attempt,'prior_attempts_counted':len(prior),
    'prior_GPU_seconds':spent,'original_deadline_unix':cfg['TR11_original_remote_deadline_unix']})
