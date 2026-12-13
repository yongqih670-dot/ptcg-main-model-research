"""Attribute each frozen-diagnostic rule-prior fallback from public history."""
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.hand_belief import public_zones
from ptcg_lab.hs1_replay_labels import canonical_sha
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.replay_data import actor_observation
from scripts.hs4_diagnostic import opportunity_rows, source_episode
from scripts.hs4_register import AUTONOMY, BASE, OWNER, ref, verify


def cause(belief, observation, deck, priors):
    if belief.proposal(observation, deck) is not None:
        raise ValueError('Frozen diagnostic fallback no longer reproduces')
    cur = observation['current']
    seat = cur['yourIndex']
    ours = cur['players'][seat]
    known = public_zones(observation, seat, True)
    visible_deck = observation['select'].get('deck')
    if visible_deck is not None:
        known.update({card['serial']: card['id'] for card in visible_deck if card})
    seen = Counter(known.values())
    total = Counter(deck)
    hidden = sum(card is None for card in ours['prize']) + (ours['deckCount'] if visible_deck is None else 0)
    if seen - total or (total - seen).total() != hidden:
        return 'own_zone_accounting'
    opponent_seen = Counter(belief.seen.values())
    if not any(not (opponent_seen - prior) for prior in priors):
        return 'no_prior_contains_public_opponent_history'
    return 'other_public_zone_constraint'


def main():
    began = time.monotonic()
    phase = read_json(AUTONOMY / 'state.json')['forward_phases']['HS4']
    if phase['controller_thread_id'] != OWNER or phase['status'] != 'diagnostic_analyzed' or (AUTONOMY / 'job.lock').exists():
        raise ValueError('Fallback audit requires the closed HS4 diagnostic and idle project')
    journal = verify(phase['diagnostic_journal'])
    roster = read_json(verify(phase['roster']))
    spec = read_json(verify(roster['HS3_search_schedule']))['policies']['C']
    priors = [Counter(deck) for deck in spec['opponent_deck_priors']]
    rows = [json.loads(line) for line in journal.read_bytes().splitlines()]
    unsupported = {row['series_id']: {r['step']: r for r in row['roots'] if r['selector_status']['rule'] == 'no_public_prior'}
                   for row in rows}
    records = []
    with ExitStack() as stack:
        archives = [stack.enter_context(ZipFile(ROOT / entry['path'])) for entry in roster['source_archives']]
        for row in rows:
            if time.monotonic() - began > 300:
                raise TimeoutError('Public fallback audit reached its five-minute bound')
            targets = unsupported[row['series_id']]
            if not targets:
                continue
            digest, replay = source_episode(archives, row)
            if digest != row['source_SHA256']:
                raise ValueError('Source member bytes differ from the accepted diagnostic')
            seat = row['candidate_seat']
            belief = IndexedHandBelief(spec['opponent_deck_priors'])
            deck = None
            for step, obs, _ in opportunity_rows(replay, seat):
                if step > max(targets):
                    break
                if obs['select'] is None:
                    deck = replay['steps'][step + 1][seat]['action']
                    continue
                public = actor_observation(obs)
                belief.update(public)
                target = targets.get(step)
                if target is None:
                    continue
                if canonical_sha(public) != target['public_root_sha256'] or deck is None:
                    raise ValueError('Fallback public root differs from the accepted diagnostic')
                reason = cause(belief, public, deck, priors)
                records.append({'series_id': row['series_id'], 'step': step, 'seat': seat,
                                'family': row['family'], 'reason': reason})
    if len(records) != sum(len(steps) for steps in unsupported.values()):
        raise ValueError('Not every registered public fallback was reproduced')
    by_family = defaultdict(Counter)
    for record in records:
        by_family[record['family']][record['reason']] += 1
    path = BASE / 'INDEPENDENT_PUBLIC_PRIOR_FALLBACK_AUDIT.json'
    result = {'at': utcnow(), 'journal': phase['diagnostic_journal'], 'analysis': phase['analysis'],
              'auditor': ref(Path(__file__)), 'frozen_priors': len(priors), 'fallback_roots': len(records),
              'affected_source_BO3': len({row['series_id'] for row in records}), 'by_family': dict(by_family),
              'reason_counts': dict(Counter(row['reason'] for row in records)), 'records': records,
              'hidden_inputs_used': False, 'selection_or_terminal_results_recomputed': False,
              'counted_CPU_seconds': time.monotonic() - began}
    atomic_json(path, result)
    print(json.dumps({k: result[k] for k in ('fallback_roots', 'affected_source_BO3', 'reason_counts', 'counted_CPU_seconds')}))


if __name__ == '__main__':
    main()
