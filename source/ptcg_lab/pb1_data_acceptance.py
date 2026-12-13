"""Finite PB1 CPU difference cases; all numerical GPU gates remain separate."""
from copy import deepcopy
from pathlib import Path
import os
import time
from .io import atomic_json, append_series, read_json, sha256, utcnow


def run(config, output):
    output = Path(output).resolve()
    root = Path(config['project_path']).resolve()
    if (config.get('forward_phase') != 'PB1' or config.get('engineering_only') is not True
            or os.environ.get('PTCG_JOB_RUN_ID') != output.name):
        raise ValueError('PB1 CPU differences require the registered controlled engineering job')
    deadline = float(os.environ['PTCG_JOB_DEADLINE_UNIX'])
    executed_root = Path(__file__).resolve().parents[1]
    for ref in config['input_files']:
        path = (root / ref['path']).resolve()
        if not path.is_relative_to(root) or path.is_symlink() or sha256(path) != ref['sha256']:
            raise ValueError('CPU difference input changed')
        if ref['path'].startswith('agents/') and sha256(executed_root / ref['path']) != ref['sha256']:
            raise ValueError('Executed native policy/deck snapshot differs from the frozen original')
    case = config['PB1_CPU_case']
    if case == 'native_deck_probe':
        import torch
        torch.set_num_threads(1)
        from .evaluate import run_rows, summarize
        count = config['series_count']
        if (config['workers'] != 1 or not 0 < count <= 60 or count % 2
                or any(c['series_count'] % 2 for c in config['matchups'])
                or not config['stop_on_internal_fallback']):
            raise ValueError('Development probes require a small frozen seat-balanced complete-BO3 panel')
        rows = []
        for row in run_rows(config, list(range(count)), output):
            append_series(output / 'series.jsonl', row)
            rows.append(row)
            atomic_json(output / 'progress.json', {'at': utcnow(), 'completed_series': len(rows), 'target_series': count})
            if row['result'] == 'error' or row['policy_invalid_count'] or row['internal_random_fallback_count']:
                atomic_json(output / 'metrics.json', {**summarize(rows), 'complete': False})
                raise ValueError('Native policy/deck failed; preserve its original series and diagnose')
            if time.time() > deadline - 60:
                raise TimeoutError('Native development probe closing reserve reached')
        result = {**summarize(rows), 'complete': len(rows) == count,
                  'scope': 'bounded native development compatibility/throughput probe, not independent strength evidence',
                  'input_policy_and_exact_deck_files_verified': True,
                  'test_replays_opened': False, 'optimizer_steps_executed': 0, 'scientific_decision_credit': 0}
    elif case == 'compiled_inputs':
        from .pb1_dataset import assemble
        from .pb1_bc_data import load_teacher_game, validate_arrays
        import numpy as np
        refs = config['compiled_shards']
        index, source_map = assemble(root, config['frozen_supervision_manifest'], refs)
        checked, decisions, conditional = 0, 0, 0
        example = None
        for ref in refs:
            folder = (root / ref['path']).parent
            for game in read_json(root / ref['path'])['games']:
                arrays, meta = game['arrays'], game['metadata']
                path = folder / arrays['path']
                sequence = load_teacher_game(path, meta, learner_revision=0,
                    expected_sha256=arrays['sha256'], expected_logical_sha256=arrays['logical_array_sha256'])
                if (len(sequence) != meta['nonforced'] or not sequence[0]['sequence_start']
                        or not sequence[-1]['terminal'] or any(d['sequence_start'] for d in sequence[1:])
                        or any(d['sequence_index'] != i for i, d in enumerate(sequence))):
                    raise ValueError('Full actor-game recurrent sequence clock differs')
                checked += 1
                decisions += len(sequence)
                conditional += sum(len(d['steps']) for d in sequence)
                if example is None:
                    with np.load(path, allow_pickle=False) as loaded:
                        example = ({key: loaded[key] for key in loaded.files}, meta)
                if time.time() > deadline - 60:
                    raise TimeoutError('Compiled-input acceptance closing reserve reached')
        arrays, meta = example
        rejected = []
        def reject(label, values, metadata):
            try:
                validate_arrays(values, metadata)
            except ValueError:
                rejected.append(label)
            else:
                raise AssertionError('Boundary mutation was accepted: ' + label)
        changed = deepcopy(arrays)
        changed['X'][0, meta['feature_layout']['oracle'][0]] = 1
        reject('hidden_oracle_identity', changed, meta)
        changed = deepcopy(arrays)
        changed['mapping'][0, 0] = -2
        reject('missing_raw_legal_support', changed, meta)
        changed = deepcopy(arrays)
        changed['decision_step_offsets'][-1] -= 1
        reject('truncated_joint_sequence', changed, meta)
        changed = deepcopy(meta)
        changed['full_game_BPTT_required'] = False
        reject('flattened_game_memory', arrays, changed)
        result = {'at': utcnow(), 'complete': True, 'complete_actor_games_verified': checked,
            'nonforced_decisions_verified': decisions, 'conditional_steps_verified': conditional,
            'source_manifest': config['frozen_supervision_manifest'], 'contract': index['contract'],
            'complete_BO3': len(index['train_groups'])+len(index['validation_groups']),
            'lossless_files_verified': len(source_map), 'boundary_mutations_rejected': rejected,
            'full_source_hash_ID_and_trajectory_binding_verified': True,
            'actor_only_supervision_and_complete_game_full_BPTT_data_verified': True,
            'real_GPU_and_gradient_acceptance_still_required': True,
            'test_replays_opened': False, 'optimizer_steps_executed': 0, 'scientific_decision_credit': 0}
    else:
        raise ValueError('Unregistered CPU data/native difference case')
    # Recheck every frozen original after the case as well as before it.
    for ref in config['input_files']:
        if sha256(root / ref['path']) != ref['sha256']:
            raise ValueError('CPU case changed a frozen input')
    atomic_json(output / 'metrics.json', result)
    return result
