import datetime
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
REPO = HERE / 'code'


def git(*args):
    return subprocess.run(['git', '-C', str(REPO), *args], check=True, capture_output=True, text=True).stdout.strip()


precheck = json.loads((HERE / 'SERVER_PRECHECK.json').read_text(encoding='utf-8'))
assert not precheck['code_exists'] and all(precheck['job_exists'].values())
assert all(not x['failures'] for x in precheck['source_checks'].values())
validation = {'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'remote_original_source_precheck': precheck,
    'local_selected_regression': {'status': 'passed', 'tests_run': 4,
        'modules': ['tests.test_tr17_evaluation_seeds', 'tests.test_tr17_statistics', 'tests.test_tr17_optimizer_snapshot'],
        'runtime_seconds_reported_by_unittest': 6.281,
        'scope': 'source packaging regression, not a new scientific/native acceptance'},
    'existing_jobs_and_live_controller_untouched': True}
(REPO / 'provenance/ORGANIZATION_VALIDATION.json').write_text(json.dumps(validation, indent=2) + '\n', encoding='utf-8')
git('add', 'tools/verify_repository.py', 'provenance/ORGANIZATION_VALIDATION.json')
git('commit', '-m', 'Record server source checks and packaging regressions; add read-only verifier')
git('branch', '-f', 'experiment/tr17-a', 'HEAD')
git('branch', '-f', 'experiment/tr17-b', 'HEAD')
git('tag', 'mainline-organized-20261104')
assert not git('status', '--porcelain')
files = {}
for name in git('ls-files').splitlines():
    p = REPO / name
    assert p.is_file() and not p.is_symlink()
    files[name] = {'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'bytes': p.stat().st_size}
manifest = {'main_commit': git('rev-parse', 'HEAD'), 'baseline_commit': git('rev-parse', 'tr16-v107'),
    'branches': git('for-each-ref', '--format=%(refname:short) %(objectname)', 'refs/heads').splitlines(),
    'tags': git('tag', '--list').splitlines(), 'files': files,
    'source_only': True, 'server_target': '/srv/storage2/project_user/ptcg-hybrid-v3/code'}
buffer = io.BytesIO()
with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
    for path in sorted(REPO.rglob('*')):
        if path.is_file():
            assert not path.is_symlink()
            archive.add(path, arcname=path.relative_to(REPO).as_posix(), recursive=False)
payload = buffer.getvalue()
(HERE / 'code-repository.tar.gz').write_bytes(payload)
manifest['package_sha256'] = hashlib.sha256(payload).hexdigest()
manifest['package_bytes'] = len(payload)
(HERE / 'DEPLOYMENT_MANIFEST.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
print(json.dumps({k: v for k, v in manifest.items() if k != 'files'}))
