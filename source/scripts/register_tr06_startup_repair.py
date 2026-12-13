"""Consume the existing TR06 second attempt after a proved pre-SSH error."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.shared_server_safety import validate_pre_ssh_startup_failure,validate_shared_server_job
from ptcg_lab.stage_control import validate_stage_job
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current job first')
validate_no_unreconciled_remote(root,s);row=s['research_stage']['hypotheses']['TR06']
if row['run_ids']!=['20261025T205445Z_tr06-entropy001_df970d'] or row['status']!='started':raise ValueError('Exact original startup failure required')
prior=root/'runs'/row['run_ids'][0];oldconfig=read_json(prior/'config.json');config=dict(oldconfig)
config.update(training_attempt_index=2,pre_ssh_startup_failure_run_id=prior.name,prior_training_seconds=read_json(prior/'attempts.json')[0]['seconds'])
validate_pre_ssh_startup_failure(root,config)
def evidence(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
failure=root/'research/autonomy/engineering/TR06-pre-SSH-startup-failure-20261026.json'
atomic_json(failure,{'at':utcnow(),'first_run_id':prior.name,'no_remote_bootstrap_occurred':True,
    'error':'NameError: package undefined after source payload helper refactor; SSHStream never constructed',
    'evidence':{name:evidence(prior/name) for name in ['attempts.json','stderr-01.log','config.json','experiment.json']},
    'actual_first_attempt_seconds':config['prior_training_seconds'],'first_raw_run_and_attempt_consumed':True,
    'original_second_attempt_only':True,'third_attempt_allowed':False,
    'repair':'Restore package path assignment; actual controller exercised up to intercepted SSH constructor before any network use.',
    'test_evidence':evidence(root/'research/autonomy/engineering/TR06-startup-repair-tests-20261026.log'),
    'tests_passed':37,'old_attempt_or_total_budget_reset':False})
review=read_json(root/'research/autonomy/engineering/TR06-fresh-training-route-20261026.json')
review.update(at=utcnow(),actual_pre_SSH_startup_failure=evidence(failure),local_targeted_tests_passed=37,
    local_test_log=evidence(root/'research/autonomy/engineering/TR06-startup-repair-tests-20261026.log'))
review['sources']={p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
for name in ['scripts/run_experiment.py','ptcg_lab/public_cg/metadata.json']:review['sources'][name]=sha256(root/name)
rp=root/'research/autonomy/engineering/TR06-second-startup-repair-route-20261026.json';atomic_json(rp,review)
s['shared_server_safety']['fresh_training_entrypoint_review']=evidence(rp)
cp=root/'configs/tr06-second-startup-repair.json';atomic_json(cp,config)
oldplan=root/row['preregistration_path'];plan=read_json(oldplan)
plan.update(at=utcnow(),parent_preregistration=evidence(oldplan),config_hashes=plan['config_hashes']+[canonical_hash(config)],
    second_attempt_reason=evidence(failure),first_consumed_raw_run=prior.name,
    continuation_rule='Original second attempt only, actualfirstbootstrap because verifiednoSSH/no initializer in attempt1. Preserve first .297s and researchrawrun; no thirdattempt or renewed hypothesis allowance.',
    remaining_original_training_attempts=1,maximum_this_second_attempt_seconds=7200,
    remaining_total_original_training_seconds=14400-config['prior_training_seconds'])
pr=root/'research/autonomy/preregistrations/TR06-second-startup-repair.json';atomic_json(pr,plan)
row.update(preregistration_path=pr.relative_to(root).as_posix(),preregistration_sha256=sha256(pr),
    original_training_attempts_consumed=1,remaining_original_training_attempts=1,first_startup_failure=evidence(failure))
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),s,True,False)
validate_shared_server_job(root,config,s)
s.update(updated_at=utcnow(),current_phase='TR06_ORIGINAL_SECOND_PRE_SSH_REPAIR_REGISTERED',
    next_action='Run originalTR06 second7200s allowance after preSSH NameError fix; firstrawrun/.297s preserved, no thirdattempt. Original learning configuration remains entropy-only0.001 from fullH002.')
atomic_json(sp,s)
print({'config':str(cp),'original_attempt':2,'wall_seconds_max':7200,'old_seconds_preserved':config['prior_training_seconds'],'third_attempt_allowed':False})
