"""Collect exactly the frozen new A BO3 source cohort without opening its labels."""
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab import evaluate
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.server_workspace import inside, owned_root
from scripts.hs4_register import ref, verify
from scripts.hs4_response_fit import finalize


def main(case='HS4_pressure_source'):
    parameters = read_json(Path(sys.argv[1]))
    root = owned_root(parameters['project_root'], parameters['project_id'])
    job = inside(root, Path(parameters['job']))
    if (parameters['case'] != case or job != ROOT.parent or job.parent != root / 'jobs'
            or parameters['CPU_cores'] != 2 or os.environ.get('CUDA_VISIBLE_DEVICES') != ''):
        raise ValueError('Invalid owned fresh pressure-source route')
    cap = read_json(job / 'capacity-admission.json')
    if cap['forward_phase'] != 'HS4' or cap['forecast_growth_bytes'] != parameters['reserved_future_bytes']:
        raise ValueError('Fresh pressure-source capacity differs')
    output = inside(ROOT, ROOT/parameters['output'])
    output.mkdir(parents=True)
    schedule = read_json(verify(parameters['fresh_schedule']))
    total = schedule['source_BO3']
    matches = [{'candidate': schedule['A'], 'reference': row['policy'], 'cell_id': row['opponent_id'],
                'series_count': row['BO3'], 'family': row['family']} for row in schedule['opponents']]
    if len(matches) != 8 or any(item['series_count'] % 2 for item in matches) or sum(item['series_count'] for item in matches) != total:
        raise ValueError('Fresh source opponent and seat allocations differ')
    config = {'matchups': matches, 'series_count': total, 'policy_seed': schedule['policy_seed'], 'workers': 2,
              'save_all_replays': True, 'reference_process_isolation': True, 'PF1_stream_replay': True}
    identities = {}
    for start in range(0, total, 32):
        if time.time() >= parameters['work_deadline_unix'] - 480:
            raise TimeoutError('Fresh holdout source batch reached finishing reserve')
        for row in evaluate.run_rows(config, range(start, min(start + 32, total)), output):
            sid = row['series_id']
            if row['statuses'] != ['DONE', 'DONE'] or row['result'] == 'error' or row['policy_invalid_count'] or row['internal_random_fallback_count']:
                raise ValueError(f'Fresh source series {sid} failed official reliability checks')
            cell = evaluate.series_config(config, sid)
            if (row['candidate_seat'] != sid % 2 or row['cell_id'] != cell['cell_id'] or sid in identities
                    or row['names'][sid % 2] != schedule['A']['id'] or row['names'][1-sid % 2] != cell['reference']['id']):
                raise ValueError('Fresh source identity, policy, or seat mismatch')
            episode = output / f'episode-{sid:05d}.json.gz'
            identities[sid] = {'series_id': sid, 'candidate_seat': sid % 2, 'opponent_id': cell['cell_id'],
                               'family': cell['family'], 'replay': episode.relative_to(ROOT).as_posix()}
            append_series(output/'series.jsonl', row)
        atomic_json(job/'progress.json', {'at': utcnow(), 'stage': 'fresh_frozen_A_source_collection',
                    'complete_source_BO3': len(identities), 'source_BO3_target': total, 'formal_BO3': 0})
    atomic_json(output/'SOURCE_SLOTS.json', {'schedule': parameters['fresh_schedule'],
                'subjects': [identities[sid] for sid in range(total)], 'formal_evaluation_credit': 0,
                'all_episodes_verified_normal_complete': True})
    finalize(job, output, {'complete': True, 'source_BO3': len(identities), 'fresh_sources_only': True,
                           'formal_BO3': 0, 'schedule': parameters['fresh_schedule'],
                           'slot_manifest': ref(output/'SOURCE_SLOTS.json')})


if __name__ == '__main__':
    main()
