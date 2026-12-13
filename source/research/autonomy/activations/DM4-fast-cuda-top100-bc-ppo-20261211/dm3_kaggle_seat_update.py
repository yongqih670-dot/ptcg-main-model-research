"""Snapshot Kaggle and submit the already accepted DM3 package at most once."""
import argparse
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import time

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[3]
RELEASES = ROOT / 'releases/validation'
DM2 = RELEASES / 'dm2-d1-top10-ppo-20261210'
DM3 = RELEASES / 'dm3-d1-top100-ppo-20261210'
ARCHIVE = DM3 / 'submission.tar.gz'
RECEIPT = DM3 / 'KAGGLE_SUBMISSION_RECEIPT.json'
SHA = '4b1058d0723ad4e032f273db025decdbe9cb83933049ef9eaa457e0c4fd1ccf0'
MARKER = 'DM3-D1-pure-top100-ppo-20261211-4b1058d0723a'
DM2_ID, PB2_ID = 59647359, 59524908
BASELINE = DM2 / 'PLATFORM_SCORE_SNAPSHOT-20261210T130240433816Z.json'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': digest(path)}


def verified_archive(legacy):
    validated, parity = (DM3 / name for name in ('RELEASE_VALIDATION.json', 'PACKAGE_PARITY.json'))
    checks, replay = legacy.read(validated), legacy.read(parity)
    closure = legacy.read(STAGE.parent / 'DM3-top100-bc-and-league-ppo-20261210/STAGE_CLOSURE.json')
    archive = ref(ARCHIVE)
    if (archive['sha256'] != SHA or checks['archive'] != archive or replay['archive'] != archive
            or closure['status'] != 'complete' or closure['release_validation'] != ref(validated)
            or checks['exact_parity'] != ref(parity) or checks['member_manifest'] != ref(DM3 / 'package-manifest.json')
            or checks['selected'] != 'DM3_D1' or replay['selected'] != 'DM3_D1'
            or not checks['passed'] or not replay['exact'] or replay['unique_complete_replays'] != 30
            or checks['complete_official_BO3'] != 10 or replay['actions_checked'] <= 0
            or checks['bytes'] != ARCHIVE.stat().st_size
            or any(checks[key] for key in ('illegal_actions', 'crashes', 'timeouts', 'random_fallbacks'))
            or checks['maximum_package_CPU_seconds_per_round'] >= 300):
        raise ValueError('The DM3 archive or its independent acceptance receipts do not match')
    return archive


def observe(api, legacy, rows, meta, rule):
    samples = {int(row['ref']): legacy.list_episodes(api, int(row['ref'])) for row in rows[:2]}
    result = legacy.snapshot(api, rows, meta, rule, episode_samples=samples)
    if any(x['episode_sample']['ambiguous_seat_records'] for x in result['tracked_slots']):
        raise ValueError('A public episode lacks a uniquely identified physical seat')
    now = datetime.now(timezone.utc)
    result['checked_at'] = now.isoformat()
    result['official_daily_used_UTC'] = sum(datetime.fromisoformat(r['date'].replace('Z', '+00:00'))
                                            .astimezone(timezone.utc).date() == now.date() for r in rows)
    result['platform_submission_record_count'] = len(rows)
    return result


def save_snapshot(legacy, result):
    at = datetime.fromisoformat(result['checked_at'])
    destination = DM3 / f'PLATFORM_SCORE_SNAPSHOT-{at:%Y%m%dT%H%M%S%fZ}.json'
    legacy.write(destination, result, new=True)
    fields = ('ref', 'description', 'publicScore', 'status', 'episode_sample')
    print(json.dumps({'snapshot': ref(destination), 'point': result['point'], 'competition': result['competition'],
                      'daily_used_UTC': result['official_daily_used_UTC'],
                      'platform_submission_record_count': result['platform_submission_record_count'],
                      'tracked_slots': [{k: item[k] for k in fields} for item in result['tracked_slots']],
                      'comparison': result.get('comparison_to_baseline')}, ensure_ascii=False), flush=True)
    return destination


def find_release(rows):
    matches = [row for row in rows if row.get('description') == MARKER]
    if len(matches) > 1 or (matches and matches[0]['totalBytes'] != ARCHIVE.stat().st_size):
        raise ValueError('Kaggle marker does not identify the one exact DM3 upload')
    return matches[0] if matches else None


def before(api, legacy):
    rows, meta, rule = legacy.submissions(api), legacy.competition(api), legacy.slot_rule(api)
    if RECEIPT.exists() or find_release(rows):
        raise ValueError('The DM3 submission is already recorded. Reconcile it using the follow entrypoint')
    if [int(x['ref']) for x in rows[:2]] != [DM2_ID, PB2_ID]:
        raise ValueError('The live pre-upload seats differ from the two authorized submissions')
    result = observe(api, legacy, rows, meta, rule)
    earlier = legacy.read(BASELINE)
    result.update(point='before_DM3_upload', release_submission_id=DM2_ID, archive_sha256=earlier['archive_sha256'])
    result['comparison_to_baseline'] = legacy.compare_with_snapshot(result, BASELINE)
    save_snapshot(legacy, result)


def quota(legacy, meta, rows):
    now = datetime.now(timezone.utc)
    deadline = datetime.fromisoformat(meta['deadline'].replace('Z', '+00:00'))
    used = sum(datetime.fromisoformat(x['date'].replace('Z', '+00:00')).astimezone(timezone.utc).date() == now.date()
               for x in rows)
    limit = int(meta['maxDailySubmissions'])
    if now >= deadline or limit != 5 or used >= limit:
        raise ValueError('The verified official deadline or daily quota prevents DM3 upload')
    return used, limit


def submit(api, legacy, snapshot_path):
    if RECEIPT.exists():
        raise ValueError('An existing receipt permits only read-only platform reconciliation')
    authorized = legacy.read(STAGE / 'TASK0_UPLOAD_AUTHORITY.json')
    archive = verified_archive(legacy)
    snap = legacy.read(snapshot_path)
    if (authorized['maximum_new_uploads'] != 1 or authorized['archive'] != archive
            or authorized['marker'] != MARKER or authorized['before_snapshot'] != ref(snapshot_path)
            or snap['point'] != 'before_DM3_upload'):
        raise ValueError('The direct user upload authority and frozen pre-upload snapshot differ')
    rows, meta, rule = legacy.submissions(api), legacy.competition(api), legacy.slot_rule(api)
    if find_release(rows) or [int(row['ref']) for row in rows[:2]] != [DM2_ID, PB2_ID]:
        raise ValueError('The authorized platform seats changed after the pre-upload snapshot')
    policy = legacy.read(ROOT / 'research/autonomy/policy.json')
    if (policy['forward_authorizations']['DM4_TASK0_DM3_UPLOAD'] != ref(STAGE / 'TASK0_UPLOAD_AUTHORITY.json')
            or len(rows) >= policy['submission']['max_attempts_total']):
        raise ValueError('The one authorized upload exceeds the prospective project ceiling')
    used, limit = quota(legacy, meta, rows)
    receipt = {'competition': legacy.SLUG, 'archive': archive, 'variant': 'DM3_D1', 'marker': MARKER,
               'status': 'upload_started', 'started_at': legacy.now().isoformat(), 'one_upload_only': True,
               'official_daily_used_before': used, 'official_daily_limit': limit, 'official_deadline': meta['deadline'],
               'preupload_snapshot': ref(snapshot_path), 'platform_rule': rule,
               'direct_user_authority': ref(STAGE / 'TASK0_UPLOAD_AUTHORITY.json')}
    legacy.write(RECEIPT, receipt, new=True)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            response = api.competition_submit(str(ARCHIVE), MARKER, legacy.SLUG, quiet=True).to_dict()
        submission_id = int(response['ref'])
        if submission_id <= 0:
            raise ValueError('The platform returned no valid submission ID')
    except Exception as ex:
        receipt.update(status='upload_requires_reconciliation', error_type=type(ex).__name__)
        legacy.write(RECEIPT, receipt)
        raise
    receipt.update(status='upload_response_received', submission_id=submission_id, responded_at=legacy.now().isoformat())
    legacy.write(RECEIPT, receipt)
    print(json.dumps({'receipt': ref(RECEIPT), 'submission_id': submission_id, 'status': receipt['status']}), flush=True)


def follow(api, legacy, seconds):
    receipt = legacy.read(RECEIPT)
    if receipt['archive'] != verified_archive(legacy) or receipt['marker'] != MARKER:
        raise ValueError('Existing receipt does not bind the requested release')
    end = time.monotonic() + seconds
    while True:
        rows = legacy.submissions(api)
        match = find_release(rows)
        status = match.get('status') if match else None
        if status in {'COMPLETE', 'FAILED', 'ERROR', 'CANCELLED'} or time.monotonic() >= end:
            break
        time.sleep(min(25, max(0, end - time.monotonic())))
    if not match:
        print(json.dumps({'status': 'awaiting_official_listing'}), flush=True)
        return 2
    sid = int(match['ref'])
    if 'submission_id' in receipt and sid != receipt['submission_id']:
        raise ValueError('Kaggle receipt ID and exact release marker disagree')
    if status is None and receipt.get('snapshot_after'):
        print(json.dumps({'status': 'awaiting_initial_platform_validation', 'submission_id': sid,
                          'tracked_slots': [int(row['ref']) for row in rows[:2]]}), flush=True)
        return 2
    meta, rule = legacy.competition(api), legacy.slot_rule(api)
    result = observe(api, legacy, rows, meta, rule)
    confirmed = [int(row['ref']) for row in rows[:2]] == [sid, DM2_ID]
    result.update(point='after_DM3_upload', release_submission_id=sid, archive_sha256=SHA,
                  requested_seats_confirmed=confirmed, departed_submission_id=PB2_ID if confirmed else None,
                  preupload_snapshot=receipt['preupload_snapshot'])
    path = save_snapshot(legacy, result)
    receipt.update(status='submission_reconciled' if confirmed else 'submission_seats_unconfirmed', submission_id=sid,
                   kaggle_status=status, snapshot_after=ref(path), latest_two_seats_confirmed=confirmed)
    legacy.write(RECEIPT, receipt)
    if confirmed and status == 'COMPLETE':
        completion = STAGE / 'TASK0_COMPLETE.json'
        if not completion.exists():
            legacy.write(completion, {'status': 'complete', 'verified_at': result['checked_at'],
                                     'submission_id': sid, 'submission_receipt': ref(RECEIPT),
                                     'before_snapshot': receipt['preupload_snapshot'], 'after_snapshot': ref(path),
                                     'active_submission_ids': [sid, DM2_ID], 'departed_submission_id': PB2_ID}, new=True)
        return 0
    return 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('before', 'submit', 'follow'))
    parser.add_argument('--before-snapshot', type=Path)
    parser.add_argument('--seconds', type=int, default=0)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location('dm2_kaggle_readonly', DM2 / 'kaggle_release.py')
    legacy = importlib.util.module_from_spec(spec)
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        spec.loader.exec_module(legacy)
        api = legacy.KaggleApi()
        api.authenticate()
    if args.operation == 'before':
        return before(api, legacy)
    if args.operation == 'submit':
        if not args.before_snapshot or args.before_snapshot.resolve().parent != DM3:
            raise ValueError('Bind the exact DM3 pre-upload snapshot')
        return submit(api, legacy, args.before_snapshot.resolve())
    return follow(api, legacy, min(600, max(0, args.seconds)))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as failure:
        print(json.dumps({'operation_failed': type(failure).__name__,
                          'http_status': getattr(getattr(failure, 'response', None), 'status_code', None)}), flush=True)
        sys.exit(1)
