"""Conditioned-hand technical confirmation of an already admitted public selector."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import ref, verify
from scripts.ko_guard_control import STAGE, publish
from scripts.ko_guard_fixture import STUDY
from scripts.ko_guard_terminal_control import load_banks, paired, run_terminal
from scripts.looking_prior_control import GIB, LOCK, state_for_study
from scripts.target_selection_precision import effect_label


def confirm():
    state = state_for_study()
    phase = state['forward_phases'][STAGE]
    parent = read_json(verify(phase['protocol']))
    development = read_json(verify(phase['development_result']))
    if phase['status'] == 'public_admitted':
        if not development['admitted_to_conditional_hand_confirmation']:
            raise ValueError('Public development admission did not pass')
        path = STUDY / 'CONDITIONAL_PROBE_PROTOCOL.json'
        runtime = read_json(verify(phase['label_protocol']))['runtime']
        atomic_json(path, {'at': utcnow(), 'protocol': phase['protocol'], 'public_result': phase['development_result'],
                           'runtime': runtime, 'cases': development['confirmation_candidates_if_admitted'],
                           'scoring': 'Check all public-development robust positive source roots in the sealed list, with two new independent 32-world banks for each offline hand condition. Unconditional signals remain the primary efficacy estimate. No correction to the action programs.',
                           'gates': parent['gates']})
        state['budget_used']['new_workspace_artifacts_gib'] += path.stat().st_size / GIB
        phase.update(confirm_protocol=ref(path), confirm_cursor=0)
        publish(state, phase, 'confirm_ready', 'Run the fixed independent conditional terminal banks')
    if phase['status'] in ('confirm_ready', 'confirm_partial'):
        run_terminal(state, phase, 'confirm')
    if phase['status'] != 'confirm_complete':
        raise ValueError('The frozen confirmation roster did not complete')
    label_protocol = read_json(verify(phase['confirm_protocol']))
    bank = load_banks(phase, 'confirm')
    originals = load_banks(phase, 'label')
    summaries = []
    for case in label_protocol['cases']:
        key = (case['task']['id'], case['step'])
        previous = {row['seed'] for block in originals[(*key, 'public')] for row in block['pairs']}
        hands = {}
        independent = {}
        for condition in ('factual', 'compatible'):
            sections = sorted(bank[(*key, condition)], key=lambda item: item['batch'])
            if [len(b['pairs']) for b in sections] == [32, 32]:
                worlds = [row for block in sections for row in block['pairs']]
                current = {row['seed'] for row in worlds}
                if len(current) != len(worlds) or current.intersection(previous):
                    raise ValueError('A conditional environment seed was repeated')
                previous.update(current)
                hands[condition] = paired(worlds, 'guarded', 'base')
                independent[condition] = [paired(part['pairs'], 'guarded', 'base')['paired_point'][0] for part in sections]
        grade = effect_label(hands, parent['gates']['changed_action_min']) if len(hands) == 2 else 'unavailable'
        robust = grade == 'positive' and all(min(values) > 0 for values in independent.values()) and all(
            stat['complete_worlds'] / stat['n'] >= parent['gates']['terminal_completion_floor'] for stat in hands.values())
        summaries.append({'task': case['task'], 'step': case['step'], 'hands': hands, 'bank_points': independent,
                          'grade': grade, 'robust': robust})
    positive = [v for v in summaries if v['robust']]
    seats = Counter(row['task']['seat'] for row in positive)
    opponents = {row['task']['opponent'] for row in positive}
    gates = parent['gates']
    passed = (len(positive) >= gates['minimum_robust_positive_sources'] and len(opponents) >= gates['minimum_opponents']
              and min(seats[0], seats[1]) >= gates['minimum_per_seat'])
    out = STUDY / 'CONDITIONAL_PROBE_RESULT.json'
    atomic_json(out, {'at': utcnow(), 'protocol': phase['confirm_protocol'], 'summary': summaries,
                      'robust_examples': len(positive), 'physical_seats': dict(seats), 'opponents': sorted(opponents),
                      'passed': passed, 'new_BO3_sources': 0})
    phase['confirm_result'] = ref(out)
    state['budget_used']['new_workspace_artifacts_gib'] += out.stat().st_size / GIB
    publish(state, phase, 'candidate_holdout_ready' if passed else 'conditional_not_admitted',
            'Adjudicate one frozen public action in a new holdout' if passed else 'Document the public candidate mixed-hand confirmation')
    print(phase['confirm_result'], passed, flush=True)


if __name__ == '__main__':
    with exclusive(LOCK):
        confirm()
