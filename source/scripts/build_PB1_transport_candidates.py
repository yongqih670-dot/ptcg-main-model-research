"""Isolate previously accepted transport/clock components under PB1 authority.

This prepares candidates only. No shared dispatch, registration or remote job is
installed by this script. Scientific model/math modules are not copied.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, sha256, utcnow

NAMES = ['server', 'server_agent', 'server_worker', 'ssh_stream', 'transport',
         'clock_health', 'live_clock', 'outbox', 'checkpoint_reserve', 'framework',
         'cold_recovery']


def main():
    folder = ROOT / 'research/autonomy/activations/PB1-public-replay-20261109/native-candidates'
    folder.mkdir(exist_ok=False)
    records = {}
    for name in NAMES:
        source = ROOT / 'ptcg_lab' / ('nt1_' + name + '.py')
        target = ROOT / 'ptcg_lab' / ('pb1_' + name + '.py')
        if target.exists():
            raise FileExistsError('Candidate source must never overwrite another phase or prior candidate')
        value = source.read_text(encoding='utf-8-sig').replace('NT1', 'PB1').replace('nt1', 'pb1')
        # All inherited scientific equations remain the ORIGINAL accepted B
        # modules. A new controller label must not select NT1 tactical code.
        for suffix in ['rl_core', 'policy_extensions', 'sampling', 'collector', 'memory_agent']:
            value = value.replace('pb1_' + suffix, 'tr17_' + suffix)
        target.write_text(value, encoding='utf-8')
        records[target.relative_to(ROOT).as_posix()] = {
            'source': source.relative_to(ROOT).as_posix(), 'source_sha256': sha256(source),
            'initial_candidate_sha256': sha256(target)}
    atomic_json(folder / 'DERIVED_TRANSPORT_CANDIDATES.json', {
        'at': utcnow(), 'sources': records, 'candidate_only': True,
        'shared_dispatch_installed': False, 'scientific_training_admitted': False,
        'requires_explicit_PB1_scope_preparation_worker_and_recovery_acceptance': True,
        'NT1_sources_modified': False, 'server_writes_or_jobs': 0})
    print({'isolated_transport_candidates': len(records), 'no_job_started': True})


if __name__ == '__main__':
    main()
