"""Explain paired next-turn prize loss using already archived native actions."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.damage_counter_ko_guard import attack_cost_missing
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import AUTONOMY, ref
from scripts.split_ko_trace_analysis import route, zipped

STUDY = AUTONOMY / 'activations/DH6-prize-followup-continuity-20261206'
PARENT = AUTONOMY / 'activations/DH6-ko-target-followup-20261205'


def pokemon(board):
    return [*board['active'], *board['bench']]


def lookup_by_line(board, lineage):
    return {lineage.get(card['serial'], card['serial']): {**card, 'position': zone}
            for zone in ('active', 'bench') for card in board[zone]}


def window(trace, path, seat, attacks):
    root = trace['root']
    start_turn = root['turn']
    target_turn = start_turn + 2
    stage = root
    lineage, seen_evo, seen_attach = {}, set(), set()
    our_evolutions, our_attaches, energy_removal = [], [], []
    attacks_used = []
    opp_damage, opp_removed = set(), {}
    for record in trace['events']:
        if stage['turn'] > target_turn:
            break
        before, after = stage, record['after']
        stage = after
        t = before['turn']
        for event in record['logs']:
            true_actor = event.get('playerIndex')
            if event['event'] == 'evolve' and event.get('serial') is not None and event.get('serialTarget') is not None:
                old, new = event['serialTarget'], event['serial']
                stamp = (t, true_actor, old, new)
                if stamp not in seen_evo:
                    seen_evo.add(stamp)
                    lineage[new] = lineage.get(old, old)
                    if true_actor == seat and t == target_turn:
                        our_evolutions.append({'original_serial': lineage[new], 'from': old, 'to': new, 'into': event.get('cardId')})
            if event['event'] == 'attach' and true_actor == seat and t == target_turn:
                stamp = (event.get('serial'), event.get('serialTarget'))
                if stamp not in seen_attach:
                    seen_attach.add(stamp)
                    our_attaches.append({'energy': event.get('cardId'), 'target_serial': event.get('serialTarget')})
            if t == target_turn and true_actor == 1-seat:
                if event['event'] == 'hp_change' and event.get('value', 0) < 0:
                    opp_damage.add(event.get('serial'))
                if event['event'] == 'move_card' and event.get('toArea')==3 and event.get('fromArea') in (4,5):
                    serial = event.get('serial')
                    if serial is not None:
                        opp_removed[serial] = event.get('cardId')
        if t == start_turn + 1:
            old = {p['serial']: p for p in pokemon(before['board'][seat])}
            new = {p['serial']: p for p in pokemon(after['board'][seat])}
            for serial in old.keys() & new.keys():
                lost = Counter(old[serial]['energy']) - Counter(new[serial]['energy'])
                if lost:
                    energy_removal.append({'serial': serial, 'lost': dict(lost), 'after': new[serial]['energy'],
                                           'events': record['logs']})
        if t == target_turn and before['seat']==seat:
            chosen = [act['attackId'] for act in record['selected'] if act['type'] in (13,'Attack')]
            for attack in chosen:
                front = before['board'][seat]['active'][0]
                attacks_used.append({'attack': attack, 'attacker': front, 'line': lineage.get(front['serial'],front['serial']),
                                     'legal': before['legal_attacks'], 'targets': lookup_by_line(before['board'][1-seat],lineage)})
    return {'attacks': attacks_used, 'attachment': our_attaches, 'evolution': our_evolutions,
            'removed_energy_in_reply': energy_removal,
            'our_turn_start': path['turn_start'].get('2'),
            'legal_attacks': path['actions_by_turn']['2']['legal'],
            'target_knockouts': [{'line':lineage.get(i,i),'serial':i,'card':opp_removed[i]} for i in opp_removed if i in opp_damage]}


def classify(row, pair, cards, attacks, seat):
    base, guard = map(route, pair['traces'])
    baseline, alternative = (window(raw, path, seat, attacks) for raw,path in zip(pair['traces'],(base,guard),strict=True))
    baseline_use = baseline['attacks'][0] if baseline['attacks'] else None
    alternate_use = alternative['attacks'][0] if alternative['attacks'] else None
    extra_early = {p['serial'] for p in guard['resolved_KO']} - {p['serial'] for p in base['resolved_KO']}
    former_target = [p for p in baseline['target_knockouts'] if p['line'] in extra_early]
    gross = row['base_own']['prizes_taken'] - row['guard_own']['prizes_taken']
    immediate = pair['replayed'][1]['immediate']['prizes']-pair['replayed'][0]['immediate']['prizes']
    reasons, other = [], []
    if baseline_use and baseline_use['attack'] not in alternative['legal_attacks']:
        reasons.append('original_attack_unavailable')
        if alternate_use and alternate_use['attacker']['id']==baseline_use['attacker']['id']:
            missing = attack_cost_missing(attacks[baseline_use['attack']]['energies'],alternate_use['attacker']['energy'])
            if missing:
                reasons.append('same_species_missing_attack_energy')
        if alternate_use and alternate_use['attacker']['id']!=baseline_use['attacker']['id']:
            other.append('different_attacker_species')
        if alternative['removed_energy_in_reply']:
            reasons.append('opponent_removed_public_energy')
        if baseline['evolution'] and not alternative['evolution']:
            other.append('evolution_occurred_only_in_original_window')
        if baseline['attachment'] and not alternative['attachment']:
            other.append('attachment_occurred_only_in_original_window')
    elif baseline_use and alternate_use and baseline_use['attack']==alternate_use['attack']:
        reasons.append('same_attack')
    else:
        reasons.append('different_attack_with_original_available_or_no_execution')
    if former_target:
        reasons.append('earlier_KO_overlaps_original_followup_target')
    if immediate >= gross:
        other.append('immediate_prize_gain_covers_followup_loss')
    missed = []
    if baseline_use and alternate_use:
        for obj in baseline['target_knockouts']:
            identity = obj['line']
            if identity in extra_early or identity in {x['line'] for x in alternative['target_knockouts']}:
                continue
            old = baseline_use['targets'].get(identity)
            new = alternate_use['targets'].get(identity)
            missed.append({'line':identity,'card':obj['card'],'base_target_on_attack':old,'guard_target_on_attack':new})
    return {'reasons': reasons, 'other_observations': other, 'original': baseline, 'guarded': alternative,
            'prior_removed_later_targets':former_target,'missed_targets_excluding_earlier_KO':missed,
            'own_next_prize_loss':gross,'guard_immediate_extra_prizes':immediate,'combined_self_prize_delta':immediate-gross,
            'public_net_prize_delta':row['prize_deltas'],'single_game_scores':row['single_game_scores']}


def audit():
    STUDY.mkdir(exist_ok=True)
    src=PARENT/'MECHANISM_RESULT.json'
    data=read_json(src)
    meta=read_json(ROOT/'ptcg_lab/public_cg/metadata.json')
    cards={p['cardId']:p for p in meta['cards']}
    attacks={p['attackId']:p for p in meta['attacks']}
    focus=[]
    controls=defaultdict(Counter)
    for case in data['case_analysis']:
        seat=case['task']['seat']
        grouped=defaultdict(dict)
        for row in case['paired_windows']:
            if not all(row[k].get('complete') for k in ('base_own','guard_own')):
                continue
            group=controls[case['group']]
            group['common_own_turn']+=1
            if row['guard_own']['prizes_taken']>=row['base_own']['prizes_taken']:
                continue
            group['own_next_prizes_lower']+=1
            grouped[row['bank']['path']][row['seed']]=row
        for bank in grouped.values():
            path=next(iter(bank.values()))['bank']
            for pair in zipped(path)['pairs']:
                if pair['seed'] not in bank:
                    continue
                row=bank[pair['seed']]
                value=classify(row,pair,cards,attacks,seat)
                controls[case['group']].update(value['reasons'])
                if case['group']=='negative_point' and row['outcome']=='split_worsens':
                    focus.append({'task':case['task'],'step':case['step'],'seed':pair['seed'],'bank':path,
                                  'case_proof':case['replay_proof'],**value})
    if len(focus)!=21:
        raise ValueError(f'The predeclared exact focus did not reproduce: {len(focus)}')
    dest=STUDY/'FOLLOWUP_PRIZE_AUDIT.json'
    atomic_json(dest, {'at':utcnow(),'parent_replay':ref(src),'spec':'The 21 worlds are all worse-terminal pairs from negative-point source BO3 where both our next turns were observed and the guarded arm won fewer prizes. All old stable-positive and tied sources remain separate control groups. A world can have multiple verified mechanisms. Earlier target KOs are checked by physical lineage and netted against the following loss.',
          'focus_count':21,'focus_distinct_source_BO3':len({r['task']['id'] for r in focus}),
          'focus_reasons':Counter(k for x in focus for k in x['reasons']),
          'controls_by_development_group':controls,'focus':focus})
    print(ref(dest),dict(Counter(k for x in focus for k in x['reasons'])),flush=True)


if __name__=='__main__':
    audit()
