"""Audit the original S2 scorer and ranker with real complete BO3 sources."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from math import log
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def load_json(path):
    return json.loads(Path(path).read_bytes())


def verified(reference):
    path = ROOT/reference['path']
    if sha256(path.read_bytes()).hexdigest() != reference['sha256']:
        raise ValueError(f'Changed frozen audit input {path}')
    return path


class Audit:
    def __init__(self, player, originals, torch):
        self.player = player
        self.torch = torch
        self.base_predict = player.model.posterior
        self.base_grid = player.outcome_distributions
        self.frames = defaultdict(Counter)
        self.ranking = Counter()
        self.mismatch = []
        self.raw = None
        self.grid = None
        self.posterior = None
        self.source = None
        self.hook = player.model.model.outcome.register_forward_hook(self.record_logits)
        player.model.posterior = self.get_posterior
        player.outcome_distributions = self.check_grid

    def record_logits(self, _module, _inputs, output):
        self.raw = output.detach().softmax(-1).cpu().tolist()

    def get_posterior(self, *args):
        result = self.base_predict(*args)
        self.posterior = result
        return result

    def consume(self, observation, actual, raw, kind):
        current = observation['current']
        seat, actor, winner = self.player.seat, current['yourIndex'], current['result']
        if actor not in (0, 1):
            raise ValueError('Search leaf actor does not identify a physical seat')
        key = f'{seat}/{"ours" if actor == seat else "opponent"}'
        counter = self.frames[key]
        counter[kind] += 1
        if winner >= 0:
            expected = [float(winner == 1-seat), float(winner == 2), float(winner == seat)]
            null = [float(winner == 1-actor), float(winner == 2), float(winner == actor)]
            counter[kind+'_draws'] += winner == 2
            counter[kind+'_wins'] += winner == seat
            counter[kind+'_losses'] += winner == 1-seat
            counter[kind+'_actor_based_negative_control_detected'] += null != expected
            if actual != expected:
                counter[kind+'_mismatch'] += 1
        else:
            expected = [raw[0], raw[1], raw[2]] if actor==seat else [raw[2], raw[1], raw[0]]
            null = raw
            delta = max(abs(a-b) for a, b in zip(expected, actual, strict=True))
            counter[kind+'_max_abs_error'] = max(counter[kind+'_max_abs_error'], delta)
            counter[kind+'_omit_conversion_negative_control_detected'] += max(abs(a-b) for a,b in zip(raw, expected)) > 1e-7
            if delta > 1e-7:
                counter[kind+'_mismatch'] += 1
        if counter[kind+'_mismatch'] and max(abs(a-b) for a,b in zip(actual, expected))>1e-7 and len(self.mismatch)<20:
            self.mismatch.append({'source':self.source,'cell':key,'kind':kind,'actual':actual,
                                  'expected':expected,'winner_physical':winner,'actor_physical':actor})
        return expected, null

    def check_grid(self, leaves, kind='native'):
        self.raw = None
        got = self.base_grid(leaves)
        raw = iter(self.raw or [])
        independent, wrong = [], []
        for row, row_actual in zip(leaves, got, strict=True):
            correct_values, wrong_values = [], []
            for obs, values in zip(row, row_actual, strict=True):
                terminal = obs['current']['result'] >= 0
                key = kind + ('_terminal' if terminal else '_nonterminal')
                expected, null = self.consume(obs, values, None if terminal else next(raw), key)
                correct_values.append(expected[2] + expected[1]*.5)
                wrong_values.append(null[2] + null[1]*.5)
            independent.append(correct_values)
            wrong.append(wrong_values)
        if next(raw, None) is not None:
            raise ValueError('Frozen model emits an extra actor-relative row')
        if kind == 'native':
            self.grid = independent, wrong
        return got

    def factual(self, views, winners, terminal):
        self.check_grid([terminal], 'actual')
        # The terminal engine often leaves the winner as yourIndex. Re-key the
        # actor in audit fixtures to test that this field is semantically irrelevant.
        flips = [{'current':{**view['current'],'yourIndex':1-view['current']['yourIndex']}}
                 for view in terminal]
        draws = [{'current':{**view['current'],'result':2}} for view in terminal[:2]]
        self.check_grid([flips+draws], 'terminal_probe')
        results = self.check_grid([views], 'factual')[0]
        for view, result, winner in zip(views, results, winners, strict=True):
            seat = self.player.seat
            actor = view['current']['yourIndex']
            counter = self.frames[f'{seat}/{"ours" if actor==seat else "opponent"}']
            target = 1 if winner==2 else 2 if winner==seat else 0
            counter['factual_target_'+str(target)] += 1
            counter['factual_nll_correct_sum'] -= log(max(result[target],1e-12))
            counter['factual_nll_inverted_sum'] -= log(max(result[2-target],1e-12))
            counter['factual_pred_win_sum'] += result[2]

    def check_ranking(self, returned, detail):
        if self.grid is None:
            if 'reason' not in detail:
                raise ValueError('No evaluated grid but no original fallback reason')
            self.ranking[detail['reason']] += 1
            return
        original_actions = detail['actions']
        expected_values, wrong_values = self.grid
        width = len(expected_values[0])
        if len(self.posterior)!=width or len(original_actions)!=len(expected_values):
            raise ValueError('Original ranker changed its projected grid shape')
        self.ranking['completed_grids'] += 1
        self.ranking['candidate_action_rows'] += len(original_actions)
        self.ranking['branch_cells'] += sum(map(len, expected_values))
        for ix, weights in enumerate(([1/width]*width,self.posterior),1):
            name = 'S'+str(ix)
            reference = [sum(x*w for x,w in zip(row,weights,strict=True)) for row in expected_values]
            wrong = [sum(x*w for x,w in zip(row,weights,strict=True)) for row in wrong_values]
            output = detail[name+'_expected_scores']
            delta = max(abs(a-b) for a,b in zip(reference,output,strict=True))
            self.ranking[name+'_score_max_abs_error'] = max(self.ranking[name+'_score_max_abs_error'],delta)
            top = max(range(len(original_actions)),key=reference.__getitem__)
            got_action = detail[name+'_action']
            disagree = got_action != original_actions[top]
            if disagree:
                got = original_actions.index(got_action)
                if not (delta <= 1e-7 and abs(reference[got]-reference[top])<=1e-7):
                    self.ranking[name+'_action_mismatch'] += 1
                else:
                    self.ranking[name+'_floating_tie'] += 1
            if delta>1e-7:
                self.ranking[name+'_score_mismatch'] += 1
            self.ranking[name+'_wrong_view_would_change_action'] += top != max(range(len(original_actions)),key=wrong.__getitem__)
        self.ranking['returned_S2_mismatch'] += returned != detail['S2_action']

    def close(self):
        self.hook.remove()
        self.player.model.posterior = self.base_predict
        self.player.outcome_distributions = self.base_grid


def materialize_source(subject, canonical_sha, validate):
    path = verified(subject['source'])
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        replay = json.load(stream)
    if replay['name']!='cabt' or replay['configuration']['bo']!=3 or replay['configuration']['version']!=2 or replay['statuses']!=['DONE','DONE']:
        raise ValueError('Require verified complete official BO3 replay')
    if replay['rewards'] != subject['rewards']:
        raise ValueError('BO3 rewards differ from the authenticated journal')
    terminals = [frame['current'] for frame in replay['steps'][0][0]['visualize'] if frame['current']['result']>=0]
    winners = {i+1:terminal['result'] for i,terminal in enumerate(terminals)}
    if [game['winner'] for game in subject['games']] != list(winners.values()) or len(winners) not in (2,3):
        raise ValueError('Physical result or number of games differs from the official ledger')
    steps = replay['steps']
    history, fingerprints, decks = [], [], {}
    for idx, step in enumerate(steps[:-1]):
        for seat, node in enumerate(step):
            if node['status']!='ACTIVE':
                continue
            obs = node['observation']
            action = steps[idx+1][seat]['action']
            if isinstance(action,dict):
                action = action['action']
            validate(obs, action)
            if obs['select'] is None:
                decks[seat] = action
                continue
            current = obs['current']
            if current['yourIndex']!=seat or seat not in decks or current['round'] not in winners:
                raise ValueError('Real replay does not align physical actors and rounds')
            public = {key:obs[key] for key in ('current','select','logs')}
            fingerprints.append((seat,current['round'],canonical_sha(public),canonical_sha(action)))
            history.append((idx,seat,obs,public,action))
    return history, decks, winners, [{'current':terminal} for terminal in terminals], canonical_sha(fingerprints)


def merge_max(cumulative, item):
    for key, value in item.items():
        if key.endswith('_max_abs_error'):
            cumulative[key] = max(cumulative[key],value)
        else:
            cumulative[key] += value


def main(parameter, mode, subjects_file):
    params = load_json(parameter)
    contract = load_json(verified(params['protocol']))
    overlay = ROOT/contract['snapshot_root']
    for file in contract['original_files']:
        verified(file['copy'])
    if params.get('support_runtime'):
        support = load_json(verified(params['support_runtime']))
        for file in support['files']:
            verified(file)
    sys.path.insert(0,str(overlay))
    for name in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):
        os.environ[name]='1'
    os.environ['CUDA_VISIBLE_DEVICES']=''
    import torch
    from ptcg_lab.agents import validate_action
    from ptcg_lab.hs1_replay_labels import canonical_sha
    from ptcg_lab.hs1_search_agent import BudgetEnded
    from ptcg_lab.hs2_search_agent import HS2SearchAgent
    from ptcg_lab.hs2_examples import IndexedHandBelief
    from ptcg_lab.io import append_series, atomic_json, utcnow
    from ptcg_lab.learned_hand import PublicHistory
    from ptcg_lab.opponent_hand_search import NativeSearch
    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
    torch.set_num_threads(1)
    schedule = load_json(verified(contract['original_search_schedule']))
    subjects = load_json(subjects_file)['subjects']
    known = set(contract['training_validation_test_trajectory_exclusions'])
    if mode == 'independent':
        old = load_json(verified(params['old_audit']))
        known.update(old['chronological_source_sha256'])
    engine = NativeSearch()
    players = []
    spec = schedule['policies']['S2']
    for seat in (0,1):
        base = ZoneMemoryAgent(schedule['policies']['S0'],seat,schedule['policy_seed'])
        player = HS2SearchAgent(base,spec,seat,schedule['policy_seed'])
        player.engine=engine
        players.append(player)
    shared = []
    frames, rank = defaultdict(Counter), Counter()
    examples, originals = [], []
    digest_list=[]
    destination = Path(parameter).parent
    journal = destination/'SOURCE_CHECKS.jsonl'
    for i, subject in enumerate(subjects,1):
        if time.time() >= params['deadline_unix']-45:
            raise TimeoutError('Perspective audit reached its time reserve')
        own = subject['candidate_seat']
        chronological, decks, winners, terminal, digest = materialize_source(subject,canonical_sha,validate_action)
        if digest in known or decks[own]!=players[own].deck:
            raise ValueError('A complete BO3 overlaps discovery or original HS2 data, or its deck differs')
        known.add(digest); digest_list.append(digest)
        player = players[own]
        player.base.choose({'select':None})
        if shared:
            player.base.model,player.base.features=shared
        player.belief = IndexedHandBelief(spec['opponent_deck_priors'])
        player.history = PublicHistory()
        player.rng.seed(schedule['policy_seed'] + 2*subject['series_id'] + own)
        audit = Audit(player, originals, torch)
        audit.source = subject['source']['sha256']
        priority = lambda idx: sha256(f'HS2-perspective:20261128:{digest}:{idx}'.encode()).digest()
        observations = defaultdict(list)
        native_roots = []
        for idx, actor, raw, public, action in chronological:
            current, selection = public['current'], public['select']
            if current['turn']>0:
                observations[actor,current['round']].append((idx, public))
            if (actor==own and current['turn']>0 and raw.get('search_begin_input')
                    and len(selection['option'])!=selection['minCount']):
                native_roots.append(idx)
        sampled = [(view,winners[rd]) for (_,rd),pool in observations.items() for idx,view in
                   sorted(pool,key=lambda v:priority(v[0]))[:8]]
        roots = set(sorted(native_roots,key=priority)[:6])
        native_holds = []
        try:
            audit.factual([view for view,_ in sampled],[winner for _,winner in sampled],terminal)
            for idx, actor, raw, public, truth in chronological:
                if actor!=own or (mode=='old' and idx>max(roots,default=-1)):
                    continue
                player.belief.update(public)
                player.history.update(public)
                baseline = player.base.choose(public)
                if not shared:
                    shared[:] = [player.base.model,player.base.features]
                if mode=='independent':
                    audit.ranking['parity_calls_original_A'] += 1
                    if baseline != truth:
                        raise ValueError('The authenticated original A does not reproduce the independent replay move')
                if idx not in roots:
                    continue
                audit.ranking['attempted_grids'] += 1
                audit.grid = None
                try:
                    action, details = player.search(raw,public,baseline,time.perf_counter()+10)
                except (ValueError,BudgetEnded) as exc:
                    audit.ranking['native_grid_unavailable'] += 1
                    if len(native_holds)<4:
                        native_holds.append(str(exc))
                else:
                    audit.check_ranking(action,details)
        finally:
            audit.close()
        rank.update({k:v for k,v in audit.ranking.items() if not k.endswith('_max_abs_error')})
        for k,v in audit.ranking.items():
            if k.endswith('_max_abs_error'):
                rank[k] = max(rank[k],v)
        for key,counters in audit.frames.items():
            merge_max(frames[key],counters)
        examples.extend(audit.mismatch[:max(0,20-len(examples))])
        append_series(journal,{'series_id':subject['series_id'],'source':subject['source'],'candidate_seat':own,
                               'chronological_source_sha256':digest,'cells':audit.frames,'ranking':audit.ranking,
                               'unavailable_examples':native_holds,'mismatches':audit.mismatch})
        atomic_json(destination/'progress.json',{'at':utcnow(),'mode':mode,'complete_BO3':i,'target_BO3':len(subjects)})
    atomic_json(destination/'AUDIT.json',{'at':utcnow(),'mode':mode,'complete_BO3':len(subjects),
        'chronological_source_sha256':digest_list,'cells':frames,'ranking':rank,'first_mismatches':examples,
        'original_scorer_path':Path(sys.modules['ptcg_lab.opponent_hand_search'].__file__).relative_to(ROOT).as_posix(),
        'original_ranker_path':Path(sys.modules['ptcg_lab.hs1_search_agent'].__file__).relative_to(ROOT).as_posix(),
        'native_platform':sys.platform,'original_native_platform':'linux','branch_RNG_reproduction_claimed':False,
        'complete':True})


if __name__=='__main__':
    main(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
