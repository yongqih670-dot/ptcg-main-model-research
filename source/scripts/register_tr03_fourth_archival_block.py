"""Register exact closed TR03 shards 768..1023 for the existing lossless archiver."""
import difflib
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.archive_ack import publication_path
from ptcg_lab.evidence_tiering import TR03_SOURCE, owned_path
from ptcg_lab.local_cache_retirement import windows_security, identity
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job

state_path = ROOT/'research/autonomy/state.json'
state = read_json(state_path)
assert state['controller_thread_id'] == '00000000-0000-0000-0000-eae5e339ca7f'
assert state['status'] == 'ready' and not state.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT, state)
name = 'TR03_CLOSED_FOURTH_256_TRAJECTORY_LOSSLESS_ARCHIVE'
assert name not in state['research_stage']['engineering_tasks']
source = ROOT/'runs'/TR03_SOURCE
original = read_json(ROOT/'research/autonomy/engineering/TR03-first256-consumed-trajectory-archival-inspection-20261026.json')
config = read_json(ROOT/'configs/tr03-consumed-third256-lossless-archive.json')
prior = ROOT/'runs/20261027T064529Z_tr03-third256-lossless-space_05c0b2'
assert read_json(prior/'metrics.json')['actual_production_read_through_all_files_passed']
assert state['research_stage']['hypotheses']['TR03']['status'] == 'completed'
sid, owner = windows_security()
tokens = original['trusted_execution_tokens']
assert hashlib.sha256(sid.encode()).hexdigest() == tokens['desktop']
catalog = read_json(ROOT/'research/autonomy/evidence-locations.json')
rows = []
for number in range(768, 1024):
    summary_path = source/'series'/f'{number:06d}.json'
    summary = read_json(summary_path)
    path = owned_path(ROOT, source/summary['trajectory_path'], tokens, owner)
    target = path.relative_to(Path(publication_path(ROOT))).as_posix()
    assert summary['series_id'] == number and summary['statuses'] == ['DONE', 'DONE']
    assert 0 <= int(summary['policy_version']) < 32 and target not in catalog['objects']
    rows.append({'target':target, 'bytes':path.stat().st_size, 'sha256':summary['trajectory_sha256'],
                 'file_identity':identity(path), 'owner_token_sha256':hashlib.sha256(owner(path).encode()).hexdigest(),
                 'summary_sha256':sha256(summary_path)})
assert sum(r['bytes'] for r in rows) <= 3*2**30
# Only the three new compact-audit snapshot roles differ from the accepted runner.
runner_before = (prior/'source/scripts/run_experiment.py').read_text()
runner_now = (ROOT/'scripts/run_experiment.py').read_text()
normalized = runner_now.replace("'actual_unique_PPO_volume','tr10_clean_checkpoint_recovery',", '').replace(", 'completed_hybrid_credit_analysis'", '').replace(",'completed_hybrid_credit_analysis'", '')
assert normalized == runner_before
for relative, digest in config['execution_sources'].items():
    if relative != 'scripts/run_experiment.py':
        assert sha256(ROOT/relative) == digest
config['execution_sources']['scripts/run_experiment.py'] = sha256(ROOT/'scripts/run_experiment.py')
proof = ROOT/'research/autonomy/engineering/TR03-fourth256-consumed-trajectory-archival-inspection-20261027.json'
destination = ROOT/'configs/tr03-consumed-fourth256-lossless-archive.json'
prereg = ROOT/'research/autonomy/preregistrations'/f'{name}.json'
assert not any(p.exists() for p in [proof, destination, prereg])
transient = 2*max(r['bytes'] for r in rows)+32*2**20
assert state['budget_used']['new_workspace_artifacts_gib']+transient/2**30 < 60
atomic_json(proof, {'at':utcnow(), 'inspection_only':True, 'metadata_only':True, 'any_file_removed':False,
                    'trusted_execution_tokens':tokens, 'rows':rows, 'protected_evidence':original['protected_evidence'],
                    'source_closed_hypothesis':'TR03', 'raw_files':256, 'raw_bytes':sum(r['bytes'] for r in rows),
                    'span_inclusive':[768,1023], 'actual_archival_executed':False,
                    'transient_forecast_bytes':transient,
                    'reviewed_controller_changes':''.join(difflib.unified_diff(runner_before.splitlines(True), runner_now.splitlines(True)))})
config.update(hypothesis_id=name, inspection_evidence={'path':proof.relative_to(ROOT).as_posix(),'sha256':sha256(proof)},
              primary_change='Lossless archival of exact closed TR03 consumed series768-1023; all raw/encoded/reconstructed SHA and durable catalog before owned single-file unlink.',
              success_criteria='Original900s accepted archiver; all256 production read-through checks; complete models/optimizer/RNG/checkpoints/league and old costs remain unchanged.')
atomic_json(destination, config)
atomic_json(prereg, {'at':utcnow(), 'hypothesis_id':name, 'research':False, 'final':False, 'diagnostic':False,
                     'max_raw_runs':1, 'maximum_attempts':1, 'allowed_job_kinds':['local_cache_retirement'],
                     'requested_wall_seconds_max':900, 'config_hashes':[canonical_hash(config)]})
state['research_stage']['engineering_tasks'][name] = {'status':'registered', 'diagnostic':False, 'run_ids':[],
    'preregistration_path':prereg.relative_to(ROOT).as_posix(), 'preregistration_sha256':sha256(prereg)}
validate_stage_job(ROOT, config, read_json(ROOT/'research/autonomy/policy.json'), state, False, False)
state.update(updated_at=utcnow(), next_action='Run fourth exact closed-trajectory lossless archive <=900s before scientific launch; two ordinary research raw and one diagnostic remain unchanged.')
atomic_json(state_path, state)
print({'config':str(destination), 'files':256, 'raw_GiB':sum(r['bytes'] for r in rows)/2**30,
       'transient_MiB':transient/2**20, 'actual_archival_executed':False})
