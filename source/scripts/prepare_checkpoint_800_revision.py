"""Prepare the authorized forward-only cadence; never launch or register a job."""
from pathlib import Path
import copy,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
OUT=ROOT/'research/autonomy/engineering/framework-v2-checkpoint-800-20261030'
OLD=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
def ref(p):return dict(path=p.relative_to(ROOT).as_posix(),sha256=sha256(p))
s=read_json(ROOT/'research/autonomy/state.json')
assert s['active_job'] is None and s['status']=='stopped_by_user' and s['forward_phases']['TR12']['no_further_training']
assert not (OUT/'prepared.json').exists()
profile=dict(schema='framework_v2_reliable_checkpoint_v1',maximum_reliable_commit_gap_seconds=800,
    commit_reserve_seconds=60,trigger_after_seconds=740,semantics='completed_commit_to_completed_commit')
path=ROOT/'research/autonomy/framework-v2-checkpoint-cadence.json';assert not path.exists();atomic_json(path,profile)
policy=read_json(ROOT/'research/autonomy/policy.json');policy['policy_version']='2026-10-30-v7-framework-v2-checkpoint-800'
policy['execution']['checkpoint_interval_minutes_scope']='Legacy routes only; prospective framework v2 uses framework_v2_checkpoint_cadence.'
active=dict(configuration=ref(path),**{k:profile[k] for k in ('maximum_reliable_commit_gap_seconds','commit_reserve_seconds','trigger_after_seconds')},
    authority=ref(OUT/'authorization.json'),applies_to='prospective_framework_v2_component_packet_and_assessment',
    formal_training_driver_integrated=False,scientific_training_authorized=False)
policy['execution']['framework_v2_checkpoint_cadence']=active
policy['forward_engineering_scopes']['framework_efficiency_v2']['checkpoint_cadence_configuration']=ref(path)
atomic_json(ROOT/'research/autonomy/policy.json',policy)
manifest=copy.deepcopy(read_json(OLD/'PERFORMANCE_CANDIDATE_MANIFEST.json'))
manifest['forward_checkpoint_cadence_revision']=ref(OUT/'authorization.json')
for name in manifest['integration_targets']:manifest['integration_targets'][name]=sha256(ROOT/name)
for name in ('ptcg_lab/framework_v2_checkpoint_cadence.py','scripts/collect_framework_v2_performance.py',path.relative_to(ROOT).as_posix()):
    manifest['source_files'][name]=sha256(ROOT/name)
atomic_json(OUT/'CANDIDATE_MANIFEST.json',manifest)
from ptcg_lab.framework_v2_checkpoint_cadence import bind_runtime_config,validate_runtime_config
config=bind_runtime_config(ROOT,read_json(OLD/'performance-candidate4-0.config.json'))
config['framework_v2_acceptance'].update(candidate_manifest_path=ref(OUT/'CANDIDATE_MANIFEST.json')['path'],
    candidate_manifest_sha256=sha256(OUT/'CANDIDATE_MANIFEST.json'))
config.update(prospective_only_not_registered=True,formal_training_route_enabled=False)
assert validate_runtime_config(ROOT,config)==profile
atomic_json(OUT/'prospective-runtime.config.json',config)
atomic_json(OUT/'prepared.json',dict(at=utcnow(),policy=ref(ROOT/'research/autonomy/policy.json'),profile=ref(path),
    manifest=ref(OUT/'CANDIDATE_MANIFEST.json'),runtime_config=ref(OUT/'prospective-runtime.config.json'),
    formal_training_driver_integrated=False,old_runs_or_original_v2_sources_changed=False,jobs_started=0))
print(dict(maximum_seconds=800,minimum_commit_reserve_seconds=60,trigger_seconds=740,registered_jobs=0,formal_training_driver_integrated=False))
