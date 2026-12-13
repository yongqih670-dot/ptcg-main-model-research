"""Forward registration for HS2 terminal-judge precision."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_early_control import AUTONOMY, LOCK, STAGE as PARENT, book, state_for_study
from scripts.hs2_early_experiment import load
from scripts.hs2_hand_outcome_control import launch
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs2_judge_precision import legacy_audit
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.hs4_run_local import save

STAGE = 'HS2_NATIVE_JUDGE_PRECISION'
STUDY = AUTONOMY/'activations/HS2-native-judge-precision-20261207'
WORKER = 'scripts/hs2_judge_native.py'


def publish(state, phase, status, message):
    phase['status'] = status
    state.update(current_phase=f'{STAGE}_{status.upper()}', next_action=message)
    save(state)
    index = AUTONOMY/'latest-continuation.json'
    latest = read_json(index); latest[STAGE] = phase
    atomic_json(index, latest)


def bind(state, phase, key, filename, data, status, message):
    path = STUDY/filename
    if path.exists():
        raise ValueError(f'Cannot replace immutable registration {filename}')
    atomic_json(path, {'at': utcnow(), **data})
    phase[key] = ref(path)
    book(state, path)
    publish(state, phase, status, message)
    print(phase[key], flush=True)


def job(state, phase, mode, cases, binding, limit, width=None):
    return launch(state, phase, mode, cases, WORKER, limit, {'action_binding': phase[binding]}, width=width, publisher=publish)


def register(state):
    parent = state['forward_phases'][PARENT]
    if parent['status'] != 'archived':
        raise ValueError('The original 128-source experiment must remain sealed')
    for k in ('report', 'result', 'action_binding', 'extension_roster'):
        verify(parent[k])
    estimates = legacy_audit(parent)
    if len(estimates) != 12:
        raise ValueError('The entire original 12-root extension must be audited')
    final = load(parent,'result')
    keys = {r['source_id'] for r in estimates}
    cases = [r for r in load(parent,'roster')['cases'] if r['source']['task']['id'] in keys]
    if len(cases)!=12:
        raise ValueError('The historical native states cannot be bound exactly')
    STUDY.mkdir(exist_ok=True)
    start_budget = dict(state['budget_used'])
    phase = {'stage_identity': STAGE, 'protocol': parent['protocol'], 'runs': [], 'initial_budget': start_budget}
    state['forward_phases'][STAGE] = phase
    bind(state, phase, 'old_banks', 'LEGACY_12_BANK_AND_PRECISION_AUDIT.json', {
        'sealed_prior':parent['result'], 'exact_old_extension_ids':sorted(keys), 'only_development':True,
        'scope':'Recompute all 12 fixed old roots, 2 hands, 72 confirmation pairs per hand, and separately show the eight old screen draws. The design scenarios impose signed changes of 10 or 15 points using old dispersion and are sensitivity calculations rather than estimates of actual effect size. The fixed-cap estimates assume no censoring.',
        'rows': estimates,
    }, 'registered', 'Bind native draw-order and continuation-policy contrasts on all old roots')
    plan = load(parent,'action_binding')
    runtime = list({r['path']:r for r in [*plan['runtime'], ref(ROOT/WORKER),
                                          ref(ROOT/'scripts/hs2_judge_precision.py')]}.values())
    guard = authorize(state, 3, 8*3600)
    bind(state, phase, 'development', 'DEVELOPMENT_NATIVE_COMPARISON.json', {
        'original_archive':parent['result'], 'old_reanalysis':phase['old_banks'], 'runtime':runtime,
        'old_cases':cases, 'diagnostic_worlds_per_hand':4,
        'diagnostic_only':{'same_world_seed_baseline':'replay first four old confirmation worlds from each hand, compare original outcomes and step counts',
            'draw_order':'permute only both unknown draw piles, holding the exact hand, prizes, same draw cards and native RNG fixed',
            'policy':'keep the actual frozen A and each original opponent through terminal to measure the effect of replacing them with the rule policy after turn+2',
            'factual':'measure old rule agreement on actual post-window public prompts and re-execute authentic legal native prefix until the first mismatch, recording RNG/map limits'},
        'planned_terminal_pairs':288, 'budget':guard,
    }, 'judge_audit_ready', 'Start one bounded 12-root native development run')
    return phase


def development():
    with exclusive(LOCK):
        state = state_for_study()
        phase = state['forward_phases'].get(STAGE) or register(state)
        if phase['status'] == 'judge_audit_failed' and 'development_before_path_fix' not in phase:
            old = load(phase,'development'); old.pop('at')
            phase['development_before_path_fix'] = phase['development']
            old['runtime'] = [ref(ROOT/WORKER) if r['path']==WORKER else r for r in old['runtime']]
            bind(state, phase, 'development', 'DEVELOPMENT_REPLAY_LOCATOR_FIX.json', {
                **old, 'previous_binding': phase['development_before_path_fix'], 'failure':phase['runs'][-1]['attempt'],
                'reason':'Fixed the nested archive locator lookup and empty-log handling before any scored case. No experimental inputs, assignments or stopping rule changed.',
            }, 'judge_audit_ready', 'Retry the same development-only binding after fixing the source locator')
        if phase['status'] in ('judge_audit_ready','judge_audit_failed'):
            job(state, phase, 'judge_audit', load(phase,'development')['old_cases'], 'development', 7200)
        if phase['status'] == 'judge_audit_complete':
            rows = read_lanes(phase['judge_audit'])
            print('Native development roots',len(rows),Counter(r['status'] for r in rows),flush=True)


if __name__ == '__main__':
    development()
