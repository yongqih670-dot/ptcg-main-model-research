"""Census a fixed, disjoint slice of archived D development BO3."""
from collections import Counter
from pathlib import Path
import gzip
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.hs3_hand_reset import HAND_RESET_CARDS, legal_hand_resets
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow

BASE = ROOT/'research/autonomy/activations/HS3-hand-reset-20261121'
SOURCE = ROOT/'research/autonomy/activations/HS1-hand-search-20261115/search-20261116/native-S0'


def main():
    start = time.monotonic()
    source_rows = []
    per_card = {str(card): Counter() for card in sorted(HAND_RESET_CARDS)}
    available = 0
    token_roots = 0
    example = []
    for series in range(0, 410, 5):
        name = f'{series:05}'
        path = SOURCE/f'episode-{name}.json.gz'
        row = read_json(SOURCE/f'results/{name}.json')
        seat = row['candidate_seat']
        assert row['series_id'] == series and row['names'][seat] == 'S0' and row['result'] != 'error'
        with gzip.open(path, 'rt', encoding='utf-8') as stream:
            replay = json.load(stream)
        assert replay['statuses'] == ['DONE','DONE']
        source_rows.append({'series_id':series, 'seat':seat, 'replay_sha256':sha256(path)})
        rounds = {card: set() for card in per_card}
        for step_index, step in enumerate(replay['steps'][:-1]):
            player = step[seat]
            if player['status'] != 'ACTIVE':
                continue
            obs = player['observation']
            root = obs.get('current')
            if not root or root['yourIndex'] != seat:
                continue
            options = legal_hand_resets(obs)
            if not options or len(options) == len(obs['select']['option']):
                continue
            available += 1
            token_roots += bool(obs.get('search_begin_input'))
            if len(example) < 16 and obs.get('search_begin_input'):
                example.append({'series_id': series, 'step': step_index, 'seat': seat,
                                'cards': sorted(set(options.values()))})
            action = replay['steps'][step_index+1][seat]['action']
            if not isinstance(action, list) or len(action) != 1 or not 0 <= action[0] < len(obs['select']['option']):
                raise ValueError(f'No aligned original D main action at {series}/{step_index}')
            for card in set(options.values()):
                key = str(card)
                rounds[key].add(root['round'])
                per_card[key]['legal_option_roots'] += 1
                per_card[key]['D_played_now'] += options.get(action[0]) == card
        for card, games in rounds.items():
            per_card[card]['BO3_with_opportunity'] += bool(games)
            per_card[card]['individual_games_with_opportunity'] += len(games)
    BASE.mkdir(exist_ok=True)
    report = {'at':utcnow(),'scope':'previously known D games, development only','BO3':len(source_rows),
              'frozen_development_selection':'S0 original IDs divisible by 5, before any outcomes examined for HS3',
              'per_card':per_card,'unique_root_calls_with_alternative':available,'root_calls_with_native_token':token_roots,
              'dev_sources':source_rows,'native_probe_examples':example,'CPU_wall_seconds':time.monotonic()-start}
    atomic_json(BASE/'D_DEVELOPMENT_TRIGGER_CENSUS.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='dev_sources'}),flush=True)


if __name__ == '__main__':
    main()
