"""Run and report the frozen A versus AC1 comparison after endpoint sealing."""
from pathlib import Path
import math
import sys
import time

from ac1_prepare import AUTONOMY, BASE, ROOT, ref, verify
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, read_series, utcnow
from scripts.hs3_eval_followthrough import (EvaluationVariant, LOCK, MAX_TICKET, TARGET,
                                            accepted_prefix, dispatch, reattach, save)
from scripts.hs3_report import POINT_SCORES, strength

VARIANT = EvaluationVariant(BASE, 'AC1', ('A', 'AC1'), 'ac1-eval')


def prepare(state):
    phase = state['forward_phases']['AC1']
    design_ref = phase['protocol']
    assert ref(ROOT / design_ref['path']) == design_ref
    design = read_json(ROOT / design_ref['path'])
    arm = phase['arms']['D']
    seal_ref = arm['latest_state_seal']
    assert ref(ROOT / seal_ref['path']) == seal_ref
    seal = read_json(ROOT / seal_ref['path'])
    assert arm['training_finished'] and seal['complete']
    exported = seal['export']
    assert all(ref(ROOT / exported[k]['path']) == exported[k] for k in ('spec', 'model'))
    model = read_json(ROOT / exported['spec']['path'])
    folder = ROOT / exported['bundle_path']
    assert model['model_sha256'] == exported['model']['sha256'] and model['kind'] == 'zone_memory_rl'
    original = design['original_A']
    verify(original)
    files = {p.relative_to(folder).as_posix(): ref(p)['sha256'] for p in folder.rglob('*')
             if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
    agents = {'A': original, 'AC1': {**model, 'files': files}}
    assert all(agents['AC1']['parameters'][key] == value for key, value in original['parameters'].items())
    assert (folder/'deck.csv').read_bytes() == (ROOT/original['path']/'deck.csv').read_bytes()
    frozen = design['holdout_schedule']
    assert ref(ROOT/frozen['path']) == frozen
    holdout = read_json(ROOT/frozen['path'])
    path = BASE/'EVALUATION_SCHEDULE.json'
    schedule = {**holdout, 'protocol': design_ref, 'policies': agents}
    if path.exists():
        assert read_json(path) == schedule
    else:
        if state['active_run_id'] or state['active_job'] or LOCK.exists():
            raise ValueError('The training controller must finish before admitting evaluation')
        atomic_json(path, schedule)
        previous = read_json(ROOT/state['forward_phases']['HS3']['evaluation_storage_profile']['path'])
        template = BASE/'EVALUATION_STORAGE_TEMPLATE.json'
        atomic_json(template, {**previous, 'authority': phase['authority']})
        phase.update(comparison_design=design_ref, evaluation_compute_authority=phase['authority'],
                     evaluation_storage_profile=ref(template), evaluation_schedule=ref(path),
                     offline_test_semantic_inspection_started=True)
        save(state)
    assert phase['evaluation_schedule'] == ref(path)
    return {arm: ref(path) for arm in VARIANT.arms}, agents, design, holdout


def report(design, holdout):
    state = read_json(AUTONOMY/'state.json')
    phase = state['forward_phases']['AC1']
    assert not state['active_run_id'] and not state['active_job'] and not LOCK.exists()
    rows = {}
    for arm in VARIANT.arms:
        _, count, folder = accepted_prefix(phase, arm, VARIANT)
        assert count == TARGET
        rows[arm] = sorted(read_series(folder/'series.jsonl'), key=lambda row: row['series_id'])
    scores, comparisons = strength(rows, {
        'weights': holdout['weights'], 'fresh_tasks': holdout['tasks'],
        'bootstrap_replicates': design['bootstrap_replicates'], 'both_require_gain_ge': design['minimum_gain'],
        'both_CI95_lower_greater_than': design['CI95_lower_strictly_greater_than'],
    }, VARIANT.arms, {'AC1_minus_A': 2026112242})
    cells = {}
    for opp in holdout['opponents']:
        cells[opp] = {}
        for arm in VARIANT.arms:
            matching = [r for r in rows[arm] if r['opponent_id'] == opp]
            cells[opp][arm] = {'BO3': len(matching), 'win': sum(r['result']=='win' for r in matching),
                               'loss': sum(r['result']=='loss' for r in matching),
                               'draw': sum(r['result']=='draw' for r in matching),
                               'score': math.fsum(POINT_SCORES[r['result']] for r in matching)/len(matching)}
    contrast = comparisons['AC1_minus_A']
    classification = ('improvement' if contrast['passes_gate'] else
                      'regression' if contrast['CI95'][1] < 0 else 'inconclusive')
    output = BASE/'COMPARISON_RESULTS.json'
    if output.exists():
        raise FileExistsError(output)
    atomic_json(output, {'at': utcnow(), 'protocol': phase['protocol'], 'schedule': phase['evaluation_schedule'],
                         'candidate_proof': phase['arms']['D']['latest_state_seal'],
                         'complete_BO3_by_arm': {arm: len(rows[arm]) for arm in VARIANT.arms},
                         'score_by_arm': scores, 'comparisons': comparisons, 'opponents': cells,
                         'classification': classification, 'holdout_limits': design['holdout_limits'],
                         'evaluation_runs': phase['evaluation_run_ids']})
    phase.update(status='complete_'+classification, comparison_results=ref(output))
    state.update(current_phase='AC1_COMPLETE', last_completed_action='Archived the fixed A vs AC1 comparison.',
                 next_action='Report the frozen AC1 comparison.')
    save(state)
    print({'scores': scores, 'comparison': contrast, 'classification': classification}, flush=True)


def main():
    stop = time.monotonic()+55*3600
    with exclusive(AUTONOMY/'ac1-evaluation-sequence.lock'):
        schedules, agents, design, holdout = prepare(read_json(AUTONOMY/'state.json'))
        if sys.argv[1:] == ['--reattach']:
            reattach(VARIANT, schedules)
        elif sys.argv[1:]:
            raise SystemExit('Usage: ac1_evaluate.py [--reattach]')
        for arm in VARIANT.arms:
            while time.monotonic()+MAX_TICKET < stop:
                if dispatch(arm, schedules, agents, VARIANT):
                    break
            else:
                raise TimeoutError('Finite AC1 evaluation controller window reached')
        report(design, holdout)


if __name__ == '__main__':
    main()
