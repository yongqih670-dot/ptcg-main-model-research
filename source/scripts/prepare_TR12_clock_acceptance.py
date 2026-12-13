"""Register one bounded CPU-only actual deadline-control difference check."""
import sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.active_clock import AUTH as WAIT_AUTH
from ptcg_lab.volume_scope import AUTH
from ptcg_lab.stage_control import validate_stage_job

start=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s)
base=read_json(ROOT/'configs/TR12/source-audit-002.json')
c={k:base[k] for k in ('project_path','project_id','host','port','user','identity_file','server_project_root','storage_profile')}
identity='TR12_ACTIVE_CLOCK_ACCEPTANCE_001'
c.update(job_kind='compact_audit',audit_variant='active_clock_acceptance',hypothesis_id=identity,
    budget_hypothesis_id='TR12',forward_phase='TR12',TR12_authorization=AUTH,workers=1,maximum_attempts=1,
    engineering_only=True,no_training_updates=True,model_selection_forbidden=True,wait_authorization=WAIT_AUTH,
    source_GPU_acceptance=s['shared_server_safety']['TR12_volume_actual_acceptance'],
    primary_change='Verify real own-service active-time notification extension and finite timeout; no GPU or model execution.',
    success_criteria='One1CPU/256MiB service survives its initial wall timeout only for measured test wait, then systemd terminates it within the bounded active allowance. Exact terminal identity and original timings retained.')
cp=ROOT/'configs/TR12/active-clock-acceptance-001.json';pr=ROOT/'research/autonomy/preregistrations'/f'{identity}.json'
assert not cp.exists() and not pr.exists()
atomic_json(cp,c);atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'requested_wall_seconds_max':1800,'allowed_job_kinds':['compact_audit'],
    'config_hashes':[canonical_hash(c)],'authority':AUTH,'wait_authority':WAIT_AUTH})
s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),s,False,False)
elapsed=time.monotonic()-start+3.9572262
s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_CLOCK_ACCEPTANCE_REGISTRATION_AND_42_TESTS',
    'budget_hypothesis_id':'TR12','CPU_seconds':elapsed,'prior_unittest_command_seconds':3.9572262,
    'tests_passed':42,'config':{'path':cp.relative_to(ROOT).as_posix(),'sha256':sha256(cp)}})
s['updated_at']=utcnow();atomic_json(sp,s)
print({'config':cp.relative_to(ROOT).as_posix(),'CPU_only':True,'service_hard_safety_seconds':110,'maximum_job_seconds':1800})
