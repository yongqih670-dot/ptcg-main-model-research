"""Frozen500-source CPU test, admitted only after all four actual models seal."""
import os
os.environ['CUDA_VISIBLE_DEVICES'] = ''
os.environ['OMP_NUM_THREADS'] = '1'
os.environ['MKL_NUM_THREADS'] = '1'
from pathlib import Path
import argparse, gzip, hashlib, json, subprocess, sys, time
from collections import Counter
import numpy as np

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow


def checked(root, ref):
    path = (root/ref['path']).resolve()
    if not path.is_relative_to(root) or path.is_symlink() or sha256(path) != ref['sha256']:
        raise ValueError('Frozen original test/model evidence changed')
    return read_json(path)


def deadline():
    value = float(os.environ['PTCG_JOB_DEADLINE_UNIX'])
    if time.time() > value-45:
        raise TimeoutError('Original CPU test closing reserve')
    return value


def verify_models(root, config):
    state = read_json(root/'research/autonomy/state.json')
    ph = state['forward_phases']['PB1']
    if (not ph.get('offline_test_semantic_inspection_started')
            or config['PB1_four_fixed_models'] != ph.get('four_fixed_models_sealed')
            or any(not ph['arms'].get(role, {}).get('training_finished') for role in ['BC', 'C', 'D'])):
        raise ValueError('All original fixed endpoints must seal before any test source is opened')
    sealed = checked(root, config['PB1_four_fixed_models'])
    if set(sealed['models']) != {'parent', 'BC', 'C', 'D'}:
        raise ValueError('Exactly the four frozen models are required')
    if config.get('PB1_frozen_test_models') != sealed['models']:
        raise ValueError('Actual snapshotted model assets differ from their original seal')
    from scripts.pb1_evaluate import verify_policy
    feature_signatures = []
    for spec in sealed['models'].values():
        verify_policy(spec)  # Uses the actual complete executed source snapshot.
        feature_signatures.append({p: h for p, h in spec['files'].items() if p.startswith(('ptcg/', 'data/'))})
    if not feature_signatures[0] or any(x != feature_signatures[0] for x in feature_signatures):
        raise ValueError('Teacher encoding must be identical across all four actual models')
    return ph, sealed['models']


def teacher_category(name, split):
    from ptcg_lab.pb1_data_contract import observed_name_aliases
    if not name or name == 'UNKNOWN':
        return 'unknown_name'
    aliases = set(observed_name_aliases(name))
    roles = {row['role'] for row in split['all_observed_alias_components'].values()
             if aliases.intersection(alias for n in row['names'] for alias in observed_name_aliases(n))}
    if 'train' in roles:
        return 'observed_training_name_component'
    if 'validation' in roles:
        return 'observed_validation_name_component'
    return 'no_observed_training_or_validation_name_link'


def acquire(root, config, output, ph, models, protocol):
    """Download only the original IDs, retain every missing/invalid/overlap case."""
    from ptcg_lab.pb1_data_contract import test_reservation, deck_digest
    from ptcg_lab.pb1_replays import extract_public_episode, trajectory_digest
    from ptcg_lab.pb1_supervision import class_key_encoder
    from ptcg_lab.pb1_bc_data import compile_game, write_lossless_game
    from ptcg_lab.token_features import TokenFeatures
    reservation = checked(root, ph['offline_test_reservation'])
    test_reservation(root, ph['offline_test_reservation'])
    episodes = reservation['episodes']
    if len(episodes) != 500:
        raise ValueError('No source replacement or test sample extension')
    split = checked(root, ph['supervision_split'])
    allowed = set(split['main_supervision_deck_sha256'])
    if len(allowed) != 8:
        raise ValueError('The same original eight main teacher lists are required')
    previous = checked(root, split['audit_series'])
    old_raw = {r['source_raw_sha256'] for r in previous['series']}
    old_trajectories = {r['visible_BO3_trajectory_sha256'] for r in previous['series']}
    policy = read_json(root/'research/autonomy/policy.json')
    state = read_json(root/'research/autonomy/state.json')
    remaining = int((policy['budget']['raw_replay_download_gib_max']-state['budget_used']['raw_replay_download_gib'])*2**30)
    download = {'episodes': episodes, 'connections': 1, 'attempts_per_file_max': 3,
        'minimum_request_interval_seconds': 3,
        'raw_download_charge_limit_bytes': min(remaining, 3*sum(int(x['size_bytes']) for x in episodes))}
    dp = output/'test-download-config.json'
    atomic_json(dp, download)
    env = dict(os.environ, PTCG_PB1_PROJECT_ROOT=str(root), PTCG_PB1_DEADLINE=str(deadline()))
    # Reuse the already accepted official transport, exact lengths, gzip and
    # per-attempt conservative byte accounting. Never edit the old4000 manifest.
    with (output/'download-stdout.log').open('wb') as out, (output/'download-stderr.log').open('wb') as err:
        child = subprocess.run([r'C:\Anaconda\python.exe', '-B', str(SOURCE/'scripts/pb1_download.py'),
            '--config', str(dp), '--output', str(output)], cwd=SOURCE, env=env,
            stdout=out, stderr=err, timeout=max(1, deadline()-time.time()-60))
    ledger = read_json(output/'download-accounting.json')
    downloaded = {str(row['episode_id']): row for row in ledger['complete_files']}
    if not set(downloaded).issubset({str(row['episode_id']) for row in episodes}):
        raise ValueError('A nonreserved source entered the test')
    features = TokenFeatures(SOURCE/models['parent']['path'])
    instrumented = class_key_encoder(features.encode)
    outcomes, groups, seen = [], [], set()
    for number, entry in enumerate(episodes):
        deadline()
        eid = str(entry['episode_id'])
        outcome = {'episode_id': eid, 'date': entry['date']}
        if eid not in downloaded:
            outcomes.append({**outcome, 'status': 'not_downloaded', 'no_replacement': True})
            continue
        receipt = downloaded[eid]
        try:
            path = root/receipt['path']
            if sha256(path) != receipt['compressed_sha256']:
                raise ValueError('Compressed source differs from original receipt')
            raw = gzip.decompress(path.read_bytes())
            if len(raw) != receipt['raw_bytes'] or hashlib.sha256(raw).hexdigest() != receipt['raw_sha256']:
                raise ValueError('Original source cannot be losslessly restored')
            opened = output/'FIRST_RESERVED_SOURCE_OPENED.json'
            if not opened.exists():
                atomic_json(opened, {'at': utcnow(), 'episode_id': eid,
                    'all_four_models_previously_sealed': config['PB1_four_fixed_models'],
                    'all_subsequent_model_updates_forbidden': True})
            episode = json.loads(raw)
            if str(episode['info']['EpisodeId']) != eid:
                raise ValueError('Requested official episode identity differs')
            records, summary = extract_public_episode(episode, 'PB1-test/'+eid)
            digest = trajectory_digest(records)
            if receipt['raw_sha256'] in old_raw or digest in old_trajectories or digest in seen:
                outcomes.append({**outcome, 'status': 'duplicate_or_development_overlap', 'trajectory_sha256': digest})
                continue
            seen.add(digest)
            actor = output/'actor-audit'/f'{eid}.jsonl.gz'
            actor.parent.mkdir(exist_ok=True)
            with gzip.open(actor, 'wt', encoding='utf-8', compresslevel=3) as stream:
                for record in records:
                    stream.write(json.dumps(record, ensure_ascii=False, separators=(',', ':'))+'\n')
            eligible = {int(seat) for seat, deck in summary['own_decks'].items() if deck_digest(deck) in allowed}
            games = {}
            for record in records:
                if record['seat'] in eligible:
                    games.setdefault((record['seat'], record['round']), []).append(record)
            compiled, forced_games = [], 0
            for (seat, game), rows in sorted(games.items()):
                arrays, metadata = compile_game(rows, features, instrumented)
                if arrays is None:
                    forced_games += 1
                    continue
                teachers = episode.get('info', {}).get('Agents', [])
                name = teachers[seat].get('Name', 'UNKNOWN') if seat < len(teachers) else 'UNKNOWN'
                metadata.update(teacher_name_proxy=name, teacher_component_report_category=teacher_category(name, split),
                    partition='test_only_never_training', source_episode_id=eid)
                target = output/'games'/f'{eid}-s{seat}-g{game}.npz'
                rr = write_lossless_game(target, arrays, metadata)
                rr['path'] = target.relative_to(root).as_posix()
                compiled.append({'arrays': rr, 'metadata': metadata})
            status = 'eligible' if compiled else 'no_eligible_nonforced_games'
            group = {**outcome, 'status': status, 'visible_BO3_trajectory_sha256': digest,
                'actor_audit': {'path': actor.relative_to(root).as_posix(), 'sha256': sha256(actor)},
                'source_receipt': receipt, 'eligible_seats': sorted(eligible), 'wholly_forced_eligible_games': forced_games,
                'games': compiled}
            groups.append(group)
            outcomes.append({**outcome, 'status': status, 'eligible_seats': sorted(eligible),
                'complete_actor_games': len(compiled), 'nonforced_decisions': sum(g['metadata']['nonforced'] for g in compiled)})
        except (ValueError, KeyError, AssertionError, TypeError) as exc:
            outcomes.append({**outcome, 'status': 'incompatible_source_or_actor_mapping',
                'error': type(exc).__name__+': '+str(exc)[:300], 'all_original_and_partial_artifacts_retained': True})
        atomic_json(output/'progress.json', {'at': utcnow(), 'processed_reserved_sources': number+1,
            'requested': 500, 'eligible_complete_BO3': sum(bool(g['games']) for g in groups)})
    if len(outcomes) != 500:
        raise ValueError('Every original reserved source needs an explicit outcome')
    index = output/'offline-test-index.json'
    atomic_json(index, {'schema': 'PB1_fixed_offline_test_only_v1', 'at': utcnow(),
        'reservation': ph['offline_test_reservation'], 'four_fixed_models': config['PB1_four_fixed_models'],
        'allowed_exact_decks': sorted(allowed), 'all500_source_outcomes': outcomes, 'groups': groups,
        'all_original_artifacts_retained': True, 'no_replacement_or_training_admission': True})
    return {'at': utcnow(), 'complete': True, 'audit_of_fixed_source_cohort_finished': True,
        'all500_sources_downloaded': len(downloaded) == 500, 'download_exit_code': child.returncode,
        'source_outcomes': dict(Counter(row['status'] for row in outcomes)),
        'eligible_complete_BO3': sum(bool(g['games']) for g in groups),
        'complete_actor_games': sum(len(g['games']) for g in groups),
        'nonforced_decisions': sum(x['metadata']['nonforced'] for g in groups for x in g['games']),
        'test_index': {'path': index.relative_to(root).as_posix(), 'sha256': sha256(index)},
        'model_or_optimizer_steps': 0, 'scientific_PPO_credit': 0,
        'raw_bytes_charged': ledger['raw_bytes_charged'], 'missing_invalid_and_overlapping_sources_not_replaced': True}


def ratio_summary(counts):
    n = counts.get('nonforced_decisions', 0)
    k = counts.get('conditional_steps', 0)
    return {'counts': dict(counts), 'joint_action_NLL': counts.get('joint_NLL_sum', 0)/n if n else None,
        'joint_class_accuracy': counts.get('joint_action_correct', 0)/n if n else None,
        'conditional_class_accuracy': counts.get('conditional_correct', 0)/k if k else None}


def paired_teacher_interval(rows, seed):
    """Resample whole fixed-source BO3s, preserving every eligible seat/game."""
    if not rows:
        return None
    a = np.asarray([[r[role]['joint_NLL_sum'], r[role]['nonforced_decisions'],
                    r[role]['joint_action_correct']] for r in rows for role in ['D', 'C']], dtype=np.float64).reshape(len(rows), 2, 3)
    if np.any(a[:, 0, 1] != a[:, 1, 1]) or np.any(a[:, :, 1] <= 0):
        raise ValueError('All four models must evaluate exactly the same eligible source decisions')
    rng = np.random.default_rng(seed)
    nll, accuracy = [], []
    for _ in range(20):
        sample = a[rng.integers(0, len(a), size=(1000, len(a)))].sum(axis=1)
        nll.extend((sample[:, 0, 0]/sample[:, 0, 1]-sample[:, 1, 0]/sample[:, 1, 1]).tolist())
        accuracy.extend((sample[:, 0, 2]/sample[:, 0, 1]-sample[:, 1, 2]/sample[:, 1, 1]).tolist())
    return {'D_minus_C_joint_NLL_95CI': np.quantile(nll, [.025, .975]).tolist(),
        'D_minus_C_joint_class_accuracy_95CI': np.quantile(accuracy, [.025, .975]).tolist(),
        'whole_BO3_replicates': 20000, 'same_fixed_teacher_sources_paired': True,
        'environment_pairing_or_strength_claim': False, 'descriptive_only': True}


def teacher(root, config, output, ph, models, protocol):
    import torch
    from ptcg_lab.tr17_rl_core import load_full_actor
    from ptcg_lab.pb1_bc_data import load_teacher_game
    from ptcg_lab.pb1_bc_objective import teacher_metrics
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    if torch.cuda.is_initialized():
        raise ValueError('Independent offline test must never initialize CUDA')
    index = checked(root, config['PB1_offline_test_index'])
    if (index['four_fixed_models'] != config['PB1_four_fixed_models']
            or index['reservation'] != ph['offline_test_reservation'] or len(index['all500_source_outcomes']) != 500):
        raise ValueError('Exact original500 test cohort and model seal required')
    groups = [g for g in index['groups'] if g['games']]
    if not groups:
        raise ValueError('No semantically compatible eligible teacher BO3s; report the original audit')
    results = {g['episode_id']: {} for g in groups}
    categories = {}
    for role in ['parent', 'BC', 'C', 'D']:
        spec = models[role]
        model, features, _ = load_full_actor(SOURCE/spec['path'], spec['model_sha256'], 'cpu',
            reset_value=False, model_extensions=spec['model_extensions'])
        for group in groups:
            counts, per_category = Counter(), {}
            for game in group['games']:
                deadline()
                arrays, metadata = game['arrays'], game['metadata']
                decisions = load_teacher_game(root/arrays['path'], metadata, learner_revision=0,
                    expected_sha256=arrays['sha256'], expected_logical_sha256=arrays['logical_array_sha256'])
                metrics = teacher_metrics(model, [decisions], features.b.STOP, safe_point=deadline)
                counts.update(metrics['counts'])
                per_category.setdefault(metadata['teacher_component_report_category'], Counter()).update(metrics['counts'])
            results[group['episode_id']][role] = dict(counts)
            for category, value in per_category.items():
                categories.setdefault(category, {}).setdefault(group['episode_id'], {})[role] = dict(value)
            atomic_json(output/'teacher-per-BO3.json', results)
            atomic_json(output/'progress.json', {'at': utcnow(), 'role': role,
                'complete_BO3_for_current_role': sum(role in r for r in results.values()), 'target_BO3': len(groups)})
        if any(parameter.grad is not None for parameter in model.parameters()):
            raise ValueError('Offline teacher inference created a parameter gradient')
        del model
    seed = protocol['evaluation_cases']['offline_test_teacher']['bootstrap_seed']
    if protocol['evaluation_cases']['offline_test_teacher']['whole_BO3_bootstrap_replicates'] != 20000:
        raise ValueError('Original fixed bootstrap count changed')
    summaries = {}
    for category, rows in [('all_eligible', results), *sorted(categories.items())]:
        totals = {role: Counter() for role in models}
        for row in rows.values():
            if set(row) != set(models):
                raise ValueError('A teacher stratum lacks an actual model result')
            for role, counts in row.items():
                totals[role].update(counts)
        summaries[category] = {'complete_BO3_clusters': len(rows),
            'policies': {role: ratio_summary(value) for role, value in totals.items()},
            'D_C_descriptive_cluster_interval': paired_teacher_interval(list(rows.values()), seed)}
    verify_models(root, config)
    return {'at': utcnow(), 'complete': True, 'original_reserved_IDs': 500,
        'eligible_complete_BO3': len(groups), 'all500_source_outcomes': index['all500_source_outcomes'],
        'summaries': summaries, 'teacher_forcing_is_not_strength': True,
        'name_components_are_observed_proxies_not_certified_human_or_unseen_policy_identity': True,
        'test_dates_straddle_training_no_pure_forward_time_claim': True,
        'whole_BO3_and_both_seats_remain_in_same_bootstrap_draw': True,
        'model_or_optimizer_steps': 0, 'scientific_PPO_credit': 0, 'CUDA_initialized': False,
        'model_selection_promotion_or_further_training': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    config = read_json(args.config)
    root = Path(config['project_path']).resolve()
    if os.environ.get('PTCG_JOB_RUN_ID') != args.output.name:
        raise ValueError('The original finite evaluation controller is required')
    deadline()
    from ptcg_lab.pb1_scope import validate
    validate(root, config)
    ph, models = verify_models(root, config)
    protocol = checked(root, ph['main_science_protocol'])
    case = config['PB1_evaluation_case']
    if case == 'offline_test_acquire_audit':
        result = acquire(root, config, args.output, ph, models, protocol)
    elif case == 'offline_test_teacher':
        result = teacher(root, config, args.output, ph, models, protocol)
    else:
        raise ValueError('Only the two original frozen CPU test cases are admitted')
    result.update(evaluation_case=case, four_fixed_models=config['PB1_four_fixed_models'])
    atomic_json(args.output/'metrics.json', result)
    print(json.dumps({k: v for k, v in result.items() if k not in ['summaries', 'all500_source_outcomes']}))


if __name__ == '__main__':
    main()
