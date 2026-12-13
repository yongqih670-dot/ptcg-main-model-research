"""Bounded native certificates for observable, same-turn bare-D winning lines."""
from collections import Counter, defaultdict
from ctypes import c_char_p, c_int, c_int64, c_void_p, CDLL, POINTER
import gzip
from itertools import permutations
import json
from pathlib import Path
import sys
import time

from pb2_d_lethal_scan import (ROOT, SOURCE, STUDY, atomic_json, card_at, checked, classify_menu,
                               index, read_json, reference, utcnow)
from ptcg_lab.hs4_replay_audit import decision_view, reconcile_visible
from ptcg_lab.opponent_hand_search import NativeSearch

FAMILIES = ('attack', 'boss', 'munk')
COIN = 46


class NativeAudit(NativeSearch):
    def __init__(self, library):
        loaded = CDLL(str(library))
        loaded.GameInitialize.argtypes = []
        loaded.GameInitialize.restype = None
        loaded.GameInitialize()
        super().__init__(loaded)
        self.guarded = hasattr(self.lib, 'PB2ProofStep')
        if self.guarded:
            signatures = {
                'PB2ProofBegin': ([c_void_p, POINTER(c_int), c_int], c_int),
                'PB2ProofStep': ([c_void_p, c_int64, POINTER(c_int), c_int], c_char_p),
                'PB2ProofIssue': ([], c_int),
                'PB2ProofTurnEnded': ([], c_int),
                'PB2ProofFile': ([], c_char_p),
                'PB2ProofLine': ([], c_int),
            }
            for name, (args, result) in signatures.items():
                function = getattr(self.lib, name)
                function.argtypes, function.restype = args, result

    def root(self, token, view, deck, placeholder=1, manual_coin=True):
        cur = view['current']
        me, other = (cur['players'][s] for s in (cur['yourIndex'], 1-cur['yourIndex']))
        if (view['select']['deck'] is not None or cur.get('looking')
            or not all(c is not None for c in other['active'])
            or not other['active'] or any(c for p in (me, other) for c in p['prize'])):
            raise ValueError('Unsupported visible root layout')
        sizes = (me['deckCount'], len(me['prize']), other['deckCount'], len(other['prize']), other['handCount'], 0)
        world = [(c_int*n)(*([placeholder]*n)) for n in sizes]
        root = self._state(self.lib.SearchBegin(self.pointer, token, len(token), *world, int(manual_coin)))
        parity, _ = reconcile_visible(decision_view(view, view), decision_view(root['observation'], view), ({}, {}))
        if parity != 'matched':
            raise ValueError(f'Original visible snapshot/menu differs: {parity}')
        if self.guarded:
            reason = self.lib.PB2ProofBegin(self.pointer, (c_int*len(deck))(*deck), len(deck))
            if reason:
                raise ValueError(f'Native hidden-reference mask refused root: {reason}')
        return root

    def guarded_step(self, node, action):
        if not self.guarded:
            return self.step(node, action), None, False
        array = (c_int*len(action))(*action)
        payload = self.lib.PB2ProofStep(self.pointer, node['searchId'], array, len(action))
        issue = self.lib.PB2ProofIssue()
        where = f"{self.lib.PB2ProofFile().decode().replace(chr(92), '/').rsplit('/', 1)[-1]}:{self.lib.PB2ProofLine()}"
        reason = {1: 'hidden_dependency', 2: 'unenumerated_randomness'}.get(issue)
        return self._state(payload), (reason, where) if reason else None, bool(self.lib.PB2ProofTurnEnded())


def descriptor(obs, option, cards):
    cur = obs['current']
    seat = cur['yourIndex']
    kind = option['type']
    result = {'type': kind}
    if kind == 13:
        result['attack_id'] = option['attackId']
    if kind in (7, 10) and option.get('area', 2) in (2, 4, 5):
        player = cur['players'][seat]
        card = player['hand'][option['index']] if kind == 7 else card_at(player, option)
        if card:
            result.update(card_id=card['id'], name=cards[card['id']]['name'])
    if kind == 3 and option.get('area') in (4, 5):
        card = card_at(cur['players'][option['playerIndex']], option)
        if card:
            result.update(card_id=card['id'], name=cards[card['id']]['name'], hp=card['hp'],
                          seat=option['playerIndex'], area=option['area'], index=option['index'])
    if kind == 0:
        result['number'] = option.get('number')
    return result


class Search:
    def __init__(self, engine, origin, deadline, depth, nodes):
        self.engine = engine
        self.seat = origin['current']['yourIndex']
        self.turn = origin['current']['turn']
        self.deadline = deadline
        self.limit_depth, self.limit_nodes = depth, nodes
        self.calls = 0
        self.unknown = Counter()
        self.response_nodes = Counter()

    def step(self, node, action, depth, boss, munk, attacked):
        if time.monotonic() >= self.deadline:
            self.unknown['timeout'] += 1
            return None, None
        if depth >= self.limit_depth:
            self.unknown['depth'] += 1
            return None, None
        if self.calls >= self.limit_nodes:
            self.unknown['nodes'] += 1
            return None, None
        self.calls += 1
        try:
            nxt, issue, turn_ended = self.engine.guarded_step(node, action)
        except (ValueError, KeyError, IndexError) as exc:
            self.unknown[f'native_transition_error:{exc}'] += 1
            return None, None
        if issue:
            reason, where = issue
            self.unknown[f'{reason}:{where}'] += 1
            return None, None
        obs = node['observation']
        sel = obs['select']
        child = nxt['observation']
        cur = child['current']
        event = {'actor': obs['current']['yourIndex'], 'context': sel['context'], 'action': action,
                 'selected': [descriptor(obs, sel['option'][i], self.engine.cards) for i in action]}
        if cur['turn'] != self.turn or turn_ended or any(e['type'] == 3 for e in child.get('logs') or []):
            return False, None
        if cur['result'] >= 0:
            event['terminal'] = {'winner': cur['result'], 'turn': cur['turn'],
                                 'prizes': [len(p['prize']) for p in cur['players']]}
            return cur['result'] == self.seat, event
        status, continuation = self.solve(nxt, depth+1, boss, munk, attacked)
        if status:
            event['next'] = continuation
        return status, event

    def solve(self, node, depth, boss, munk, attacked):
        obs = node['observation']
        cur, sel = obs['current'], obs.get('select')
        if sel is None or not sel.get('option') and sel['minCount'] > 0:
            self.unknown['missing_menu'] += 1
            return None, None
        other = cur['yourIndex'] != self.seat
        coin = sel['context'] == COIN
        universal = other or coin
        if coin and (sel['minCount'] != 1 or sel['maxCount'] != 1 or
                     sorted(o['type'] for o in sel['option']) != [1, 2]):
            self.unknown['unrecognized_coin_menu'] += 1
            return None, None
        if depth >= self.limit_depth:
            self.unknown['depth'] += 1
            return None, None
        if sel['context'] == 0:
            if other:
                self.unknown['opposing_main_phase'] += 1
                return None, None
            if attacked:
                return False, None
            families, _ = classify_menu(cur, sel, [])
            actions = (([i], boss+int(k=='boss'), munk+int(k=='munk'), k=='attack')
                       for k in FAMILIES if (k!='boss' or not boss) and (k!='munk' or munk < 2)
                       for i in families.get(k, []))
        else:
            opts = range(len(sel['option']))
            # The native input is ordered. Enumerate every permutation for universal choices.
            actions = ((list(p), boss, munk, attacked) for count in range(sel['minCount'], sel['maxCount']+1)
                       for p in permutations(opts, count))
        winners, undecided = [], False
        if universal:
            self.response_nodes['coin' if coin else 'opponent'] += 1
        for action, b, m, a in actions:
            outcome, evidence = self.step(node, action, depth, b, m, a)
            if outcome is None:
                if universal:
                    return None, None
                undecided = True
                if self.calls >= self.limit_nodes or time.monotonic() >= self.deadline:
                    break
            elif universal and not outcome:
                return False, None
            elif outcome:
                if not universal:
                    return True, evidence
                winners.append(evidence)
        if universal:
            if not winners:
                self.unknown['missing_universal_branches'] += 1
                return None, None
            return True, {'all': winners, 'reason': 'coin' if coin else 'opponent_choice'}
        return (None, None) if undecided else (False, None)

    def roots(self, node, options):
        results = {}
        for family in FAMILIES:
            if family not in options:
                continue
            results[family] = {'status': 'no_win_in_scoped_search'}
            incomplete = False
            for option in options[family]:
                out, tree = self.step(node, [option], 0, int(family=='boss'), int(family=='munk'), family=='attack')
                if out:
                    results[family] = {'status': 'proved', 'tree': tree}
                    break
                incomplete |= out is None
            else:
                if incomplete:
                    results[family]['status'] = 'uncovered'
        return results


def origin_at(episode, seat, step):
    player = episode['steps'][step][seat]
    if player['status'] != 'ACTIVE':
        raise ValueError('Replay root is not an acting-seat observation')
    obs = player['observation']
    return {key: obs[key] for key in ('current','select','logs')}, (obs.get('search_begin_input') or '').encode('ascii')


def load_cases(phase):
    p = read_json(SOURCE/'PREREGISTRATION.json')
    originals = {r['series_id']: r for r in index(SOURCE/'ATTEMPT_INDEX.jsonl.gz', p)}
    receipt = read_json(STUDY/f'{phase}_RECEIPT.json')
    rows = [json.loads(line) for line in checked(receipt['journal']).splitlines()]
    return p, [(row, originals[row['series_id']]) for row in rows]


def certificate_probe(engine, plan, budget, episode, seat, window, deck, wall_deadline, placeholder=1):
    result = {'round': window['round'], 'turn': window['turn'], 'factual': window['factual'],
              'root_count': len(window['roots']), 'family_statuses': {}, 'unknown': {}, 'native_calls': 0,
              'response_nodes': {}}
    reasons, answers, decision_counts = Counter(), defaultdict(Counter), Counter()
    for row in window['roots']:
        remaining = {f: opts for f, opts in row['offer'].items()
                     if result['family_statuses'].get(f, {}).get('status') != 'proved'}
        if not remaining:
            continue
        if time.monotonic() >= wall_deadline:
            raise TimeoutError('Proof wall time exhausted before the next root')
        view, token = origin_at(episode, seat, row['step'])
        try:
            if not token:
                raise FileNotFoundError('missing_native_token')
            root = engine.root(token, view, deck, placeholder)
            probe = Search(engine, view, min(wall_deadline, time.monotonic()+budget['proof_root_seconds_max']),
                           budget['proof_max_native_depth'], budget['proof_max_native_nodes_per_root'])
            answers_at_root = probe.roots(root, remaining)
            for f, outcome in answers_at_root.items():
                answers[f][outcome['status']] += 1
                if outcome['status'] == 'proved':
                    result['family_statuses'][f] = {**outcome, 'step': row['step'],
                        'factual_action': row['action'], 'factual_submitted_family': row['submitted'],
                        'root_prizes': len(view['current']['players'][seat]['prize'])}
            reasons.update(probe.unknown)
            decision_counts.update(probe.response_nodes)
            result['native_calls'] += probe.calls
        except (KeyError, ValueError, IndexError, FileNotFoundError) as exc:
            reasons[f'root_uncovered:{exc}'] += 1
            for f in remaining:
                answers[f]['uncovered'] += 1
        finally:
            engine.end()
    for family, counts in answers.items():
        if family not in result['family_statuses']:
            result['family_statuses'][family] = {'status': 'uncovered' if counts['uncovered'] else 'no_win_in_scoped_search'}
        result['family_statuses'][family]['root_results'] = dict(counts)
    result['unknown'] = dict(reasons)
    result['response_nodes'] = dict(decision_counts)
    return result


def proved_windows(result):
    return [w for w in result['windows'] if any(v['status'] == 'proved' for v in w['family_statuses'].values())]


def run(phase):
    import psutil
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    begin, cpu = time.monotonic(), time.process_time()
    plan = read_json(STUDY/'PROTOCOL.json')
    caps = plan['budget']
    deadline = begin+min(caps['native_fixture_wall_seconds'] if phase=='DEV' else caps['proof_wave_wall_seconds'],
                         plan['report_unix']-time.time()-120)
    binding = read_json(STUDY/'NATIVE_BUILD_V3.json')['library']
    if reference(ROOT/binding['path']) != binding:
        raise ValueError('Bound proof engine bytes differ')
    engine = NativeAudit(ROOT/binding['path'])
    original, cases = load_cases(phase)
    deck_path = ROOT/'agents/learned/pb2-D-PPO-endpoint/deck.csv'
    deck = list(map(int, deck_path.read_text(encoding='utf-8-sig').split()))
    journal = STUDY/f'{phase}_PROOF_V3.jsonl'
    totals, cells, families, reasons = Counter(), defaultdict(Counter), Counter(), Counter()
    progress = STUDY/f'{phase}_PROOF_V3_PROGRESS.json'
    with journal.open('x', encoding='utf-8') as out:
        for i, (scanned, source) in enumerate(cases, 1):
            seat = source['task']['seat']
            cell = cells[source['task']['opponent'], seat]
            item = {'task': source['task'], 'series_id': source['series_id'], 'source': source['source'],
                    'trajectory': source['trajectory'], 'windows': []}
            if 'status' in scanned:
                item['status'] = scanned['status']
            elif any(w['roots'] for w in scanned['windows']):
                ep = json.loads(gzip.decompress(checked(source['source'])))
                for window in scanned['windows']:
                    if not window['roots']:
                        continue
                    w = certificate_probe(engine, plan, caps, ep, seat, window, deck, deadline)
                    item['windows'].append(w)
                    for k, f in w['family_statuses'].items():
                        families[k, f['status']] += 1
                    reasons.update(w['unknown'])
            out.write(json.dumps(item, separators=(',', ':'))+'\n')
            won = proved_windows(item)
            counts = Counter(w['factual'] for w in won)
            counts.update(series_processed=1, series_with_certificate=bool(won),
                          candidate_windows=len(item['windows']),
                          native_calls=sum(w['native_calls'] for w in item['windows']))
            for label in {w['factual'] for w in won}:
                counts[f'series_{label}'] += 1
            totals.update(counts)
            cell.update(counts)
            if i == len(cases) or i%(4 if phase=='DEV' else 16)==0:
                out.flush()
                atomic_json(progress, {'at': utcnow(), 'processed': i, 'scheduled': len(cases),
                    'status': 'complete' if i==len(cases) else 'running',
                    'totals': dict(totals), 'unknown_roots_or_edges': dict(reasons),
                    'family_windows': [{'family': k, 'status': s, 'n': n} for (k, s), n in sorted(families.items())],
                    'cells': [{'opponent': o, 'seat': s, **dict(v)} for (o, s), v in sorted(cells.items())],
                    'wall_seconds': time.monotonic()-begin, 'process_cpu_seconds': time.process_time()-cpu})
    atomic_json(STUDY/f'{phase}_PROOF_V3_RECEIPT.json', {
        'at': utcnow(), 'engine': binding, 'runtime': reference(Path(__file__).resolve()),
        'proof_journal': reference(journal), 'progress': reference(progress),
        'wall_seconds': time.monotonic()-begin, 'process_cpu_seconds': time.process_time()-cpu,
        'gpu_job_wall_seconds': 0})


if __name__ == '__main__':
    run(sys.argv[1])
