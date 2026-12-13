"""Validate archive byte bindings, thirty complete trajectories, and ten BO3."""
import importlib.util
from pathlib import Path
import tempfile

from dm3_common import ROOT, STAGE, load, ref, save, utcnow
from dm2_release_validate import PackagedActor, materialize_package, parity
from dm3_evaluate import INCUMBENT, PLAN, RULES, actor_for, incumbent, load_energy

DEST = ROOT / 'releases/validation/dm3-d1-top100-ppo-20261210'


def parity_sources(selected):
    selection = []
    for panel in ('A', 'B', 'C'):
        used = set()
        path = STAGE / 'formal' / panel / 'RESULT_INDEX.json'
        for row in sorted(load(path), key=lambda value: value['task']['id']):
            item = row['task']
            key = (item['opponent'], item['seat'])
            if item['arm'] == selected and key not in used:
                used.add(key)
                selection.append(row)
        if len(used) != {'A': 16, 'B': 12, 'C': 2}[panel]:
            raise ValueError('Package action parity needs both seats in each selected-arm opponent cell')
    return selection


def ten_series(unpacked, official, log):
    from ptcg_lab.evaluate import load_official, play_series

    folder = STAGE / 'package_validation_BO3'
    folder.mkdir(exist_ok=True)
    engine = load_official(folder)
    rule = load_energy(RULES[INCUMBENT])
    rows = []
    for k in range(10):
        ident = 17000000 + k
        seat = ident % 2
        seed = 202612109000 + 2 * k
        packed = PackagedActor(unpacked, seat, seed + seat, log)
        packed.name = 'DM3 packaged official agent'
        packed.identity['id'] = packed.name
        try:
            resident = actor_for(official, 1-seat, seed + 1-seat, rule=rule)
            row = play_series(engine, {'candidate': {'id': 'packed DM3 official'}, 'reference': official['actor'],
                              'cell_id': 'packaged_DM3_vs_DM2_INCUMBENT', 'policy_seed': seed - 2 * ident,
                              'PF1_stream_replay': True, 'save_all_replays': True}, ident, folder,
                              candidate_factory=lambda *_: packed, reference_factory=lambda *_: resident)
            if (row['statuses'] != ['DONE', 'DONE'] or row['error'] or row['policy_invalid_count']
                    or row['internal_random_fallback_count'] or len(row['games']) not in (2, 3)):
                raise ValueError(f'Official package series {ident} failed')
            rows.append({'series': ref(folder / 'results' / f'{ident}.json'),
                         'replay': ref(folder / f'episode-{ident}.json.gz'), 'candidate_seat': seat,
                         'outcome': row['result'], 'package_CPU_seconds_by_round': dict(packed.CPU_round_seconds),
                         'maximum_framework_round_seconds': max(row['framework_round_seconds_max_observed'].values())})
        finally:
            if packed.process.poll() is None:
                packed.close()
    return rows


def main():
    import torch
    torch.set_num_threads(1)
    spec = importlib.util.spec_from_file_location('dm3_package', DEST / 'package.py')
    package = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package)
    archive = package.freeze()
    archive_ref = ref(archive)
    selected = load(STAGE / 'PANEL_C_SELECTION.json')['selected']
    files, manifest = package.verified_member_map(archive)
    official = incumbent(load(PLAN))
    with tempfile.TemporaryDirectory(prefix='dm3-isolated-', dir=DEST) as name:
        unpacked = Path(name).resolve()
        if unpacked.parent != DEST:
            raise ValueError('Package isolated extraction escaped its owned validation directory')
        materialize_package(unpacked, files)
        stderr = STAGE / 'PACKAGE_ISOLATED_STDERR.log'
        checks = parity(unpacked, stderr, parity_sources(selected))
        save(DEST / 'PACKAGE_PARITY.json', {
            'at': utcnow(), 'exact': True, 'selected': selected, 'archive': archive_ref, 'full_replays': checks,
            'unique_complete_replays': len(checks), 'actions_checked': sum(x['verified_legal_calls'] for x in checks),
            'package_model_sha256': manifest['model_sha256'], 'exact_D1': manifest['exact_deck_sha256'],
            'network_and_subprocess_and_external_asset_reads_blocked_in_entry': True,
        })
        outcomes = ten_series(unpacked, official, stderr)
    cpu = max(limit for row in outcomes for n, limit in row['package_CPU_seconds_by_round'].items() if int(n) > 0)
    framework = max(row['maximum_framework_round_seconds'] for row in outcomes)
    if max(cpu, framework) >= 300 or not 0 < archive.stat().st_size < package.CAP_BYTES:
        raise ValueError('Isolated validation must retain the 300s timing and 197.7 MiB caps')
    receipt = DEST / 'RELEASE_VALIDATION.json'
    save(receipt, {'at': utcnow(), 'passed': True, 'archive': archive_ref, 'member_manifest': ref(DEST / 'package-manifest.json'),
                   'bytes': archive.stat().st_size, 'MiB': archive.stat().st_size / 2**20, 'selected': selected,
                   'complete_official_BO3': len(outcomes), 'against': INCUMBENT, 'full_series': outcomes,
                   'illegal_actions': 0, 'crashes': 0, 'timeouts': 0, 'random_fallbacks': 0,
                   'maximum_package_CPU_seconds_per_round': cpu, 'maximum_framework_seconds_per_round': framework,
                   'exact_parity': ref(DEST / 'PACKAGE_PARITY.json'), 'submission_uploads': 0})
    print(ref(receipt), flush=True)


if __name__ == '__main__':
    main()
