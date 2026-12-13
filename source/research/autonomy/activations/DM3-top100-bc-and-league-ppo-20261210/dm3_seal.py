"""Seal only the registered current scientific state and verified BC export."""
import argparse
import shutil
import time

from dm3_common import (AUTONOMY, BC_ORIGIN, D1, HOLDOUT, KEY, LEAGUE, PARENT, PARENT_BUNDLE,
                        ROOT, STAGE, deck, deck_hash, exclusive, idle, load, publish, ref, save, utcnow, verify)
from dm2_parent import files
from dm2_seal import archive
from ptcg_lab.pb2_gpu_checks import validate_parity_metrics
from ptcg_lab.pb2_league import FIXED_WEIGHTS
from ptcg_lab.pb2_server_agent import DM3_AUTH, DM3_TARGET

BC_ROLE = 'OPPONENT_BC'
POOL = ROOT / 'agents/learned/dm3-opponent-pool-v2'


def export_bundle(destination, origin, model, cards, identifier, provenance):
    actual = deck_hash(cards)
    spec = load(origin / 'spec.json')
    for key in ('PB1_exact_deck_sha256', 'PB2_exact_deck_sha256'):
        spec.pop(key, None)
    spec.update(id=identifier, path=destination.relative_to(ROOT).as_posix(),
                model_sha256=model['sha256'], exact_deck_sha256=actual, **provenance)
    if not destination.exists():
        shutil.copytree(origin, destination, ignore=shutil.ignore_patterns('model.pt', 'spec.json', '__pycache__', '*.pyc'))
        shutil.copyfile(verify(model), destination / 'model.pt')
        (destination / 'deck.csv').write_text(''.join(f'{value}\n' for value in cards), encoding='ascii')
        save(destination / 'spec.json', spec)
    if (load(destination / 'spec.json') != spec or deck(destination / 'deck.csv') != cards
            or ref(destination / 'model.pt')['sha256'] != model['sha256']):
        raise ValueError(f'Bundle changed after immutable export: {destination.name}')
    return spec


def export_pool(model, receipt):
    roster = load(STAGE / 'FROZEN_EXACT_DECK_ROSTER.json')
    public = load(verify(roster['metadata']))
    from ptcg_lab.tr17_rl_core import RLFeatures
    buffers = RLFeatures(BC_ORIGIN).b
    supported = buffers.N_CARDS - 2
    if supported != 1431 or buffers.N_ATTACKS - 2 != 1755:
        raise ValueError('BC origin public tables must support 1431 cards and 1755 skills')
    opponents = {}
    learner = load(PARENT_BUNDLE / 'spec.json')
    pairs = {name: value for name, value in LEAGUE}
    for prefix in (*pairs, *HOLDOUT[:-1]):
        row = roster['decks_by_prefix'][prefix]
        cards = row['cards']
        if len(cards) != 60 or deck_hash(cards) != row['exact_deck_sha256'] or not all(1 <= x <= supported for x in cards):
            raise ValueError(f'Invalid exact exported deck {prefix}')
        if prefix == D1[:12]:
            if deck(PARENT_BUNDLE / 'deck.csv') != cards:
                raise ValueError('D1 self-play deck order changed')
            spec = {**learner, 'id': 'dm2-D1-selfplay-anchor', 'exact_deck_sha256': D1}
            directory = PARENT_BUNDLE
        else:
            identifier = ('dm3-B-' if prefix in HOLDOUT else 'dm3-v2-') + prefix
            directory = POOL / identifier
            spec = export_bundle(directory, BC_ORIGIN, model, cards, identifier,
                                 {'DM3_supervised_state': receipt, 'scientific_training_decisions': 0,
                                  'training_run_id': receipt['path'].split('/')[1]})
        opponents[prefix] = {**spec, 'files': files(directory), 'archetype': row['archetype'],
                             'weight': pairs[prefix] / 100 if prefix in pairs else 0}
    from dm2_panels import grass_alt
    grass = grass_alt()
    if grass['exact_deck_sha256'] != roster['decks_by_prefix'][HOLDOUT[-1]]['exact_deck_sha256']:
        raise ValueError('Grass holdout exact hash differs')
    opponents[HOLDOUT[-1]] = grass
    by_training = [opponents[key] for key, _ in LEAGUE]
    holdout_hashes = {opponents[key]['exact_deck_sha256'] for key in HOLDOUT}
    if (len(holdout_hashes) != 6 or holdout_hashes & {x['exact_deck_sha256'] for x in by_training}
            or sum(round(x['weight'] * 100) for x in by_training) != 100):
        raise ValueError('Exact-deck holdout or frozen eleven-member weights changed')
    selection = STAGE / 'EXACT_OPPONENT_POLICY_BINDINGS.json'
    save(selection, {'at': utcnow(), 'opponents_by_exact_prefix': opponents, 'frozen_roster': ref(STAGE / 'FROZEN_EXACT_DECK_ROSTER.json'),
                     'holdout': ref(STAGE / 'DOUBLE_HOLDOUT_BEFORE_TRAINING.json'), 'BC_model': model,
                     'public_card_table': supported, 'public_skill_table': buffers.N_ATTACKS - 2,
                     'public_metadata_card_count': len(public['cards']), 'training_holdout_overlap': []})
    league = STAGE / 'FROZEN_PPO_OPPONENTS.json'
    save(league, {'at': utcnow(), 'opponents': by_training, 'mixture': FIXED_WEIGHTS,
                  'full_policy_and_exact_deck_hashes': ref(selection), 'full_holdout_exact_sha256': sorted(holdout_hashes)})
    return ref(selection), ref(league)


def seal_BC(phase, folder, scope, audit_path, proof, native_path=None):
    arm = phase['arms'][BC_ROLE]
    expected = arm.get('latest_scientific_source')
    if scope.get('source_run_id') != expected:
        raise ValueError('BC can seal only the planned latest native continuation')
    native_path = native_path or folder / 'remote-results/trial-metrics.json'
    native = load(native_path)
    actual = proof['checked_points'][-1]
    positive = proof['positive_optimizer_evidence']
    if not (positive and positive['complete'] and not positive['shared_opponent_adapter_only']
            and positive['value_only_heads_byte_equal_during_BC'] and proof['actual_unique'] == 0):
        raise ValueError('BC optimizer/zero PPO credit proof differs')
    completed = bool(native['complete'])
    if completed and (not native['BC_finished_full_frozen_pass']
                      or native['complete_training_BO3'] != 1638 or not proof['endpoint_model']
                      or native['validation_after']['complete_BO3_ids'] != native['validation_before']['complete_BO3_ids']
                      or len(native['validation_after']['complete_BO3_ids']) != 179):
        raise ValueError('BC terminal is missing the one full pass or isolated validation')
    path = folder / 'SCIENTIFIC_BC_STATE_SEALED.json'
    save(path, {'at': utcnow(), 'complete': completed, 'authority': DM3_AUTH,
                'source_run_id': folder.name, 'full_CPU_archive_proof': ref(audit_path / 'metrics.json'),
                'latest_point': proof['latest_point'], 'actual_complete_BO3': native['complete_training_BO3'],
                'PPO_effective_unique_credit': 0, 'positive_optimizer': positive, 'cursor': actual,
                'model_export': proof['endpoint_model'], 'native_metrics': ref(native_path),
                'GPU_restore_required_inline_before_next_optimizer': proof['GPU_restore_required_inline_before_next_optimizer'],
                'all_original_hash_ACKs_and_two_recovery_points_verified': True})
    arm.setdefault('original_input_capsule', folder.name)
    arm.update(latest_scientific_source=folder.name, latest_state_seal=ref(path),
               latest_archive_catalog=ref(audit_path / 'verified-archive-catalog.json'),
               training_finished=completed, positive_optimizer_state_exists=True)
    if completed:
        pool, league = export_pool(proof['endpoint_model'], ref(path))
        phase.update(status='BC_complete', opponent_policy_bindings=pool, frozen_PPO_opponents=league)
    return ref(path)


def seal_PPO(phase, folder, scope, audit_path, proof):
    arm = phase['arms']['D']
    results = folder / 'remote-results'
    exact = load(results / 'latest-exact-GPU-restore.json')
    original = load(results / 'complete-inherited-state-restore.json')
    bound = load(results / 'DM3-own-deck-binding.json')
    if (not exact['model_optimizer_all_RNG_exact'] or not original['all_rng_and_CPU_sampler_exact']
            or exact['source_run_id'] != scope['source_run_id'] or bound['exact_deck_sha256'] != D1
            or original['source_run_id'] != scope['source_run_id']):
        raise ValueError('Live original DM2/D1 state and next-action sampler were not restored')
    restore = {'GPU': ref(results / 'latest-exact-GPU-restore.json'),
               'CPU_sampler': ref(results / 'complete-inherited-state-restore.json'),
               'exact_deck': ref(results / 'DM3-own-deck-binding.json'),
               'cold_both': ref(results / 'framework-v2-cold-recovery.json')}
    if scope['engineering_only']:
        values = load(results / 'PB2-real-input-parity.json')
        validate_parity_metrics(values)
        expected = load(verify(phase['parent_restore_audit']))
        if (proof['actual_unique'] != 98389 or proof['new_PPO_updates'] != 12
                or values['real_decisions'] != proof['latest_pending_decisions'] or values['real_decisions'] < 512
                or any(p['model_state_revision'] != expected['parent_revision'] for p in proof['checked_points'])):
            raise ValueError('DM3 needs native D1/league parity without engineering weight updates')
        accept = load(STAGE.parent / 'DM2-D1-top10-ppo-20261210' / 'DM2_REAL_D1_ACCEPTANCE.json')
        accept.update(at=utcnow(), DM3_authority=DM3_AUTH, DM3_engineering_run=folder.name,
                      DM3_exact_restore=restore, DM3_independent_archive=ref(audit_path / 'metrics.json'),
                      DM3_real_league_input_parity=ref(results / 'PB2-real-input-parity.json'),
                      DM3_engineering_states_never_adopted=True,
                      DM3_frozen_PPO_league=phase['frozen_PPO_opponents'])
        path = STAGE / 'DM3_REAL_DIFFERENCE_ACCEPTANCE.json'
        save(path, accept)
        phase.update(status='PPO_ready', real_difference_acceptance=ref(path), PPO_acceptance_complete=True,
                     scientific_training_admitted=True)
        return ref(path)
    if scope['source_run_id'] != arm['latest_scientific_source'] or not proof['positive_optimizer_evidence']['complete']:
        raise ValueError('Only the latest original positive scientific DM3 continuation is sealable')
    count = proof['actual_unique']
    terminal = count >= DM3_TARGET
    path = folder / 'SCIENTIFIC_PPO_STATE_SEALED.json'
    export = None
    if terminal:
        if not proof['endpoint_model'] or proof['latest_pending_decisions'] or proof['checked_points'][-1]['partial_PPO']:
            raise ValueError('Fixed DM3 endpoint requires a full update and immutable actor export')
        name = 'dm3-D1-top100-ppo-endpoint'
        destination = ROOT / 'agents/learned' / name
        # The endpoint metadata reports the new phase's actual credits and full archive.
        export_bundle(destination, PARENT_BUNDLE, proof['endpoint_model'], deck(PARENT_BUNDLE / 'deck.csv'), name,
                      {'training_run_id': folder.name, 'checkpoint_version': proof['latest_point']['cursor']['version'],
                       'stage_effective_unique': count - 98389, 'scientific_training_decisions': count - 98389,
                       'stage_PPO_updates': proof['new_PPO_updates'] - 12,
                       'DM3_full_archive': ref(audit_path / 'metrics.json')})
        export = {'spec': ref(destination / 'spec.json'), 'model': ref(destination / 'model.pt'),
                  'deck': ref(destination / 'deck.csv')}
    save(path, {'at': utcnow(), 'authority': DM3_AUTH, 'source_run_id': folder.name, 'complete': terminal,
                'original_DM2': phase['parent_restore_audit'], 'live_exact_restore': restore,
                'actual_effective_unique': count, 'new_effective_unique': count - 98389,
                'actual_PPO_updates': proof['new_PPO_updates'], 'new_PPO_updates': proof['new_PPO_updates'] - 12,
                'full_CPU_archive_proof': ref(audit_path / 'metrics.json'), 'latest_point': proof['latest_point'],
                'whole_update_overshoot': max(count - DM3_TARGET, 0), 'export': export})
    arm.update(latest_scientific_source=folder.name, latest_state_seal=ref(path), training_finished=terminal,
               actual_effective_unique=count, latest_archive_catalog=ref(audit_path / 'verified-archive-catalog.json'))
    if export:
        arm['exported_endpoint'] = export
        phase['status'] = 'PPO_complete'
    return ref(path)


def seal(run_id):
    began = time.monotonic()
    state = idle()
    phase = state['forward_phases'][KEY]
    folder = ROOT / 'runs' / run_id
    scope = load(folder / 'config.json')
    name = 'engineering_run_ids' if scope['engineering_only'] else 'training_run_ids'
    if state['last_run_id'] != run_id or phase[name][-1] != run_id or scope['PB2_authorization'] != DM3_AUTH:
        raise ValueError('Seal the owned most recent DM3 ticket only')
    attempts = load(folder / 'attempts.json')
    if len(attempts) != 1 or attempts[0]['status'] not in ('completed', 'checkpointed'):
        raise ValueError('Original interrupted ticket needs full identity, archive and clock reconciliation')
    audit_path, proof = archive(scope, folder, None)
    if scope['PB2_learning_role'] == BC_ROLE:
        receipt = seal_BC(phase, folder, scope, audit_path, proof)
    else:
        receipt = seal_PPO(phase, folder, scope, audit_path, proof)
    elapsed = time.monotonic() - began
    state['budget_used']['cpu_job_wall_hours'] += elapsed / 3600
    charge = folder / 'DM3_SEAL_CPU_CHARGE.json'
    save(charge, {'at': utcnow(), 'CPU_seconds': elapsed, 'verified_state': receipt})
    phase.setdefault('support_CPU_receipts', []).append(ref(charge))
    publish(state, f'Sealed the original DM3 state from {run_id}.')
    print(receipt, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('run_id')
    args = parser.parse_args()
    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        seal(args.run_id)
