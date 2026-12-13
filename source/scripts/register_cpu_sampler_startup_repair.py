"""Preserve the failed wrapper and spend only the remaining original CPU time."""
from pathlib import Path
import copy,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.cpu_sampling_scope import validate

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect failed wrapper first')
validate_no_unreconciled_remote(p,s)
rid='20261025T232927Z_tr07-CPU-sampler-acceptance_9c3c7c';old=p/'runs'/rid;attempts=read_json(old/'attempts.json')
identity='TR07_SERVER_CPU_SAMPLER_ACCEPTANCE';row=s['research_stage']['engineering_tasks'][identity]
if row['run_ids']!=[rid]:raise ValueError('Only one exact pre-workload startup repair is admitted')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
c=copy.deepcopy(read_json(old/'config.json'));c.update(check_wall_seconds=891,
    CPU_sampler_repair_parent_run_ids=[rid],prior_CPU_sampler_seconds=attempts[0]['seconds'])
validate(p,c)
rp=p/'research/autonomy/engineering/CPU-sampler-startup-repair-20261026.json'
review=copy.deepcopy(read_json(p/s['shared_server_safety']['CPU_sampler_entrypoint_review']['path']))
review.update(at=utcnow(),sources={f.relative_to(p).as_posix():sha256(f) for f in (p/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts},
    exact_original_startup_failure=ev(old/'remote-final-logs/stderr.log'),terminal=ev(old/'remote-terminal.json'),
    startup_regression_test=ev(p/'research/autonomy/engineering/CPU-worker-startup-scope-fix-20261026.log'),
    prior_failed_seconds=attempts[0]['seconds'],remaining_seconds_max=891,original_total_scope_seconds_max=900,
    one_unchanged_CPU_workload_no_new_scientific_attempt=True)
review['sources']['scripts/run_experiment.py']=sha256(p/'scripts/run_experiment.py');atomic_json(rp,review)
s['shared_server_safety']['CPU_sampler_entrypoint_review']=ev(rp)
cp=p/'configs/tr07-cpu-sampler-startup-repair.json';atomic_json(cp,c)
previous=p/row['preregistration_path'];plan=copy.deepcopy(read_json(previous))
plan.update(at=utcnow(),max_raw_runs=2,previous_preregistration=ev(previous),original_total_scope_seconds_max=900,
    first_failed_seconds_preserved=attempts[0]['seconds'],one_unstarted_wrapper_repair_remaining_seconds_max=891)
plan['config_hashes'].append(canonical_hash(c))
pr=p/'research/autonomy/preregistrations'/f'{identity}-startup-repair.json';atomic_json(pr,plan)
row.update(preregistration_path=pr.relative_to(p).as_posix(),preregistration_sha256=sha256(pr))
validate_stage_job(p,c,read_json(p/'research/autonomy/policy.json'),s,False,False);validate_shared_server_job(p,c,s)
s.update(updated_at=utcnow(),current_phase='TR07_CPU_SAMPLER_UNSTARTED_WRAPPER_REPAIR_REGISTERED',
    next_action='Use only891s remaining from original900s engineering scope; failed8.031s and oldraw wrapper retained, no scientific secondattempt consumed. All actual acceptance and protection requirements unchanged.')
atomic_json(sp,s);print({'config':str(cp),'old_seconds_preserved':attempts[0]['seconds'],'remaining_seconds':891,'scientific_attempts_added':0})
