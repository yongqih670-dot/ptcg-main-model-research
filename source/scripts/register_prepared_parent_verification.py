"""Bind the distinct read-only numerical phase only when an authorized GPU is idle."""
import copy
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.prepared_parent_verify import PREPARED,validate_local

sp=ROOT/'research/autonomy/state.json';state=read_json(sp)
assert not state.get('active_job') and not state.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
gpu_reference=read_json(ROOT/'research/autonomy/engineering/latest-gpu-probe-reference.json')
probe=read_json(ROOT/gpu_reference['path'])
if probe['selected'] is None:
    print({'registered':False,'reason':'No authorized idle GPU; no new job or scientific raw is created.'})
    sys.exit(0)
name='CONTINUOUS_PREPARED_PARENT_NUMERIC_VERIFY'
assert name not in state['research_stage']['engineering_tasks']
source=ROOT/'runs'/PREPARED
ref=read_json(source/'latest-remote-observation-reference.json');assert sha256(ROOT/ref['path'])==ref['sha256']
observed=read_json(ROOT/ref['path']);point=observed['files']['checkpoint-commits/index.json']['data']['commits'][-1]
lease=read_json(source/'remote-job.json')
old=read_json(source/'config.json');config=copy.deepcopy(old)
config.update(check_variant='continuous_prepared_verify',hypothesis_id=name,
    existing_restore_source={'run_id':PREPARED,'manifest_sha256':sha256(source/'remote-training-manifest.json'),
        'identity':lease['identity'],'lease_epoch':lease['lease_epoch'],
        'checkpoint_reference':point['checkpoint'],'cursor':point['cursor']},
    original_checkpoint_sha256=point['checkpoint']['sha256'],
    prepared_payload_config_sha256=observed['files']['payload-config.json']['sha256'],
    prepared_evidence={n:sha256(source/n) for n in ['remote-training-manifest.json','remote-job.json','remote-terminal.json','attempts.json']},
    gpu_index=probe['selected']['index'],gpu_uuid=probe['selected']['uuid'],
    gpu_preflight_evidence={'path':gpu_reference['path'],'sha256':sha256(ROOT/gpu_reference['path'])},
    primary_change='Read-only GPU/CPU numerical verification of the already complete immutable preparation; do not repeat its copies or restart its failed service.',
    success_criteria='Two fresh processes restore exact full127/97/allRNG and48real CPU/GPU outputs; milestone/full-parent objects ACK locally; zero new games and zero optimizer steps.')
validate_local(ROOT,config)
cp=ROOT/'configs/continuous-prepared-parent-numeric-verify.json';pr=ROOT/'research/autonomy/preregistrations'/f'{name}.json'
assert not cp.exists() and not pr.exists();atomic_json(cp,config)
atomic_json(pr,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':['remote_train_ppo'],'requested_wall_seconds_max':300,
    'config_hashes':[canonical_hash(config)],'prior_failed_preparation_unchanged':PREPARED,
    'distinct_scope':'Numerical inspection and archive validation only. Prior preparation output reused read-only; no rerun of preparation, service resume, or original deadline extension.',
    'new_engineering_jobs_after_this_max':0,'combined_preparation_and_inspection_seconds_max':600})
state['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
review=ROOT/'research/autonomy/engineering/continuous-mainline-route-review-20261027.json'
previous=read_json(review);history=review.with_name('continuous-mainline-route-review-before-prepared-inspection-20261027.json')
assert not history.exists();atomic_json(history,previous)
previous.update(at=utcnow(),sources={f.relative_to(ROOT).as_posix():sha256(f) for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts},
    prepared_object_inspection={'prepared_source':PREPARED,'seconds_max':300,'no_original_preparation_resume':True,'no_optimizer_or_new_games':True},
    original300s_preparation_failed_and_expenditure_retained=True)
atomic_json(review,previous);state['shared_server_safety']['continuous_mainline_entrypoint_review']['sha256']=sha256(review)
validate_stage_job(ROOT,config,read_json(ROOT/'research/autonomy/policy.json'),state,False,False)
state.update(updated_at=utcnow(),current_phase='TR11_PREPARED_PARENT_NUMERIC_VERIFICATION_REGISTERED',next_action='Run sole300s distinct read-only numerical inspection of complete prepared objects; no scientific training until actual restore/archive pass.')
atomic_json(sp,state)
print({'registered':True,'config':str(cp),'raw_research_unchanged':state['budget_used']['executed_research_experiments']})
