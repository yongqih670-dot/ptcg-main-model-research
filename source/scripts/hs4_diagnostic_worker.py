"""Linux worker for the CPU-only HS4 case. Never serves a policy endpoint."""
import hashlib
import os
from pathlib import Path
import shutil
import sys
import time
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.server_workspace import inside, owned_root
from scripts.hs4_diagnostic import run
from scripts.hs4_register import verify


def verified_source(job, root, item, deadline):
    local_path = Path(item['path'])
    if len(local_path.parts) != 3 or local_path.parts[0] != 'runs' or local_path.name != 'artifacts.zip':
        raise ValueError('Unexpected local reference for resident source archive')
    source = inside(root, root / 'jobs' / local_path.parts[1] / local_path.name)
    if source.parent.parent != job.parent or source.name != 'artifacts.zip' or source.stat().st_size != item['bytes']:
        raise ValueError('Resident source archive identity differs')
    began, size = time.monotonic(), 0
    digest = hashlib.sha256()
    with source.open('rb') as stream:
        while block := stream.read(2**20):
            if time.time() >= deadline:
                raise TimeoutError('Archive verification reached the ticket deadline')
            digest.update(block)
            size += len(block)
            delay = size / (16 * 2**20) - (time.monotonic() - began)
            if delay > 0:
                time.sleep(delay)
    if digest.hexdigest() != item['sha256'] or size != item['bytes']:
        raise ValueError('Resident archive failed full hash verification')
    return source


def main():
    parameters = read_json(Path(sys.argv[1]))
    if parameters['case'] != 'HS4_hand_diagnostic' or parameters['compute_kind'] != 'cpu' or parameters['CPU_cores'] != 1:
        raise ValueError('Invalid CPU-only HS4 workload')
    root = owned_root(parameters['project_root'], parameters['project_id'])
    job = inside(root, Path(parameters['job']))
    if job.parent != root / 'jobs' or job != ROOT.parent or os.environ.get('CUDA_VISIBLE_DEVICES') != '':
        raise ValueError('HS4 working root or CUDA isolation differs')
    capacity = read_json(job / 'capacity-admission.json')
    if capacity['forward_phase'] != 'HS4' or capacity['forecast_growth_bytes'] != parameters['reserved_future_bytes']:
        raise ValueError('HS4 capacity admission differs')
    output = inside(ROOT, ROOT / parameters['output'])
    output.mkdir(parents=True)
    deadline = parameters['work_deadline_unix']
    roster = read_json(verify(parameters['roster']))
    verify(parameters['protocol'])
    atomic_json(job / 'progress.json', {'at': utcnow(), 'stage': 'full_resident_source_hash_verification', 'series_done': 0})
    sources = [verified_source(job, root, item, deadline) for item in roster['source_archives']]

    def progress(row):
        if shutil.disk_usage(root).free < 20 * 2**30 + 64 * 2**20:
            raise OSError('Physical disk reserve reached')
        if sum(path.stat().st_size for path in output.rglob('*') if path.is_file()) > 48 * 2**20:
            raise OSError('Diagnostic workspace output bound reached')
        atomic_json(job / 'progress.json', row)

    repair_protocol = parameters.get('repair_protocol')
    engineering = run('engineering', output / 'linux-engineering', min(deadline, time.time() + 900),
                      sources, progress, repair_protocol)
    excluded = set()
    if repair_protocol:
        gate = read_json(verify(repair_protocol))['development_acceptance']
        if (engineering['joint_selector_fixture_coverage'] < gate['joint_fixture_coverage_min']
                or engineering['ESS']['min_final'] < gate['minimum_final_ESS']
                or any(key.endswith(':native_root_incompatible') for key in engineering['root_status_counts'])):
            raise ValueError('Linux repair fixtures did not meet preregistered structural acceptance')
        excluded = set(read_json(verify(parameters['exclusion_keys']))['keys'])
    diagnostic = run('diagnostic', output / 'diagnostic', deadline, sources, progress, repair_protocol, excluded)
    if diagnostic['series_done'] != 410:
        raise ValueError('The full frozen diagnostic cohort did not finish')
    metrics = {**diagnostic, 'case': parameters['case'], 'complete': True, 'linux_engineering': engineering,
                'diagnostic_only': True, 'optimizer_steps': 0, 'new_formal_BO3': 0, 'original_resident_bytes_reused': sum(x['bytes'] for x in roster['source_archives'])}
    atomic_json(output / 'metrics.json', metrics)
    with ZipFile(job / 'artifacts.zip', 'x', compression=ZIP_DEFLATED, compresslevel=1) as archive:
        for path in sorted(output.rglob('*')):
            if path.is_file():
                archive.write(path, path.relative_to(ROOT).as_posix())
    atomic_json(job / 'metrics.json', metrics)


if __name__ == '__main__':
    main()
