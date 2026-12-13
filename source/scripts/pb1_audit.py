"""Full BO3 data audit and descriptive deck evidence, before learning."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
import numpy as np

ROOT = Path(os.environ.get('PTCG_PB1_PROJECT_ROOT', Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pb1_replays import extract_public_episode, poison_excluded_fields, trajectory_digest, source_episode_id
from ptcg_lab.token_features import forced_selection, TokenFeatures, conditional_targets
from ptcg_lab.pb1_supervision import class_key_encoder, canonical_teacher_decision


def interval(successes, n):
    if not n:
        return None
    z = 1.959963984540054
    p = successes / n
    center = (p + z*z/(2*n)) / (1 + z*z/n)
    half = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / (1 + z*z/n)
    return [max(0, center-half), min(1, center+half)]


def archetype(pokemon):
    names = set(pokemon)
    for cue, label in [('Dragapult ex', 'Dragapult'), ('Alakazam', 'Alakazam'), ('Slowking', 'Slowking'), ('Hydrapple ex', 'Hydrapple-Ogerpon'), ('Dhelmise', 'Dhelmise-Banette'), ('Mega Excadrill ex', 'Metagross-MegaExcadrill'), ('Mega Kangaskhan ex', 'Kangaskhan-Crustle'), ('Archaludon ex', 'Archaludon'), ('Lucario ex', 'Lucario'), ('Mega Lucario ex', 'Lucario'), ('Starmie ex', 'Starmie')]:
        if cue in names:
            return label
    if 'Dipplin' in names and 'Thwackey' in names:
        return 'FestivalLead'
    utility = {'Meowth ex', 'Fezandipiti ex', 'Squawkabilly ex', 'Mew ex', 'Rotom V', 'Budew'}
    core = sorted(((n, c) for n, c in pokemon.items() if n not in utility), key=lambda x: (-x[1], x[0]))
    return 'Other:' + '+'.join(n for n, _ in core[:2])


def cluster_score_ci(clusters):
    # Whole BO3 resampling keeps mirror seats together. This is a descriptive
    # source-sample interval, not proof of ladder strength or a final gate.
    values = np.asarray(list(clusters.values()), dtype=np.float64)
    if not len(values):
        return None
    rng = np.random.default_rng(20261109)
    samples = []
    for _ in range(20):
        indices = rng.integers(0, len(values), size=(1000, len(values)))
        draw = values[indices].sum(axis=1)
        samples.append(draw[:, 0] / draw[:, 1])
    return np.quantile(np.concatenate(samples), [.025, .975]).tolist()


def public_identities(config):
    identities = {}
    for rel in config.get('public_submission_metadata', []):
        document = read_json(ROOT / rel)
        for result in document['results']:
            for episodes in result['episodes_by_submission'].values():
                for episode in episodes:
                    key = str(episode['id'])
                    if key in identities and identities[key] != episode:
                        raise ValueError('Public episode metadata disagreement')
                    identities[key] = episode
    return identities


def verified_identity(episode, names, rewards):
    if not episode:
        return {}, {}, False
    if episode['state'] != 'COMPLETED' or episode['type'] != 'EPISODE_TYPE_PUBLIC':
        return {}, {}, True
    submissions, teams = {}, {}
    for agent in episode['agents']:
        seat = agent.get('index', 0)
        if seat not in (0, 1) or agent.get('teamName') != names[seat] or agent.get('reward', 0) != rewards[seat] or seat in submissions:
            return {}, {}, True
        submissions[str(seat)] = agent['submissionId']
        if agent.get('teamId') is not None:
            teams[str(seat)] = agent['teamId']
    return (submissions, teams, False) if len(submissions) == 2 else ({}, {}, True)


def merge_audits(output, config):
    """Merge disjoint source shards; resample complete BO3 again for all CIs."""
    series, details, input_receipts, encoder_counts = [], {}, [], Counter()
    invalid = []
    classified = {}
    for ref in config.get('known_incomplete_sources', []):
        path = ROOT / ref['path']
        if sha256(path) != ref['sha256']:
            raise ValueError('Immutable incomplete-source classification changed')
        quality = read_json(path)
        folder = ROOT / 'runs' / quality['audit_run']
        if (not quality['complete'] or quality['model_or_optimizer_steps'] != 0
                or not quality['all_raw_sources_and_fees_retained']
                or quality['audit_metrics_sha256'] != sha256(folder / 'metrics.json')
                or quality['audit_series_sha256'] != sha256(folder / 'audit-series.json')):
            raise ValueError('Incomplete-source classification is not bound to its original audit')
        for row in quality['invalid_sources']:
            if (row['episode_id'] in classified or row['normal_complete_BO3']
                    or row['classification'] != 'abnormal_terminal_status_in_official_source'
                    or row['top_statuses'] == ['DONE', 'DONE']
                    or row['original_audit_error']['detail'] != 'Require normally completed full series'
                    or not row['no_partial_rounds_or_winner_only_records_used_for_BC']):
                raise ValueError('Only explicitly classified abnormal terminal sources can be excluded from BC')
            classified[row['episode_id']] = row
    decision_counts, nonforced_counts = Counter(), Counter()
    for rel in config['merge_audit_runs']:
        folder = ROOT / rel
        metrics = read_json(folder / 'metrics.json')
        audit = read_json(folder / 'audit-series.json')
        if not metrics['complete'] or metrics['invalid_BO3'] != len(audit['invalid']):
            raise ValueError('Incomplete/invalid shard cannot silently disappear')
        for error in audit['invalid']:
            if error['episode_id'] not in classified or classified[error['episode_id']]['original_audit_error'] != error:
                raise ValueError('Unclassified parser/semantic failures cannot disappear from the frozen corpus')
        invalid.extend(audit['invalid'])
        series.extend(audit['series'])
        for row in read_json(folder / 'deck-descriptive-evidence.json')['decks']:
            key = row['deck_sha256']
            if key in details and details[key]['ids'] != row['ids']:
                raise ValueError('Exact deck identity disagreement')
            details[key] = row
        if (folder / 'inherited-encoder-compatibility.json').exists():
            encoder_counts.update(read_json(folder / 'inherited-encoder-compatibility.json')['counts'])
        input_receipts.append({'path': rel, 'metrics_sha256': sha256(folder / 'metrics.json'), 'series_sha256': sha256(folder / 'audit-series.json'), 'deck_evidence_sha256': sha256(folder / 'deck-descriptive-evidence.json')})
    manifest = read_json(ROOT / config['frozen_corpus']['path'])
    if sha256(ROOT / config['frozen_corpus']['path']) != config['frozen_corpus']['sha256']:
        raise ValueError('Frozen corpus manifest changed')
    wanted = {str(r['episode_id']) for r in manifest['episodes']}
    source_rows = {str(r['episode_id']): r for r in manifest['episodes']}
    all_ids = [r['episode_id'] for r in series + invalid]
    if (len(set(all_ids)) != len(all_ids) or set(all_ids) != wanted
            or {r['episode_id'] for r in invalid} != set(classified)):
        raise ValueError('Whole-BO3 audit shards overlap or omit fixed sources')
    sources = {}
    for ref in config['source_download_receipts']:
        if sha256(ROOT / ref['path']) != ref['sha256']:
            raise ValueError('Original immutable download receipt changed')
        for row in read_json(ROOT / ref['path'])['complete_files']:
            key = str(row['episode_id'])
            if key not in wanted:
                continue
            if key in sources and any(row[name] != sources[key][name] for name in ('raw_sha256', 'raw_bytes', 'compressed_sha256')):
                raise ValueError('Original complete-source download receipts conflict')
            sources[key] = row
    if set(sources) != wanted:
        raise ValueError('The whole frozen source corpus lacks original lossless download receipts')
    bindings = []
    valid_by_id = {r['episode_id']: r for r in series}
    for eid in sorted(wanted):
        row = sources[eid]
        path = ROOT / row['path']
        original = valid_by_id[eid]['source_raw_sha256'] if eid in valid_by_id else classified[eid]['source']['raw_sha256']
        if (not row['lossless_restoration_verified'] or row['raw_sha256'] != original
                or sha256(path) != row['compressed_sha256']):
            raise ValueError('Original source hash/custody differs from its accepted actor audit')
        observed = source_episode_id(path)
        if str(observed) != eid:
            raise ValueError('Source internal EpisodeId differs from the requested official manifest ID')
        if eid in valid_by_id:
            valid_by_id[eid]['source_episode_identity_verified'] = True
        else:
            quality_source = classified[eid]['source']
            if any(row[k] != quality_source[k] for k in ('raw_sha256', 'raw_bytes', 'compressed_sha256')):
                raise ValueError('Classified incomplete source is not the original downloaded object')
        bindings.append({'episode_id': eid, 'source_internal_EpisodeId': observed,
                         'raw_sha256': row['raw_sha256'], 'compressed_sha256': row['compressed_sha256']})
    source_count = len(wanted)
    unique, duplicates, trajectories = [], [], {}
    for record in sorted(series, key=lambda r: r['episode_id']):
        if time.time() > float(os.environ['PTCG_PB1_DEADLINE']) - 30:
            raise TimeoutError('Whole-trajectory merge closing reserve')
        path = ROOT / record['actor_audit_path']
        if sha256(path) != record['actor_audit_sha256']:
            raise ValueError('Actor-only complete BO3 changed after shard audit')
        if 'visible_BO3_trajectory_sha256' not in record:
            with gzip.open(path, 'rt', encoding='utf-8') as stream:
                actors = [json.loads(line) for line in stream]
            record['visible_BO3_trajectory_sha256'] = trajectory_digest(actors)
            record['seat_actor_decisions'] = {str(seat): sum(r['seat'] == seat for r in actors) for seat in (0, 1)}
            record['seat_nonforced_decisions'] = {str(seat): sum(r['seat'] == seat and not forced_selection(r['observation']['select']) for r in actors) for seat in (0, 1)}
        digest = record['visible_BO3_trajectory_sha256']
        if digest in trajectories:
            original = trajectories[digest]
            if record['deck_hashes'] != original['deck_hashes'] or record['terminal_rewards_descriptive_only'] != original['terminal_rewards_descriptive_only']:
                raise ValueError('Identical visible BO3 has inconsistent deck/result metadata')
            duplicates.append({'duplicate': record['episode_id'], 'canonical_episode_id': original['episode_id'], 'trajectory_sha256': digest, 'source_actor_audit_retained': record['actor_audit_path']})
            continue
        trajectories[digest] = record
        unique.append(record)
        for seat in (0, 1):
            key = record['deck_hashes'][str(seat)]
            decision_counts[key] += record['seat_actor_decisions'][str(seat)]
            nonforced_counts[key] += record['seat_nonforced_decisions'][str(seat)]
    series = unique
    identities = public_identities(config)
    for record in series:
        if record['episode_id'] in identities:
            submissions, teams, conflict = verified_identity(identities[record['episode_id']], record['teacher_name_proxies'], record['terminal_rewards_descriptive_only'])
            if record['verified_submission_ids'] and record['verified_submission_ids'] != submissions:
                raise ValueError('New metadata conflicts with an accepted exact teacher identity')
            record.update(verified_submission_ids=submissions, verified_team_ids=teams, public_identity_conflict=conflict)
    stats = defaultdict(lambda: {'n': 0, 'wins': 0, 'draws': 0, 'losses': 0, 'mirror': 0, 'nonmirror': Counter(), 'teachers': set(), 'names': set(), 'dates': Counter(), 'seat_results': defaultdict(Counter), 'date_results': defaultdict(Counter), 'matrix': defaultdict(Counter), 'clusters': {}})
    arch_stats, arch_clusters = defaultdict(Counter), defaultdict(dict)
    for record in series:
        source = source_rows[record['episode_id']]
        record['published_source_date'] = record['date']
        record['episode_create_time'] = source['create_time']
        record['episode_create_date'] = source['create_time'][:10]
        rewards = record['terminal_rewards_descriptive_only']
        for seat in (0, 1):
            key = record['deck_hashes'][str(seat)]
            other = record['deck_hashes'][str(1-seat)]
            result = 'wins' if rewards[seat] > rewards[1-seat] else 'losses' if rewards[seat] < rewards[1-seat] else 'draws'
            score = 1 if result == 'wins' else .5 if result == 'draws' else 0
            row = stats[key]
            row['n'] += 1
            row[result] += 1
            row['mirror'] += int(key == other)
            if key != other:
                row['nonmirror'][result] += 1
            if str(seat) in record['verified_submission_ids']:
                row['teachers'].add(record['verified_submission_ids'][str(seat)])
            names = record.get('teacher_name_proxies', [])
            row['names'].add(names[seat] if seat < len(names) and names[seat] else 'UNKNOWN')
            row['dates'][record['date']] += 1
            row['seat_results'][str(seat)][result] += 1
            row['date_results'][record['date']][result] += 1
            row['matrix'][other][result] += 1
            cluster = row['clusters'].setdefault(record['episode_id'], [0., 0])
            cluster[0] += score
            cluster[1] += 1
            arch = details[key]['archetype']
            arch_stats[arch][result] += 1
            arch_stats[arch]['appearances'] += 1
            cluster = arch_clusters[arch].setdefault(record['episode_id'], [0., 0])
            cluster[0] += score
            cluster[1] += 1
    rows = []
    for key, row in stats.items():
        n, nonmirror = row['n'], row['n']-row['mirror']
        static = {k: details[key][k] for k in ['archetype', 'ids', 'pokemon', 'unknown_card_ids', 'current_parent_UNK_card_ids', 'current_parent_zero_attack_ids']}
        rows.append({'deck_sha256': key, **static, 'appearances': n, 'wins': row['wins'], 'draws': row['draws'], 'losses': row['losses'], 'mirror_appearances': row['mirror'], 'nonmirror_results': dict(row['nonmirror']), 'sample_share': n/(2*len(series)), 'score_rate': (row['wins']+.5*row['draws'])/n, 'win_rate': row['wins']/n, 'pure_win_wilson95': interval(row['wins'], n), 'BO3_cluster_bootstrap_score95': cluster_score_ci(row['clusters']), 'nonmirror_score_rate': (row['nonmirror']['wins']+.5*row['nonmirror']['draws'])/nonmirror if nonmirror else None, 'teacher_name_proxies': sorted(row['names']), 'verified_submission_ids_subset': sorted(row['teachers']), 'dates': dict(row['dates']), 'date_results': row['date_results'], 'seat_results': row['seat_results'], 'matrix': row['matrix'], 'decisions': decision_counts[key], 'nonforced_decisions': nonforced_counts[key]})
    rows.sort(key=lambda r: -r['appearances'])
    archetypes = [{'archetype': name, **counts, 'sample_share': counts['appearances']/(2*len(series)), 'score_rate': (counts['wins']+.5*counts['draws'])/counts['appearances'], 'BO3_cluster_bootstrap_score95': cluster_score_ci(arch_clusters[name])} for name, counts in arch_stats.items()]
    archetypes.sort(key=lambda r: -r['appearances'])
    abnormal_decks = defaultdict(lambda: {'abnormal_appearances': 0, 'terminal_statuses': Counter(), 'assumed_score_sum': 0, 'assumed_score_count': 0, 'episode_ids': []})
    for record in classified.values():
        for seat, key in record['deck_hashes_descriptive_only'].items():
            row = abnormal_decks[key]
            row['abnormal_appearances'] += 1
            row['terminal_statuses'][record['top_statuses'][int(seat)]] += 1
            row['episode_ids'].append(record['episode_id'])
            if record['conservative_noncompletion_score_sensitivity'] is not None:
                row['assumed_score_sum'] += record['conservative_noncompletion_score_sensitivity'][int(seat)]
                row['assumed_score_count'] += 1
    normal_by_deck = {r['deck_sha256']: r for r in rows}
    sensitivity = []
    for key in sorted(set(normal_by_deck) | set(abnormal_decks)):
        normal, abnormal = normal_by_deck.get(key), abnormal_decks[key]
        n = normal['appearances'] if normal else 0
        score_sum = normal['wins'] + .5*normal['draws'] if normal else 0
        total = n + abnormal['assumed_score_count']
        sensitivity.append({'deck_sha256': key, 'normal_complete_appearances': n,
            'normal_complete_score_rate': normal['score_rate'] if normal else None,
            **abnormal, 'all_terminal_assumption_score_rate': (score_sum+abnormal['assumed_score_sum'])/total if total else None,
            'all_terminal_assumption_scored_appearances': total})
    atomic_json(output / 'source-quality-and-sensitivity.json', {'at': utcnow(), 'processed_sources': source_count,
        'normal_complete_BO3': len(series), 'incomplete_sources': list(classified.values()),
        'classification_refs': config.get('known_incomplete_sources', []), 'decks': sensitivity,
        'sensitivity_is_not_observed_complete_BO3_score': True,
        'no_partial_rounds_or_winner_only_records_used_for_BC': True,
        'no_source_replacement_or_result_based_sample_extension': True, 'all_originals_and_fees_retained': True})
    atomic_json(output / 'audit-series.json', {'series': series, 'invalid': invalid, 'duplicate_sources': duplicates})
    atomic_json(output / 'source-ID-bindings.json', {'complete': True, 'bindings': bindings,
                'original_lossless_receipts': config['source_download_receipts'], 'past_run_receipts_not_rewritten': True})
    atomic_json(output / 'deck-descriptive-evidence.json', {'at': utcnow(), 'decks': rows, 'archetypes': archetypes, 'exact_submission_ids_verified_BO3': sum(bool(r['verified_submission_ids']) for r in series), 'unmapped_teacher_names_are_only_proxies': True, 'whole_BO3_intervals_recomputed_after_merge': True, 'source_bias': 'Official daily rating-ranked20GiB sample; not full ladder usage or causal deck strength', 'not_a_deck_selection_or_strength_claim': True})
    atomic_json(output / 'inherited-encoder-compatibility.json', {'counts': dict(encoder_counts), 'full_BC_semantic_acceptance': False, 'scope': 'combined context-limited data audits; full selected BC corpus and real GPU acceptance still required'})
    atomic_json(output / 'input-audit-receipts.json', {'inputs': input_receipts, 'frozen_corpus': config['frozen_corpus'], 'known_incomplete_sources': config.get('known_incomplete_sources', []), 'public_metadata': [{'path': rel, 'sha256': sha256(ROOT / rel)} for rel in config.get('public_submission_metadata', [])]})
    atomic_json(output / 'metrics.json', {'at': utcnow(), 'complete': True, 'processed_sources': source_count, 'valid_complete_BO3': len(series), 'invalid_BO3': len(invalid), 'explicitly_classified_abnormal_sources': len(classified), 'duplicate_sources': len(duplicates), 'valid_actor_decisions': sum(r['decision_count'] for r in series), 'exact_decks': len(rows), 'training_admitted': False, 'disjoint_source_shards_verified': True, 'visible_complete_BO3_trajectory_deduplication': True, 'source_episode_identity_verified_all': True, 'no_unclassified_semantic_failure': True})
    print(json.dumps(read_json(output / 'metrics.json')), flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--config', required=True, type=Path)
    a = p.parse_args()
    cfg = read_json(a.config)
    if cfg.get('merge_audit_runs'):
        merge_audits(a.output, cfg)
        return
    sources = []
    for name in cfg['download_runs']:
        d = read_json(ROOT / name / 'download-accounting.json')
        sources += d['complete_files']
    if cfg.get('episode_ids'):
        wanted = set(cfg['episode_ids'])
        found = {r['episode_id'] for r in sources if r['episode_id'] in wanted}
        if found != wanted:
            raise ValueError('Requested whole-BO3 audit shard has missing sources')
        sources = [r for r in sources if r['episode_id'] in wanted]
    cards = {c['cardId']: c for c in read_json(ROOT / 'ptcg_lab/public_cg/metadata.json')['cards']}
    features = TokenFeatures(a.output / 'source/feature_bundle') if cfg.get('feature_bundle') else None
    instrumented = class_key_encoder(features.encode) if features else None
    encoder_contexts, encoder_totals = Counter(), Counter()
    encoder_examples = []
    identity_by_episode = public_identities(cfg)
    deck_stats = defaultdict(lambda: {'appearances': 0, 'wins': 0, 'draws': 0, 'losses': 0, 'mirror_appearances': 0, 'nonmirror_wins': 0, 'nonmirror_draws': 0, 'nonmirror_losses': 0, 'teacher_name_proxies': set(), 'dates': Counter(), 'seat_counts': Counter(), 'seat_results': defaultdict(Counter), 'date_results': defaultdict(Counter), 'decisions': 0, 'nonforced_decisions': 0, 'unknown_card_ids': set(), 'pokemon': {}, 'ids': {}, 'matrix': defaultdict(Counter)})
    summaries, invalid, duplicates = [], [], []
    seen_episodes, seen_game_bytes = set(), set()
    deck_clusters, archetype_clusters = defaultdict(dict), defaultdict(dict)
    archetype_counts = defaultdict(Counter)
    started = time.monotonic()
    for number, row in enumerate(sources):
        if time.time() > float(os.environ['PTCG_PB1_DEADLINE']) - 30:
            raise TimeoutError('Audit closing reserve')
        if row['episode_id'] in seen_episodes or row['raw_sha256'] in seen_game_bytes:
            duplicates.append(row['episode_id'])
            continue
        seen_episodes.add(row['episode_id'])
        seen_game_bytes.add(row['raw_sha256'])
        try:
            path = ROOT / row['path']
            if sha256(path) != row['compressed_sha256']:
                raise ValueError('Compressed source hash changed')
            raw = gzip.decompress(path.read_bytes())
            if len(raw) != row['raw_bytes'] or hashlib.sha256(raw).hexdigest() != row['raw_sha256']:
                raise ValueError('Raw source cannot be exactly restored')
            episode = json.loads(raw)
            if str(episode.get('info', {}).get('EpisodeId')) != row['episode_id']:
                raise ValueError('Internal official EpisodeId differs from requested source ID')
            records, summary = extract_public_episode(episode, 'PB1/' + row['episode_id'])
            summary['source_episode_identity_verified'] = True
            summary['visible_BO3_trajectory_sha256'] = trajectory_digest(records)
            summary['seat_actor_decisions'] = {str(seat): sum(r['seat'] == seat for r in records) for seat in (0, 1)}
            summary['seat_nonforced_decisions'] = {str(seat): sum(r['seat'] == seat and not forced_selection(r['observation']['select']) for r in records) for seat in (0, 1)}
            if number < cfg.get('leak_poison_checks', 8):
                poisoned, _ = extract_public_episode(poison_excluded_fields(episode), summary['group_id'])
                assert records == poisoned
            reward = episode.get('rewards')
            if not isinstance(reward, list) or len(reward) != 2 or any(type(v) not in (int, float) for v in reward):
                raise ValueError('Missing numeric terminal result')
            # Only descriptive deck statistics below use terminal rewards and
            # both submitted decks. Neither enters actor features or labels.
            decks = summary['own_decks']
            deck_hashes = {seat: hashlib.sha256(json.dumps(sorted(deck), separators=(',', ':')).encode()).hexdigest() for seat, deck in decks.items()}
            teachers = episode.get('info', {}).get('Agents', [])
            teacher_names = [teachers[seat].get('Name', 'UNKNOWN') if seat < len(teachers) else 'UNKNOWN' for seat in (0, 1)]
            public_identity = identity_by_episode.get(str(row['episode_id']))
            teacher_ids, teacher_teams, identity_conflict = verified_identity(public_identity, teacher_names, reward)
            contexts = Counter()
            choices = Counter()
            repeated_visible = Counter(r['observation_sha256'] for r in records)
            trackers, forced_runs = {}, {}
            for r in records:
                sel = r['observation']['select']
                forced = forced_selection(sel)
                contexts[str(r['context'])] += 1
                choices['forced' if forced else 'nonforced'] += 1
                if features:
                    game = (r['seat'], r['round'])
                    if game not in trackers:
                        trackers[game] = features.Tracker(r['own_deck'])
                        forced_runs[game] = 0
                    trackers[game].update(r['observation'])
                    if not forced and encoder_contexts[str(r['context'])] < cfg.get('encoder_checks_per_context', 50):
                        encoder_contexts[str(r['context'])] += 1
                        try:
                            canonical = canonical_teacher_decision(features, r['observation'], trackers[game], forced_runs[game], r['action'], instrumented)
                            encoder_totals['canonical_decisions_accepted'] += 1
                            encoder_totals['canonical_remapped_picks'] += canonical['remapped_picks']
                        except (ValueError, KeyError, AssertionError) as exc:
                            encoder_totals['canonical_mapping_failures'] += 1
                            if len(encoder_examples) < 12:
                                encoder_examples.append({'episode_id': row['episode_id'], 'decision_id': r['decision_id'], 'canonical_error': str(exc)[:200]})
                        for picked, target_index in conditional_targets(sel, r['action']):
                            n = len(sel['option'])
                            if n > features.b.STOP:
                                encoder_totals['overflow_steps_requiring_global_mapping'] += 1
                                continue
                            buffer = np.zeros(features.b.OBS_SIZE, dtype=np.float32)
                            features.encode(buffer, r['observation'], picked, len(picked) >= sel['minCount'], forced_runs[game], tracker=trackers[game])
                            if features.field(buffer, 'oracle').any() or not np.isfinite(buffer).all():
                                raise ValueError('Nonblind/nonfinite source encoder row')
                            mapped = features.b.STOP if target_index == n else target_index
                            encoder_totals['conditional_steps_checked'] += 1
                            if not features.field(buffer, 'opt_mask')[mapped]:
                                encoder_totals['teacher_raw_target_masked_by_inherited_equivalence'] += 1
                                if len(encoder_examples) < 12:
                                    encoder_examples.append({'episode_id': row['episode_id'], 'decision_id': r['decision_id'], 'context': r['context'], 'picked': picked, 'teacher_raw_target': target_index, 'option': sel['option'][target_index] if target_index < n else 'STOP'})
                    forced_runs[game] = forced_runs[game] + 1 if forced else 0
                if sel['maxCount'] > 1:
                    choices['multi_or_optional'] += 1
                d = deck_stats[deck_hashes[r['seat']]]
                d['decisions'] += 1
                d['nonforced_decisions'] += int(not forced)
            for seat, deck in decks.items():
                d = deck_stats[deck_hashes[seat]]
                result = 'wins' if reward[seat] > reward[1-seat] else 'losses' if reward[seat] < reward[1-seat] else 'draws'
                d['appearances'] += 1
                d[result] += 1
                mirror = deck_hashes[0] == deck_hashes[1]
                d['mirror_appearances'] += int(mirror)
                if not mirror:
                    d['nonmirror_' + result] += 1
                name = teachers[seat].get('Name', 'UNKNOWN') if seat < len(teachers) else 'UNKNOWN'
                d['teacher_name_proxies'].add(name)
                d['dates'][row['date']] += 1
                d['seat_counts'][str(seat)] += 1
                d['seat_results'][str(seat)][result] += 1
                d['date_results'][row['date']][result] += 1
                d['unknown_card_ids'].update(c for c in deck if c not in cards)
                d['pokemon'] = dict(Counter(cards.get(c, {}).get('name', 'UNKNOWN:' + str(c)) for c in deck if cards.get(c, {}).get('cardType') == 0))
                d['ids'] = dict(Counter(deck))
                d['matrix'][deck_hashes[1-seat]][result] += 1
                cluster = deck_clusters[deck_hashes[seat]].setdefault(str(row['episode_id']), [0.0, 0])
                cluster[0] += 1 if result == 'wins' else .5 if result == 'draws' else 0
                cluster[1] += 1
                arch = archetype(d['pokemon'])
                archetype_counts[arch][result] += 1
                archetype_counts[arch]['appearances'] += 1
                arch_cluster = archetype_clusters[arch].setdefault(str(row['episode_id']), [0.0, 0])
                arch_cluster[0] += 1 if result == 'wins' else .5 if result == 'draws' else 0
                arch_cluster[1] += 1
            # Keep audited actor-only sequences for later grouping. These are
            # not a BC-ready dataset until semantic and split acceptance.
            target = a.output / 'actor-audit' / (row['episode_id'] + '.jsonl.gz')
            target.parent.mkdir(exist_ok=True)
            with gzip.open(target, 'wt', encoding='utf-8', compresslevel=3) as stream:
                for record in records:
                    stream.write(json.dumps(record, separators=(',', ':'), ensure_ascii=False) + '\n')
            summaries.append({k: v for k, v in summary.items() if k != 'own_decks'} | {'episode_id': row['episode_id'], 'date': row['date'], 'source_raw_sha256': row['raw_sha256'], 'deck_hashes': deck_hashes, 'terminal_rewards_descriptive_only': reward, 'first_player_by_game': {r['round']: r['observation']['current']['firstPlayer'] for r in records if r['observation']['current']['firstPlayer'] >= 0}, 'choices': dict(choices), 'duplicate_visible_observations_within_BO3': sum(n-1 for n in repeated_visible.values()), 'teacher_name_proxies': teacher_names, 'verified_submission_ids': teacher_ids, 'verified_team_ids': teacher_teams, 'public_identity_conflict': identity_conflict, 'manifest_avg_score': float(row['avg_score']), 'manifest_min_score': float(row['min_score']), 'actor_audit_path': target.relative_to(ROOT).as_posix(), 'actor_audit_sha256': sha256(target)})
        except (ValueError, KeyError, AssertionError, TypeError) as exc:
            invalid.append({'episode_id': row['episode_id'], 'date': row['date'], 'error_type': type(exc).__name__, 'detail': str(exc)[:300]})
        if (number + 1) % 10 == 0:
            atomic_json(a.output / 'audit-progress.json', {'at': utcnow(), 'processed': number+1, 'valid': len(summaries), 'invalid': invalid})
            print(json.dumps({'processed': number+1, 'valid': len(summaries), 'invalid': len(invalid)}), flush=True)
    rows = []
    for key, d in deck_stats.items():
        n = d['appearances']
        if not n:
            continue
        nonmirror = n - d['mirror_appearances']
        verified_ids = {teacher for series in summaries for seat, teacher in series['verified_submission_ids'].items() if series['deck_hashes'].get(int(seat), series['deck_hashes'].get(str(seat))) == key}
        collapsed = [int(cid) for cid in d['ids'] if int(cid) > 1267]
        collapsed_attacks = sorted({aid for cid in d['ids'] for aid in cards.get(int(cid), {}).get('attacks', []) if aid > 1556})
        rows.append({'deck_sha256': key, 'archetype': archetype(d['pokemon']), **{k: dict(v) if isinstance(v, (Counter, defaultdict)) else sorted(v) if isinstance(v, set) else v for k, v in d.items()}, 'current_parent_UNK_card_ids': collapsed, 'current_parent_zero_attack_ids': collapsed_attacks, 'verified_submission_ids_subset': sorted(verified_ids), 'sample_share': n / (2*len(summaries)) if summaries else 0, 'score_rate': (d['wins'] + .5*d['draws']) / n, 'win_rate': d['wins'] / n, 'pure_win_wilson95': interval(d['wins'], n), 'BO3_cluster_bootstrap_score95': cluster_score_ci(deck_clusters[key]), 'nonmirror_score_rate': (d['nonmirror_wins'] + .5*d['nonmirror_draws']) / nonmirror if nonmirror else None, 'uncertainty_note': 'descriptive20000whole-BO3 bootstrap; source sample, matchmaking/date/teacher confounding remain'})
    rows.sort(key=lambda d: -d['appearances'])
    if features:
        atomic_json(a.output / 'inherited-encoder-compatibility.json', {'at': utcnow(), 'bundle': cfg['feature_bundle'], 'sampled_nonforced_decisions_by_context': dict(encoder_contexts), 'counts': dict(encoder_totals), 'examples': encoder_examples, 'full_BC_semantic_acceptance': False, 'meaning': 'Canonical target mapping uses exact inherited encoder classes and byte-identical rows; it does not claim full simulator-state equivalence of physical copies. Limited-context audit is not full corpus/GPU acceptance.'})
    archetypes = [{'archetype': name, **counts, 'sample_share': counts['appearances']/(2*len(summaries)), 'score_rate': (counts['wins']+.5*counts['draws'])/counts['appearances'], 'BO3_cluster_bootstrap_score95': cluster_score_ci(archetype_clusters[name])} for name, counts in archetype_counts.items()]
    archetypes.sort(key=lambda r: -r['appearances'])
    atomic_json(a.output / 'deck-descriptive-evidence.json', {'at': utcnow(), 'decks': rows, 'archetypes': archetypes, 'exact_submission_ids_verified_BO3': sum(bool(s['verified_submission_ids']) for s in summaries), 'unmapped_teacher_names_are_only_proxies': True, 'archetype_rule': 'named main Pokemon cues, utility exclusions, then top2counts; exact60card lists remain separate', 'not_a_deck_selection_or_strength_claim': True, 'caveats': ['sample share is not full ladder usage', 'score-matched games and teacher/date confounding', 'older dates and differing source configuration version', 'all sampled outcomes retained; no winner-only filtering']})
    atomic_json(a.output / 'audit-series.json', {'series': summaries, 'invalid': invalid, 'duplicate_sources': duplicates})
    atomic_json(a.output / 'metrics.json', {'at': utcnow(), 'complete': True, 'processed_sources': len(sources), 'valid_complete_BO3': len(summaries), 'invalid_BO3': len(invalid), 'duplicate_sources': len(duplicates), 'valid_actor_decisions': sum(r['decision_count'] for r in summaries), 'exact_decks': len(rows), 'wall_seconds': time.monotonic()-started, 'training_admitted': False, 'leak_poison_checks_requested': cfg.get('leak_poison_checks', 8), 'native_reenactment_claimed': False, 'source_version_not_overwritten': True})
    print(json.dumps(read_json(a.output / 'metrics.json')), flush=True)


if __name__ == '__main__':
    main()
