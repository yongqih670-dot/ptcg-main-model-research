"""One zero-training local schema repair, inside the original cumulative600s."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current work first')
name='TR10_FIRST_FULL_RECOVERY_AND_ACTUAL_COUNT_AUDIT';row=s['research_stage']['engineering_tasks'][name]
rid='20261027T093218Z_tr10-full-cold-recovery_d78614';old=root/'runs'/rid
if row['run_ids']!=[rid]:raise ValueError('Only original single failed local audit can be repaired here')
attempts=read_json(old/'attempts.json');error=(old/'stderr-01.log').read_text(encoding='utf-8')
if len(attempts)!=1 or attempts[0]['status']!='failed' or "KeyError: 'archive_restore'" not in error:
    raise ValueError('Different failure requires its own evidence')
spent=attempts[0]['seconds']
if not 0<spent<10:raise ValueError('Original schema-only failure cost differs')
c=read_json(old/'config.json');c['local_audit_prior_run_ids']=[rid]
cp=root/'configs/tr10-original-first-full-recovery-audit-repair.json';atomic_json(cp,c)
pp=root/row['preregistration_path'];prior=root/'research/autonomy/engineering/TR10-original-local-audit-preregistration-preserved.json'
if prior.exists():raise RuntimeError('Repair was already registered')
atomic_json(prior,read_json(pp));p=read_json(pp)
p.update(updated_at=utcnow(),max_raw_runs=2,requested_wall_seconds_max=595,
    original_cumulative_actual_CPU_seconds_max=600,repair_starts_max=1,scientific_attempts_added=0,
    prior_failed_local_audit_seconds=spent,prior_failure={'path':(old/'stderr-01.log').relative_to(root).as_posix(),'sha256':sha256(old/'stderr-01.log')},
    change='Derive fresh compact archive spec from its actual immutable prefix; read-only reuse prior verified reconstructed bytes. Preserve original failure and cost; no new training.',
    config_hashes=[*p['config_hashes'],canonical_hash(c)])
atomic_json(pp,p);row.update(preregistration_sha256=sha256(pp),local_engineering_repair_count=1)
validate_stage_job(root,c,read_json(root/'research/autonomy/policy.json'),s,False,False)
atomic_json(sp,s)
print({'config':str(cp),'prior_CPU_seconds_preserved':spent,'new_job_max_seconds':595,'cumulative_max_seconds':600,'scientific_attempts_added':0})
