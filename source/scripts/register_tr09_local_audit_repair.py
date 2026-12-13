import sys,time
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);policy=read_json(root/'research/autonomy/policy.json')
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect prior job first')
validate_activation(root,policy,s);validate_no_unreconciled_remote(root,s)
identity='TR09_FIRST_CLEAN_RECOVERY_AUDIT';row=s['research_stage']['engineering_tasks'][identity];rid='20261026T182508Z_tr09-original-full-local-audit_96d1c7'
if row['run_ids']!=[rid]:raise RuntimeError('Only one original local read-only audit failure may be repaired')
source=root/'runs'/rid;attempts=read_json(source/'attempts.json')
if len(attempts)!=1 or attempts[0]['status']!='failed' or not 0<attempts[0]['seconds']<10:raise ValueError('Different failed local audit')
deadline=datetime.fromisoformat(read_json(source/'experiment.json')['created_at']).timestamp()+240
c=read_json(source/'config.json');c.update(local_readonly_repair_of=rid,original_audit_absolute_deadline=deadline,
    primary_change='Boundedlocalreadonlyrepair: originalfailedcontrollerneverpublishedmetrics.json; requireexactprovedwrapperfailure thenreadits originalhashboundcoldpayloadmetrics. Do not createoldmetrics or reinterpretexit1/6278.281s.')
cp=root/'configs/tr09-local-audit-repair.json';atomic_json(cp,c);prior=root/row['preregistration_path'];p=read_json(prior)
pp=root/f'research/autonomy/preregistrations/{identity}-one-local-repair.json'
if pp.exists():raise RuntimeError('Local audit repair cannot reset')
atomic_json(pp,{**p,'at':utcnow(),'max_raw_runs':2,'maximum_additional_local_audits':1,
    'original_total_seconds_max':240,'original_absolute_deadline':deadline,'prior_actual_failed_seconds':attempts[0]['seconds'],
    'prior_plan':{'path':prior.relative_to(root).as_posix(),'sha256':sha256(prior)},'config_hashes':[*p['config_hashes'],canonical_hash(c)]})
row.update(preregistration_path=pp.relative_to(root).as_posix(),preregistration_sha256=sha256(pp));validate_stage_job(root,c,policy,s,False,False)
atomic_json(sp,s);print({'config':str(cp),'remaining_original_seconds':int(deadline-time.time()),'new_training_attempts':0})
