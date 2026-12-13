"""Full frozen-panel continuation and sequential paired evidence."""
from hashlib import sha256
from collections import Counter
import json
import multiprocessing
import random
import time
import traceback

from ptcg_lab.hand_belief import _fill_prizes
from ptcg_lab.opponent_hand_search import Rollout
from ptcg_lab.replay_data import actor_observation
from scripts.decision_opportunity_probe import clone
from scripts.hs2_early_native import looking_options, native_root
from scripts.hs2_early_report import paired_arrays
from scripts.hs2_judge_native import continue_game
from scripts.hs2_judge_precision import describe
from ptcg_lab.hs4_replay_audit import decision_view


def _opponent_actor(connection, spec, seat, seed, prefix):
    from ptcg_lab.public_agent import create_agent
    import torch

    torch.set_num_threads(1)
    agent = original = None

    def new():
        policy = create_agent(spec, None, seat, seed)
        deck_calls = 0
        for obs, fact in prefix:
            if policy.choose(obs) != fact:
                raise ValueError('Frozen isolated opponent does not recover its factual public prefix')
            deck_calls += obs.get('select') is None
        if not deck_calls:
            raise ValueError('Missing original deck prompt before the counterfactual root')
        return policy

    try:
        if spec['kind'] == 'zone_memory_rl':
            original = new()
        connection.send(('ready',None))
        while True:
            command, payload = connection.recv()
            if command == 'stop':
                break
            if command == 'reset':
                if agent:
                    agent.close()
                agent = clone(original) if original else new()
                connection.send(('ready',None))
            elif command == 'action':
                if payload.get('search_begin_input') is not None:
                    raise ValueError('Native search data entered isolated opponent IPC')
                result = agent.choose(payload)
                connection.send(('action', result))
    except (EOFError, BrokenPipeError):
        pass
    except Exception:
        connection.send(('error',traceback.format_exc()))
    finally:
        if agent:
            agent.close()
        if original:
            original.close()
        connection.close()


class ReplayOpponent:
    """Use one isolated worker per source and reset to the same public history."""
    def __init__(self, task, panel, prefix):
        spec = panel['opponents'][task['opponent']]
        seat = 1-task['seat']
        ctx = multiprocessing.get_context('spawn')
        self.pipe, far = ctx.Pipe()
        self.child = ctx.Process(target=_opponent_actor, args=(far, spec, seat, task['policy_seed']+seat, prefix), daemon=True)
        self.child.start(); far.close()
        try:
            self.receive('ready')
        except BaseException:
            self.close()
            raise

    def receive(self, expected):
        if not self.pipe.poll(120):
            raise TimeoutError('The owned original opponent did not respond within 120 seconds')
        actual, payload = self.pipe.recv()
        if actual != expected:
            raise ValueError(f'Original opponent branch failed: {actual}: {payload}')
        return payload

    def reset(self):
        self.pipe.send(('reset',None)); self.receive('ready')

    def choose(self, obs):
        public = json.loads(json.dumps(actor_observation(obs)))
        public['search_begin_input'] = None
        self.pipe.send(('action',public))
        return self.receive('action')

    def close(self):
        try:
            if self.child.is_alive():
                self.pipe.send(('stop',None)); self.child.join(3)
        except (BrokenPipeError,EOFError,OSError):
            pass
        finally:
            if self.child.is_alive():
                self.child.terminate(); self.child.join(3)
            self.pipe.close()


def pair(engine,x,opponent,world,seed,check):
    results = {}
    try:
        root = native_root(engine,x['origin'],x['token'],world,seed)
        view = decision_view(root['observation'],x['origin'])
        options = looking_options(view)
        if not options or [options[m[0]]['id'] for m in x['moves']] != [c['id'] for c in x['target_cards']]:
            raise ValueError('Replayed native options do not preserve the two nominated card IDs')
        for i, move in enumerate(x['moves']):
            engine.reset_branch_rng(seed)
            opponent.reset()
            results[str(i)] = continue_game(engine,engine.step(root,move),x,clone(x['actor']),opponent,
                                              Rollout(engine),check,649,False)
    except ValueError as exc:
        results = {str(i):{'terminal':None,'reason':str(exc)} for i in range(2)}
    finally:
        engine.end()
    return {'seed':seed,'arms':results}


def terminal_outcomes(row):
    return [r['terminal'] for r in row['arms'].values()]


def coupled_allocation(x, stream, n):
    """Common random priorities across hands, with exact conditional marginals."""
    p=x['worlds'].p
    (pool,_),=p['compatible']
    known=Counter(p['known_hand'])
    fixed=[]
    for hand in x['hands']:
        extra=Counter(hand)-known
        if known-Counter(hand) or extra-Counter(pool) or extra.total()!=p['sizes'][2]:
            raise ValueError('Natural current-hand specimen left its exact public deck support')
        used=set()
        for j, card in enumerate(pool):
            if extra[card]>0:
                used.add(j); extra[card]-=1
        fixed.append(used)
    draws,prizes,_=p['sizes']
    banks=[[],[]]; seeds=[]
    for i in range(n):
        rng=random.Random(f'HS2PRECISION-COUPLED-v1:{x["key"]}:{stream}:{i}')
        own=rng.sample(p['own_pool'],len(p['own_pool']))
        order=rng.sample(range(len(pool)),len(pool))
        seeds.append(rng.getrandbits(32))
        own_prizes=_fill_prizes(p['own_prizes'],own[p['own_draws']:])
        for h in range(2):
            remain=[pool[j] for j in order if j not in fixed[h]]
            hand=rng.sample(x['hands'][h],len(x['hands'][h]))
            banks[h].append((own[:p['own_draws']],own_prizes,remain[:draws],
                _fill_prizes(p['other_prizes'],remain[draws:draws+prizes]),hand,[]))
    return banks,seeds


def score(engine,x,case,plan,panel,check):
    start = time.monotonic()
    opponent = ReplayOpponent(case['source']['task'],panel,x['prefix'])
    try:
        if case.get('role')=='parity':
            y=[]
            for h, hand in enumerate(x['hands']):
                n=plan['diagnostic_worlds_per_hand']; stream=f'confirm-independent-terminal-hand-{h}'
                worlds,seeds=x['worlds'].bank(x['key'],stream,n,hand)
                y.append([pair(engine,x,opponent,w,s,check) for w,s in zip(worlds,seeds,strict=True)])
        else:
            banks,seeds=coupled_allocation(x,case['role'],case['pairs_per_hand'])
            if len(set(seeds))!=len(seeds) or set(seeds).intersection(case.get('exclude_native_seeds',())):
                raise ValueError('Duplicate native seed across independent judging banks')
            y=[[pair(engine,x,opponent,w,s,check) for w,s in zip(worlds,seeds,strict=True)] for worlds in banks]
        return {'case':case,'status':'scored','banks':y,'wall_seconds':time.monotonic()-start,
                'hand_digests':[sha256(json.dumps(h).encode()).hexdigest() for h in x['hands']]}
    finally:
        opponent.close()


def confidence(batches):
    heads = [[w for b in batches for w in b[h]] for h in range(2)]
    stats = [paired_arrays(w) for w in heads]
    bounds = describe([d-e for d,e,_ in stats],[d+e for d,e,_ in stats])
    return {'numbers':list(map(len,heads)), 'finished':[int(ok.sum()) for _,_,ok in stats],
            'points':[float(d.mean()) for d,_,_ in stats], **bounds}
