"""Register exact latest original C/D state; never restart a positive arm."""
from pathlib import Path
import argparse, copy, sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from scripts.pb2_main_registration import register


def checked(ref):
    path = ROOT/ref['path']
    if sha256(path) != ref['sha256']:
        raise ValueError('Frozen original evidence changed')
    return read_json(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--role', choices=['C', 'D'], required=True)
    args = parser.parse_args()
    sp = ROOT/'research/autonomy/state.json'
    state = read_json(sp)
    ph = state['forward_phases']['PB2']
    arm = ph['arms'][args.role]
    if state.get('active_job') or state.get('active_run_id'):
        raise ValueError('Original scientific source must be fully terminal first')
    if not arm.get('positive_optimizer_state_exists') or arm.get('training_finished'):
        raise ValueError('Only unfinished original positive same-arm state may continue')
    if len(ph['training_run_ids']) >= ph['raw_limits']['training']:
        raise ValueError('No automatic extra training raw')
    protocol = checked(ph['main_science_protocol'])
    seal = checked(arm['latest_state_seal'])
    proof = checked(arm['latest_full_archive_audit'])
    source = ROOT/'runs'/arm['latest_scientific_source']
    target = protocol['PPO_effective_unique_decisions_per_arm']
    if (source.name != seal['source_run_id'] or source.name != proof['source_run_id']
            or seal['learning_role'] != args.role or seal['engineering_only'] or seal['complete']
            or not proof['complete'] or not proof['all_full_original_hashes_verified']
            or not proof['two_recovery_points_retained'] or not proof['within_800_seconds']
            or proof['actual_unique'] >= target):
        raise ValueError('Latest source, full proof or unfinished frozen endpoint differs')
    previous = read_json(source/'config.json')
    lease = read_json(source/'remote-job.json')
    index = source/'remote-results/recovery-v2.json'
    if sha256(index) != proof['source_v2_index_sha256'] or read_json(index)['points'][-1] != proof['latest_point']:
        raise ValueError('Exact latest reliable checkpoint only')
    config = copy.deepcopy(previous)
    for name in ['PB2_fork_input', 'PB2_frozen_start', 'PB2_failed_source_interruption']:
        config.pop(name, None)
    config.update(source_run_id=source.name,
        existing_restore_source={'run_id': source.name, 'lease_epoch': lease['lease_epoch'],
            'identity': lease['identity'], 'manifest_sha256': sha256(source/'remote-training-manifest.json')},
        source_v2={'index_sha256': sha256(index), 'point': proof['latest_point']},
        PB2_latest_scientific_state_seal=arm['latest_state_seal'],
        framework_v3_manifest=ph['current_runtime_candidate'],
        PB2_acceptance_bundle=ph['real_difference_acceptance'],
        PB2_science_protocol=ph['main_science_protocol'],
        TR17_lineage_parent_run_id=source.name,
        primary_change=f'Only latest ORIGINAL {args.role} model/Adam/all RNG/pending/partial cursor from {source.name} to the unchanged nominal{target}; no repeated optimizer steps or parent restart')
    catalog = read_json(ROOT/arm['latest_full_archive_audit']['path']).get('verified_archive_catalog')
    catalog_path = ROOT/catalog['path'] if catalog else ROOT/arm['latest_full_archive_audit']['path']
    if not catalog:
        catalog_path = catalog_path.parent/'verified-archive-catalog.json'
    if catalog and sha256(catalog_path) != catalog['sha256']:
        raise ValueError('Verified archive catalog changed')
    archive = read_json(catalog_path)
    if not archive['all_full_raw_and_encoded_SHA256_verified']:
        raise ValueError('No unverified archive inputs')
    config['local_archive_sources'] = archive['objects']
    # Keep the original immutable input capsule to avoid a growing capsule chain.
    # Scientific model/optimizer/pending/RNG ALWAYS use the independent latest source above.
    capsule = previous['PB2_input_capsule']
    manifest_path = ROOT/'runs'/capsule['run_id']/'remote-training-manifest.json'
    if sha256(manifest_path) != capsule['manifest_sha256']:
        raise ValueError('Original input capsule changed')
    config['PB2_input_capsule'] = capsule
    from ptcg_lab.pb2_server import input_objects
    _, mapping, _, _ = input_objects(ROOT, ROOT, config)
    cached = {row['path']: row for row in read_json(manifest_path)['file_map']}
    if any(cached.get(row['path']) != row for row in mapping):
        raise ValueError('Original capsule must cover every unchanged static input exactly')
    count = len(ph['role_run_ids'][args.role])+1
    cp = ROOT/f'configs/pb2-{args.role}-PPO-science-{count:03d}.json'
    register(cp, config)
    from ptcg_lab.pb2_scope import validate_stage
    from ptcg_lab.shared_server_safety import validate_shared_server_job
    validate_stage(ROOT, config, read_json(ROOT/'research/autonomy/policy.json'), state, True, False)
    validate_shared_server_job(ROOT, config, state)
    ph['last_prepared_config'] = {'path': cp.relative_to(ROOT).as_posix(), 'sha256': sha256(cp)}
    state.update(updated_at=utcnow(), last_completed_action='Registered latest original '+args.role+' PPO continuation; full state and pending/partial cursor retained')
    atomic_json(sp, state)
    print({'config': ph['last_prepared_config'], 'source': source.name,
        'actual_effective_unique': proof['actual_unique'], 'fixed_target': target,
        'original_static_capsule_only': True, 'parent_restart': False})


if __name__ == '__main__':
    main()
