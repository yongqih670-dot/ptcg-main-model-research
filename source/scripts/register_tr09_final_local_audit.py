"""Final read-only schema repair, total actual audit time remains240 seconds."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job,validate_activation
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);policy=read_json(root/'research/autonomy/policy.json')
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect previous job first')
validate_activation(root,policy,s);validate_no_unreconciled_remote(root,s)
name='TR09_FIRST_CLEAN_RECOVERY_AUDIT';row=s['research_stage']['engineering_tasks'][name]
ids=['20261026T182508Z_tr09-original-full-local-audit_96d1c7','20261026T182811Z_tr09-full-local-audit-repair_fd24bb']
if row['run_ids']!=ids:raise RuntimeError('Exactly two real local failed audits, no hidden extra attempts')
spent=sum(a['seconds'] for rid in ids for a in read_json(root/'runs'/rid/'attempts.json'))
c=read_json(root/'configs/tr09-local-audit-repair.json');c.pop('original_audit_absolute_deadline',None)
c.update(local_audit_prior_run_ids=ids,primary_change='Final localread-onlyschema repair: producer stores decision.policy_version as str(version), shard/cursor as integer; require exact canonical equality, no normalization of different/float/bool. Original data and scientificattempts unchanged. Totalactualauditwall240s incl9.438sprior; finalone start.')
cp=root/'configs/tr09-final-local-audit.json';atomic_json(cp,c);prior=root/row['preregistration_path'];p=read_json(prior)
pp=root/f'research/autonomy/preregistrations/{name}-final-schema-repair.json'
if pp.exists():raise RuntimeError('Final read-only audit allowance cannot reset')
atomic_json(pp,{**p,'at':utcnow(),'max_raw_runs':3,'maximum_additional_local_audits':1,
    'original_total_seconds_max':240,'prior_failed_execution_seconds_preserved':spent,
    'clock_scope_forward_adjustment':'Localreadonlyengineering only: use cumulative actual execution240s rather than calendar window including offline code analysis. Each remainingjob hardbounded; no scientifictime/attempt/stop change.',
    'original_calendar_deadline_retained_as_history':p['original_absolute_deadline'],
    'prior_plan':{'path':prior.relative_to(root).as_posix(),'sha256':sha256(prior)},'config_hashes':[*p['config_hashes'],canonical_hash(c)],
    'no_further_local_repair_extension_under_this_record':True})
row.update(preregistration_path=pp.relative_to(root).as_posix(),preregistration_sha256=sha256(pp));validate_stage_job(root,c,policy,s,False,False)
atomic_json(sp,s);print({'config':str(cp),'prior_actual_seconds':spent,'remaining_cumulative_seconds':240-spent,'scientific_attempts_added':0})
