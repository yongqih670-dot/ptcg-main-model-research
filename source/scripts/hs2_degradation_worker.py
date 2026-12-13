"""Run the fixed continuation × leaf-value diagnosis on complete archived BO3s."""
from collections import Counter
from copy import copy, deepcopy
import ctypes
from hashlib import sha256
import os
from pathlib import Path
import random
import sys
import time
from unittest.mock import patch

from hs2_perspective_audit import load_json, materialize_source, verified

ROOT = Path(__file__).resolve().parents[1]
ARMS = ('legacy', 'continuation', 'leaf', 'both')


def project(raw, round_id, wins):
    from ptcg_lab.hs1_search_agent import public_branch

    return public_branch(raw, round_id, wins)


def local_priority(key):
    return sha256(key.encode()).digest()


def native_engine(path):
    from ptcg_lab.opponent_hand_search import NativeSearch

    class PairedNative(NativeSearch):
        def __init__(self):
            from kaggle_environments.envs.cabt.cg import sim

            lib = ctypes.CDLL(str(path))
            lib.GameInitialize.argtypes = []
            lib.GameInitialize.restype = None
            lib.GameInitialize()
            # The archived constructor has no injectable library argument.
            # Scope the replacement to its original constructor call.
            with patch.object(sim, 'get_lib', return_value=lib):
                super().__init__()
            lib.HS3ResetSearchRng.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            lib.HS3ResetSearchRng.restype = ctypes.c_int

        def reset(self, seed):
            if self.lib.HS3ResetSearchRng(self.pointer, seed):
                raise RuntimeError('Native branch RNG did not reset')

    return PairedNative()


def clone(base):
    player = copy(base)
    player.tracker = deepcopy(base.tracker)
    return player


def draw_worlds(belief, obs, deck, count, seed, key):
    stream = random.Random(f'HS2-continued:{seed}:{key}')
    rngs = [stream.getrandbits(32) for _ in range(count)]
    worlds = belief.sample(obs, deck, stream, count)
    if worlds and len(worlds)!=len(rngs):
        raise ValueError('Original prior did not supply the full paired bank')
    return worlds, rngs


def get_anchor(history, deck, player, belief, public_history, cohort, digest, legacy, taught):
    """Rebuild the original recurrent memory before selecting one complete-source anchor."""
    seat = player.seat
    from ptcg_lab.token_features import forced_selection

    eligible = None
    facts = []
    exact = affected = 0
    chosen_priority = None
    for idx, actor, raw, view, factual in history:
        cur = view['current']
        if actor != seat:
            facts.append((idx, actor, cur['round'], cur['turn'], legacy.choose(view), taught.choose(view), factual))
            continue
        base = player.choose(view)
        if cohort == 'A':
            if base != factual:
                raise ValueError('Archived frozen A actions do not match the historical scorer')
            exact += 1
        belief.update(view)
        public_history.update(view)
        facts.append((idx, actor, cur['round'], cur['turn'], legacy.choose(view), base, factual))
        changed = base != factual
        affected += changed
        if cur['turn'] <= 0 or forced_selection(view['select']) or not raw.get('search_begin_input'):
            if cohort == 'S2' and changed and eligible is None:
                return None, {'invalid_historical_first_divergence':True}
            continue
        key = local_priority(f'HS2-CV-20261128-fixed-root:{digest}:{idx}')
        if (cohort == 'S2' and changed and eligible is None) or (cohort == 'A' and (chosen_priority is None or key<chosen_priority)
                and belief.proposal(view,deck) is not None):
            chosen_priority = key
            eligible = {'idx':idx,'obs':view,'raw':raw,'factual':factual,'A':base,
                        'actor':clone(player),'belief':deepcopy(belief),'history':deepcopy(public_history)}
    measured = Counter({'historical_changes':affected,'exact_A_replay_actions':exact})
    if eligible:
        pos = eligible['obs']['current']
        for idx, who, rd, turn, ordinary, alternative, factual in facts:
            if idx <= eligible['idx'] or rd!=pos['round'] or turn>=pos['turn']+2:
                continue
            role = 'ours' if who==seat else 'opponent'
            measured[role+'_compared']+=1
            measured[role+'_legacy_matches_factual']+=ordinary==factual
            measured[role+'_aligned_matches_factual']+=alternative==factual
    return eligible, dict(measured)


def branch_view(engine, state, current):
    return project(state['observation'],current['round'],[p['win'] for p in current['players']])


def game_score(view, seat):
    result = view['current']['result']
    return None if result<0 else .5 if result==2 else float(result==seat)


def prefix(engine, state, raw, first, base, legacy, responder, aligned, budget, seed):
    engine.reset(seed)
    player = clone(base)
    seat, turn = raw['yourIndex'], raw['turn']
    state = engine.step(state, first)
    view = branch_view(engine,state,raw)
    for _ in range(budget['rollout_steps']):
        pos = view['current']
        if pos['result']>=0 or view['select'] is None or pos['turn']>=turn+2:
            break
        if pos['yourIndex']==seat:
            replayed = player.choose(view)
            action = replayed if aligned else legacy.choose(view)
        else:
            action = responder.choose(view) if aligned else legacy.choose(view)
        state = engine.step(state,action)
        view = branch_view(engine,state,raw)
    return state,view,player


def to_terminal(engine, state, view, root, player, legacy, opponent, budget, seed, check):
    engine.reset(seed)
    seat, turn = root['yourIndex'], root['turn']
    for step in range(budget['step_limit']):
        current = view['current']
        if current['result']>=0 or view['select'] is None or current['turn']>=turn+budget['turn_limit']:
            break
        if step % 64 == 0:
            check()
        who = current['yourIndex']
        if who==seat and current['turn']<=turn+2:
            action=player.choose(view)
        elif who!=seat and current['turn']<=turn+2:
            action=opponent.choose(view)
        else:
            action=legacy.choose(view)
        state=engine.step(state,action)
        view=branch_view(engine,state,root)
    return game_score(view,seat)


def root_matches(engine, token, world, seed, raw, expected):
    engine.reset(seed)
    root = engine.begin(token,world)
    actual = branch_view(engine,root,raw)
    if actual['current']!=expected['current'] or actual['select']!=expected['select']:
        raise ValueError('Sampled native root differs from the frozen public observation')
    return root


def ranking(matrix, weights):
    values = [sum(p*w for p,w in zip(row,weights,strict=True)) for row in matrix]
    return {'index':max(range(len(values)),key=values.__getitem__),'scores':values}


def run_root(engine, anchor, original, legacy, taught, cfg, key, cohort, check):
    view = anchor['obs']
    cur = view['current']; seat = cur['yourIndex']
    expected = project(view,cur['round'],[p['win'] for p in cur['players']])
    budget = cfg['original_budget']
    actions = original.candidate_actions(view,anchor['A'],legacy)
    if cohort=='S2' and anchor['factual'] not in actions:
        raise ValueError('Recorded S2 first divergence is not an original HS2 candidate')
    if len(actions)<2:
        return {'status':'one_candidate'}
    token = anchor['raw']['search_begin_input'].encode('ascii')
    n = budget['worlds']
    seeds = cfg['rng']
    belief,hist,base = (anchor[k] for k in ('belief','history','actor'))
    worlds, prefix_seeds = draw_worlds(belief,view,base.deck,n,seeds['selection'],key)
    if not worlds:
        return {'status':'original_prior_unavailable'}
    suffix_stream = random.Random(f'leaf-suffix:{seeds["leaf_suffix"]}:{key}')
    suffix_seeds = [suffix_stream.getrandbits(32) for _ in range(n)]
    banks = {kind:draw_worlds(belief,view,base.deck,cfg['terminal']['worlds_per_judge'],seeds['terminal_'+kind],key)
             for kind in ('old','trained')}
    all_seeds = [*prefix_seeds,*suffix_seeds,*(s for _,ss in banks.values() for s in ss)]
    if len(set(all_seeds))!=len(all_seeds):
        raise ValueError('Named selection and terminal seed streams intersect')
    weights=original.model.posterior(view,hist.events,worlds)
    leaves=[[[None for _ in worlds] for _ in actions] for _ in (0,1)]
    suffix=[[[None for _ in worlds] for _ in actions] for _ in (0,1)]
    terminal = {kind:[[] for _ in actions] for kind in banks}
    try:
        for w,(world,seed) in enumerate(zip(worlds,prefix_seeds,strict=True)):
            check()
            try:
                root=root_matches(engine,token,world,seed,cur,expected)
                for i, action in enumerate(actions):
                    for axis in (0,1):
                        state,leaf,actor=prefix(engine,root,cur,action,base,legacy,taught,axis,budget,seed)
                        leaves[axis][i][w]=leaf
                        tail=taught if w%2 else legacy
                        suffix[axis][i][w]=to_terminal(engine,state,leaf,cur,actor,legacy,tail,cfg['terminal'],suffix_seeds[w],check)
            finally:
                engine.end()
        for kind,(held_worlds,held_seeds) in banks.items():
            opponent=legacy if kind=='old' else taught
            for world,seed in zip(held_worlds,held_seeds,strict=True):
                check()
                try:
                    root=root_matches(engine,token,world,seed,cur,expected)
                    for i,action in enumerate(actions):
                        engine.reset(seed)
                        state=engine.step(root,action)
                        leaf=branch_view(engine,state,cur)
                        terminal[kind][i].append(to_terminal(engine,state,leaf,cur,clone(base),legacy,opponent,cfg['terminal'],seed,check))
                finally:
                    engine.end()
    except ValueError as exc:
        return {'status':'native_incompatible','native_error':str(exc)}
    scored = []
    for axis in (0,1):
        distributions=original.outcome_distributions(leaves[axis])
        scored.append([[row[2]+.5*row[1] for row in action] for action in distributions])
    replaced = [[[reference if reference is not None else predicted for reference,predicted in zip(r,v,strict=True)]
                 for r,v in zip(suffix[axis],scored[axis],strict=True)] for axis in (0,1)]
    grids=dict(zip(ARMS,(scored[0],scored[1],replaced[0],replaced[1]),strict=True))
    desc = {name:ranking(matrix,weights) for name,matrix in grids.items()}
    # Independently invoke the original weighted distribution reducer for the legacy grid.
    from ptcg_lab.opponent_hand_search import weighted_outcomes
    audit=[sum(p*w for p,w in zip(weighted_outcomes(array,weights),(0.,.5,1.)))
           for array in original.outcome_distributions(leaves[0])]
    expected_ix=max(range(len(audit)),key=audit.__getitem__)
    if max(abs(a-b) for a,b in zip(audit,desc['legacy']['scores']))>1e-7:
        raise ValueError('Original legacy action reducer disagrees with reconstruction')
    desc['legacy']={'index':expected_ix,'scores':audit}
    return {'status':'complete','actions':actions,'recorded_index':actions.index(anchor['factual']),
        'root_step':anchor['idx'],'round':cur['round'],'turn':cur['turn'],'context':view['select']['context'],
        'choices':desc,'terminal':terminal,'leaf_tail_independent_of_terminal':True,
        'suffix_count':sum(value is not None for axis in suffix for action in axis for value in action),
        'suffix_total':2*n*len(actions),'legacy_leaf_values':scored[0],'legacy_leaf_suffix_targets':suffix[0]}


def main(parameters):
    params=load_json(parameters)
    cfg=load_json(verified(params['protocol']))
    for item in cfg['runtime']:
        verified(item)
    original_cfg=load_json(verified(cfg['original_perspective_inputs']))
    for item in original_cfg['original_files']:
        verified(item['copy'])
    if cfg['original_support_bytes']:
        for item in load_json(verified(cfg['original_support_bytes']))['files']:
            verified(item)
    overlay=ROOT/original_cfg['snapshot_root']
    sys.path.insert(0,str(overlay))
    for name in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):
        os.environ[name]='1'
    os.environ['CUDA_VISIBLE_DEVICES']=''
    import torch
    import ptcg_lab
    ptcg_lab.__path__.append(str(ROOT/'ptcg_lab'))
    from ptcg_lab.agents import validate_action
    from ptcg_lab.hs1_replay_labels import canonical_sha
    from ptcg_lab.hs2_examples import IndexedHandBelief
    from ptcg_lab.hs2_search_agent import HS2SearchAgent
    from ptcg_lab.hs4_response_policy import ResponseModel,ResponsePolicy
    from ptcg_lab.io import append_series,atomic_json,utcnow
    from ptcg_lab.learned_hand import PublicHistory
    from ptcg_lab.opponent_hand_search import Rollout
    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
    torch.set_num_threads(1)
    schedule=load_json(verified(cfg['original_search_schedule']))
    cfg['original_budget']=schedule['budget']
    cohort=params['cohort']
    src=load_json(verified(cfg['historical_'+cohort+'_sources']))
    source_keys=set(load_json(verified(cfg['historical_'+cohort+'_audit']))['chronological_source_sha256'])
    engine=native_engine(verified(cfg['paired_engine']))
    legacy=Rollout(engine)
    model=ResponseModel()
    model.load_state_dict(torch.load(verified(cfg['response_model']),map_location='cpu',weights_only=True)['model'])
    taught=ResponsePolicy(model,engine.cards,engine.attacks)
    spec=schedule['policies']['S2']; shared=[]; originals={}
    receipts=Counter()
    stage=Path(parameters).parent
    journal=stage/'DIAGNOSIS.jsonl'

    def check():
        if time.time()>params['deadline_unix']-45:
            raise TimeoutError('Continuation-value audit reached its hard work reserve')

    for i, entry in enumerate(src['subjects'],1):
        check()
        history,decks,_,terminal,digest=materialize_source(entry,canonical_sha,validate_action)
        del terminal
        if digest not in source_keys:
            raise ValueError('Input source failed the original chronological identity')
        source_keys.remove(digest)
        seat=entry['candidate_seat']; seed=schedule['policy_seed']+2*entry['series_id']+seat
        player=ZoneMemoryAgent(schedule['policies']['S0'],seat,seed)
        if shared:
            player.model,player.features=shared
        if seat not in originals:
            originals[seat]=HS2SearchAgent(player,spec,seat,seed)
        if decks[seat]!=player.deck:
            raise ValueError('Frozen A submitted deck changed')
        anchor,facts=get_anchor(history,player.deck,player,IndexedHandBelief(spec['opponent_deck_priors']),PublicHistory(),cohort,digest,legacy,taught)
        if not shared:
            shared[:] = [player.model,player.features]
        result=run_root(engine,anchor,originals[seat],legacy,taught,cfg,digest,cohort,check) if anchor else {'status':'no_eligible_anchor'}
        receipts.update([result['status']])
        append_series(journal,{'series_id':entry['series_id'],'seat':seat,'opponent':entry['opponent_id'],
            'source':entry['source'],'trajectory_sha256':digest,'fidelity':facts,'cohort':cohort,**result})
        atomic_json(stage/'progress.json',{'at':utcnow(),'cohort':cohort,'complete_BO3':i,'target_BO3':len(src['subjects']),
                    'status_counts':receipts})
    if source_keys:
        raise ValueError('Authenticated source identities remain unconsumed')
    atomic_json(stage/'METRICS.json',{'at':utcnow(),'cohort':cohort,'complete_BO3':len(src['subjects']),
        'journal_sha256':sha256(journal.read_bytes()).hexdigest(),'statuses':receipts,'complete':True})


if __name__=='__main__':
    main(Path(sys.argv[1]))
