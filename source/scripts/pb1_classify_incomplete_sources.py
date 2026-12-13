"""Preserve abnormal official sources separately from complete BO3 supervision."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.agents import validate_action
from ptcg_lab.pb1_data_contract import deck_digest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-run', required=True)
    args = parser.parse_args()
    run = ROOT / 'runs' / args.audit_run
    metrics, audit = read_json(run / 'metrics.json'), read_json(run / 'audit-series.json')
    if not metrics['complete'] or metrics['invalid_BO3'] != len(audit['invalid']):
        raise ValueError('A completed source audit is required before quality classification')
    config = read_json(run / 'input-config.json')
    sources = {}
    for name in config['download_runs']:
        for row in read_json(ROOT / name / 'download-accounting.json')['complete_files']:
            sources[str(row['episode_id'])] = row
    results = []
    for error in audit['invalid']:
        eid = error['episode_id']
        source = sources[eid]
        path = ROOT / source['path']
        if sha256(path) != source['compressed_sha256'] or source['raw_bytes'] > 256*2**20:
            raise ValueError('Original abnormal source identity/size changed')
        raw = gzip.decompress(path.read_bytes())
        if len(raw) != source['raw_bytes'] or hashlib.sha256(raw).hexdigest() != source['raw_sha256']:
            raise ValueError('Abnormal source original bytes differ')
        episode = json.loads(raw)
        statuses = episode.get('statuses')
        if (str(episode.get('info', {}).get('EpisodeId')) != eid or episode.get('name') != 'cabt'
                or episode.get('configuration', {}).get('bo') != 3 or statuses == ['DONE', 'DONE']
                or not isinstance(statuses, list) or len(statuses) != 2
                or error['detail'] != 'Require normally completed full series'):
            raise ValueError('Parser/semantic failures cannot be reclassified as incomplete official sources')
        decks = {}
        for i, step in enumerate(episode['steps'][:-1]):
            for seat, player in enumerate(step):
                obs = player.get('observation')
                if player.get('status') != 'ACTIVE' or not isinstance(obs, dict) or obs.get('select') is not None:
                    continue
                action = episode['steps'][i+1][seat].get('action')
                if isinstance(action, dict):
                    action = action.get('action')
                validate_action(obs, action)
                if seat in decks and decks[seat] != action:
                    raise ValueError('Abnormal source submitted deck changed')
                decks[seat] = action
        rewards = episode.get('rewards')
        sensitivity = None
        if (isinstance(rewards, list) and len(rewards) == 2 and statuses.count('DONE') == 1):
            winner = statuses.index('DONE')
            if rewards[winner] == 1:
                sensitivity = [int(i == winner) for i in (0, 1)]
        results.append({'episode_id': eid, 'source': source, 'original_audit_error': error,
            'classification': 'abnormal_terminal_status_in_official_source', 'normal_complete_BO3': False,
            'top_statuses': statuses, 'raw_terminal_rewards': rewards,
            'teacher_name_proxies': [row.get('Name') for row in episode.get('info', {}).get('Agents', [])],
            'own_decks_descriptive_only': {str(seat): deck for seat, deck in decks.items()},
            'deck_hashes_descriptive_only': {str(seat): deck_digest(deck) for seat, deck in decks.items()},
            'conservative_noncompletion_score_sensitivity': sensitivity,
            'sensitivity_assumption': 'Only when the normally ended opponent has reward1: failed policy scores0, opponent1. This is not an observed complete BO3 score.',
            'raw_source_retained': True, 'no_partial_rounds_or_winner_only_records_used_for_BC': True})
    target = ROOT / 'research/autonomy/activations/PB1-public-replay-20261109' / (args.audit_run + '-SOURCE_QUALITY.json')
    if target.exists():
        raise FileExistsError('Quality classification is immutable')
    atomic_json(target, {'at': utcnow(), 'complete': True, 'audit_run': args.audit_run,
        'audit_metrics_sha256': sha256(run / 'metrics.json'), 'audit_series_sha256': sha256(run / 'audit-series.json'),
        'invalid_sources': results, 'preregistered_eligibility': 'normally completed full BO3 only',
        'all_raw_sources_and_fees_retained': True, 'no_source_replacement_or_result_based_sample_extension': True,
        'model_or_optimizer_steps': 0})
    print({'classified_incomplete_sources': len(results), 'receipt': str(target), 'sha256': sha256(target)})


if __name__ == '__main__':
    main()
