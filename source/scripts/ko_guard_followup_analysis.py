"""Read early paired mechanisms from the archived native trace banks."""
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.ko_evolution_line import evolution_sources, live_lines, newly_cleared_lines
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.ko_guard_followup_trace import STAGE, STUDY
from scripts.ko_guard_visible_proof import visible_records
from scripts.split_ko_trace_analysis import outcome, route, small_example, timing, zipped
from scripts.split_ko_trace_worker import observed
from scripts.split_ko_window_detail import signatures


def branch_window(trace, path, offset, actor):
    start = path['turn_start'].get(str(offset))
    if not start:
        return {'reach': False, 'ended_before': path['terminal_state']['result'] >= 0}
    end = path['turn_start'].get(str(offset + 1))
    if not end and path['terminal_state']['result'] >= 0 and path['terminal_state']['turn'] == start['turn']:
        end = path['terminal_state']
    chosen = path['actions_by_turn'][str(offset)]
    events = [event for event in path['tactical'] if event['turn_offset'] == offset and event['action_seat'] == actor]
    return {'reach': True, 'complete': bool(end), 'terminal_in_window': bool(end and end['result'] >= 0),
            'prizes_taken': start['board'][actor]['prizes'] - end['board'][actor]['prizes'] if end else None,
            'legal_attacks': chosen['legal'], 'executed_attacks': chosen['used'],
            'attach_prompts': sum(any(action['type'] in (8, 'Attach') for action in event['action']) for event in events),
            'evolution_prompts': sum(any(action['type'] in (9, 'Evolve') for action in event['action']) for event in events),
            'front_changes': sum(str(actor) in event['active_changes'] for event in events)}


def native_target_map(front, original):
    return {a['serial']: b['serial'] for zone in ('active', 'bench')
            for a, b in zip(original[zone], front[zone], strict=True) if a['id'] == b['id']}


def evolution_descendants(trace, initial_serials, foe):
    """Follow native serial replacement through later public evolutions and attacks."""
    line = set(initial_serials)
    current = trace['root']
    root_turn = current['turn']
    events = []
    for entry in trace['events']:
        if current['seat'] == foe:
            if any(action['type'] in (9, 'Evolve') for action in entry['selected']):
                for event in entry['logs']:
                    if (event['event'] == 'evolve' and event.get('playerIndex') == foe
                            and event.get('serialTarget') in line and isinstance(event.get('serial'), int)):
                        line.add(event['serial'])
                        events.append({'kind': 'evolve', 'turn_offset': current['turn'] - root_turn,
                                       'previous_serial': event['serialTarget'], 'new_serial': event.get('serial'),
                                       'new_card_id': event.get('cardId')})
            if any(card['serial'] in line for card in current['board'][foe]['active']):
                events.extend({'kind': 'attack', 'turn_offset': current['turn'] - root_turn, 'attack_id': action['attackId']}
                              for action in entry['selected'] if action['type'] in (13, 'Attack'))
        current = entry['after']
    return events


def analyze_case(item, done):
    case = item['source']
    seat = case['task']['seat']
    actual = zipped(done['actual'])
    visible = actual['steps'][0]['before']
    source_ko = case['proof']['arms']
    extra = set(source_ko['guarded']['KO']) - set(source_ko['base']['KO'])
    by_outcome = defaultdict(Counter)
    pairs_data = []
    examples = {}
    for bank in done['banks']:
        for pair in zipped(bank)['pairs']:
            a, b = map(route, pair['traces'])
            if a['root']['board'] != b['root']['board']:
                raise ValueError('Paired native replay started from different boards')
            flavor = outcome(pair)
            data = by_outcome[flavor]
            data['pairs'] += 1
            windows, catch = timing(a, b, seat)
            base_opp, guard_opp = (branch_window(trace, r, 1, 1 - seat) for trace, r in zip(pair['traces'], (a, b)))
            base_ours, guard_ours = (branch_window(trace, r, 2, seat) for trace, r in zip(pair['traces'], (a, b)))
            restricted = ['prizes_taken', 'executed_attacks', 'legal_attacks']
            for prefix, first, second in [('opponent', base_opp, guard_opp), ('our_followup', base_ours, guard_ours)]:
                data[f'{prefix}_both_reached'] += bool(first['reach'] and second['reach'])
                data[f'{prefix}_only_one_reached'] += first['reach'] != second['reach']
                if first['reach'] and second['reach']:
                    for metric in restricted[1:]:
                        if first[metric] != second[metric]:
                            data[f'{prefix}_{metric}_differs'] += 1
                    data[f'{prefix}_guard_gains_attack'] += bool(second['executed_attacks'] and not first['executed_attacks'])
                    data[f'{prefix}_guard_loses_attack'] += bool(first['executed_attacks'] and not second['executed_attacks'])
                if first['reach'] and second['reach'] and first['complete'] and second['complete']:
                    data[f'{prefix}_both_resolved'] += 1
                    data[f'{prefix}_guard_more_prizes'] += second['prizes_taken'] > first['prizes_taken']
                    data[f'{prefix}_guard_fewer_prizes'] += second['prizes_taken'] < first['prizes_taken']
            mapping = native_target_map(a['root']['board'][1-seat], visible['board'][1-seat])
            extra_serials = {mapping[x] for x in extra}
            first_response = signatures(pair['traces'][0], seat)
            evolved = [entry for entry in first_response['evolutions'] if entry['source'] in extra_serials]
            descendants = evolution_descendants(pair['traces'][0], extra_serials, 1-seat)
            data['original_extra_survivor_evolved_next_turn'] += bool(evolved)
            data['original_extra_line_evolved_by_terminal'] += any(entry['kind'] == 'evolve' for entry in descendants)
            data['original_extra_line_attacked_by_terminal'] += any(entry['kind'] == 'attack' for entry in descendants)
            data['original_extra_survivor_attacked_next_turn'] += any(
                bool(set(entry['active_serials']) & extra_serials) for entry in first_response['executed_attacks'])
            data['guard_immediate_game_win'] += pair['replayed'][1]['immediate']['result'] == seat
            data['original_immediate_game_win'] += pair['replayed'][0]['immediate']['result'] == seat
            data[f'original_to_guard_opponent_prize_{pair["replayed"][0]["opponent_prize"]}_{pair["replayed"][1]["opponent_prize"]}'] += 1
            data['guard_lead_caught_by_opponent_turn'] += catch is not None and catch <= 2
            data['guard_lead_caught_by_own_followup'] += catch == 3
            if flavor not in examples:
                examples[flavor] = small_example(pair, (a, b), windows, catch, bank)
            pairs_data.append({'seed': pair['seed'], 'bank': bank, 'outcome': flavor,
                               'base_opponent': base_opp, 'guard_opponent': guard_opp, 'base_own': base_ours,
                               'guard_own': guard_ours, 'prize_deltas': windows, 'first_catch_offset': catch,
                               'original_extra_survivor_evolved': evolved, 'original_extra_line_actions': descendants,
                               'single_game_scores': [a['terminal'] for a in pair['replayed']]})
    return {'task': case['task'], 'step': case['step'], 'group': item['group'], 'old_metrics': item['old_metrics'],
            'public_root': visible, 'allocation': source_ko, 'replay_proof': done['record'], 'groups': by_outcome,
            'representative_action_chains': examples, 'paired_windows': pairs_data}


def feature_rows(state, metadata):
    parents = state['forward_phases']['DH6_KO_GUARD']
    old = read_json(verify(parents['development_result']))
    index = {(row['task']['id'], row['step']): row['comparison']['guard_vs_base'] for row in old['case_details']
             if 'guard_vs_base_changed' in row['membership']}
    evolves = evolution_sources(metadata)
    labels = []
    coverage = 0
    for row in visible_records(parents):
        proposals = [x for x in row['audit'] if x.get('programs', {}).get('guarded')]
        if not proposals:
            continue
        count = 0
        with gzip.open(verify(row['source']), 'rt', encoding='utf-8') as handle:
            raw = json.load(handle)
        seat = row['task']['seat']
        for prospect in proposals:
            root = observed(raw['steps'][prospect['step']][seat]['observation'])
            lines = live_lines(root['board'][1-seat], metadata, evolves)
            arms = prospect['arms']
            matched = newly_cleared_lines(lines, arms['base']['KO'], arms['guarded']['KO'])
            metrics = index.get((row['task']['id'], prospect['step']))
            labels.append({'task': row['task'], 'step': prospect['step'], 'newly_cleared_species': matched,
                           'score': metrics['paired_point'][0] if metrics else None,
                           'guard_immediate_win': arms['guarded']['result'] == seat})
            count += bool(matched)
        coverage += bool(count)
    return labels, coverage


def analyze():
    state = read_json(AUTONOMY / 'state.json')
    phase = state['forward_phases'][STAGE]
    if phase['status'] != 'trace_complete':
        raise ValueError('All requested paired chains must finish before choosing the one feature')
    original = read_json(verify(phase['protocol']))
    receipt = read_json(verify(phase['trace_receipt']))
    cases = {(x['source']['task']['id'], x['source']['step']): x for x in original['cases']}
    archived = []
    for record in receipt['source_proofs']:
        done = read_json(verify(record))
        archived.append(analyze_case(cases[(done['task']['id'], done['step'])], dict(done, record=record)))
    cards = {x['cardId']: x for x in read_json(ROOT / 'ptcg_lab/public_cg/metadata.json')['cards']}
    features, matches = feature_rows(state, cards)
    path = STUDY / 'MECHANISM_RESULT.json'
    if path.exists():
        raise FileExistsError(path)
    atomic_json(path, {'at': utcnow(), 'trace': phase['trace_receipt'], 'case_analysis': archived,
                       'classification_uses_only_pre_action_public_inputs': 'Keep the original KO set and take all remaining alive copies of at least one public, naturally evolvable species that the original allocation would leave on the board. The static metadata identifies natural evolution without reading a hidden hand or future events. This only filters the unchanged guarded allocation.',
                       'candidate_frozen_for_new_sources_if_supported': 'complete_remaining_evolution_line',
                       'legacy_development_feature_rows': features, 'legacy_full_BO3_sources': 768,
                       'legacy_BO3_trigger_count': matches,
                       'limit': 'The rule is proposed on viewed cases. Ultimate prize, evolution and own attack windows are consequences of the full allocation. A matched pair does not randomize which later step mediates it. Early terminals and censored worlds are kept distinctly.'})
    print(ref(path), 'old sources matching condition', matches, flush=True)


if __name__ == '__main__':
    analyze()
