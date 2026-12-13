"""Seal the split-KO retrospective once the fixed native jobs have ended."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.looking_prior_control import GIB, LOCK, state_for_study
from scripts.split_ko_trace_binding import STUDY
from scripts.split_ko_trace_control import STAGE, publish


def close():
    state = state_for_study()
    stage = state['forward_phases'][STAGE]
    if stage['status'] != 'node_complete' or len(stage['runs']) != 3:
        raise ValueError('Close only after the three fixed native jobs have completed')
    run_rows = []
    for run in stage['runs']:
        attempt, = read_json(verify(run['attempt']))
        if attempt['status'] != 'complete':
            raise ValueError('An owned attempt was incomplete')
        run_rows.append({'run_id': run['run_id'], 'receipt': run['attempt'],
                         'cpu_wall_seconds': attempt['counted_execution_seconds']})
    replay = read_json(verify(stage['trace_receipt']))
    node = read_json(verify(stage['node_result']))
    if replay['distinct_development_source_BO3'] != 8 or replay['pair_counts'] != {
            'both_chains_retained': 1024, 'original_exact_pairs': 1024}:
        raise ValueError('The exact replay denominator drifted')
    if node['distinct_source_BO3'] != 1 or any(v['all_worlds']['n'] != 32 for v in node['outcomes'].values()):
        raise ValueError('The intervention denominator drifted')
    additional = {p.stem: p for p in (STUDY / name for name in (
        'ROUTE_ANALYSIS.json', 'WINDOW_DETAIL.json', 'RULE_REVIEW_BINDING.json',
        'RULE_REVIEW_RESULT.json', 'ANALYSIS.md'))}
    rules = read_json(additional['RULE_REVIEW_RESULT'])
    if rules['new_BO3'] or any(rules['comparisons'][rule]['directionally_positive_sources'] for rule in (
            'retain_and_gain', 'retain_and_win_now')):
        raise ValueError('The evidence must be reviewed before publishing a stop decision')
    result = STUDY / 'STAGE_DECISION.json'
    if result.exists():
        raise FileExistsError(result)
    spent = state['budget_used']
    spent['new_workspace_artifacts_gib'] += sum(p.stat().st_size for p in additional.values()) / GIB
    accounting = {k: spent[k] - value for k, value in stage['initial_usage'].items() if isinstance(value, (int, float))}
    atomic_json(result, {
        'at': utcnow(), 'classification': 'replayed_and_explained_multiple_mechanisms_no_admitted_public_action',
        'strength_objective_achieved': False,
        'application_goal_status_before_and_after': state['forward_phases']['DH6']['goal']['status'],
        'trace': stage['trace_receipt'], 'public_forecast': stage['public_shadow_result'],
        'mechanism_intervention': stage['node_result'], 'analysis': {k: ref(v) for k, v in additional.items()},
        'actual_counts': {'archived_BO3_sources': 66, 'archived_additional_prize_sources': 8, 'exact_trace_pairs': 1024,
                          'node_intervention_pairs': 64, 'new_BO3_sources': 0, 'training_updates': 0,
                          'candidate_holdout_BO3': 0, 'formal_BO3': 0},
        'stopping_reason': 'The two prospective-input public rules are exploratory on old sources. Each yields zero repeated directionally positive roots, and no competitive lift. Source 245 localized evidence cannot substitute for a repeated public action benefit across independently sourced BO3.',
        'run_accounting': run_rows, 'accounting_before_sealing_this_receipt': accounting,
    })
    spent['new_workspace_artifacts_gib'] += result.stat().st_size / GIB
    stage['stage_decision'] = ref(result)
    publish(state, stage, 'retrospective_archived_no_admission',
            'Preserve the eight-source retrospective and unchanged DH6/DH7 receipts. No split damage candidate meets the existing action admission gate.')
    print(stage['stage_decision'], flush=True)


if __name__ == '__main__':
    with exclusive(LOCK):
        close()
