"""Audit complete regular-size PF1 updates from a closed, local S4 archive."""
from collections import Counter
from datetime import datetime
from pathlib import Path
import json
import statistics
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import torch

from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pf1_background import verify_rollout


SOURCE = ROOT / 'runs/20261119T051802Z_pf1-train_S4_003_455d97'
CLOSED_POINTS = (4, 12, 20, 28, 35)
NORMAL_ROLLOUT = 8192


def need(condition, message):
    if not condition:
        raise ValueError(message)


def point(generation):
    folder = SOURCE / 'prediction-recovery' / f'{generation:06}'
    receipt = read_json(folder / 'LOCAL_FULL_ACK.json')
    path = folder / 'state.pt'
    descriptor = receipt['checkpoint_bundle']['descriptor']
    need(receipt['checkpoint_bundle']['generation'] == generation and
         receipt['all_model_Adam_RNG_pending_and_partial_bytes_verified'] is True and
         (ROOT / receipt['full_state']['path']).resolve() == path.resolve() and
         sha256(path) == receipt['full_state']['sha256'] == descriptor['checkpoint_sha256'],
         f'Historical generation {generation} does not match the full ACK')
    full = torch.load(path, map_location='cpu', weights_only=False)
    state = full['state']
    need(state['partial_PPO'] is None and not state['pending'] and
         state['cursor'] == descriptor['cursor'] and state['version'] == descriptor['epoch'] and
         state['effective_unique'] == descriptor['effective_unique'],
         f'Generation {generation} is not a complete update boundary')
    return {'generation': generation, 'at': receipt['at'], 'cursor': state['cursor'],
            'version': state['version'], 'effective_unique': state['effective_unique'],
            'optimizer_steps': state['optimizer_steps'], 'checkpoint': receipt['full_state'],
            'handle': receipt['handle'], 'updates': state['updates'], 'rollouts': state['rollouts_manifest']}


def inspect_update(archive, series_paths, left, right):
    update = right['updates'][-1]
    need(right['version'] == left['version'] + 1 and right['updates'][:-1] == left['updates'] and
         left['handle'] == right['handle'], 'Start and end do not bound the same original update')
    wanted = list(range(left['cursor'], right['cursor']))
    rollouts = right['rollouts'][left['cursor']:right['cursor']]
    need([row['series_id'] for row in rollouts] == wanted, 'Complete BO3 cursor or manifest differs')
    series = []
    for sid, row in zip(wanted, rollouts):
        raw = json.loads(archive.read(series_paths[sid]))
        need(raw['series_id'] == sid and raw['policy_version'] == left['version'] == row['policy_version'] and
             raw['learner_decisions'] == row['complete_decisions'] and raw['timing_diagnostics']['configuration']['bo'] == 3,
             f'BO3 {sid} does not match the native summary or original archive')
        verify_rollout(ROOT / row['canonical_path'], row)
        series.append(raw)
    identities = update['first_epoch_successful_unique_identities']
    count = sum(row['complete_decisions'] for row in rollouts)
    steps = [row for row in update['logs'] if not row['skipped_for_kl']]
    need(NORMAL_ROLLOUT <= count == update['input_complete_decisions'] == len(identities) == len(set(identities))
         == right['effective_unique'] - left['effective_unique'] and
         count - rollouts[-1]['complete_decisions'] < NORMAL_ROLLOUT and
         len(steps) == right['optimizer_steps'] - left['optimizer_steps'],
         'Historical update does not meet regular whole-BO3 and successful unique accounting')
    need(Counter(int(identity.split(':', 2)[1]) for identity in identities)
         == {row['series_id']: row['complete_decisions'] for row in rollouts},
         'Successful first-epoch identities do not cover every original BO3')
    elapsed = (datetime.fromisoformat(right['at']) - datetime.fromisoformat(left['at'])).total_seconds()
    sampling = sum(row['seconds'] for row in series)
    need(0 < sampling <= elapsed, 'Recorded sampling exceeds the archival wall interval')
    return {'start_generation': left['generation'], 'end_generation': right['generation'], 'version': right['version'],
            'series_first': wanted[0], 'series_last': wanted[-1], 'complete_BO3': len(wanted),
            'sampled_decisions': count, 'first_epoch_successful_unique': len(identities), 'positive_PPO_steps': len(steps),
            'natural_overshoot': count - NORMAL_ROLLOUT, 'ACK_to_ACK_wall_seconds': elapsed, 'BO3_sampling_wall_seconds': sampling,
            'remaining_wall_seconds_unattributed': elapsed - sampling,
            'native_maintenance_seconds_nonadditive': sum(row['timing_diagnostics']['maintenance_seconds'] for row in series),
            'learner_inference_seconds_nonadditive': sum(row['learner_inference_seconds'] for row in series),
            'original_rollout_bytes': sum(row['original_bytes'] for row in rollouts),
            'encoded_rollout_bytes': sum(row['encoded_bytes'] for row in rollouts),
            'end_checkpoint': right['checkpoint']}


def main(output):
    began = time.monotonic()
    need(not output.exists(), 'Historical baseline receipt already exists')
    points = [point(generation) for generation in CLOSED_POINTS]
    bundle = SOURCE / 'artifacts.zip'
    with zipfile.ZipFile(bundle) as archive:
        paths = [name for name in archive.namelist() if Path(name).name.startswith('series-')]
        series_paths = {int(Path(name).stem.split('-')[1]): name for name in paths}
        need(len(series_paths) == len(paths), 'Historical native summary names are not unique')
        windows = [inspect_update(archive, series_paths, left, right) for left, right in zip(points, points[1:])]
    terminal = read_json(SOURCE / 'remote-terminal.json')
    metrics = read_json(SOURCE / 'metrics.json')
    properties = terminal['properties']
    need(terminal['terminal'] and properties['Result'] == 'success' and properties['ExecMainStatus'] == '0'
         and not properties['ControlGroup'] and all(p['handle']['invocation_id'] == properties['InvocationID'] for p in points)
         and metrics['complete'] and metrics['full_actual_pending_CPU_GPU_parity']
         and metrics['all_complete_BO3_original_bytes_archived_online'], 'Original run did not complete verified S4 training')
    record = {'schema': 'PF1_historical_representative_single_GPU_baseline_v1', 'at': utcnow(),
              'source_run': SOURCE.name, 'archive': {'path': bundle.relative_to(ROOT).as_posix(), 'sha256': sha256(bundle)},
              'terminal_receipt': {'path': (SOURCE/'remote-terminal.json').relative_to(ROOT).as_posix(),
                                   'sha256': sha256(SOURCE/'remote-terminal.json')},
              'windows': windows, 'median_ACK_wall_seconds': statistics.median(x['ACK_to_ACK_wall_seconds'] for x in windows),
              'maximum_ACK_wall_seconds': max(x['ACK_to_ACK_wall_seconds'] for x in windows),
              'verified_original_ROLLOUT_bytes': sum(x['original_rollout_bytes'] for x in windows),
              'verified_BO3': sum(x['complete_BO3'] for x in windows),
              'verified_effective_first_epoch_unique': sum(x['first_epoch_successful_unique'] for x in windows),
              'new_GPU_device_seconds': 0, 'historical_same_run_windows_are_not_independent_trials': True,
              'historical_per_window_GPU_and_CPU_seconds_available': False, 'historical_per_window_full_archive_wall_available': False,
              'whole_training_speed_proved': False, 'new_scientific_credit': 0}
    record['local_audit_wall_seconds'] = time.monotonic() - began
    atomic_json(output, record)
    print(json.dumps({name: record[name] for name in ('verified_BO3', 'verified_effective_first_epoch_unique',
                                                          'median_ACK_wall_seconds', 'maximum_ACK_wall_seconds')}))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
