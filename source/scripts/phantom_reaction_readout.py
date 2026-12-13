"""Attribute native paired prize changes to ordered attack, KO and reserve events."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.hs4_attack_continuity import energy_shortfall
from ptcg_lab.hs4_attack_resolution import log_delta
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import ref, verify
from scripts.phantom_reaction_audit import STUDY


def metadata():
    raw = read_json(ROOT/'ptcg_lab/public_cg/metadata.json')
    return ({v['cardId']: v for v in raw['cards']}, {v['attackId']: v for v in raw['attacks']})


def front(board, seat):
    return next(iter(board[seat]['active']), None)


def cards_on(board, seat):
    return board[seat]['active']+board[seat]['bench']


def native_path(trace, seat):
    origin = trace['root']
    enemy = 1-seat
    initial = origin['turn']
    before = origin
    aliases = {}
    attacks = [[], [], []]
    prize_deltas = [[0, 0] for _ in range(3)]
    hp = {p['serial']: p['hp'] for side in (0, 1) for p in cards_on(origin['board'], side)}
    removals = []
    promotions = []
    own_next = []
    previous_logs = []
    first_enemy_prize = None
    first_enemy_snapshot = None
    end_enemy = None

    def chain(serial):
        return aliases.get(serial, serial)

    def card_chain(card):
        return {**card, 'root_serial': chain(card['serial'])} if card else None

    for index, event in enumerate(trace['events']):
        phase = before['turn']-initial
        after = event['after']
        actor = before['seat']
        now = before['board']
        target = front(now, 1-actor)
        active = front(now, actor)
        actions = event['selected']
        if phase == 1 and first_enemy_snapshot is None:
            first_enemy_snapshot = before
        if phase == 2 and actor == seat and before['context'] in (0, 'Main'):
            own_next.append({'front': card_chain(active), 'bench': [card_chain(p) for p in now[seat]['bench']],
                             'legal_attacks': before['legal_attacks']})
        for action in actions:
            if action['type'] in (13, 'Attack'):
                attacks[phase].append({'step': index, 'seat': actor, 'attack': action['attackId'],
                                       'attacker': card_chain(active), 'target': card_chain(target)})
        fresh_logs = log_delta(previous_logs, event['logs'])
        previous_logs = event['logs']
        for log in fresh_logs:
            name = log['event']
            if name in ('evolve', 'devolve') and 'serialBefore' in log and 'serialAfter' in log:
                aliases[log['serialAfter']] = chain(log['serialBefore'])
            if name == 'hp_change' and log.get('serial') in hp:
                hp[log['serial']] += log['value']
            if (name in ('move_card', 'move_face_down') and log.get('toArea') in (3, 'Discard')
                    and log.get('fromArea') in (4, 5, 'Active', 'Bench') and log.get('serial') in hp):
                serial = log['serial']
                if hp[serial] <= 0:
                    removals.append({'step': index, 'phase': phase, 'serial': serial, 'root_serial': chain(serial)})
        board = after['board']
        for side in (0, 1):
            for pokemon in cards_on(board, side):
                hp[pokemon['serial']] = pokemon['hp']
            delta = now[side]['prizes']-board[side]['prizes']
            prize_deltas[phase][side] += delta
            if side == enemy and delta > 0 and first_enemy_prize is None:
                first_enemy_prize = {'step': index, 'phase': phase, 'amount_on_step': delta}
            old_front, new_front = front(now, side), front(board, side)
            if new_front and (not old_front or chain(old_front['serial']) != chain(new_front['serial'])):
                promotions.append({'phase': phase, 'step': index, 'seat': side, 'before': card_chain(old_front),
                                   'after': card_chain(new_front), 'forced_prompt': before['context'] in (4, 'Change')})
        before = after
        if end_enemy is None and (after['result'] >= 0 or after['turn'] >= initial + 2):
            end_enemy = after
    if end_enemy is None:
        raise ValueError('The exact native replay lacks its archived prize window')
    enemy_prizes = origin['board'][enemy]['prizes']-end_enemy['board'][enemy]['prizes']
    if bool(enemy_prizes) != bool(trace['score']['opponent_prize']):
        raise ValueError('The independently measured opponent prize count differs from the archived indicator')
    original_front = (front(origin['board'], seat) or {}).get('serial')
    enemy_front = (front(origin['board'], enemy) or {}).get('serial')
    counter = next((a for a in attacks[1] if a['seat']==enemy), None)
    pre_counter_enemy_front = front(first_enemy_snapshot['board'], enemy) if first_enemy_snapshot else None
    last_counter = None
    if first_enemy_prize:
        last_counter = next((a for a in reversed(attacks[1]) if a['seat']==enemy
                             and a['step']<=first_enemy_prize['step']), None)
    own_original_ko = bool(last_counter and last_counter['target']
                           and last_counter['target']['root_serial']==original_front
                           and any(k['root_serial']==original_front and last_counter['step']<=k['step']<=first_enemy_prize['step']
                                   for k in removals))
    killed_foe_front = any(k['root_serial']==enemy_front and k['phase']==0 for k in removals)
    post_ko_counter = bool(killed_foe_front and counter and counter['attacker']
                           and any(p['seat']==enemy and p['forced_prompt'] and p['step']<=counter['step']
                                   and p['after']['root_serial']==counter['attacker']['root_serial']
                                   for p in promotions))
    return {'opponent_prizes': enemy_prizes, 'prize_windows': prize_deltas, 'attacks': attacks,
            'removals': removals, 'promotions': promotions, 'first_enemy_prize': first_enemy_prize,
            'counter': counter, 'prize_counter': last_counter, 'damaged_front_ko': own_original_ko,
            'enemy_original_front_KO': killed_foe_front, 'counter_is_forced_replacement': post_ko_counter,
            'enemy_front_at_start': pre_counter_enemy_front, 'own_next_menus': own_next,
            'terminal': trace['score']['terminal']}


def reserve_loss(base, changed, alternative, attacks):
    recipient = alternative['original_recipient']
    use = next((a for a in base['attacks'][2] if a['attacker'] and a['attacker']['root_serial']==recipient), None)
    if not use or recipient == alternative['recipient']:
        return False
    if any(a['attacker'] and a['attacker']['root_serial']==recipient and a['attack']==use['attack']
           for a in changed['attacks'][2]):
        return False
    opportunities = [p for window in changed['own_next_menus']
                     for p in ([window['front']] if window['front'] else [])+window['bench']
                     if p['root_serial']==recipient and p['id']==use['attacker']['id']]
    cost = tuple(sorted(attacks[use['attack']]['energies'] or ()))
    def short(available):
        return energy_shortfall(cost, tuple(sorted(available)))
    return bool(opportunities and all(short(p['energy'])==1 and not short([*p['energy'], alternative['old_energy']])
                                     for p in opportunities))


def same_counter(base, changed):
    a, b = (row['prize_counter'] or row['counter'] for row in (base, changed))
    return bool(a and b and a['attacker'] and b['attacker']
                and a['attacker']['root_serial']==b['attacker']['root_serial'])


def root_features(root, seat, cards, attacks):
    our = front(root['board'], seat)
    other = front(root['board'], 1-seat)
    opposition = cards_on(root['board'], 1-seat)
    our_spec = cards[our['id']]

    def public_lethal(p, shortfall):
        spec = cards[p['id']]
        for aid in spec.get('attacks') or ():
            move = attacks[aid]
            damage = move.get('damage') or 0
            if spec.get('pokemonType') == our_spec.get('weakness'):
                damage *= 2
            if spec.get('pokemonType') == our_spec.get('resistance'):
                damage = max(0, damage-30)
            if damage and damage>=our['hp'] and energy_shortfall(
                    tuple(sorted(move['energies'] or ())), tuple(sorted(p['energy'])))<=shortfall:
                return True
        return False

    return {'front_hp': our['hp'], 'opponent_front_hp': other['hp'],
            'own_prizes': root['board'][seat]['prizes'], 'enemy_prizes': root['board'][1-seat]['prizes'],
            'op_front_lethal_funded': public_lethal(other, 0),
            'op_bench_lethal_funded': any(public_lethal(p, 0) for p in opposition[1:]),
            'op_bench_lethal_one_energy': any(public_lethal(p, 1) for p in opposition[1:])}


def run():
    receipt = read_json(STUDY/'TRACE_RECEIPT.json')
    cards, attacks = metadata()
    groups = defaultdict(list)
    rows = []
    for item in receipt['rows']:
        with gzip.open(verify(item['trace']), 'rt', encoding='utf-8') as handle:
            case = json.load(handle)
        seat = case['task']['seat']
        for pair in case['pairs']:
            before, after = (native_path(pair['arms'][tag], seat) for tag in ('base', 'guarded'))
            delta = after['opponent_prizes']-before['opponent_prizes']
            changed_counter = not same_counter(before, after)
            promoted = after['counter_is_forced_replacement'] and changed_counter
            original = after['damaged_front_ko'] and not before['damaged_front_ko']
            reserve = reserve_loss(before, after, case['alternative'], attacks)
            flags = {'promoted_different_counter_after_KO': promoted,
                     'original_front_KO_only_after_redirect': original,
                     'original_front_KO_with_same_counter': original and not changed_counter,
                     'reserve_line_cost_not_restored': reserve}
            strata = 'added' if pair['stratum']=='added' else 'exact_tie' if delta==0 else 'binary_control_unequal'
            entry = {'task': case['task'], 'root_step': case['step'], 'seed': pair['seed'], 'batch': pair['batch'],
                     'original_binary_group': pair['stratum'], 'delta_enemy_prizes': delta, 'flags': flags,
                     'public_root': root_features(pair['arms']['base']['root'], seat, cards, attacks),
                     'first_prize_events': [before['first_enemy_prize'], after['first_enemy_prize']],
                     'three_turn_prizes': [before['prize_windows'], after['prize_windows']],
                     'counter_attacks': [before['counter'], after['counter']],
                     'attacks_next_own': [before['attacks'][2], after['attacks'][2]],
                     'terminal': [before['terminal'], after['terminal']], 'trace': item['trace']}
            groups[strata].append(entry)
            rows.append(entry)
    if len(rows)!=receipt['exact_pairs']:
        raise ValueError('The reported native pairs differ from the registered receipt')
    summaries = {}
    for key, values in groups.items():
        summaries[key] = {'pairs': len(values), 'source_BO3': len({v['task']['id'] for v in values}),
                          'prize_deltas': dict(Counter(v['delta_enemy_prizes'] for v in values)),
                          'path_flags': {k: sum(v['flags'][k] for v in values) for k in values[0]['flags']},
                          'source_flags': {k: len({v['task']['id'] for v in values if v['flags'][k]}) for k in values[0]['flags']},
                          'visible_features': {k: sum(v['public_root'][k] for v in values)
                                               for k in ('op_front_lethal_funded', 'op_bench_lethal_funded',
                                                         'op_bench_lethal_one_energy')},
                          'terminal_differences': dict(Counter(v['terminal'][1]-v['terminal'][0] for v in values))}
    out = STUDY/'REACTION_DIAGNOSIS.json'
    atomic_json(out, {'at': utcnow(), 'trace': ref(STUDY/'TRACE_RECEIPT.json'), 'summaries': summaries, 'rows': rows,
                      'scope':'Development tracing. Event flags overlap. A ready printed counter and the observed sequence are different fields. Matched controls do not estimate panel prevalence. A trace establishes timing, not a counterfactual intervention on any downstream step.'})
    print(ref(out), summaries, flush=True)


if __name__ == '__main__':
    run()
