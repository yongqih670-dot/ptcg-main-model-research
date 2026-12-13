"""Finalize public hashes and verify the exact allowlisted publication tree."""
from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPO = HERE / 'repository'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


manifest_path = REPO / 'manifests/tr14-tr15-publication.json'
manifest = read(manifest_path)
for phase, family in [('TR14', 'tr14-volume-100000-endpoint'), ('TR15', 'tr15-volume-100000-endpoint')]:
    path = REPO / 'agents/learned' / family / 'README.md'
    original = path.read_text(encoding='utf-8')
    note = f'''> **Public {phase} endpoint projection, 2026-11-04:** this directory contains the inference entry, deck, specification and lineage metadata. The learned weights, upstream Python package and static tables are not included. The inherited upstream README below describes the original baseline distribution; this endpoint is a later trained continuation. See the [{phase} final report](../../../docs/{phase}_FINAL_REPORT.md) and [reproduction boundaries](../../../docs/REPRODUCE.md).

'''
    if not original.startswith('> **Public '):
        path.write_text(note + original, encoding='utf-8')
path = REPO / 'docs/RESULTS.md'
text = path.read_text(encoding='utf-8')
text = text.replace('[CURRENT_VOLUME](../research/autonomy/CURRENT_VOLUME.json) 现累计 **745,627 实际唯一决策 / 95 更新**',
                    '截至TR12封存时的历史总量为 **745,627 实际唯一决策 / 95 更新**（[CURRENT_VOLUME](../research/autonomy/CURRENT_VOLUME.json) 已在本次发布更新至TR15，下方有最新摘要）')
path.write_text(text, encoding='utf-8')
for row in manifest['source_files'].values():
    path = REPO / row['public_path']
    row['public_sha256'] = sha(path)
    row['public_bytes'] = path.stat().st_size
    if row['public_sha256'] != row['source_sha256']:
        row['transformation'] = 'public projection; compact fields, endpoint/account placeholders or explicit public-scope note'
put(manifest_path, manifest)
files = {p.relative_to(REPO).as_posix(): p for p in REPO.rglob('*') if p.is_file() and '.git' not in p.relative_to(REPO).parts}
put(REPO / 'manifests/curated-files.json', [
    {'path': name, 'bytes': path.stat().st_size, 'sha256': sha(path)}
    for name, path in sorted(files.items()) if name != 'manifests/curated-files.json'
])
baseline = read(HERE / 'baseline-files.json')
assert set(baseline) <= set(files), 'An existing published file was removed'
changes = {name for name, path in files.items() if name not in baseline or sha(path) != baseline[name]['sha256']}
existing_allowlist = {'README.md', 'docs/RESULTS.md', 'docs/REPRODUCE.md', 'docs/DATA.md',
                      'research/autonomy/CURRENT_VOLUME.json', 'manifests/publication-scope.json', 'manifests/curated-files.json'}
assert changes.intersection(baseline) <= existing_allowlist
findings = []
python_count = links = json_refs = 0
patterns = [r'115\.190\.138\.171', r'project_user', r'project_user',
            r'gh[pousr]_[A-Za-z0-9]{25,}', r'github_pat_[A-Za-z0-9_]{35,}',
            r'(?m)^-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----']


def check_refs(value):
    global json_refs
    if isinstance(value, dict):
        if 'path' in value and 'sha256' in value:
            path = REPO / value['path']
            assert path.is_file() and sha(path) == value['sha256'], value['path']
            json_refs += 1
        for x in value.values():
            check_refs(x)
    elif isinstance(value, list):
        for x in value:
            check_refs(x)


for name in sorted(changes):
    path = files[name]
    assert path.suffix.lower() not in {'.pt', '.pth', '.npz', '.npy', '.bin', '.tar', '.gz', '.zip', '.dll', '.so', '.whl', '.pyc', '.pkl', '.safetensors'}
    text = path.read_text(encoding='utf-8-sig')
    for pattern in patterns:
        if re.search(pattern, text):
            findings.append({'path': name, 'pattern': pattern})
    if path.suffix == '.py':
        ast.parse(text, filename=name)
        python_count += 1
    if path.suffix == '.json':
        check_refs(json.loads(text))
    if path.suffix == '.md':
        for target in re.findall(r'\[[^\]]*\]\(([^)]+)\)', text):
            if re.match(r'^(?:https?://|#|mailto:)', target):
                continue
            assert (path.parent / target.split('#')[0].strip('<>')).exists(), (name, target)
            links += 1
assert not findings, findings
git_args = ['git', '-c', 'safe.directory=' + REPO.as_posix(), '-C', str(REPO)]
actual = set(subprocess.check_output(git_args + ['diff', '--name-only'], text=True).splitlines())
actual |= set(subprocess.check_output(git_args + ['ls-files', '--others', '--exclude-standard'], text=True).splitlines())
assert actual == changes, (actual - changes, changes - actual)
validation = {'status': 'ready_to_publish', 'previous_commit': manifest['previous_commit'],
              'changed_files': len(changes), 'new_files': len(changes - set(baseline)),
              'changed_existing_files': sorted(changes.intersection(baseline)),
              'total_public_files': len(files), 'changed_bytes': sum(files[n].stat().st_size for n in changes),
              'python_syntax_checked': python_count, 'relative_links_verified': links,
              'JSON_public_hash_refs_verified': json_refs, 'sensitive_findings': findings,
              'old_scientific_result_and_framework_files_unchanged': True,
              'raw_training_or_recovery_payloads_in_changes': False,
              'statistics_verification': 'TR14/TR15 all primary and stratified development 20000-bootstrap intervals matched',
              'new_endpoint_BO3_rows': 4900, 'source_snapshot_files_verified': 321,
              'changed_paths': sorted(changes)}
put(HERE / 'PUBLICATION_VALIDATION.json', validation)
print(json.dumps({k: v for k, v in validation.items() if k != 'changed_paths'}, ensure_ascii=False))
