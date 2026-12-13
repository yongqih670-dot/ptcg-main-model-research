"""Collect complete sources and score one frozen public reaction correction."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json
from ptcg_lab.opponent_hand_search import Rollout
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone
from scripts.hs4_register import ref, verify
from scripts.looking_action_worker import BranchOpponent
from scripts.panel_response_worker import branch, live_source, native_root, source_context
from scripts.phantom_reaction_audit import PublicReaction
from scripts.phantom_reaction_readout import native_path
from scripts.split_ko_public_shadow import public_actor_setup


def scan(raw, seat, cards, attacks):
    from ptcg_lab.phantom_reaction_rule import opportunity

    counts = Counter()
    candidates = []
    steps = raw['steps']
    for step, nodes in enumerate(steps[:-1]):
        view = nodes[seat]['observation']
        if nodes[seat]['status']!='ACTIVE' or not view or not view.get('select'):
            continue
        action = steps[step+1][seat]['action']
        if isinstance(action, dict):
            action = action['action']
        if not action:
            continue
        family, eligible, alternate = opportunity(view, action, cards, attacks)
        counts.update(family=family, in_scope=eligible)
        if alternate:
            candidates.append({'step': step, 'base': action, 'alternative': alternate})
    return {'family_count': counts['family'], 'in_scope': counts['in_scope'], 'opportunities': candidates}


def prepare(case, runtime, prior, engine, check):
    from ptcg_lab.phantom_reaction_rule import opportunity

    root, base, actor, token = public_actor_setup(case, runtime, check)
    if base != case['base'] or opportunity(root, base, engine.cards, engine.attacks)[2] != case['alternative']:
        raise ValueError('The original actor or the frozen public alternative changed')
    if not token:
        return None, 'native_token_missing'
    law = prior.proposal(actor.tracker._pf1_belief, root, actor.deck)
    if law is None:
        return None, 'public_prior_unsupported'
    with gzip.open(verify(case['source']), 'rt', encoding='utf-8') as handle:
        raw = json.load(handle)
    _, _, _, _, history = source_context(raw, case['source']['sha256'])
    seat, step = case['task']['seat'], case['step']
    prefix = [(view, action) for i, who, view, action in history if i<step and who==1-seat]
    return (root, base, actor, token.encode('ascii'), law, prefix), None


def summarize(trace, score, origin, seat):
    path = native_path({'root': trace.root, 'events': trace.events,
                        'score': {'terminal': score['terminal'], 'opponent_prize': score['risk']}}, seat)
    current = origin['current']
    start = trace.root['turn']
    own_now = (((start+1)^current['firstPlayer'])&1)==seat
    own_offset = int(not own_now)
    enemy_offset = own_offset+1
    enemy = 1-seat
    window = path['prize_windows'][enemy_offset][enemy]
    promoted = next(iter(trace.events[0]['after']['board'][seat]['active']), None)
    counter = next((a for a in path['attacks'][enemy_offset] if a['seat']==enemy),None)
    faces_original = bool(counter and counter['target'] and promoted
                          and counter['target']['root_serial']==promoted['serial'])
    return {'terminal': score['terminal'], 'opponent_prize': int(window>0), 'steps': score['steps'],
            'first_upcoming_own_attack': next((a for a in path['attacks'][own_offset] if a['seat']==seat),None),
            'first_counter': counter, 'opponent_prizes': window,
            'opponent_used_counter_against_promoted': faces_original,
            'promoted_KO_in_reply': bool(promoted and any(
                k['root_serial']==promoted['serial'] and k['phase']==enemy_offset for k in path['removals'])),
            'first_step_front': promoted}


def score(case, prepared, engine, binding, check, write_bank, size):
    from ptcg_lab.phantom_reaction_rule import native_mechanics, opportunity

    origin, base, actor, token, law, prefix = prepared
    seat = case['task']['seat']
    key = f"{case['source']['sha256']}:{case['step']}:PHANTOM-REACTION-v1"
    rule = Rollout(engine)
    seen = set()
    for bank in (0, 1):
        worlds, seeds = law.bank(f'{key}:heldout-score-bank-{bank}', 'score-native', size)
        if len(set(seeds))!=size or seen.intersection(seeds):
            raise ValueError('Invalid independent native seed roster')
        seen.update(seeds)
        records = []
        for world, seed in zip(worlds, seeds, strict=True):
            check()
            try:
                root = native_root(engine, origin, token, world, seed)
                view = decision_view(root['observation'], origin)
                alternate = opportunity(view, base, engine.cards, engine.attacks)[2]
                if alternate != case['alternative']:
                    raise ValueError('The native world changes the public condition')
                arms = {}
                for tag, action in (('base', base), ('guarded', alternate['action'])):
                    watched = PublicReaction(engine, origin)
                    opponent = BranchOpponent(case['task'], binding, prefix)
                    try:
                        end = branch(watched, root, origin, action, clone(actor), opponent, rule, seed, check, True, ())
                        arms[tag] = summarize(watched, end, origin, seat)
                    finally:
                        opponent.close()
                mechanical = native_mechanics(arms, alternate)
            except (KeyError, ValueError) as exc:
                arms = {tag: {'terminal': None, 'error': str(exc)} for tag in ('base', 'guarded')}
                mechanical = False
            finally:
                engine.end()
            records.append({'seed': seed, 'arms': arms, 'mechanical': mechanical})
        write_bank({'batch': bank, 'pairs': records})


def run(config_path):
    from ptcg_lab.evaluate import load_official

    cfg = read_json(config_path)
    protocol = read_json(verify(cfg['protocol']))
    for component in protocol['runtime']:
        verify(component)
    calibration = read_json(verify(protocol['calibration']))
    for component in read_json(verify(calibration['native_windows_official']))['files'].values():
        verify(component)
    binding = read_json(verify(protocol['panel']))
    runtime, engine, prior = components(calibration)
    out = config_path.parent
    journal = out/'JOURNAL.jsonl'

    def check():
        if time.time()>=cfg['deadline']-30:
            raise TimeoutError('Public reaction experiment reached the worker safety deadline')

    if cfg['mode']=='survey':
        official = load_official(out)
        excluded = set(protocol['excluded_full_BO3'])|set(cfg['already_seen'])
        for i, task in enumerate(cfg['tasks'], 1):
            check()
            row = live_source(out, task, binding, runtime, official)
            fingerprint = row['source_trace_sha256']
            if fingerprint in excluded:
                raise ValueError('Official source overlaps an old or already generated complete BO3')
            excluded.add(fingerprint)
            with gzip.open(verify(row['source']), 'rt', encoding='utf-8') as handle:
                row.update(scan(json.load(handle), task['seat'], engine.cards, engine.attacks))
            append_series(journal, row)
            atomic_json(out/'PROGRESS.json', {'completed': i, 'expected': len(cfg['tasks'])})
    else:
        roster = read_json(verify(cfg['label_roster']))
        known = {case['task']['id']: case for case in roster['cases']}
        for i, case in enumerate(cfg['cases'], 1):
            check()
            source = case['task']['id']
            if known[source]!=case:
                raise ValueError('The score root is absent from the frozen label roster')
            prepared, issue = prepare(case, runtime, prior, engine, check)
            if issue:
                value = {'case': case, 'banks': None, 'unavailable': issue}
            else:
                bank = out/f'BANKS_{source}_{case["step"]}.jsonl'
                score(case, prepared, engine, binding, check, lambda row: append_series(bank, row),
                      protocol['worlds_per_bank'])
                value = {'case': case, 'banks': ref(bank)}
            append_series(journal, value)
            atomic_json(out/'PROGRESS.json', {'completed': i, 'expected': len(cfg['cases'])})
    atomic_json(out/'RESULT.json', {'journal': ref(journal)})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
