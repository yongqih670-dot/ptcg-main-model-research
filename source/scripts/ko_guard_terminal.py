"""Independent native terminal banks for the already fixed public allocations."""
from collections import Counter
import gzip
import json

from ptcg_lab.damage_counter_plan import DamageAllocation
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.opponent_hand_search import Rollout
from scripts.decision_opportunity_probe import clone
from scripts.hs4_register import ref, verify
from scripts.ko_guard_worker import serial_map, short_proof
from scripts.looking_action_worker import BranchOpponent
from scripts.panel_response_worker import branch, material_check, native_root, source_context
from scripts.split_ko_public_shadow import public_actor_setup

ARMS = ('base', 'prize_only', 'guarded')


def score(subject, runtime, engine, prior, binding, worlds_per_bank, check, checkpoint,
          hand_conditions=False):
    origin, old, actor, token = public_actor_setup(subject, runtime, check)
    seat, step = subject['task']['seat'], subject['step']
    with gzip.open(verify(subject['source']), 'rt', encoding='utf-8') as stream:
        episode = json.load(stream)
    aligned, _, _, _, history = source_context(episode, subject['source']['sha256'])
    prefix = [(view, action) for i, who, view, action in history if i < step and who == 1 - seat]
    law = prior.proposal(actor.tracker._pf1_belief, origin, actor.deck)
    if not token or law is None:
        raise ValueError('Scoring could not restore a publicly verified root')
    key = f"{subject['source']['sha256']}:{step}:KO-GUARD-v1"
    hands = {'public': None}
    if hand_conditions:
        target = next(item for row, item in aligned if row['step'] == step and row['seat'] == seat)
        factual = target['opponent_hand']
        options, hand_seeds = law.bank(f'{key}:choose-compatible-hand', 'select-label-hand', 16)
        compatible = next((w[4] for w in options if Counter(w[4]) != Counter(factual) and law.condition(w[4]) is not None), None)
        if compatible is None or law.condition(factual) is None:
            return {'status': 'unavailable', 'reason': 'alternate_hand_not_available'}
        hands = {'factual': factual, 'compatible': compatible}
    else:
        hand_seeds = []
    scheduled = subject['proof']['programs']
    groups = {name: tuple(scheduled.get(name, ())) for name in ARMS}
    used_seeds = set(hand_seeds) | set(subject['proof']['mechanical_seeds'])
    control = Rollout(engine)
    caps = (32 if hand_conditions else worlds_per_bank)
    for hand_name, hand in hands.items():
        for index in range(2):
            check()
            worlds, seeds = law.bank(f'{key}:independent-{hand_name}-terminal-bank-{index}', 'score-terminal', caps,
                                     law.condition(hand) if hand is not None else None)
            if len(set(seeds)) != caps or set(seeds) & used_seeds:
                raise ValueError('Selection or earlier terminal random stream reused')
            used_seeds.update(seeds)
            results = []
            for world, seed in zip(worlds, seeds, strict=True):
                check()
                if hand is not None:
                    material_check(world, law, hand)
                scored = {}
                try:
                    root = native_root(engine, origin, token.encode('ascii'), world, seed)
                    view = decision_view(root['observation'], origin)
                    translated = serial_map(origin, view)
                    inverse = {native: source for source, native in translated.items()}
                    for name in ARMS:
                        program = groups[name]
                        same = next((previous for previous in scored if groups[previous] == program), None)
                        if same is not None:
                            scored[name] = scored[same]
                            continue
                        policy = (DamageAllocation(clone(actor), view, engine.cards, [translated[s] for s in program])
                                  if program else clone(actor))
                        proof_policy = (DamageAllocation(clone(actor), view, engine.cards, [translated[s] for s in program])
                                        if program else clone(actor))
                        proof_first = proof_policy.override(view, old) if program else old
                        mechanics = short_proof(engine, root, origin, proof_first, proof_policy, seed, inverse)
                        first = policy.override(view, old) if program else old
                        opponent = BranchOpponent(subject['task'], binding, prefix)
                        try:
                            outcome = branch(engine, root, origin, first, policy, opponent, control, seed, check, True, ())
                        finally:
                            opponent.close()
                        scored[name] = {'terminal': outcome['terminal'], 'opponent_prize': outcome['risk'],
                                        'steps': outcome['steps'], 'immediate': mechanics}
                except (KeyError, ValueError) as exc:
                    remaining = {'terminal': None, 'opponent_prize': None, 'error': str(exc)}
                    for name in ARMS:
                        scored.setdefault(name, remaining)
                finally:
                    engine.end()
                results.append({'seed': seed, 'arms': scored})
            checkpoint({'task_id': subject['task']['id'], 'step': step, 'hand': hand_name, 'batch': index, 'pairs': results})
    return {'status': 'scored', 'worlds': caps * 2 * len(hands)}


def score_lane(params, plan, binding, runtime, engine, prior, check):
    if params['mode'] == 'reproof':
        from scripts.ko_guard_visible_proof import reproof_lane

        reproof_lane(params, runtime, engine, prior, check)
        return
    assignment = read_json(verify(params['label_protocol']))
    if assignment['protocol'] != params['protocol']:
        raise ValueError('The scoring assignment and survey mismatched')
    for resource in assignment['runtime']:
        verify(resource)
    folder = params['folder']
    journal = folder / 'LABELS.jsonl'
    banks = folder / 'WORLD_BANKS.jsonl'
    stage = params['mode']
    for index, case in enumerate(params['cases'], 1):
        tick = utcnow()
        result = score(case, runtime, engine, prior, binding, plan['scoring']['worlds_per_public_bank'], check,
                       lambda bank: append_series(banks, bank), hand_conditions=stage == 'confirm')
        append_series(journal, {'case': case, 'scoring': result, 'began': tick, 'ended': utcnow()})
        atomic_json(folder / 'PROGRESS.json', {'at': utcnow(), 'completed': index, 'expected': len(params['cases'])})
    atomic_json(folder / 'RESULT.json', {'journal': ref(journal), 'banks': ref(banks) if banks.exists() else None})
