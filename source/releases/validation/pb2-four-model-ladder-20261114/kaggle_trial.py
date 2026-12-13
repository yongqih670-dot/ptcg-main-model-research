"""Four explicitly requested model submissions with durable distinct markers."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

from kaggle.api.kaggle_api_extended import KaggleApi

BASE = Path(__file__).resolve().parent
SLUG = 'the-pokemon-company-ptcg-ai-battle-challenge-playground'


def now():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    path.write_text(json.dumps(value, default=str, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def current(api):
    return [row.to_dict() for row in (api.competition_submissions(SLUG, page_size=100) or [])]


def snapshot(api):
    records = current(api)
    response = api.competitions_list(search='PTCG', page_size=20).to_dict()
    metadata = next(c for c in response['competitions'] if c['ref'].rstrip('/').endswith('/' + SLUG))
    pages = [page.to_dict() for page in api.competition_list_pages(SLUG)]
    result = {'at': now(), 'competition': metadata, 'pages': pages, 'submissions': records}
    write(BASE / 'OFFICIAL_PLATFORM_SNAPSHOT.json', result)
    print(json.dumps({'at': result['at'], 'daily_limit': metadata['maxDailySubmissions'],
                      'deadline': metadata['deadline'], 'existing_submissions': len(records),
                      'rules': [p['content'] for p in pages if p['name'].lower() == 'evaluation']}))
    return result


def submit(api, role):
    labels = read(BASE / 'FOUR_MODEL_LABELS.json')
    record = next(x for x in labels['models'] if x['role'] == role)
    proof = read(BASE / role / 'PACKAGE_PARITY_ACCEPTED.json')
    assert proof['complete'] and proof['actions_exact'] and proof['CPU_only']
    assert proof['archive_sha256'] == record['archive_sha256'] == sha(Path(record['archive']))
    receipt_path = BASE / role / 'KAGGLE_SUBMISSION_RECEIPT.json'
    if receipt_path.exists():
        raise RuntimeError('Submission receipt exists; use status to reconcile, never upload twice')
    platform = read(BASE / 'OFFICIAL_PLATFORM_SNAPSHOT.json')
    assert datetime.fromisoformat(platform['competition']['deadline'].replace('Z', '+00:00')) > datetime.now(timezone.utc)
    records = current(api)
    write(BASE / role / 'SUBMISSIONS_BEFORE.json', {'at': now(), 'submissions': records})
    assert not any(record['marker'] in str(x.get('description', '')) for x in records)
    today = datetime.now(timezone.utc).date()
    today_count = sum(datetime.fromisoformat(str(x['date']).replace('Z', '+00:00')).date() == today for x in records)
    assert today_count < platform['competition']['maxDailySubmissions']
    # The direct instruction explicitly requests four trials. Preserve the old
    # policy (2/day, 6 total) untouched; this task uses <=4 new, <=6 total uploads.
    assert len(records) < 6
    receipt = dict(record, at=now(), competition=SLUG, status='upload_started',
                   user_instruction=labels['user_instruction'], scientific_promotion=False,
                   one_upload_only=True, official_daily_count_before=today_count)
    write(receipt_path, receipt)
    try:
        response = api.competition_submit(record['archive'], record['marker'] + '; fixed public1431 Dragapult; four-model trial', SLUG, quiet=True)
    except Exception as error:
        receipt.update(status='upload_outcome_requires_reconciliation', error_type=type(error).__name__, error_at=now())
        write(receipt_path, receipt)
        raise
    receipt.update(status='upload_response_received', response=response.to_dict(), response_at=now())
    write(receipt_path, receipt)
    print(json.dumps({'role': role, 'marker': record['marker'], 'response': response.to_dict(), 'at': now()}, default=str))


def status(api):
    records = current(api)
    results = []
    labels = read(BASE / 'FOUR_MODEL_LABELS.json')
    for record in labels['models']:
        matches = [x for x in records if record['marker'] in str(x.get('description', ''))]
        assert len(matches) <= 1
        if not matches:
            results.append({'role': record['role'], 'status': 'not_submitted'})
            continue
        submission = matches[0]
        episodes = [x.to_dict() for x in api.competition_list_episodes(int(submission['ref']))]
        item = {'at': now(), 'role': record['role'], 'marker': record['marker'],
                'submission': submission, 'episodes': episodes}
        write(BASE / record['role'] / 'PLATFORM_STATUS.json', item)
        brief = {'role': record['role'], 'submission_id': submission['ref'],
                 'status': submission.get('status', 'PENDING'), 'score': submission.get('publicScore'),
                 'episodes_returned': len(episodes),
                 'completed_validation_episodes': sum(e.get('type') == 'EPISODE_TYPE_VALIDATION' and e.get('state') == 'COMPLETED' for e in episodes),
                 'completed_normal_episodes': sum(e.get('type') != 'EPISODE_TYPE_VALIDATION' and e.get('state') == 'COMPLETED' for e in episodes)}
        if episodes:
            brief['recent_episodes'] = episodes[:2]
        results.append(brief)
    report = {'at': now(), 'models': results, 'no_training_or_champion_change': True}
    write(BASE / 'PLATFORM_STATUS.json', report)
    write(BASE / ('PLATFORM_STATUS-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json'), report)
    print(json.dumps(report, default=str))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=('snapshot', 'submit', 'status'))
    parser.add_argument('--role', choices=('parent', 'BC', 'C', 'D'))
    args = parser.parse_args()
    api = KaggleApi()
    api.authenticate()
    if args.operation == 'snapshot':
        snapshot(api)
    elif args.operation == 'submit':
        assert args.role
        submit(api, args.role)
    else:
        status(api)


if __name__ == '__main__':
    main()
