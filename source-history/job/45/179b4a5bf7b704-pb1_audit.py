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

ROOT = Path(os.environ.get('PTCG_PB1_PROJECT_ROOT', Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pb1_replays import extract_public_episode, poison_excluded_fields
from ptcg_lab.token_features import forced_selection


def interval(successes, n):
    if not n:
        return None
    z = 1.959963984540054
    p = successes / n
    center = (p + z*z/(2*n)) / (1 + z*z/n)
    half = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / (1 + z*z/n)
    return [max(0, center-half), min(1, center+half)]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--config', required=True, type=Path)
    a = p.parse_args()
    cfg = read_json(a.config)
    sources = []
    for name in cfg['download_runs']:
        d = read_json(ROOT / name / 'download-accounting.json')
        sources += d['complete_files']
    cards = {c['cardId']: c for c in read_json(ROOT / 'ptcg_lab/public_cg/metadata.json')['cards']}
    deck_stats = defaultdict(lambda: {'appearances': 0, 'wins': 0, 'draws': 0, 'losses': 0, 'mirror_appearances': 0, 'nonmirror_wins': 0, 'nonmirror_draws': 0, 'nonmirror_losses': 0, 'teacher_name_proxies': set(), 'dates': Counter(), 'seat_counts': Counter(), 'decisions': 0, 'nonforced_decisions': 0, 'unknown_card_ids': set(), 'pokemon': {}, 'ids': {}, 'matrix': defaultdict(Counter)})
    summaries, invalid, duplicates = [], [], []
    seen_episodes, seen_game_bytes = set(), set()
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
            records, summary = extract_public_episode(episode, 'PB1/' + row['episode_id'])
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
            contexts = Counter()
            choices = Counter()
            repeated_visible = Counter(r['observation_sha256'] for r in records)
            for r in records:
                sel = r['observation']['select']
                forced = forced_selection(sel)
                contexts[str(r['context'])] += 1
                choices['forced' if forced else 'nonforced'] += 1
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
                d['unknown_card_ids'].update(c for c in deck if c not in cards)
                d['pokemon'] = dict(Counter(cards.get(c, {}).get('name', 'UNKNOWN:' + str(c)) for c in deck if cards.get(c, {}).get('cardType') == 0))
                d['ids'] = dict(Counter(deck))
                d['matrix'][deck_hashes[1-seat]][result] += 1
            # Keep audited actor-only sequences for later grouping. These are
            # not a BC-ready dataset until semantic and split acceptance.
            target = a.output / 'actor-audit' / (row['episode_id'] + '.jsonl.gz')
            target.parent.mkdir(exist_ok=True)
            with gzip.open(target, 'wt', encoding='utf-8', compresslevel=3) as stream:
                for record in records:
                    stream.write(json.dumps(record, separators=(',', ':'), ensure_ascii=False) + '\n')
            summaries.append({k: v for k, v in summary.items() if k != 'own_decks'} | {'episode_id': row['episode_id'], 'date': row['date'], 'source_raw_sha256': row['raw_sha256'], 'deck_hashes': deck_hashes, 'choices': dict(choices), 'duplicate_visible_observations_within_BO3': sum(n-1 for n in repeated_visible.values()), 'teacher_name_proxies': [t.get('Name') for t in teachers], 'manifest_avg_score': float(row['avg_score']), 'manifest_min_score': float(row['min_score']), 'actor_audit_path': target.relative_to(ROOT).as_posix(), 'actor_audit_sha256': sha256(target)})
        except (ValueError, KeyError, AssertionError, TypeError) as exc:
            invalid.append({'episode_id': row['episode_id'], 'date': row['date'], 'error_type': type(exc).__name__, 'detail': str(exc)[:300]})
        if (number + 1) % 10 == 0:
            atomic_json(a.output / 'audit-progress.json', {'at': utcnow(), 'processed': number+1, 'valid': len(summaries), 'invalid': invalid})
            print(json.dumps({'processed': number+1, 'valid': len(summaries), 'invalid': len(invalid)}), flush=True)
    rows = []
    for key, d in deck_stats.items():
        n = d['appearances']
        nonmirror = n - d['mirror_appearances']
        rows.append({'deck_sha256': key, **{k: dict(v) if isinstance(v, (Counter, defaultdict)) else sorted(v) if isinstance(v, set) else v for k, v in d.items()}, 'sample_share': n / (2*len(summaries)) if summaries else 0, 'score_rate': (d['wins'] + .5*d['draws']) / n, 'win_rate': d['wins'] / n, 'pure_win_wilson95': interval(d['wins'], n), 'nonmirror_score_rate': (d['nonmirror_wins'] + .5*d['nonmirror_draws']) / nonmirror if nonmirror else None, 'uncertainty_note': 'seat appearances within mirrored BO3 are dependent; Wilson is descriptive pure-win only; final inference requires complete-BO3 cluster/stratified bootstrap'})
    rows.sort(key=lambda d: -d['appearances'])
    atomic_json(a.output / 'deck-descriptive-evidence.json', {'at': utcnow(), 'decks': rows, 'exact_submission_ids_available': False, 'teacher_names_are_only_proxies': True, 'not_a_deck_selection_or_strength_claim': True, 'caveats': ['sample share is not full ladder usage', 'score-matched games and teacher/date confounding', 'older dates and differing source configuration version', 'all sampled outcomes retained; no winner-only filtering']})
    atomic_json(a.output / 'audit-series.json', {'series': summaries, 'invalid': invalid, 'duplicate_sources': duplicates})
    atomic_json(a.output / 'metrics.json', {'at': utcnow(), 'complete': True, 'processed_sources': len(sources), 'valid_complete_BO3': len(summaries), 'invalid_BO3': len(invalid), 'duplicate_sources': len(duplicates), 'valid_actor_decisions': sum(r['decision_count'] for r in summaries), 'exact_decks': len(rows), 'wall_seconds': time.monotonic()-started, 'training_admitted': False, 'leak_poison_checks_requested': cfg.get('leak_poison_checks', 8), 'native_reenactment_claimed': False, 'source_version_not_overwritten': True})
    print(json.dumps(read_json(a.output / 'metrics.json')), flush=True)


if __name__ == '__main__':
    main()
