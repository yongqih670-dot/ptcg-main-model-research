"""Inventory the archived bare-D games using only legal observation/action pairs."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.agents import validate_action
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.pb1_replays import trajectory_digest

AUTONOMY = ROOT / 'research/autonomy'
STUDY = AUTONOMY / 'activations/PB2-D-missed-lethal-20261208'
SOURCE = AUTONOMY / 'activations/PB2-D-two-public-rules-5600-20261207'
MODEL = ROOT / 'agents/learned/pb2-D-PPO-endpoint/model.pt'
D_SHA = '3b83bc378406a7bcb62be19e04c28e8a5a48905a7a20d8e1109ac637f41bb0e3'
INDEX_SHA = '8530c0812fd3b981af23c312d466e12d38fca57e21e482dbb080c1bad78c7fd3'
BOSS, MUNK = 1182, 112


def checked(ref):
    path = ROOT / ref['path']
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != ref['sha256']:
        raise ValueError(f'Hash mismatch: {path}')
    return raw


def reference(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path.read_bytes()).hexdigest()}


def index(path, plan):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        rows = [r for r in map(json.loads, stream) if r['task']['arm'] == 'D' and r['status'] == 'accepted']
    expected = {r['id']: r for r in plan['schedule'] if r['arm'] == 'D'}
    cells = Counter((r['task']['opponent'], r['task']['seat']) for r in rows)
    for key in ('series_id', 'episode_id', 'trajectory', 'actor_sha'):
        if len({r[key] for r in rows}) != 5600:
            raise ValueError(f'Incomplete or duplicate {key}')
    if (len(cells) != 16 or set(cells.values()) != {350} or len(expected) != 5600
        or {r['task']['id'] for r in rows} != expected.keys()
        or any(r['task'] != expected[r['task']['id']] for r in rows)):
        raise ValueError('Source schedule differs from the sealed eight-opponent two-seat bare-D allocation')
    if (set(plan['excluded_public_trajectories']) & {r['trajectory'] for r in rows}
        or set(plan['excluded_actor_traces']) & {r['actor_sha'] for r in rows}):
        raise ValueError('Replay identity overlaps the excluded historical sources')
    return sorted(rows, key=lambda r: (r['task']['replicate'] >= 4, r['task']['id']))


def card_at(player, option):
    zone = {4: 'active', 5: 'bench'}.get(option.get('area'))
    if zone is not None:
        return player[zone][option['index']]
    return None


def classify_menu(current, selection, action):
    """Screen menus. Count complete legal counterfactuals only in the native stage."""
    seat = current['yourIndex']
    own, other = current['players'][seat], current['players'][1-seat]
    families = defaultdict(list)
    if selection['context'] == 0:
        for i, option in enumerate(selection['option']):
            kind = option['type']
            if kind == 13:
                families['attack'].append(i)
            elif kind == 7 and own['hand'][option['index']]['id'] == BOSS:
                families['boss'].append(i)
            elif kind == 10 and (card_at(own, option) or {}).get('id') == MUNK:
                families['munk'].append(i)
    offered = {k: v for k, v in sorted(families.items()) if v}
    submitted = sorted(k for k, options in offered.items() if set(action).intersection(options))
    return offered, submitted


def acting_records(episode):
    decks = {}
    steps = episode['steps']
    for step, pair in enumerate(steps[:-1]):
        for seat, node in enumerate(pair):
            if node['status'] != 'ACTIVE':
                continue
            obs = node['observation']
            action = steps[step+1][seat]['action']
            if isinstance(action, dict):
                action = action['action']
            validate_action(obs, action)
            if obs['select'] is None:
                deck = sorted(action)
                if seat in decks and decks[seat] != deck:
                    raise ValueError('Submitted deck changed within series')
                decks[seat] = deck
                continue
            cur = obs['current']
            opp = cur['players'][1-seat]
            if (cur['yourIndex'] != seat or seat not in decks
                or any(c is not None and c != 0 for k in ('hand', 'prize') for c in opp.get(k) or [])):
                raise ValueError('Acting-seat identity/deck or visibility mismatch')
            view = {key: obs[key] for key in ('current', 'select', 'logs')}
            yield {'seat': seat, 'round': cur['round'], 'step': step, 'own_deck': decks[seat],
                   'observation': view, 'action': action}


def append_trace(digest, value):
    digest.update(json.dumps(value, sort_keys=True, separators=(',', ':')).encode('ascii'))
    digest.update(b'\n')


def scan(row):
    task = row['task']
    seat = task['seat']
    start = json.loads(checked(row['start']))
    series = json.loads(checked(row['series']))
    episode = json.loads(gzip.decompress(checked(row['source'])))
    identity = series['identities'][seat]
    cfg = episode['configuration']
    if (start['case'] != {'task': task, 'attempt': row['attempt']}
        or start['series_id'] != row['series_id'] or series['series_id'] != row['series_id']
        or series['candidate_seat'] != seat or series['cell_id'] != task['opponent']
        or identity['model_sha256'] != D_SHA or identity['rule_arm'] != 'D'
        or series['internal_random_fallback_count'] != 0 or series['policy_invalid_count'] != 0
        or episode['id'] != row['episode_id'] or episode['name'] != 'cabt'
        or cfg['version'] != 2 or cfg['bo'] != 3
        or episode['statuses'] != ['DONE', 'DONE'] or episode['statuses'] != series['statuses']):
        raise ValueError('Replay, candidate or attempt identity mismatch')
    frames = episode['steps'][0][0]['visualize']
    terminal = [f['current'] for f in frames if f['current']['result'] >= 0]
    games = [{'round': i, 'winner': t['result'], 'last_turn': t['turn']} for i, t in enumerate(terminal, 1)]
    if len(games) not in (2, 3) or [g['winner'] for g in games] != [g['winner'] for g in series['games']]:
        raise ValueError('Small-game terminals disagree with the accepted result')
    wins = Counter(g['winner'] for g in games)
    result = 'win' if wins[seat] > wins[1-seat] else 'loss' if wins[seat] < wins[1-seat] else 'draw'
    if result != series['result'] or episode['rewards'] != series['rewards']:
        raise ValueError('BO3 result differs from the accepted result')
    obs_trace, action_trace = sha256(), sha256()
    root_turns, all_turns = {}, set()
    missing_tokens = 0

    def records():
        nonlocal missing_tokens
        for record in acting_records(episode):
            yield record
            if record['seat'] != seat:
                continue
            view, action = record['observation'], record['action']
            current, sel = view['current'], view['select']
            append_trace(obs_trace, view)
            append_trace(action_trace, {'view': view, 'action': action})
            rnd, turn = current['round'], current['turn']
            if turn <= 0 or (current['firstPlayer'] + turn - 1) % 2 != seat:
                continue
            all_turns.add((rnd, turn))
            prizes = len(current['players'][seat]['prize'])
            if not 1 <= prizes <= 2:
                continue
            window = root_turns.setdefault((rnd, turn), {'round': rnd, 'turn': turn, 'prizes': prizes, 'roots': []})
            offered, submitted = classify_menu(current, sel, action)
            if offered:
                step = record['step']
                has_token = bool(episode['steps'][step][seat]['observation'].get('search_begin_input'))
                missing_tokens += not has_token
                window['roots'].append({'step': step, 'action_count': current['turnActionCount'],
                                        'prizes': prizes, 'offer': offered, 'submitted': submitted,
                                        'action': action, 'native_token': has_token})

    trajectory = trajectory_digest(records())
    diag = series['policy_diagnostics'][seat][0]
    if (trajectory != row['trajectory'] or obs_trace.hexdigest() != row['actor_sha']
        or obs_trace.hexdigest() != diag['actor_observation_trace_sha256']
        or action_trace.hexdigest() != diag['actor_action_trace_sha256']):
        raise ValueError('Recomputed bare-D action/public trajectory fingerprint mismatch')
    for (rnd, turn), window in sorted(root_turns.items()):
        g = games[rnd-1]
        window['factual'] = ('D_won_same_turn' if g['winner'] == seat and g['last_turn'] == turn
                             else 'D_won_later' if g['winner'] == seat
                             else 'D_drew_game' if g['winner'] == 2 else 'D_lost_game')
    return {'task': task, 'series_id': row['series_id'], 'trajectory': trajectory, 'bo3': result,
            'split': 'development' if task['replicate'] < 4 else 'census',
            'games': games, 'own_turn_count': len(all_turns), 'missing_tokens': missing_tokens,
            'windows': list(root_turns.values())}


def run(limit=None):
    import psutil
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    protocol = read_json(STUDY / 'PROTOCOL.json')
    begin, cpu = time.monotonic(), time.process_time()
    stage = source = None
    try:
        source = read_json(SOURCE / 'FINAL_RESULT.json')
        index_file = SOURCE / 'ATTEMPT_INDEX.jsonl.gz'
        if reference(index_file) != source['per_attempt_index'] or reference(index_file)['sha256'] != INDEX_SHA:
            raise ValueError('Sealed index binding differs')
        if reference(MODEL)['sha256'] != D_SHA:
            raise ValueError('Frozen bare-D model differs')
        plan = json.loads(checked(source['preregistration']))
        rows = index(index_file, plan)
        stage = 'DEV' if limit is not None else 'CENSUS'
        if limit is not None:
            rows = rows[:limit]
        else:
            rows = [r for r in rows if r['task']['replicate'] >= 4]
        counts = Counter()
        cells = defaultdict(Counter)
        scanned = 0
        journal = STUDY / f'{stage}_SCAN.jsonl'
        with journal.open('x', encoding='utf-8') as out:
            for row in rows:
                if (time.monotonic()-begin >= protocol['budget']['scan_per_phase_seconds']
                    or time.time() >= protocol['report_unix'] - 120):
                    raise TimeoutError('Scan reached its elapsed budget')
                task = row['task']
                cell = cells[task['opponent'], task['seat']]
                try:
                    item = scan(row)
                except FileNotFoundError as exc:
                    item = {'task': task, 'series_id': row['series_id'], 'status': 'missing_replay_or_receipt',
                            'detail': str(exc)}
                except (KeyError, ValueError, OSError, IndexError) as exc:
                    item = {'task': task, 'series_id': row['series_id'], 'status': 'source_verification_failed',
                            'detail': str(exc)}
                tally = Counter({item.get('status', 'verified_BO3'): 1})
                if 'games' in item:
                    tally.update(games=len(item['games']), D_turns=item['own_turn_count'],
                                 eligible_turns=len(item['windows']), missing_tokens=item['missing_tokens'])
                    families = set()
                    for w in item['windows']:
                        groups = set()
                        for root in w['roots']:
                            root_groups = set(root['offer'])
                            if {'attack','boss'} <= root_groups:
                                root_groups.add('boss_attack_same_menu')
                            groups.update(root_groups)
                            tally.update([f'root_{k}' for k in root_groups])
                            tally.update([f'factual_submitted_{k}' for k in root['submitted']])
                        families.update(groups)
                        tally.update([f'turn_{k}' for k in groups])
                    tally.update([f'BO3_{k}' for k in families])
                out.write(json.dumps(item, separators=(',', ':'))+'\n')
                counts.update(tally)
                cell.update(tally)
                scanned += 1
                if scanned == len(rows) or scanned % (8 if limit else 32) == 0:
                    out.flush()
                    atomic_json(STUDY / f'{stage}_PROGRESS.json', {
                        'at': utcnow(), 'status': 'complete' if scanned == len(rows) else 'running',
                        'scanned': scanned, 'scheduled': len(rows), 'counts': dict(counts),
                        'wall_seconds': time.monotonic()-begin, 'process_cpu_seconds': time.process_time()-cpu,
                        'cells': [{'opponent': o, 'seat': s, **dict(v)} for (o, s), v in sorted(cells.items())],
                        'workspace_free_bytes': shutil.disk_usage(ROOT).free,
                    })
                    if shutil.disk_usage(ROOT).free < 20*2**30:
                        raise OSError('Protected free disk floor')
        atomic_json(STUDY / f'{stage}_RECEIPT.json', {
            'status': 'complete', 'protocol': reference(STUDY/'PROTOCOL.json'),
            'journal': reference(journal), 'progress': reference(STUDY/f'{stage}_PROGRESS.json'),
            'scanner': reference(Path(__file__).resolve()), 'wall_seconds': time.monotonic()-begin,
            'process_cpu_seconds': time.process_time()-cpu, 'gpu_job_wall_seconds': 0,
        })
    except BaseException as exc:
        atomic_json(STUDY / f'{stage or "SCAN"}_FAILURE.json',
                    {'at': utcnow(), 'error': repr(exc), 'wall_seconds': time.monotonic()-begin,
                     'process_cpu_seconds': time.process_time()-cpu})
        raise


if __name__ == '__main__':
    run(64 if sys.argv[1:] == ['dev'] else None)
