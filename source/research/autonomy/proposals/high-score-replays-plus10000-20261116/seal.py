"""Export ranked training candidates and book the completed data acquisition."""
import json
import time

import expand as e
from accounting import reconcile


def prepare():
    q = e.read(e.TASK / 'SOURCE_QUALITY_INDEX.json')
    plan = e.read(e.TASK / 'FROZEN_MANIFEST.json')
    ledger = e.read(e.TASK / 'DOWNLOAD_ACCOUNTING.json')
    assert q['complete'] and ledger['complete']
    assert q['processed'] == plan['selected_new_unique_sources']
    ranked = []
    for row in q['rows']:
        if row.get('future_ranked_training_candidate'):
            matched_names = {r['name'] for r in row['public_rank_matches']}
            ranked.append({**row,
                'preferred_supervised_seats': [seat for seat, name in enumerate(row['public_teacher_names']) if name in matched_names],
                'priority_tier': 'both_top100' if len(row['public_rank_matches']) == 2 else 'one_top100',
                'seat_priority_is_data_annotation_not_an_activated_training_protocol': True})
    normal = [r for r in q['rows'] if r.get('normal_complete_BO3') and not r.get('duplicate_of_episode_id')]
    common = {'at': e.now(), 'scientific_training_admitted': False,
        'fresh_frozen_holdout_required_before_retraining': True,
        'storage': 'Lossless original official ZIP members; no full uncompressed working copy needed',
        'quality_index': e.reference(e.TASK / 'SOURCE_QUALITY_INDEX.json'),
        'ranking_snapshot': e.reference(e.TASK / 'PUBLIC_TOP100.json')}
    e.save(e.TASK / 'RANKED_TRAINING_CANDIDATES.json', {**common, 'count': len(ranked), 'sources': ranked})
    e.save(e.TASK / 'ALL_NORMAL_UNIQUE_REPLAYS.json', {**common, 'count': len(normal), 'sources': normal})
    costs = sorted(p for p in e.TASK.glob('COST_*.json') if p.name != 'COST_TO_RECONCILE.json')
    measured = sum(e.read(p)['CPU_job_wall_seconds'] for p in costs)
    accounted = sum(e.read(p).get('accounted_CPU_seconds', e.read(p)['CPU_job_wall_seconds']) for p in costs)
    charge = {'at': e.now(), 'measured_CPU_job_wall_seconds': measured,
        'minor_unmetered_setup_upper_bound_charged_seconds': 60.,
        'setup_charge_is_conservative_estimate_not_observed_runtime': True,
        'CPU_seconds_accounted_before_setup_reserve': accounted,
        'multiworker_accounting_basis': 'Maximum of each job wall and measured aggregate process CPU; original sequential cost retained',
        'total_CPU_seconds_to_charge': accounted+60., 'GPU_seconds': 0, 'new_scientific_raw': 0,
        'source_receipts': [e.reference(p) for p in costs]}
    e.save(e.TASK / 'COST_TO_RECONCILE.json', charge)
    http = [json.loads(line) for line in (e.TASK / 'direct-http.jsonl').read_text(encoding='utf-8').splitlines()]
    assert http and all(r['explicit_proxy_used'] is False and r['trust_env'] is False for r in http)
    report = {'at': e.now(), 'complete': True,
        'downloaded_new_unique_BO3_source_files': plan['selected_new_unique_sources'],
        'downloaded_package_source_files_including_preexisting_IDs': plan['package_source_files_including_existing_duplicates'],
        'preexisting_ID_duplicates_not_counted_as_new': plan['package_source_files_including_existing_duplicates']-plan['selected_new_unique_sources'],
        'previous_formal_unique_sources': plan['previous_unique_sources'],
        'total_formal_downloaded_unique_sources': plan['previous_unique_sources']+plan['selected_new_unique_sources'],
        'all_new_sources_scanned': q['processed'], 'normal_unique_BO3': len(normal),
        'future_training_candidates': len(ranked),
        'unique_public_top100_teacher_names_in_candidates': len({m['name'] for r in ranked for m in r['public_rank_matches']}),
        'quality_summary': {k: v for k, v in q.items() if k != 'rows'},
        'raw_original_bytes_charged_including_repeated_pilot_downloads': ledger['raw_bytes_charged'],
        'raw_accounting_basis': 'Every original source in every official package, including already-owned episode IDs and any failed attempts',
        'actual_download_payload_bytes': sum(r.get('actual_payload_bytes', 0) for r in ledger['attempts']),
        'cumulative_download_limit_GiB': plan['new_cumulative_raw_budget_GiB'],
        'limit_is_user_project_budget_not_official_Kaggle_quota': True,
        'direct_only': True, 'application_proxy_fallback_used': False,
        'actual_peer_IPs': sorted({r['peer'][0] for r in http if r.get('peer')}),
        'rank_match_is_exact_public_team_display_name_not_verified_account_identity': True,
        'new_scientific_training_started': False,
        'current_frozen_models_search_and_original_holdout_partitions_unchanged': True,
        'requires_new_frozen_holdout_before_retraining': True,
        'authority': e.reference(e.ROOT / 'research/autonomy/authorizations/public-replay-plus10000-20261116.json'),
        'training_candidates': e.reference(e.TASK / 'RANKED_TRAINING_CANDIDATES.json'),
        'other_normal_replays': e.reference(e.TASK / 'ALL_NORMAL_UNIQUE_REPLAYS.json'),
        'cost': e.reference(e.TASK / 'COST_TO_RECONCILE.json'),
        'download_accounting': e.reference(e.TASK / 'DOWNLOAD_ACCOUNTING.json'),
        'frozen_manifest': e.reference(e.TASK / 'FROZEN_MANIFEST.json')}
    e.save(e.TASK / 'DELIVERY_REPORT.json', report)
    return report, charge


if __name__ == '__main__':
    applied = e.TASK / 'ACCOUNTING_APPLIED.json'
    if applied.exists():
        receipt = e.read(applied)
        assert e.reference(e.TASK / 'DELIVERY_REPORT.json') == receipt['report']
        report = e.read(e.TASK / 'DELIVERY_REPORT.json')
    else:
        report, charge = prepare()
        receipt = reconcile(report, charge)
    print(json.dumps({'downloaded_new_unique_sources': report['downloaded_new_unique_BO3_source_files'],
        'total_unique_sources': report['total_formal_downloaded_unique_sources'],
        'normal_unique_BO3': report['normal_unique_BO3'],
        'ranked_training_candidates': report['future_training_candidates'],
        'cumulative_raw_GiB': receipt['after_budget']['raw_replay_download_gib'],
        'CPU_seconds_added': receipt['CPU_seconds_added'], 'direct_only': True}))
