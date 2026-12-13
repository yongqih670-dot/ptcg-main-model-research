import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);p=read_json(root/'research/autonomy/policy.json')
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect prior job first')
validate_activation(root,p,s);validate_no_unreconciled_remote(root,s);name='HDD2_VERIFIED_RECOVERY_AND_VOLUME_REPORT'
if name in s['research_stage']['engineering_tasks']:raise RuntimeError('Report allowance cannot reset')
rid='20261026T184403Z_tr09-final-cold-local-audit_27d098';source=root/'runs'/rid;core=read_json(source/'analysis.json')
if not core.get('complete'):raise ValueError('Core checks actually completed before aggregation failure are required')
c={'job_kind':'compact_audit','audit_variant':'tr09_verified_migration_report','hypothesis_id':name,'project_path':str(root),
    'workers':1,'maximum_attempts':1,'engineering_only':True,'model_selection_forbidden':True,
    'core_audit_run_id':rid,'core_analysis_sha256':sha256(source/'analysis.json'),
    'related_local_audit_run_ids':['20261026T182508Z_tr09-original-full-local-audit_96d1c7','20261026T182811Z_tr09-full-local-audit-repair_fd24bb',rid],
    'primary_change':'Reportonly aggregation: realfullcorechecks already completed; completed historicalmetrics updates is scalar, validate fulljournals andcount canonicalfamily once. Do not rerun checkpoints or erase actualfailedcontroller.',
    'success_criteria':'<=60s, relatedlocalexecutiontotal<=240s inclall16.141oldseconds; exactcompletedproof/hash andactualcountledger, no new sampling/PPO or scientificattempt.'}
cp=root/'configs/hdd2-verified-recovery-summary.json';atomic_json(cp,c);pp=root/f'research/autonomy/preregistrations/{name}.json'
atomic_json(pp,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,'maximum_attempts':1,
    'requested_wall_seconds_max':60,'allowed_job_kinds':['compact_audit'],'config_hashes':[canonical_hash(c)]})
s['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],'preregistration_path':pp.relative_to(root).as_posix(),'preregistration_sha256':sha256(pp)}
validate_stage_job(root,c,p,s,False,False);atomic_json(sp,s);print({'config':str(cp),'model_checks_rerun':False,'old_failures_preserved':True})
