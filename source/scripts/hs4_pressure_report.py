"""Source-cluster analysis of the preregistered high-pressure decomposition."""
import argparse
from collections import defaultdict, Counter
import json
import os
from pathlib import Path
import sys
import time

os.environ['OPENBLAS_NUM_THREADS'] = '1'
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import AUTONOMY, OWNER, ref, verify
from scripts.hs4_response_dispatch import PRESSURE
from scripts.hs4_run_local import save

NAMES = ('overall_bias', 'pre_response_gain', 'remaining_response_bias', 'opponent_model_gain_at_entry',
         'factual_first_action_gain', 'factual_pickup', 'from_A_trained', 'anchored_trained', 'first_action_match')
VALUE = ('HS2_Brier', 'constant_half_Brier', 'leaf_mean', 'terminal_mean', 'squared_gap_error',
         'action_gap_agreement', 'short_leaf_cases', 'comparator_worlds')


def probability(scores, n):
    if scores is None or len(scores) != n or None in scores:
        return None
    return sum(x > 0 for x in scores) / n


def counts(row, n):
    bias, value, cover = np.zeros(10), np.zeros(10), np.zeros(2)
    for root in row['roots']:
        weight = root['weight']
        cover[1] += weight
        full = root.get('from_A_root', {})
        entry = root.get('from_factual_entry', {})
        learned_root, learned_entry, old_entry, teacher = (probability(bank.get(name), n) for bank, name in
            ((full, 'trained'), (entry, 'trained'), (entry, 'heuristic'), (entry, 'first_teacher')))
        if None not in (learned_root, learned_entry, old_entry, teacher):
            fact = float(root['observed'] > 0)
            cover[0] += weight
            bias += weight * np.array([fact-learned_root, learned_entry-learned_root, fact-learned_entry,
                learned_entry-old_entry, teacher-learned_entry, fact, learned_root, learned_entry,
                float(root['factual_first_action']==root['model_first_action']), 1.])
        branches = root.get('value_branches', [])
        if not branches:
            continue
        original = root['candidates'].index(root['A_action'])
        for group in branches:
            for item in group:
                if item['HS2_leaf'] is not None and item['terminal'] is not None and not item['short_terminal']:
                    p, y = item['HS2_leaf'], item['terminal']
                    value[:4] += weight*np.array([(p-y)**2, (.5-y)**2, p, y])
                    value[6] += weight
        for i, group in enumerate(branches):
            if i == original:
                continue
            finished = [(b, a) for a,b in zip(branches[original], group, strict=True)
                        if all(entry['HS2_leaf'] is not None and entry['terminal'] is not None for entry in (a,b))]
            value[9] += weight * n
            value[7] += weight * len(finished)
            if finished:
                p = sum(b['HS2_leaf']-a['HS2_leaf'] for b,a in finished)/len(finished)
                y = sum(b['terminal']-a['terminal'] for b,a in finished)/len(finished)
                value[4] += weight * (p-y)**2
                value[5] += weight * (float(np.sign(p) == np.sign(y)) if p and y else .5)
                value[8] += weight
    return np.concatenate((bias, value, cover))


def statistics(rows, weights, settings, n):
    strata = defaultdict(list)
    for row in rows:
        strata[row['cohort'], row['opponent_id'], row['candidate_seat']].append(counts(row, n))
    rng = np.random.default_rng(settings['bootstrap_seed'])
    samples = np.zeros((settings['bootstrap_replicates'], 22))
    total = np.zeros(22)
    mix = {'repair_retest': 410/570, 'response_blind': 160/570}
    for (cohort, opponent, _), entries in sorted(strata.items()):
        data = np.asarray(entries)
        x = len(data)
        weight = weights[opponent] * mix[cohort] / (2*x)
        total += data.sum(axis=0) * weight
        samples += (rng.multinomial(x, [1/x]*x, size=len(samples)) @ data)*weight
    def ratio(a, b):
        valid = samples[:, b] > 0
        if total[b] == 0 or not valid.any():
            return None
        return {'mean': float(total[a]/total[b]), 'CI95': np.quantile(samples[valid, a]/samples[valid, b], [.025,.975]).tolist()}
    result = {name: ratio(k, 9) for k,name in enumerate(NAMES)}
    for k, name in enumerate(VALUE[:6]):
        result[name] = ratio(k + 10, 16 if k < 4 else 18)
    result['matched_anchor_coverage'] = ratio(20, 21)
    result['paired_terminal_coverage'] = ratio(17, 19)
    with np.errstate(divide='ignore', invalid='ignore'):
        values = (samples[:,1]-samples[:,2])/samples[:,9]
    valid = np.isfinite(values)
    result['pre_response_minus_remaining_bias'] = {'mean': float((total[1]-total[2])/total[9]),
        'CI95': np.quantile(values[valid], [.025,.975]).tolist()} if total[9] and valid.any() else None
    return result


def analyze():
    begun = time.monotonic()
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        s=read_json(AUTONOMY/'state.json')
        phase=s['forward_phases']['HS4']['pressure']
        if s['controller_thread_id']!=OWNER or s['active_job'] or phase['status']!='probe_archived':
            raise ValueError('Expected sealed pressure diagnosis')
        meta=read_json(verify(phase['probe_metrics']))
        doc=read_json(verify(phase['protocol']))
        roster=read_json(verify(doc['source_roster']))
        expected=read_json(verify(doc['development_cohort']))['sources']
        rows=list(map(json.loads,verify(meta['source_journal']).read_bytes().splitlines()))
        if [(r['series_id'],r['source_SHA256']) for r in rows]!=[(r['series_id'],r['source_SHA256']) for r in expected]:
            raise ValueError('Diagnosis roster differs')
        roots=[r for row in rows for r in row['roots']]
        if len(roots)!=180 or any([r['step'] for r in x['roots']]!=[r['step'] for r in y['pressure_roots']] for x,y in zip(rows,expected,strict=True)):
            raise ValueError('Frozen pressure root list differs')
        estimates=statistics(rows,roster['opponent_weights'],doc['analysis'],doc['probe']['worlds'])
        why=estimates['pre_response_gain'],estimates['remaining_response_bias']
        if estimates['matched_anchor_coverage']['mean']<doc['analysis']['minimum_anchor_coverage']:
            route='insufficient_anchor_coverage'
        elif max(x['mean'] for x in why) < .05:
            route='branch_value'
        else:
            route='A_continuation' if why[0]['mean'] > why[1]['mean'] else 'opponent_response'
        par=PRESSURE/'DECOMPOSITION_RESULTS.json'
        result={'at':utcnow(),'protocol':phase['protocol'],'probe':phase['probe_metrics'],'source_BO3':len(rows),'roots':len(roots),
            'status_counts':dict(Counter(x['status'] for x in roots)),'estimates':estimates,
            'by_cohort':{name:statistics([r for r in rows if r['cohort']==name],roster['opponent_weights'],doc['analysis'],doc['probe']['worlds'])
                        for name in ('repair_retest','response_blind')},'route':route,'fresh_holdout_opened':0}
        atomic_json(par,result)
        phase.update(status='probe_analyzed',analysis=ref(par),route=route)
        s['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-begun)/3600
        s['budget_used']['new_workspace_artifacts_gib']+=par.stat().st_size/2**30
        s.update(current_phase='HS4_PRESSURE_PROBE_ANALYZED',next_action='Train the supported pressure component: '+route)
        save(s)
        print(json.dumps({k:result[k] for k in ('source_BO3','roots','status_counts','route','estimates')}))


def seal_failed_holdout():
    """Bind one completed set of observations to the prespecified no-promotion decision."""
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        state = read_json(AUTONOMY/'state.json')
        phase = state['forward_phases']['HS4']['pressure']
        if (state['controller_thread_id'] != OWNER or state['active_job'] or state['active_run_id']
                or (AUTONOMY/'job.lock').exists() or phase['status'] != 'holdout_not_passed'):
            raise ValueError('The pressure cohort has no terminal no-promotion decision to seal')
        report = read_json(verify(phase['analysis']))
        fitted = read_json(verify(phase['pfit_metrics']))
        if report['decision']['passed'] or report['new_formal_BO3'] or report['protocol'] != phase['forward_contract']:
            raise ValueError('The independent pressure result does not authorize this closure')
        protocol = read_json(verify(phase['forward_contract']))
        run_receipts = {}
        for stage in ('probe', 'pfit', 'source', 'pholdout'):
            run = ROOT/'runs'/phase['runs'][stage]
            terminal = read_json(run/'remote-terminal.json')
            handle = read_json(run/'remote-job.json')
            download = read_json(run/'ARTIFACT_DOWNLOAD.json')
            props = terminal['properties']
            if (not terminal['terminal'] or props['InvocationID'] != handle['invocation_id']
                    or props['ExecMainStartTimestampMonotonic'] != handle['start_monotonic']
                    or props['Result'] != 'success' or props['ExecMainStatus'] != '0'
                    or download['exit_code'] or ref(run/'artifacts.zip')['sha256'] != download['sha256']):
                raise ValueError(f'Archive or terminal identity differs for {stage}')
            names = ['REGISTRATION.json', 'SOURCE_INPUTS.json', 'remote-job.json', 'remote-terminal.json',
                     'ARTIFACT_DOWNLOAD.json', 'attempts.json', 'metrics.json']
            names.extend(name for name in ('ssh-errors.log', 'RPC_RECOVERED.json', 'CONTROL_ERROR.json')
                         if (run/name).exists())
            run_receipts[stage] = {name: ref(run/name) for name in names}
        estimates = report['estimates']
        total = state['budget_used']
        delta = {key: total[key] - amount for key, amount in phase['baseline_budget_used'].items()
                 if isinstance(amount, (int, float))}
        record = {'at': utcnow(), 'status': 'complete_independent_holdout_formal_gate_not_met',
                  'authority': phase['authority'], 'probe_protocol': phase['protocol'],
                  'diagnosis': protocol['probe_result'], 'training_and_holdout_protocol': phase['forward_contract'],
                  'route': phase['route'], 'selected_checkpoint': fitted['selected']['checkpoint'],
                  'native_acceptance': phase['native_acceptance'], 'independent_holdout': phase['analysis'],
                  'source_archive': phase['fresh_source_archive'], 'runs': run_receipts,
                  'training': {key: fitted[key] for key in ('optimizer_steps', 'fit_decisions', 'tune_decisions',
                      'initial_tune', 'selected', 'fit_sources_with_decisions', 'tune_sources_with_decisions')},
                  'holdout': {key: report[key] for key in ('source_BO3','source_BO3_with_sampled_roots',
                      'held_excluded_slots','sampled_roots','decision')},
                  'primary': {key: estimates.get(key) for key in ('calibration/current_hand/all', 'coverage',
                      'action/current_hand/new-A', 'action/current_hand/new-old')},
                  'budget_delta_before_sealing': delta, 'fresh_formal_BO3': 0}
        target = PRESSURE/'PRESSURE_CLOSURE.json'
        if target.exists():
            raise ValueError('The closure receipt already exists')
        atomic_json(target, record)
        phase.update(status='closed_holdout_gate_not_met', closure=ref(target))
        total['new_workspace_artifacts_gib'] += target.stat().st_size / 2**30
        state.update(current_phase='HS4_PRESSURE_CLOSED', next_action='Archive closed after registered independent gate result')
        save(state)
        print(json.dumps({'receipt': phase['closure'], 'budget': delta, 'gates': report['decision']}), flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seal-failed-holdout', action='store_true')
    seal_failed_holdout() if parser.parse_args().seal_failed_holdout else analyze()
