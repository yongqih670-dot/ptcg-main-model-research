"""Register the next distinct closed-rollout span; no data is removed here."""
import difflib
import hashlib
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.archive_ack import publication_path
from ptcg_lab.evidence_tiering import TR03_SOURCE, owned_path
from ptcg_lab.local_cache_retirement import windows_security, identity
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job

root = Path(__file__).resolve().parents[1]
state_path = root/'research/autonomy/state.json'
state = read_json(state_path)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():
    raise RuntimeError('Current sole heavy job must finish first')
validate_no_unreconciled_remote(root, state)
name = 'TR03_CLOSED_THIRD_256_TRAJECTORY_LOSSLESS_ARCHIVE'
if name in state['research_stage']['engineering_tasks']:
    raise RuntimeError('Existing third block allowance must not be recreated')
source = root/'runs'/TR03_SOURCE
original = read_json(root/'research/autonomy/engineering/TR03-first256-consumed-trajectory-archival-inspection-20261026.json')
config = read_json(root/'configs/tr03-consumed-second256-lossless-archive.json')
prior = root/'runs/20261026T150517Z_tr03-second256-lossless-space_3f612d'
if not read_json(prior/'metrics.json')['actual_production_read_through_all_files_passed']:
    raise RuntimeError('Existing actual identical archiver acceptance missing')
if state['research_stage']['hypotheses']['TR03']['status'] != 'completed':
    raise RuntimeError('Only closed TR03 consumed evidence may archive')
tokens = original['trusted_execution_tokens']
sid, owner = windows_security()
if hashlib.sha256(sid.encode()).hexdigest() != tokens['desktop']:
    raise ValueError('Expected actual project owner')
catalog = read_json(root/'research/autonomy/evidence-locations.json')
rows = []
for number in range(512, 768):
    path = source/'series'/f'{number:06d}.json'
    summary = read_json(path)
    trajectory = owned_path(root, source/summary['trajectory_path'], tokens, owner)
    target = trajectory.relative_to(Path(publication_path(root))).as_posix()
    if (summary['series_id'] != number or summary['statuses'] != ['DONE','DONE']
            or not 0 <= int(summary['policy_version']) < 32 or target in catalog['objects']):
        raise ValueError('Wrong or already archived consumed span')
    rows.append({'target':target, 'bytes':trajectory.stat().st_size,
        'sha256':summary['trajectory_sha256'], 'file_identity':identity(trajectory),
        'owner_token_sha256':hashlib.sha256(owner(trajectory).encode()).hexdigest(),
        'summary_sha256':sha256(path)})
if sum(row['bytes'] for row in rows) > 3*2**30:
    raise ValueError('Same per-job three GiB input bound applies')
changes = {}
for relative, digest in config['execution_sources'].items():
    current = sha256(root/relative)
    if current == digest:
        continue
    if relative != 'scripts/run_experiment.py' or sha256(prior/'source'/relative) != digest:
        raise ValueError('Actually accepted archiver implementation changed')
    changes[relative] = {'before':digest, 'after':current,
        'review':'Added remote migration/acceptance roles, their resume-only branch, and compact audit snapshot roles. Current local_cache_retirement branch, limits and accounting unchanged.',
        'diff':''.join(difflib.unified_diff((prior/'source'/relative).read_text().splitlines(True),
                                         (root/relative).read_text().splitlines(True)))}
    config['execution_sources'][relative] = current
proof = root/'research/autonomy/engineering/TR03-third256-consumed-trajectory-archival-inspection-20261027.json'
dest = root/'configs/tr03-consumed-third256-lossless-archive.json'
prereg = root/'research/autonomy/preregistrations'/f'{name}.json'
if any(p.exists() for p in [proof, dest, prereg]):
    raise ValueError('Never replace a registered or prepared inventory')
atomic_json(proof, {'at':utcnow(),'inspection_only':True,'metadata_only':True,'any_file_removed':False,
    'trusted_execution_tokens':tokens,'rows':rows,'protected_evidence':original['protected_evidence'],
    'source_closed_hypothesis':'TR03','raw_files':256,'raw_bytes':sum(r['bytes'] for r in rows),
    'span_inclusive':[512,767],'actual_archival_executed':False,'reviewed_controller_changes':changes,
    'transient_forecast_bytes':2*max(r['bytes'] for r in rows)+32*2**20,
    'forecast_basis':'One immutable shard at a time; full gzip/readback and durable catalog before its raw unlink. Code-only snapshot; no all-raw duplicate.'})
config.update(hypothesis_id=name,
    inspection_evidence={'path':proof.relative_to(root).as_posix(),'sha256':sha256(proof)},
    controller_changes_reviewed=changes,
    primary_change='Lossless archival of distinct closed TR03 series512-767 only; retain all original raw bytes through verified gzip and strict read-through catalog.',
    success_criteria='One900sCPUjob; same allraw/encoded/reconstructedSHA and owner/path checks before each unlink; all256 productionreadbacks; originalmodels/checkpoints/league/fees/attempts unchanged.')
policy = read_json(root/'research/autonomy/policy.json')
if state['budget_used']['new_workspace_artifacts_gib'] + read_json(proof)['transient_forecast_bytes']/2**30 >= policy['budget']['new_workspace_artifacts_gib_max']:
    raise RuntimeError('Transient archival forecast exceeds unchanged local cap')
atomic_json(dest, config)
atomic_json(prereg, {'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':['local_cache_retirement'],
    'requested_wall_seconds_max':900,'config_hashes':[canonical_hash(config)]})
state['research_stage']['engineering_tasks'][name] = {'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':prereg.relative_to(root).as_posix(),'preregistration_sha256':sha256(prereg)}
validate_stage_job(root, config, policy, state, False, False)
state.update(updated_at=utcnow(), next_action='Run the registered third distinct256-shard lossless archival through runner<=900s; diagnostic science remains limited to2, old TR03 remains closed. Then measure throughput bottleneck before next diagnostic training.')
atomic_json(state_path, state)
print({'config':str(dest),'original_files':len(rows),'raw_GiB':sum(r['bytes'] for r in rows)/2**30,'metadata_only':True})
