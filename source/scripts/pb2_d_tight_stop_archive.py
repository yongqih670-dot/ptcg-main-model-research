"""Reconcile the user-stopped tight-KO study without opening another match."""
from collections import Counter, defaultdict
import gzip
import json
import shutil
import time

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import ref, verify
from scripts.pb2_d_rule_scale_control import Ledger, alive
from scripts.pb2_d_tight_control import AUTONOMY, GIB, JOB_LOCK, LOCK, ROOT, STAGE, STUDY, book, load, publish
from scripts.pb2_d_tight_formal import rows_from
from scripts.pb2_d_tight_report import verify_effects


def file_snapshot(path):
    return {
        p.relative_to(path).as_posix(): (s.st_size, s.st_mtime_ns)
        for p in path.rglob('*') if p.is_file()
        for s in (p.stat(),)
    }


def verify_attempt(row):
    task = row['task']
    start = read_json(verify(row['start']))
    if start['case'] != {'task': task, 'attempt': row['attempt']} or start['series_id'] != row['series_id']:
        raise ValueError('Frozen attempt or native series number changed')
    for key in ('source', 'series', 'official_identity', 'committed_identity'):
        if row.get(key):
            verify(row[key])
    if row['status'] != 'accepted':
        return
    series = read_json(ROOT / row['series']['path'])
    identity = read_json(ROOT / row['official_identity']['path'])
    if (any(row[key] != value for key, value in identity.items())
            or series['statuses'] != ['DONE', 'DONE']
            or series['result'] != row['bo3_result']
            or series['rewards'] != identity['rewards']
            or int(series['result'] == 'win') != row['win_strict']):
        raise ValueError('Saved official identity and results disagree')


def write_index(path, records):
    if path.exists():
        with gzip.open(path, 'rt', encoding='utf8') as stream:
            if any(a != b for a, b in zip(map(json.loads, stream), records, strict=True)):
                raise ValueError('Immutable index and recovered attempts disagree')
        return
    tmp = path.with_suffix('.tmp')
    with gzip.open(tmp, 'wt', encoding='utf8', compresslevel=4) as stream:
        for row in records:
            stream.write(json.dumps(row, separators=(',', ':')) + '\n')
    tmp.replace(path)


def archive():
    opened = time.monotonic()
    with exclusive(LOCK):
        state = read_json(AUTONOMY / 'state.json')
        phase = state['forward_phases'][STAGE]
        if phase.get('stop_archive_status') == 'sealed':
            print(verify(phase['stop_archive']), flush=True)
            return
        if phase['status'] != 'archived' or phase.get('stop_archive_status') != 'reconciling':
            raise RuntimeError('Close the exact owned dispatcher and lease before reconciling')
        request = read_json(verify(phase['user_stop_request']))
        stop = read_json(verify(phase['process_stop_receipt']))
        lease = request['lease']

        def owner_idle():
            return (not JOB_LOCK.exists() and not state.get('active_job') and not state.get('active_run_id')
                    and not any(alive(p) for p in [lease, *request['verified_owned_tree'], *request['registered_lanes']]))

        if not owner_idle() or lease['run_id'] != stop['run_id']:
            raise RuntimeError('A research owner is still live or its identity changed')
        plan = load(phase, 'formal_plan')
        for item in plan['runtime']:
            verify(item)
        with gzip.open(verify(plan['fixed_schedule']), 'rt', encoding='utf8') as stream:
            schedule = json.load(stream)
        ledger = Ledger({'schedule': schedule, **read_json(verify(plan['excluded_all_older_whole_sources']))})
        stopped_folder = ROOT / 'runs' / lease['run_id']
        snapshot = file_snapshot(stopped_folder)
        run_receipts = []
        stopped_rows = []
        for run in phase['runs']:
            folder = ROOT / 'runs' / run['run_id']
            receipt = {'summary': run, 'registration': ref(folder / 'REGISTRATION.json')}
            verify(run['attempt'])
            if run['mode'] == 'formal':
                rows = rows_from(run, plan)
                for row in rows:
                    verify_attempt(row)
                ledger.add(rows)
                receipt['attempt_fates'] = dict(Counter(r['status'] for r in rows))
                if run['run_id'] == lease['run_id']:
                    stopped_rows = rows
                    recovered = folder / 'RECOVERED_ATTEMPTS.json'
                    run['recovered'] = ref(recovered)
                    with recovered.open(encoding='utf8') as stream:
                        if json.load(stream)['recovered'] != rows:
                            raise ValueError('Recovered attempt receipt differs from the exact lane census')
                    book(state, recovered)
            run_receipts.append(receipt)

        records = [r for _, attempts in sorted(ledger.attempts.items()) for _, r in sorted(attempts.items())]
        accepted = [r for _, r in sorted(ledger.done.items())]
        partial_accepted = sum(r['status'] == 'accepted' for r in stopped_rows)
        if len(accepted) != phase['complete_BO3'] + partial_accepted:
            raise ValueError('Previously accepted waves plus recovered final results no longer reconcile')
        raw_endpoints = sum(x.startswith(tuple(f'lane-{i:02d}/results/' for i in range(lease['workers'])))
                            and x.endswith('.json') for x in snapshot)
        if raw_endpoints != sum('series' in r for r in stopped_rows):
            raise ValueError('One or more fully committed outcomes from the stopped wave were not archived')
        after = file_snapshot(stopped_folder)
        after.pop('RECOVERED_ATTEMPTS.json', None)
        snapshot.pop('RECOVERED_ATTEMPTS.json', None)
        if after != snapshot or not owner_idle():
            raise RuntimeError('Raw source files or live process status changed after the stop')

        scope = verify_effects(accepted, plan)
        cells = defaultdict(Counter)
        arms = defaultdict(Counter)
        dispatched = {case['task']['id']
                      for run in phase['runs'] if run['mode'] == 'formal'
                      for cfg in (ROOT / 'runs' / run['run_id']).glob('lane-*/PARAMETERS.json')
                      for case in read_json(cfg)['assignments']}
        for t in schedule:
            key = (t['arm'], t['opponent'], t['seat'])
            i = t['id']
            row = ledger.done.get(i)
            seen = ledger.attempts.get(i)
            if row:
                fact = {'accepted': 1, row['bo3_result']: 1, 'first_eligible': int(bool(row['first_eligible_guard']))}
            elif seen:
                latest = seen[max(seen)]
                fate = latest['status']
                fact = {'started_without_accepted_result': 1, fate: 1}
                if latest.get('committed_identity'):
                    fact['native_done_without_required_score_receipt'] = 1
            else:
                fact = {'unstarted': 1, 'assigned_unstarted' if i in dispatched else 'never_dispatched': 1}
            cells[key].update(fact)
            arms[t['arm']].update(fact)

        if any(sum(a[k] for k in ('accepted', 'started_without_accepted_result', 'unstarted')) !=
               plan['n_per_arm_opponent_seat']*16 for a in arms.values()):
            raise ValueError('Accepted, interrupted and unstarted slots do not cover the fixed schedule')
        index = STUDY / 'USER_STOP_ATTEMPT_INDEX.jsonl.gz'
        write_index(index, records)
        book(state, index)
        state['budget_used']['cpu_job_wall_hours'] += (time.monotonic() - opened) / 3600
        report = STUDY / 'USER_STOP_ARCHIVE.json'
        if report.exists():
            raise FileExistsError('The user-stop archive has already been written')
        atomic_json(report, {
            'at': utcnow(), 'status': 'user_stopped_partial_archive',
            'reason': request['reason'], 'prespecified_confirmation_complete': False,
            'strength_claim': None, 'acceptance': dict(Counter(r['status'] for r in records)),
            'fixed_n': len(schedule), 'accepted': len(accepted), 'recovered_last_wave': partial_accepted,
            'arm_counts': {a: dict(c) for a, c in sorted(arms.items())},
            'opponent_seat_counts': [
                {'arm': a, 'opponent': o, 'physical_seat': s, **c} for (a, o, s), c in sorted(cells.items())
            ],
            'description': 'Counts only. The fixed scientific readout and strength confirmation do not apply after the user-directed early stop.',
            'proof_audit': scope, 'plan': phase['formal_plan'], 'fixed_schedule': plan['fixed_schedule'],
            'attempt_index': ref(index), 'run_receipts': run_receipts,
            'stop_request': phase['user_stop_request'], 'process_receipt': phase['process_stop_receipt'],
            'custody': {'raw_run_folders_preserved_in_place': True, 'stopped_raw_unchanged_after_exit': True,
                        'released_lease': True, 'owned_processes_remaining': 0, 'automatic_resume': False,
                        'free_GiB': shutil.disk_usage(ROOT).free/GIB},
            'analysis_code': ref(ROOT / 'scripts/pb2_d_tight_stop_archive.py'),
            'actual_cost': {k: v-phase['initial_budget'].get(k, 0) for k, v in state['budget_used'].items()
                            if isinstance(v, (int, float))},
        })
        book(state, report)
        phase.update(stop_archive=ref(report), stop_archive_status='sealed',
                     complete_BO3=len(accepted), accepted_arm_counts={a: c['accepted'] for a, c in arms.items()})
        phase['decision'] = phase['stop_archive']
        publish(state, phase, 'archived', 'User stop sealed. No automatic resume, additional matches or strength confirmation.')
        print({'report': phase['stop_archive'], 'accepted': len(accepted), 'recovered_last_wave': partial_accepted,
               'arms': dict(arms), 'processes_remaining': 0}, flush=True)


if __name__ == '__main__':
    archive()
