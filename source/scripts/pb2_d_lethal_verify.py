"""Audit closed certificates against official native transitions and bare D."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

from pb2_d_lethal_prove import NativeAudit, origin_at, proved_windows, descriptor
from pb2_d_lethal_scan import ROOT, STUDY, SOURCE, D_SHA, checked, read_json, reference, atomic_json, utcnow
from ptcg_lab.hs4_replay_audit import decision_view, reconcile_visible


def trees(tree):
    if 'all' in tree:
        yield from tree['all']
    else:
        yield tree


def action_map(menu, other, positions):
    result = []
    for i in positions:
        want = menu['option'][i]
        matches = [j for j, option in enumerate(other['option']) if option == want and j not in result]
        occurrence = sum(option == want for option in menu['option'][:i])
        all_matches = [j for j, option in enumerate(other['option']) if option == want]
        if not matches or occurrence >= len(all_matches):
            raise ValueError(f'Proved action missing from the original native menu: {want}')
        result.append(all_matches[occurrence])
    return result


def observe(engine_node, origin):
    return decision_view(engine_node['observation'], origin)


def compare_tree(audit, official, a, b, origin, tree):
    """Traverse the complete previously chosen proof, including all reply edges."""
    ao, bo = observe(a, origin), observe(b, origin)
    current_only_a = {'current': ao['current'], 'select': None}
    current_only_b = {'current': bo['current'], 'select': None}
    if reconcile_visible(current_only_a, current_only_b, ({}, {}))[0] != 'matched':
        raise ValueError('Native reference board differs')
    count = Counter()
    for edge in trees(tree):
        key = tree.get('reason', 'actor')
        if edge['actor'] != ao['current']['yourIndex'] or ao['select']['context'] != edge['context']:
            raise ValueError('Recorded proof tree actor or context differs')
        br = action_map(ao['select'], bo['select'], edge['action'])
        na, issue, ended = audit.guarded_step(a, edge['action'])
        nb = official.step(b, br)
        if issue or ended:
            raise ValueError(f'Previously certified branch now hits a hidden read or turn boundary: {issue}')
        count.update([key])
        after_a, after_b = observe(na, origin), observe(nb, origin)
        if 'terminal' in edge:
            expected = edge['terminal']
            for actual in (after_a, after_b):
                cur = actual['current']
                observed = {'winner':cur['result'], 'turn':cur['turn'],
                            'prizes':[len(p['prize']) for p in cur['players']]}
                if observed != expected:
                    raise ValueError('Original native terminal differs')
            count['terminal_leaves'] += 1
        else:
            count.update(compare_tree(audit, official, na, nb, origin, edge['next']))
    return count


def actor_prefix(episode, plan, task, last, cache, deadline):
    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
    seat = task['seat']
    actor = ZoneMemoryAgent(plan['D'], seat, task['policy_seed']+seat)
    if cache:
        actor.model, actor.features = cache
    count = 0
    try:
        for step, pair in enumerate(episode['steps'][:last+1]):
            if time.monotonic() >= deadline:
                raise TimeoutError('Frozen actor parity reached the wall limit')
            player = pair[seat]
            if player['status'] != 'ACTIVE':
                continue
            view = player['observation']
            action = episode['steps'][step+1][seat]['action']
            action = action['action'] if isinstance(action, dict) else action
            emitted = actor.choose(view)
            if emitted != action:
                raise ValueError(f'Original frozen D and sealed submitted actions differ at {step}')
            if not cache and actor.model is not None:
                cache.extend((actor.model, actor.features))
            count += 1
    finally:
        actor.close()
    return count


def factual_actions(episode, row, window, proof, cards):
    seat, start = row['task']['seat'], proof['step']
    out = []
    for step, pair in enumerate(episode['steps'][start:-1],start):
        rec = pair[seat]
        if rec['status'] != 'ACTIVE':
            continue
        view = rec['observation']
        cur = view['current']
        if (cur['round'],cur['turn']) != (window['round'],window['turn']):
            break
        action = episode['steps'][step+1][seat]['action']
        action = action['action'] if isinstance(action, dict) else action
        selected = [descriptor(view,view['select']['option'][i],cards) for i in action]
        out.append({'step':step, 'context':view['select']['context'], 'action':action, 'selected':selected})
    return out


def choose_examples(rows, phase):
    if phase == 'DEV':
        # First proof by source order per family, plus every potential miss.
        families = set()
        for row in rows:
            for w in proved_windows(row):
                for f, proof in w['family_statuses'].items():
                    if proof['status'] == 'proved' and (f not in families or w['factual'] != 'D_won_same_turn'):
                        families.add(f)
                        yield row, w, f, proof
        if families != {'attack','boss','munk'}:
            raise ValueError(f'Positive native fixture coverage incomplete: {families}')
    else:
        for row in rows:
            for w in proved_windows(row):
                if w['factual'] == 'D_won_same_turn':
                    continue
                for f, proof in w['family_statuses'].items():
                    if proof['status'] == 'proved':
                        yield row, w, f, proof


def run(phase):
    import psutil
    import torch
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    torch.set_num_threads(1)
    begin, cpu = time.monotonic(), time.process_time()
    caps = read_json(STUDY/'PROTOCOL.json')
    seconds = caps['budget']['native_fixture_wall_seconds'] if phase=='DEV' else caps['budget']['proof_wave_wall_seconds']
    deadline = begin + min(seconds, caps['report_unix']-time.time()-60)
    binding = read_json(STUDY/'NATIVE_BUILD_V3.json')['library']
    proof_journal = read_json(STUDY/f'{phase}_PROOF_V3_RECEIPT.json')['proof_journal']
    rows = [json.loads(line) for line in checked(proof_journal).splitlines()]
    plan = read_json(SOURCE/'PREREGISTRATION.json')
    original_manifest = json.loads(checked(plan['official_engine']))
    original = original_manifest['files']['cg/cg.dll']
    for ref in (binding, original):
        if reference(ROOT/ref['path']) != ref:
            raise ValueError('Native verification library differs from bound bytes')
    audit = NativeAudit(ROOT/binding['path'])
    official = NativeAudit(ROOT/original['path'])
    model = reference(ROOT/plan['D']['path']/'model.pt')
    if model['sha256'] != D_SHA:
        raise ValueError('Frozen actor model hash differs')
    deck_path = ROOT/plan['D']['path']/'deck.csv'
    deck = list(map(int, deck_path.read_text(encoding='utf-8-sig').split()))
    by_source = {}
    for row, w, f, proof in choose_examples(rows, phase):
        by_source.setdefault(row['series_id'], (row, []) )[1].append((w,f,proof))
    count, cache = Counter(), []
    verified = STUDY/f'{phase}_VERIFIED_CASES.jsonl'
    with verified.open('x',encoding='utf-8') as out:
        for sid, (row, cases) in by_source.items():
            if time.monotonic() >= deadline:
                raise TimeoutError('Independent native fixture reached its wall limit')
            ep = json.loads(gzip.decompress(checked(row['source'])))
            prompts = actor_prefix(ep, plan, row['task'], max(p['step'] for w, f, p in cases), cache, deadline)
            count.update(BO3s=1, original_D_prompts_matched=prompts)
            for w, f, proof in cases:
                view, token = origin_at(ep, row['task']['seat'], proof['step'])
                comparisons = Counter()
                for placeholder in (1, 167):
                    try:
                        a = audit.root(token, view, deck, placeholder)
                        b = official.root(token, view, deck, placeholder)
                        comparisons.update(compare_tree(audit, official, a, b, view, proof['tree']))
                    finally:
                        audit.end()
                        official.end()
                outcome = {'series_id': sid, 'source':row['source'], 'task':row['task'], 'trajectory':row['trajectory'],
                           'round': w['round'], 'turn': w['turn'], 'factual':w['factual'], 'family': f,
                           'certificate': proof,'native_regression_counts':dict(comparisons),
                           'frozen_D_prefix_prompts_matched': prompts}
                if w['factual'] != 'D_won_same_turn':
                    outcome['factual_same_turn_suffix'] = factual_actions(ep, row, w, proof, audit.cards)
                    outcome['initial_action_differs'] = proof['tree']['action'] != proof['factual_action']
                out.write(json.dumps(outcome, separators=(',', ':'))+'\n')
                count.update(cases=1, **comparisons)
            out.flush()
    atomic_json(STUDY/f'{phase}_VERIFIED_CASES_RECEIPT.json', {
        'at': utcnow(), 'status': 'complete', 'model':model,'official_engine':original,'engine':binding,
        'proof_journal':proof_journal,'verified_cases':reference(verified),'verifier':reference(Path(__file__).resolve()),
        'counts':dict(count),'wall_seconds':time.monotonic()-begin,'process_cpu_seconds':time.process_time()-cpu,
        'scientific_role':'engine regression and factual frozen-strategy parity; independent validation of a modified agent is a separate stage',
    })


if __name__ == '__main__':
    run(sys.argv[1])
