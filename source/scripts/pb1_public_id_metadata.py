"""Bounded read-only public ID enrichment; no replay downloads or submissions."""
from pathlib import Path
import json
import os
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, utcnow

start = time.monotonic()
folder = ROOT / 'research/autonomy/activations/PB1-public-replay-20261109'
target = folder / 'PUBLIC_SUBMISSION_EPISODE_ENRICHMENT.json'
assert not target.exists()
results = []


def watchdog():
    atomic_json(folder / 'PUBLIC_ID_QUERY_DEADLINE.json', {'at': utcnow(), 'seconds_max': 180, 'partial_results_retained': True})
    os._exit(124)


timer = threading.Timer(180, watchdog)
timer.daemon = True
timer.start()
try:
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    leaders = read_json(folder / 'PUBLIC_LEADERBOARD_METADATA.json')['rows'][3:20]
    for team in leaders:
        if time.monotonic() - start > 145:
            break
        submissions = [s.to_dict() for s in api.competition_team_submissions(team['teamId'])]
        result = {'team': team, 'submissions': submissions, 'episodes_by_submission': {}}
        for sub in submissions[:2]:
            if time.monotonic() - start > 150:
                break
            episodes = [e.to_dict() for e in api.competition_list_episodes(sub['id'])]
            result['episodes_by_submission'][str(sub['id'])] = episodes
        results.append(result)
        atomic_json(target, {'at': utcnow(), 'results': results, 'seconds': time.monotonic()-start, 'read_only': True, 'no_replay_bytes_downloaded': True})
    print(json.dumps({'queried_teams': len(results), 'episodes_metadata': sum(len(v) for r in results for v in r['episodes_by_submission'].values()), 'seconds': time.monotonic()-start}), flush=True)
finally:
    timer.cancel()
    atomic_json(folder / 'PUBLIC_ID_QUERY_TIME.json', {'at': utcnow(), 'seconds': time.monotonic()-start, 'maximum_seconds': 180, 'read_only': True})
