import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.engineering_retry import admit_connection_resume
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current job first')
name='HDD2_ACTUAL_FULL_RECOVERY_ACCEPTANCE';row=s['research_stage']['engineering_tasks'][name]
rid='20261026T174645Z_hdd2-CPU-metadata-repair_20549a'
if row['run_ids'][-1]!=rid or len(row['run_ids'])!=4:raise RuntimeError('Only original fourth raw engineering run may retry its uninitialized connection')
run=root/'runs'/rid;c=read_json(run/'config.json');a=read_json(run/'attempts.json');prior=root/row['preregistration_path'];p=read_json(prior)
pp=root/f'research/autonomy/preregistrations/{name}-readonly-handshake-retry.json'
if pp.exists():raise RuntimeError('Existing bounded handshake retry allowance cannot reset')
p.update(at=utcnow(),prior_plan={'path':prior.relative_to(root).as_posix(),'sha256':sha256(prior)},
    connection_retry_source_run_id=rid,read_only_preinitialize_connection_attempts_max=3,
    scope='Only existingfourthrawrun beforebootstrap/initialize, originalabsolute1000sdeadline andall0.578spriorcost kept. No fifthrawengineeringrun, no remoteworkerrestart, no science attempt.')
atomic_json(pp,p);row.update(preregistration_path=pp.relative_to(root).as_posix(),preregistration_sha256=sha256(pp))
deadline=admit_connection_resume(root,run,c,a,s);atomic_json(sp,s)
print({'same_run':rid,'maximum_preinitialize_connections_total':3,'absolute_original_deadline':deadline,'new_raw_runs':0})
