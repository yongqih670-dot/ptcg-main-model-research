"""Run local native paired-branch probes over the archived D development split."""
from collections import Counter
from pathlib import Path
import argparse
import gzip
import hashlib
import json
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]
import torch
from ptcg_lab.hs1_search_agent import public_branch, memory_snapshot, assert_memory
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs2_predictor import load
from ptcg_lab.hs3_hand_reset import (IncompleteGrid, branch_features, legal_hand_resets, paired_native_engine,
                                   rank_common_grid, root_candidates, score_leaves, simulate_common_grid)
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.learned_hand import PublicHistory
from ptcg_lab.replay_data import actor_observation
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from hs3_development_census import BASE, SOURCE

TEMPLATE = ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116/search/SEARCH_TEMPLATE_FROZEN.json'


def stable_hash(value):
    encoded = json.dumps(value, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(encoded).hexdigest()


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--split', choices=['probe', 'dev', 'train'], default='probe')
    split = args.parse_args().split
    torch.set_num_threads(1)
    started = time.monotonic()
    template = read_json(TEMPLATE)
    assert sha256(ROOT/template['predictor']['path']) == template['predictor']['sha256']
    predictor = load(ROOT/template['predictor']['path'])
    census = read_json(BASE/'D_DEVELOPMENT_TRIGGER_CENSUS.json')
    counts = Counter()
    probes = []
    records = []
    library = (BASE/'dev-native/hs3_pair.dll').resolve()
    engine = paired_native_engine(library)
    if split == 'train':
        roster = []
        for sid in [i for i in range(410) if i % 5][:96]:
            row = read_json(SOURCE/f'results/{sid:05}.json')
            assert row['series_id']==sid and row['result']!='error' and row['names'][row['candidate_seat']]=='S0'
            roster.append({'series_id':sid, 'seat':row['candidate_seat'],
                           'replay_sha256':sha256(SOURCE/f'episode-{sid:05}.json.gz')})
    else:
        roster = census['dev_sources'] if split == 'dev' else census['dev_sources'][:24]
    for record in roster:
        if time.monotonic()-started > 600:
            raise TimeoutError('Development or corpus generation exceeded its CPU ticket')
        sid, seat = record['series_id'], record['seat']
        path = SOURCE/f'episode-{sid:05}.json.gz'
        assert sha256(path) == record['replay_sha256']
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            replay = json.load(stream)
        deck = ZoneMemoryAgent(template['D'], seat, template['policy_seed']+sid*2+seat)
        belief = IndexedHandBelief(template['search_spec']['opponent_deck_priors'])
        history = PublicHistory()
        seen_cards = set()
        matched = 0
        for index, step in enumerate(replay['steps'][:-1]):
            player = step[seat]
            if player['status'] != 'ACTIVE':
                continue
            obs = player['observation']
            current = obs.get('current')
            if obs.get('select') is not None and current['yourIndex'] != seat:
                continue
            public = actor_observation(obs)
            action, decision = deck.choose_with_decision(public)
            original = replay['steps'][index+1][seat]['action']
            if action != original:
                raise ValueError(f'Archived D action differs before dev probe at {sid}/{index}')
            matched += 1
            if public['select'] is None:
                continue
            belief.update(public)
            history.update(public)
            legal = legal_hand_resets(public)
            cards = set(legal.values())
            if not (cards-seen_cards) or decision is None:
                continue
            candidates = root_candidates(public, action, decision['steps'][0]['old_full_logp'])
            if len(candidates) < 2:
                continue
            seen_cards.update(cards)
            rng = random.Random(2026112101+sid*1000003+index)
            worlds = belief.sample(public, deck.deck, rng, 8)
            item = {'series_id':sid,'step':index,'seat':seat,'cards':sorted(cards),'D':action,
                    'actions':candidates,'original_D_calls_exact_through_root':matched,
                    'public_root_sha256':stable_hash(public)}
            if worlds:
                token = obs['search_begin_input']
                real = memory_snapshot(deck)
                seeds = [rng.getrandbits(32) for _ in worlds]
                try:
                    # A repeated action from the same native root must reproduce
                    # its entire public continuation, including shuffled draws.
                    comparison, _ = simulate_common_grid(engine,public,token,worlds[:1],(candidates[0], candidates[0]),128,seeds[:1])
                    assert comparison[0] == comparison[1], 'Native common-root RNG is not repeatable'
                    grid, steps = simulate_common_grid(engine,public,token,worlds,candidates,128,seeds)
                except IncompleteGrid:
                    item['status'] = 'incomplete_horizon'
                else:
                    posterior = predictor.posterior(public,history.events,worlds)
                    values = score_leaves(predictor,grid,seat)
                    item.update(status='complete',native_repeat_public_hash_equal=True,native_steps=steps,branch_seeds=seeds,
                                values=values,weights=posterior,branch_leaf_sha256=[[stable_hash(x) for x in row] for row in grid],
                                **rank_common_grid(candidates,values,posterior,action,.025,3.))
                    item['simulated_opponent_next_turn_prizes'] = [
                        [len(public['current']['players'][1-seat]['prize'])-
                         len(leaf['current']['players'][1-seat]['prize']) for leaf in row]
                        for row in grid]
                    if split == 'train':
                        for candidate, row, scores in zip(candidates, grid, values):
                            for wi, (leaf, target) in enumerate(zip(row, scores)):
                                terminal = leaf['current']['result'] >= 0
                                records.append({'id':f'{sid}/{index}/{candidate[0]}/{wi}',
                                    'source_BO3':record['replay_sha256'],'series_id':sid,
                                    'root_step':index,'sample_world':wi,'candidate_index':candidate[0],
                                    'terminal_simulation':terminal,
                                    'label_kind':'native_simulated_terminal' if terminal else 'frozen_HS2_simulated_leaf',
                                    'x':branch_features(public,candidate,legal,leaf),'y':target})
                finally:
                    assert_memory(real,memory_snapshot(deck))
            else:
                item['status'] = 'no_compatible_world'
            probes.append(item)
            counts[item['status']] += 1
            if len(seen_cards) == 2:
                break
        deck.close()
        if split == 'probe' and counts['complete'] >= 12 and len({p['series_id'] for p in probes if p['status']=='complete'}) >= 8:
            break
    result = {'at':utcnow(),'split':split,'score_edges_not_real_BO3_gain':True,
              'until_opponent_turn_completed_or_terminal':True,'counts':counts,'samples':probes,
              'native_library_sha256':sha256(library),
              'native_rollout_policy':'frozen HS2 rule for each side using its own actor view',
              'source_replays':roster,'CPU_elapsed_seconds':time.monotonic()-started}
    if split == 'train':
        assert not {r['source_BO3'] for r in records} & {r['replay_sha256'] for r in census['dev_sources']}
        assert len({r['id'] for r in records})==len(records) and records
        manifest = BASE/'SIMULATED_TRAIN_BRANCHES.pt'
        with manifest.open('xb') as stream:
            torch.save({'schema':'HS3_train_public_branches_v1','rows':records},stream)
        result.update(data={'path':manifest.relative_to(ROOT).as_posix(),'sha256':sha256(manifest),
                           'bytes':manifest.stat().st_size,'rows':len(records)},
                      label_counts=Counter(r['label_kind'] for r in records))
    names = {'probe':'NATIVE_DEVELOPMENT_PAIRED_GRID.json','dev':'EXPANDED_DEVELOPMENT_PAIRED_GRID.json',
             'train':'TRAIN_BRANCH_DATASET.json'}
    output = BASE/names[split]
    assert not output.exists()
    atomic_json(output,result)
    print(json.dumps({'counts':counts,'matched_source_BO3':len({p['series_id'] for p in probes}),
                      'elapsed_seconds':result['CPU_elapsed_seconds']}),flush=True)


if __name__ == '__main__':
    main()
