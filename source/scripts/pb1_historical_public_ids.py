"""One bounded public-submission metadata pass; no replay or private data."""
import argparse
import json
import os
from pathlib import Path
import sys
import threading
import time
from urllib.parse import urlsplit

ROOT = Path(os.environ.get('PTCG_PB1_PROJECT_ROOT', Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ptcg_lab.io import atomic_json, read_json, utcnow


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--config', required=True, type=Path)
    args = parser.parse_args()
    config = read_json(args.config)
    ids = config['historical_submission_ids']
    if len(ids) > 12 or len(set(ids)) != len(ids) or any(type(i) is not int or i <= 0 for i in ids):
        raise ValueError('At most12fixed public submission queries are admitted')
    started = time.monotonic()
    deadline = min(time.time() + 180, float(os.environ['PTCG_PB1_DEADLINE']) - 15)
    result = {'at': utcnow(), 'read_only': True, 'no_replay_bytes_downloaded': True,
              'results': [], 'requests': [], 'stopped_after_HTTP_error': False}
    target = args.output / 'PUBLIC_HISTORICAL_IDS.json'

    def publish():
        result['at'] = utcnow()
        result['seconds'] = time.monotonic() - started
        atomic_json(target, result)

    def terminate():
        result['hard_deadline_reached'] = True
        publish()
        os._exit(124)

    timer = threading.Timer(max(1, deadline - time.time()), terminate)
    timer.daemon = True
    timer.start()
    blocked, next_request = False, 0.
    try:
        from kaggle.api.kaggle_api_extended import KaggleApi, ApiListSubmissionEpisodesRequest
        api = KaggleApi()
        api.authenticate()
        with api.build_kaggle_client() as client:
            session = client.http_client()._session
            original = session.send

            def send(request, **settings):
                nonlocal blocked, next_request
                if blocked:
                    raise RuntimeError('A prior HTTP error stops this whole metadata pass')
                delay = max(0., next_request - time.monotonic())
                if time.time() + delay > deadline - 35:
                    raise TimeoutError('Original metadata closing reserve')
                if delay:
                    time.sleep(delay)
                next_request = time.monotonic() + 3
                remaining = min(30, deadline-time.time()-5)
                settings['timeout'] = (min(10, remaining), remaining)
                response = original(request, **settings)
                result['requests'].append({'at': utcnow(), 'public_endpoint_path': urlsplit(request.url).path,
                    'http_status': response.status_code, 'Retry_After': response.headers.get('Retry-After')})
                if response.status_code >= 400:
                    blocked = True
                    result['stopped_after_HTTP_error'] = True
                publish()
                return response

            session.send = send
            for sid in ids:
                request = ApiListSubmissionEpisodesRequest()
                request.submission_id = sid
                try:
                    episodes = client.competitions.competition_api_client.list_submission_episodes(request).episodes
                except Exception as exc:
                    result['failure'] = {'submission_id': sid, 'error_class': type(exc).__name__}
                    publish()
                    raise
                public = [e.to_dict() for e in episodes if e.type.name == 'EPISODE_TYPE_PUBLIC']
                result['results'].append({'submission_id': sid, 'episodes_by_submission': {str(sid): public}})
                publish()
        result['complete'] = True
        publish()
        print(json.dumps({'queried_public_submissions': len(result['results']),
            'public_episode_metadata': sum(len(v) for row in result['results'] for v in row['episodes_by_submission'].values()),
            'seconds': time.monotonic()-started, 'no_replay_downloads': True}), flush=True)
    finally:
        timer.cancel()


if __name__ == '__main__':
    main()
