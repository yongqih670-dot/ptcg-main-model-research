"""Verify the downloaded official Windows engine with the supplied random agent.

Run from any directory. No kaggle-environments dependency is needed.
Python seed controls agent choices, not the engine's internal randomness.
"""
import json
import os
import random
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sample = root / 'data/competition/sample_submission/sample_submission/sample_submission'
sys.path.insert(0, str(sample))
os.chdir(sample)
from cg.api import all_card_data, all_attack
from cg.game import battle_start, battle_select, battle_finish
from main import agent, read_deck_csv

random.seed(42)
cards = all_card_data()
attacks = all_attack()
deck = read_deck_csv()
obs, start = battle_start(deck, deck)
if obs is None:
    raise RuntimeError(f'Invalid deck: player={start.errorPlayer}, type={start.errorType}')
start_time = time.perf_counter()
initial = obs
steps = 0
try:
    while obs['current']['result'] == -1 and steps < 20000:
        action = agent(obs)
        select = obs['select']
        assert select['minCount'] <= len(action) <= select['maxCount']
        assert len(set(action)) == len(action)
        assert all(0 <= i < len(select['option']) for i in action)
        obs = battle_select(action)
        steps += 1
    report = {
        'engine': 'official bundled cg.dll',
        'card_metadata_count': len(cards),
        'attack_metadata_count': len(attacks),
        'deck_size': len(deck),
        'steps': steps,
        'turn': obs['current']['turn'],
        'result': obs['current']['result'],
        'finished': obs['current']['result'] != -1,
        'seconds': round(time.perf_counter() - start_time, 3),
        'initial_observation': initial,
        'final_observation': obs,
    }
    (root / 'research/smoke-result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if not k.endswith('_observation')}, indent=2))
    assert report['finished'], 'Step cap reached before completion'
finally:
    battle_finish()
