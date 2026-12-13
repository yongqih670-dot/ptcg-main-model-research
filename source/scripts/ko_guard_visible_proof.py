"""Rebind the short candidate proof to strictly observable seeds before scoring."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.hs4_register import ref, verify
from scripts.ko_guard_control import GIB, records, run_lanes, publish
from scripts.ko_guard_fixture import STUDY
from scripts.ko_guard_worker import proof
from scripts.split_ko_trace_worker import board

AMENDMENT = STUDY / 'VISIBLE_SEED_AMENDMENT.json'


class VisibleProposal:
    def __init__(self, law, key):
        self.law = law
        self.key = key

    def bank(self, unused_archive_key, stream, count):
        if stream != 'short-mechanics-independent':
            raise ValueError('The visible seed adapter only binds the short candidate proof')
        return self.law.bank(self.key, stream, count)


class VisibleSeedPrior:
    def __init__(self, prior, seed):
        self.prior = prior
        self.seed = seed

    def proposal(self, belief, view, own_deck):
        law = self.prior.proposal(belief, view, own_deck)
        if law is None:
            return None
        current = view['current']
        if current['players'][1 - current['yourIndex']]['hand'] is not None:
            raise ValueError('The seed input unexpectedly contains the other hand')
        effect = view['select'].get('effect') or {}
        snapshot = {'precommitted_actor_seed': self.seed, 'seat': current['yourIndex'],
                    'round': current['round'], 'turn': current['turn'], 'board': board(current),
                    'effect_serial': effect.get('serial'), 'remaining_counters': view['select']['remainDamageCounter']}
        digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(',', ':')).encode('ascii')).hexdigest()
        return VisibleProposal(law, 'KO-guard-visible-root-v2:' + digest)


def amend():
    if AMENDMENT.exists():
        raise FileExistsError(AMENDMENT)
    atomic_json(AMENDMENT, {'at': utcnow(), 'protocol': ref(STUDY / 'PREREGISTRATION.json'),
        'runtime': ref(Path(__file__).resolve()), 'timing': 'Registered during first official source enrollment, prior to terminal scoring.',
        'scope': 'Retain all raw baseline BO3. Repeat every eligible native short check with a policy seed fixed before collection and a digest of root round, turn, acting seat, public board, public effect identity and remaining counters. The completed source hash is only for identity, split, and the disjoint offline scoring bank. It cannot affect the action or mechanical check seeds.',
        'census_policy': 'Retain any originally enrolled full waves. Rebuild the candidate ledger before score roster creation. If the original exposure-triggered expansion already starts, all of its fixed waves stay in the study. The reference thresholds and all terminal streams and statistics stay frozen.',
        'prior_output_treatment': 'The first candidate ledger is retained as a technical run. Counts generated with the visible-only seed replace it for every scientific estimate.',
        'new_terminal_labels_seen': 0})
    print(ref(AMENDMENT), flush=True)


def reproof_lane(params, runtime, engine, prior, check):
    request = read_json(verify(params['label_protocol']))
    for resource in request['runtime']:
        verify(resource)
    file = params['folder'] / 'VISIBLE_ROOTS.jsonl'
    for index, case in enumerate(params['cases'], 1):
        audit = []
        restricted = VisibleSeedPrior(prior, case['task']['policy_seed'])
        for step in case['steps']:
            check()
            actual = proof(dict(case, step=step), runtime, engine, restricted, check)
            audit.append(dict(step=step, **actual))
        append_series(file, {'case': case, 'visible_audit': audit})
        atomic_json(params['folder'] / 'PROGRESS.json', {'at': utcnow(), 'completed': index, 'expected': len(params['cases'])})
    atomic_json(params['folder'] / 'RESULT.json', {'journal': ref(file), 'sources': len(params['cases'])})


def visible_records(phase):
    rows = records(phase, 'survey')
    corrected = {}
    for entry in records(phase, 'reproof'):
        case, audit = entry['case'], entry['visible_audit']
        task_id = case['task']['id']
        if task_id in corrected or [r['step'] for r in audit] != case['steps']:
            raise ValueError('The corrected mechanical ledger has duplicate or missing roots')
        corrected[task_id] = (case, audit)
    expected = {row['task']['id'] for row in rows if row['audit']}
    if set(corrected) != expected:
        raise ValueError('Every source with eligible roots requires a corrected public audit')
    for row in rows:
        if row['task']['id'] not in corrected:
            continue
        case, audit = corrected[row['task']['id']]
        if row['source'] != case['source'] or [r['step'] for r in row['audit']] != case['steps']:
            raise ValueError('Source identity or eligible root changed during the technical correction')
        row['technical_original_audit'] = row['audit']
        row['audit'] = audit
    return rows


def run_reproof(state, phase):
    if phase['status'] != 'survey_complete':
        raise ValueError('Finish source enrollment before the public-seed correction')
    original = read_json(AMENDMENT)
    verify(original['runtime'])
    rows = records(phase, 'survey')
    cases = [{'task': row['task'], 'source': row['source'], 'steps': [r['step'] for r in row['audit']]}
             for row in rows if row['audit']]
    binding = STUDY / 'VISIBLE_PROOF_BINDING.json'
    atomic_json(binding, {'at': utcnow(), 'amendment': ref(AMENDMENT), 'protocol': phase['protocol'],
                           'old_census': phase['census'], 'cases': cases, 'runtime': [original['runtime']]})
    phase['visible_proof_binding'] = ref(binding)
    phase['reproof_cursor'] = 0
    used = state['budget_used']
    used['new_workspace_artifacts_gib'] += (binding.stat().st_size + AMENDMENT.stat().st_size) / GIB
    if cases:
        import psutil

        width = min(len(cases), 6 if psutil.virtual_memory().available >= 13 * GIB else 4)
        run_lanes(state, phase, 'reproof', [{'cases': cases[i::width], 'label_protocol': ref(binding)}
                                         for i in range(width)], 7200, 'reproof_sampled')
    checked = visible_records(phase)
    changed = 0
    status = Counter()
    for row in checked:
        for a, b in zip(row.get('technical_original_audit', []), row['audit'], strict=True):
            changed += a.get('programs') != b.get('programs')
            status[b['status']] += 1
    receipt = STUDY / 'VISIBLE_CANDIDATE_CENSUS.json'
    atomic_json(receipt, {'at': utcnow(), 'binding': ref(binding), 'complete_source_BO3': len(checked),
                          'all_damage_effects': sum(r['all_effects'] for r in checked), 'root_status': status,
                          'guard_changed_sources': sum(any(a.get('programs', {}).get('guarded') for a in r['audit']) for r in checked),
                          'guard_disagreement_sources': sum(any(a.get('guard_refuses_or_redirects') for a in r['audit']) for r in checked),
                          'programs_changed_by_seed_correction': changed, 'terminal_labels_opened': 0})
    phase['visible_census'] = ref(receipt)
    used['new_workspace_artifacts_gib'] += receipt.stat().st_size / GIB
    publish(state, phase, 'visible_proof_complete', 'Bind eligible public action cases before opening independent terminal seeds')
    print(phase['visible_census'], read_json(receipt), flush=True)


if __name__ == '__main__':
    amend()
