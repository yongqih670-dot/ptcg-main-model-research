"""Read-only source/evidence verification. Does not import or launch training."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8-sig'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-server-resources', action='store_true')
    args = parser.parse_args()
    source = read('provenance/TR17_SOURCE_BINDINGS.json')
    checked = 0
    for relative, expected in source['included_source_sha256'].items():
        data = (ROOT / relative).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected: raise ValueError('Source changed: ' + relative)
        if relative.endswith('.py'): compile(data, relative, 'exec')
        checked += 1
    records = read('provenance/FROZEN_RECORDS.json')['records']
    for entry in records:
        data = (ROOT / entry['path']).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry['sha256']: raise ValueError('Frozen record changed: ' + entry['path'])
    for forbidden in ['research/autonomy/state.json', 'research/autonomy/policy.json', 'jobs', '.venv']:
        if (ROOT / forbidden).exists(): raise ValueError('Live runtime data in source-only repository: ' + forbidden)
    result = subprocess.run(['git', '--no-optional-locks', '-C', str(ROOT), 'status', '--porcelain'], check=True, capture_output=True, text=True)
    if result.stdout.strip(): raise ValueError('Git checkout differs from committed state: ' + result.stdout)
    resources = read('resources/EXTERNAL_RESOURCES.json')
    if args.check_server_resources:
        for run, entry in resources['required_jobs'].items():
            if not Path(entry['server_directory']).is_dir(): raise ValueError('Referenced input/recovery job missing: ' + run)
    print(json.dumps({'status': 'passed', 'source_files': checked, 'frozen_records': len(records),
                      'server_resource_directories_checked': len(resources['required_jobs']) if args.check_server_resources else 0,
                      'training_executed': False}))


if __name__ == '__main__': main()
