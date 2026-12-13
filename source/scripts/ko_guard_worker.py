"""Collect fresh BO3 and verify public full-allocation candidates in the native engine."""
import gzip
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.damage_counter_ko_guard import choose_groups, feasible_groups, group_plan, public_pressure
from ptcg_lab.damage_counter_plan import DamageAllocation, effect_identity
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.damage_counter_mechanics import components, resolve_effect
from scripts.decision_opportunity_probe import clone, rank
from scripts.hs4_register import ref, verify
from scripts.panel_response_worker import live_source, native_root
from scripts.split_ko_public_shadow import public_actor_setup


def roots(episode, seat, cards):
    whole, possible, previous = 0, [], None
    for step, states in enumerate(episode['steps'][:-1]):
        node = states[seat]
        if node['status'] != 'ACTIVE':
            if any(state['status'] == 'ACTIVE' for state in states):
                previous = None
            continue
        obs = node['observation']
        if not obs or not obs.get('select') or obs['select']['context'] != 14:
            previous = None
            continue
        key = effect_identity(obs)
        if key == previous:
            continue
        previous = key
        whole += 1
        if feasible_groups(obs, cards):
            possible.append(step)
    return whole, possible


def serial_map(origin, view):
    maps = []
    for old, new in zip(origin['current']['players'], view['current']['players'], strict=True):
        maps.append({a['serial']: b['serial'] for zone in ('active', 'bench')
                     for a, b in zip(old[zone], new[zone], strict=True) if a and b and a['id'] == b['id']})
    return maps[1 - origin['current']['yourIndex']]


def short_proof(engine, root, origin, action, actor, seed, untranslated):
    raw = resolve_effect(engine, root, origin, action, actor, seed)
    if raw['pending_boundary'] == 'step_cap':
        raise ValueError('Did not finish the entire native allocation')
    return {'KO': sorted(untranslated[s] for s in raw['knocked_out_targets']),
            'prizes': raw['prizes_taken'], 'result': raw['terminal'], 'steps': len(raw['path'])}


def proof(subject, runtime, engine, prior, check):
    origin, old, actor, token = public_actor_setup(subject, runtime, check)
    cur = origin['current']
    groups = feasible_groups(origin, engine.cards)
    if not groups or not token:
        return {'status': 'unavailable', 'reason': 'no_legal_groups_or_token'}
    law = prior.proposal(actor.tracker._pf1_belief, origin, actor.deck)
    if law is None:
        return {'status': 'unavailable', 'reason': 'public_inventory'}
    key = f"{subject['source']['sha256']}:{subject['step']}:KO-GUARD-v1"
    worlds, seeds = law.bank(key, 'short-mechanics-independent', 2)
    pressure = public_pressure(origin, engine.cards, engine.attacks)
    remaining = len(cur['players'][cur['yourIndex']]['prize'])
    results = []
    plans = []
    for world, seed in zip(worlds, seeds, strict=True):
        check()
        try:
            root = native_root(engine, origin, token.encode('ascii'), world, seed)
            view = decision_view(root['observation'], origin)
            mapping = serial_map(origin, view)
            inverse = {value: key for key, value in mapping.items()}
            base = short_proof(engine, root, origin, old, clone(actor), seed, inverse)
            generic, guarded = choose_groups(groups, base['KO'], base['prizes'], remaining, pressure)
            row = {'base': base}
            programs = {}
            for name, group in (('prize_only', generic), ('guarded', guarded)):
                program = group_plan(group)
                if not program or base['result'] == cur['yourIndex']:
                    continue
                policy = DamageAllocation(clone(actor), view, engine.cards, [mapping[serial] for serial in program])
                alternate = short_proof(engine, root, origin, policy.override(view, old), policy, seed, inverse)
                if alternate['prizes'] < base['prizes'] or not set(program) <= set(alternate['KO']):
                    continue
                if alternate['KO'] == base['KO']:
                    continue
                critical = set(pressure['charged']) | set(pressure['evolution_pivots'])
                if name == 'guarded' and (critical & set(base['KO'])) - set(alternate['KO']):
                    continue
                row[name] = alternate
                programs[name] = program
            results.append(row)
            plans.append(programs)
        except (KeyError, ValueError) as error:
            return {'status': 'unavailable', 'reason': str(error), 'mechanical_seeds': seeds}
        finally:
            engine.end()
    if results[0] != results[1] or plans[0] != plans[1]:
        return {'status': 'unavailable', 'reason': 'unstable_public_mechanics', 'mechanical_seeds': seeds}
    base = set(results[0]['base']['KO'])
    generic_KO = set(results[0].get('prize_only', results[0]['base'])['KO'])
    critical = set(pressure['charged']) | set(pressure['evolution_pivots'])
    return {'status': 'covered', 'pressure': pressure, 'arms': results[0], 'programs': plans[0],
            'mechanical_seeds': seeds, 'guard_refuses_or_redirects': bool(plans[0].get('prize_only'))
                and plans[0].get('guarded') != plans[0].get('prize_only'),
            'critical_removed_by_original_left_by_prize_only': sorted((base - generic_KO) & critical),
            'gust_exposed_front_retained_by_prize_only': sorted(set(pressure['gust_spread_front']) - generic_KO)}


def survey(params, plan, calibration, binding, runtime, engine, prior, check):
    from ptcg_lab.evaluate import load_official

    folder = params['folder']
    official = load_official(folder)
    output = folder / 'SOURCES.jsonl'
    seen = set(plan['excluded_full_source_fingerprints'])
    for index, task in enumerate(params['tasks'], 1):
        check()
        record = live_source(folder, task, binding, runtime, official)
        if record['source_trace_sha256'] in seen:
            raise ValueError('The complete source repeats an excluded trajectory')
        seen.add(record['source_trace_sha256'])
        with gzip.open(verify(record['source']), 'rt', encoding='utf-8') as stream:
            episode = json.load(stream)
        count, options = roots(episode, task['seat'], engine.cards)
        audited = [dict(step=step, **proof(dict(record, step=step), runtime, engine, prior, check)) for step in options]
        append_series(output, {**record, 'all_effects': count, 'audit': audited})
        atomic_json(folder / 'PROGRESS.json', {'at': utcnow(), 'completed': index, 'expected': len(params['tasks'])})
    atomic_json(folder / 'RESULT.json', {'journal': ref(output), 'sources': len(params['tasks'])})


def worker(path):
    params = read_json(path)
    plan = read_json(verify(params['protocol']))
    for resource in plan['runtime']:
        verify(resource)
    calibration = read_json(verify(plan['calibration']))
    for component in read_json(verify(calibration['native_windows_official']))['files'].values():
        verify(component)
    binding = read_json(verify(calibration['official_formal_binding']))
    runtime, engine, prior = components(calibration)
    params['folder'] = path.parent

    def check():
        if time.time() >= params['deadline'] - 24:
            raise TimeoutError('Owned KO-guard worker reached its deadline')

    if params['mode'] == 'survey':
        survey(params, plan, calibration, binding, runtime, engine, prior, check)
    else:
        from scripts.ko_guard_terminal import score_lane

        score_lane(params, plan, binding, runtime, engine, prior, check)


if __name__ == '__main__':
    worker(Path(sys.argv[1]).resolve())
