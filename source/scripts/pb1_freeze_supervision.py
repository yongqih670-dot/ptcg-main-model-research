"""Freeze the actual qualified cohort using deck/teacher/date eligibility only."""
from pathlib import Path
import sys
from collections import defaultdict, Counter
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from ptcg_lab.pb1_data_contract import teacher_components, validate_manifest, deck_digest


def main():
    base = ROOT/'research/autonomy/activations/PB1-public-replay-20261109'
    audit = ROOT/'runs/20261109T192746Z_pb1-audit_04970a'
    native = ROOT/'runs/20261109T194345Z_pb1-cpu-native-decks-002_13c4f9'
    status = read_json(native/'metrics.json')
    if not status['complete'] or status['errors'] or status['invalid_actions'] or status['internal_random_fallbacks']:
        raise ValueError('The fixed native compatibility gate has not passed')
    candidate_plan = read_json(base/'EXACT_DECK_CANDIDATES_FROZEN.json')
    # All three candidates passed. Preserve the predeclared coverage preference,
    # independent of the tiny probe's scores.
    selected = candidate_plan['candidate_decks'][0]['deck_sha256']
    deck_rows = read_json(audit/'deck-descriptive-evidence.json')['decks']
    allowed_main = {r['deck_sha256'] for r in deck_rows if r['archetype'] == 'Dragapult'
                    and r['appearances'] >= 50 and not r['current_parent_UNK_card_ids']
                    and not r['current_parent_zero_attack_ids']}
    opponent = next(r['deck_sha256'] for r in deck_rows if r['deck_sha256'].startswith('27d93fec'))
    bundle = 'agents/learned/pb1-native-candidate-da197928-v2'
    opponent_bundle = 'agents/learned/pb1-native-candidate-27d93fec-v2'
    for folder, digest in [(bundle, selected), (opponent_bundle, opponent)]:
        cards = list(map(int, (ROOT/folder/'deck.csv').read_text(encoding='utf-8').split()))
        if len(cards) != 60 or deck_digest(cards) != digest:
            raise ValueError('Frozen native bundle no longer contains the exact60card multiset')
    originals = read_json(audit/'audit-series.json')['series']
    candidates = []
    for source in originals:
        seats = [seat for seat in (0, 1) if source['deck_hashes'][str(seat)] in allowed_main | {opponent}]
        if not seats:
            continue
        identities = {str(seat): {'name': source['teacher_name_proxies'][seat],
            'verified_team_id': source.get('verified_team_ids', {}).get(str(seat)),
            'verified_submission_id': source['verified_submission_ids'].get(str(seat))} for seat in seats}
        candidates.append({'episode_id': source['episode_id'], 'eligible_seats': seats,
                           'teacher_identity': identities, 'source': source})
    components = teacher_components(candidates)
    names = defaultdict(set)
    for group in candidates:
        for seat in group['eligible_seats']:
            names[components[(group['episode_id'], seat)]].add(group['teacher_identity'][str(seat)]['name'])
    validation_names = {'Raihan Ramadistra', 'knshnb', 'tyr1218'}
    held_names = {'Darren Sheehan', 'islet', 'Hawksartelier', 'Capitaalgain'}
    validation = {key for key, values in names.items() if values & validation_names}
    held = {key for key, values in names.items() if values & held_names}
    if validation & held:
        raise ValueError('A teacher alias component spans reserved roles')
    train_dates = {'2026-10-22', '2026-10-28', '2026-11-02'}
    validation_dates = {'2026-11-08'}
    groups, counts = [], Counter()
    for group in candidates:
        source = group['source']
        date = source['episode_create_date']
        role = 'train' if date in train_dates else 'validation' if date in validation_dates else None
        if role is None:
            continue
        seats = [seat for seat in group['eligible_seats'] if components[(group['episode_id'], seat)] not in held
                 and ((components[(group['episode_id'], seat)] in validation) == (role == 'validation'))]
        if not seats:
            continue
        groups.append({**{k: source[k] for k in ('episode_id', 'episode_create_date', 'actor_audit_path',
            'actor_audit_sha256', 'visible_BO3_trajectory_sha256')}, 'partition': role,
            'eligible_seats': seats, 'teacher_identity': {str(seat): group['teacher_identity'][str(seat)] for seat in seats}})
        for name, allowed in [('main', allowed_main), ('opponent', {opponent}), ('selected_exact_own', {selected})]:
            matching = [seat for seat in seats if source['deck_hashes'][str(seat)] in allowed]
            if matching:
                counts[role+'_'+name+'_complete_BO3'] += 1
                counts[role+'_'+name+'_nonforced'] += sum(source['seat_nonforced_decisions'][str(seat)] for seat in matching)
    encoder_files = []
    for child in ('ptcg', 'data'):
        encoder_files += [p for p in (ROOT/bundle/child).rglob('*') if p.is_file()
                         and '__pycache__' not in p.parts and p.suffix != '.pyc']
    encoder_files += [ROOT/'ptcg_lab'/name for name in ('replay_data.py', 'pb1_bc_data.py',
        'pb1_supervision.py', 'token_features.py', 'bc_features.py', 'public_agent.py', 'agents.py', 'pb1_data_contract.py')]
    encoder_files += [p for p in (ROOT/'ptcg_lab/public_cg').rglob('*') if p.is_file()
                     and '__pycache__' not in p.parts and p.suffix != '.pyc']
    def ref(path):
        return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}
    manifest = {'at': utcnow(), 'schema': 'pb1_supervised_complete_BO3_v1',
        'actor_targets_only': True, 'whole_game_BPTT': True, 'scientific_PPO_credit': 0,
        'feature_bundle': bundle, 'encoder_files': [ref(p) for p in sorted(set(encoder_files))],
        'audit_series': ref(audit/'audit-series.json'), 'selected_own_deck_sha256': selected,
        'supervision_allowed_deck_sha256': sorted(allowed_main | {opponent}),
        'main_supervision_deck_sha256': sorted(allowed_main), 'opponent_supervision_deck_sha256': [opponent],
        'own_bundle': bundle, 'opponent_bundle': opponent_bundle, 'groups': groups,
        'offline_test_reservation': read_json(ROOT/'research/autonomy/state.json')['forward_phases']['PB1']['offline_test_reservation'],
        'train_create_dates': sorted(train_dates), 'validation_create_dates': sorted(validation_dates),
        'validation_name_proxy_components': {key: sorted(names[key]) for key in sorted(validation)},
        'reserved_test_name_proxy_components': {key: sorted(names[key]) for key in sorted(held)},
        'all_observed_alias_components': {key: {'names': sorted(values),
            'role': 'validation' if key in validation else 'reserved_test' if key in held else 'train'}
            for key, values in sorted(names.items())},
        'selection_rule': 'Normal complete source, compatible exact deck with>=50source appearances, date and global observed teacher alias role; no win/loss filter. Full BO3 never spans partitions; only selected teacher seats are targets. Preserve every round/game for eligible seats.',
        'main_BC_is_family_conditioned': True,
        'main_BC_family_conditioning_note': '8fully represented concrete Dragapult lists, each original teacher actual own deck conditioning. Main C/D PPO always the single selected da197928 list. Actual qualified960trainBO3, not2000; only95selected-exact-deck trainBO3, disclosed separately.',
        'sample_and_identity_limitations': 'Official rating-ranked capped daily sample; observed names and matched team IDs are exclusion components. Unmatched names remain proxies; unobserved real-human aliases cannot be certified.',
        'qualified_counts': dict(counts), 'candidate_preference': ref(base/'EXACT_DECK_CANDIDATES_FROZEN.json'),
        'native_compatibility': ref(native/'metrics.json'), 'independent_test_not_opened': True}
    contract = validate_manifest(ROOT, manifest)
    path = base/'SUPERVISION_SPLIT_FROZEN.json'
    if path.exists():
        raise FileExistsError('Qualified source cohort is immutable')
    atomic_json(path, manifest)
    atomic_json(base/'SELECTED_EXACT_DECK_AND_DATA_FROZEN.json', {'at': utcnow(), 'complete': True,
        'own_deck_sha256': selected, 'own_deck_file': ref(ROOT/bundle/'deck.csv'),
        'opponent_BC_deck_sha256': opponent, 'supervision_manifest': ref(path), 'qualified_counts': dict(counts),
        'contract': contract, 'tiny_native_scores_not_used_for_ranking': True,
        'no_model_or_optimizer_updates': True, 'full_BC_and_PPO_Gates_still_required': True})
    print({'manifest': str(path), 'sha256': sha256(path), 'counts': dict(counts), 'contract': contract})


if __name__ == '__main__':
    main()
