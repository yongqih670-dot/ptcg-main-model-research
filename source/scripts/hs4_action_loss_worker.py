"""Authenticate public replay histories and score common-world single-action pairs."""
from collections import Counter
from contextlib import ExitStack
import os
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for name in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):
    os.environ[name] = '1'
os.environ['CUDA_VISIBLE_DEVICES'] = ''

from ptcg_lab.agents import validate_action
from ptcg_lab.hs1_replay_labels import canonical_sha
from ptcg_lab.hs1_search_agent import assert_memory, memory_snapshot, public_branch
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs4_action_losses import alternatives, situation
from ptcg_lab.hs4_hand_diagnostic import world_bank
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs4_attack_continuity_worker import JUDGES, play
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import ref, verify


def public_history(replay):
    """Reproduce the existing trajectory fingerprint from official actor steps alone."""
    config = replay['configuration']
    if replay['name'] != 'cabt' or config['version'] != 2 or config['bo'] != 3 or replay['statuses'] != ['DONE', 'DONE']:
        raise ValueError('Only complete native BO3 sources are supported')
    history, trajectory, decks = [], [], {}
    steps = replay['steps']
    for step_id, step in enumerate(steps[:-1]):
        for seat, player in enumerate(step):
            if player['status'] != 'ACTIVE':
                continue
            obs = player['observation']
            action = steps[step_id+1][seat]['action']
            if isinstance(action, dict):
                action = action['action']
            validate_action(obs, action)
            if obs['select'] is None:
                if seat in decks and decks[seat] != action:
                    raise ValueError('Repeated deck submission differs')
                decks[seat] = action
                continue
            public = {key: obs[key] for key in ('current', 'select', 'logs')}
            current = public['current']
            if current['yourIndex'] != seat or seat not in decks:
                raise ValueError('Source actor seat mismatch')
            if any(card is not None and card != 0 for card in current['players'][1-seat].get('hand') or ()):
                raise ValueError('An actor step includes a private opposing hand')
            public_sha = canonical_sha(public)
            trajectory.append((seat, current['round'], public_sha, canonical_sha(action)))
            history.append((step_id, seat, public, action, public_sha))
    if set(decks) != {0, 1}:
        raise ValueError('Source does not contain both submitted decks')
    return history, canonical_sha(trajectory), decks


def verified_source(archive, row, frozen_decks):
    raw, replay = source_episode([archive], row)
    history, trajectory, decks = public_history(replay)
    seat = row['candidate_seat']
    if raw != row['source_SHA256'] or trajectory != row['public_trajectory_SHA256']:
        raise ValueError('A replay identity changed after census registration')
    if list(replay['rewards']) != row['rewards'] or decks[seat] != frozen_decks['A'] or decks[1-seat] != frozen_decks[row['opponent_id']]:
        raise ValueError('Complete-source outcome, deck or physical seat does not agree with the official ledger')
    if sum(actor == seat for _, actor, *_ in history) != row['official_A_decisions']:
        raise ValueError('Original A action count differs')
    return replay, history


def inspect_source(row, archive, decks, cards, attacks):
    replay, history = verified_source(archive, row, decks)
    seat = row['candidate_seat']
    games = {g['round']: g['winner'] for g in row['games']}
    if set(games) != {obs['current']['round'] for _, _, obs, _, _ in history}:
        raise ValueError('Official round boundaries do not match the replay')
    events = []
    for step, actor, obs, action, public_sha in history:
        if actor != seat:
            continue
        current = obs['current']
        candidates = alternatives(obs, action, cards, attacks)
        if not candidates:
            continue
        round_id = current['round']
        winner = games[round_id]
        for family, choice in candidates.items():
            events.append({'family': family, 'step': step, 'round': round_id, 'turn': current['turn'],
                'public_sha256': public_sha, 'actual': action, 'alternative': choice, 'risk': choice != action,
                'position': situation(obs, cards, attacks), 'game': 'draw' if winner == 2 else 'win' if winner == seat else 'loss',
                'native_token': bool(replay['steps'][step][actor]['observation'].get('search_begin_input'))})
    return {**row, 'events': events}


def terminal_pairs(engine, obs, token, proposal, exact, actions, actor, responder, cfg, key, check):
    rd = obs['current']['round']
    wins = [p['win'] for p in obs['current']['players']]
    expected = public_branch(obs, rd, wins)
    key = f'action-loss-terminal:{cfg["seed"]}:{key}'
    bank = proposal.bank if proposal else None
    if bank is not None:
        worlds, seeds = bank(key, 'score-terminal', cfg['worlds_per_judge'])
    elif exact is not None:
        worlds, seeds = world_bank(exact, key, 'score-terminal', cfg['worlds_per_judge'])
    else:
        return {}
    output = {judge: [] for judge in JUDGES}
    memory = memory_snapshot(actor)
    for judge in JUDGES:
        for world, seed in zip(worlds, seeds, strict=True):
            check()
            try:
                engine.reset_branch_rng(seed)
                try:
                    root = engine.begin(token.encode('ascii'), world)
                except ValueError:
                    output[judge].append({'status': 'incompatible_root'})
                    continue
                visible = public_branch(root['observation'], rd, wins)
                if any(visible[k] != expected[k] for k in ('current', 'select')):
                    output[judge].append({'status': 'incompatible_root'})
                    continue
                first, second = (play(engine, root, visible, seed, action, actor, responder, judge, cfg, 10, False, check)
                                 for action in actions)
                output[judge].append({'status': 'native_legal', 'A': first['terminal_score'],
                                      'alternative': second['terminal_score'],
                                      'action_counts': [first['simulation_actions'], second['simulation_actions']]})
            finally:
                engine.end()
    assert_memory(memory, memory_snapshot(actor))
    return output


def score_source(row, archive, decks, roster, assets, cfg, shared, check):
    replay, history = verified_source(archive, row, decks)
    repair, spec, engine, _, responder = assets
    seat = row['candidate_seat']
    player = ZoneMemoryAgent(roster['A'], seat, row['policy_seed']+2*row['series_id']+seat)
    if shared:
        player.model, player.features = shared
    belief = IndexedHandBelief(spec['opponent_deck_priors'])
    roots = {root['step']: [] for root in row['roots']}
    for root in row['roots']:
        roots[root['step']].append(root)
    scored, parity = [], 0
    try:
        for step, actor, obs, action, public_sha in history:
            if step > max(roots):
                break
            if actor != seat:
                continue
            check()
            actual = player.choose_with_decision(obs)[0]
            if not shared:
                shared[:] = [player.model, player.features]
            if actual != action:
                raise ValueError('Original A choice cannot be reproduced exactly')
            parity += 1
            belief.update(obs)
            if step not in roots:
                continue
            offered = alternatives(obs, actual, engine.cards, engine.attacks)
            token = replay['steps'][step][seat]['observation'].get('search_begin_input')
            proposal = repair.proposal(belief, obs, player.deck) if token else None
            exact = belief.proposal(obs, player.deck) if token and proposal is None else None
            for root in roots[step]:
                candidate = offered[root['family']]
                if actual == candidate or root['public_sha256'] != public_sha or root['actual'] != actual or root['alternative'] != candidate:
                    raise ValueError('Frozen public alternative differs on native recertification')
                key = f'{row["cohort"]}:{row["source_SHA256"]}:{step}:{root["family"]}'
                banks = terminal_pairs(engine, obs, token, proposal, exact, (actual, candidate), player, responder, cfg, key, check) if token else {}
                scored.append({**root, 'banks': banks})
    finally:
        player.close()
    if len(scored) != len(row['roots']):
        raise ValueError('At least one frozen root was not reached')
    return {**row, 'roots': scored, 'A_exact_replay_calls': parity}


def main(parameters):
    import torch

    torch.set_num_threads(1)
    params = read_json(parameters)
    protocol = read_json(verify(params['protocol']))
    for path in protocol['runtime']:
        verify(path)
    inputs = read_json(verify(protocol['inputs']))
    cont = read_json(verify(inputs['continuity_protocol']))
    roster = read_json(verify(cont['source_roster']))
    metadata = read_json(verify(cont['card_metadata']))
    cards = {r['cardId']: r for r in metadata['cards']}
    attacks = {r['attackId']: r for r in metadata['attacks']}
    panel = read_json(verify(params['subjects']))
    rows = panel['subjects']
    outcomes = Counter()
    mode = params['mode']
    if mode == 'pairs':
        assets = load_models(cont, roster, roster['windows_native'])
        shared = []
    output = parameters.parent / 'JOURNAL.jsonl'

    def check():
        if time.time() >= params['deadline_unix']-45:
            raise TimeoutError('Reached the registered worker finishing reserve')

    with ExitStack() as resources:
        archives = {cohort: resources.enter_context(ZipFile(verify(path))) for cohort, path in panel['archives'].items()}
        for i, row in enumerate(rows, 1):
            check()
            archive = archives[row['cohort']]
            if mode == 'census':
                item = inspect_source(row, archive, panel['decks'], cards, attacks)
            else:
                item = score_source(row, archive, panel['decks'], roster, assets, protocol['native'], shared, check)
            outcomes[item['result']] += 1
            append_series(output, item)
            if i == 1 or i % 16 == 0 or i == len(rows):
                atomic_json(parameters.parent/'progress.json', {'at': utcnow(), 'stage': mode, 'complete_BO3': i, 'total_BO3': len(rows)})
    atomic_json(parameters.parent/'METRICS_INDEX.json', {'at': utcnow(), 'protocol': params['protocol'], 'subjects': params['subjects'],
        'mode': mode, 'source_BO3': len(rows), 'journal': ref(output), 'outcomes': outcomes, 'complete': True})


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
