"""Submit the frozen fit or independent holdout through the owned CPU runner."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
from uuid import uuid4

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from scripts.hs4_register import AUTONOMY, BASE, OWNER, ref, verify
from scripts.hs4_run_local import save
from pb2_hdd4_artifact_job import execute

FOLDER = BASE / 'response-20261123'
PRESSURE = BASE / 'pressure-20261123'
GROWTH = 384 * 2**20
PRIOR_RUN = '20261122T160023Z_hs4-retest_125721'


def admit_holdout():
    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        state = read_json(AUTONOMY / 'state.json')
        phase = state['forward_phases']['HS4']['pressure']
        if (state['controller_thread_id'] != OWNER or phase['status'] != 'source_archived'
                or state['active_job'] or state['active_run_id'] or (AUTONOMY / 'job.lock').exists()):
            raise ValueError('Only an idle controller with a sealed source can admit the pressure holdout')
        contract = read_json(verify(phase['forward_contract']))
        schedule = read_json(verify(contract['fresh_schedule']))
        run = ROOT / 'runs' / phase['runs']['source']
        terminal, handle, download = (read_json(run / name) for name in
            ('remote-terminal.json', 'remote-job.json', 'ARTIFACT_DOWNLOAD.json'))
        props = terminal['properties']
        # The owned terminal poll verifies that a retained cgroup path has no processes.
        if (not terminal['terminal'] or props['InvocationID'] != handle['invocation_id']
                or props['ExecMainStartTimestampMonotonic'] != handle['start_monotonic']
                or (props['ActiveState'] != 'inactive' and props['SubState'] != 'exited')
                or props['Result'] != 'success' or props['ExecMainStatus'] != '0' or download['exit_code'] != 0):
            raise ValueError('Original remote source terminal or archive identity differs')
        archive = ref(run / 'artifacts.zip')
        if archive['sha256'] != download['sha256'] or (ROOT / archive['path']).stat().st_size != download['bytes']:
            raise ValueError('Returned source archive bytes differ from the original')
        metrics = read_json(verify(phase['source_metrics']))
        slots = read_json(verify(metrics['slot_manifest']))
        subjects = slots['subjects']
        actual = Counter((row['opponent_id'], row['candidate_seat']) for row in subjects)
        expected = {(row['opponent_id'], seat): row['BO3']//2 for row in schedule['opponents'] for seat in (0, 1)}
        size = contract['holdout']['sources']
        if (metrics != terminal['metrics'] or not metrics['complete'] or not metrics['fresh_sources_only'] or metrics['formal_BO3']
                or metrics['schedule'] != contract['fresh_schedule'] or slots['schedule'] != contract['fresh_schedule']
                or metrics['source_BO3'] != size or slots['formal_evaluation_credit']
                or not slots['all_episodes_verified_normal_complete'] or len(subjects) != size
                or {row['series_id'] for row in subjects} != set(range(size)) or actual != expected):
            raise ValueError('Independent source slot count or opponent/seat allocation differs')
        state['budget_used']['raw_replay_download_gib'] += download['bytes']/2**30
        phase.update(status='pholdout_admitted', fresh_source_archive=archive, fresh_source_download_bytes=download['bytes'],
                     fresh_source_terminal=ref(run / 'remote-terminal.json'))
        state.update(current_phase='HS4_PRESSURE_HOLDOUT_ADMITTED',
                     next_action='Execute the frozen one-pass blind high-pressure holdout')
        save(state)
        print(json.dumps({'fresh_source_BO3': size, 'opponents': len(expected)//2, 'source_archive': archive}), flush=True)


def run(mode):
    state_path = AUTONOMY / 'state.json'
    lock = AUTONOMY / 'job.lock'
    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        state, policy = read_json(state_path), read_json(AUTONOMY / 'policy.json')
        pressure = mode not in ('fit', 'holdout')
        h = state['forward_phases']['HS4']['pressure' if pressure else 'response']
        expected = {'fit': 'fit_admitted', 'holdout': 'fit_archived', 'probe': 'probe_admitted', 'pfit': 'pfit_admitted',
                    'source': 'source_admitted', 'pholdout': 'pholdout_admitted'}[mode]
        if (state['controller_thread_id'] != OWNER or state['active_job'] or state['active_run_id'] or lock.exists()
                or h['status'] != expected or mode in h['runs']):
            raise ValueError('Response stage does not own an idle admitted job slot')
        protocol = read_json(verify(h['protocol']))
        verify(h['authority'])
        verify(h['preflight'])
        forward = pressure and mode != 'probe'
        run_contract = read_json(verify(h['forward_contract'])) if forward else protocol
        deadline_seconds = run_contract['runtime'][mode + '_ticket_seconds']
        growth = 1536 * 2**20 if mode == 'source' else GROWTH
        used = state['budget_used']; budget = policy['budget']
        if (used['cpu_job_wall_hours'] + deadline_seconds / 3600 > budget['cpu_job_wall_hours_max'] - budget['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments'] + 1 > budget['executed_research_experiments_max'] - policy['stopping']['new_raw_research_runs_reserved_final']
                or used['new_workspace_artifacts_gib'] + growth / 2**30 > budget['new_workspace_artifacts_gib_max']
                or shutil.disk_usage(ROOT).free < budget['disk_free_gib_min'] * 2**30 + growth):
            raise ValueError('The response ticket exceeds protected project headroom')
        started = time.monotonic()
        deadline = time.time() + deadline_seconds
        label = ('pressure-' if pressure else 'response-') + (mode[1:] if mode in ('pfit','pholdout') else mode)
        run_id = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + f'_hs4-{label}_' + uuid4().hex[:6]
        run_dir = ROOT / 'runs' / run_id
        run_dir.mkdir()
        output = ((PRESSURE if pressure else FOLDER) / run_id).relative_to(ROOT).as_posix()
        profile = read_json(ROOT / 'runs' / PRIOR_RUN / 'HS4_DIAGNOSTIC_STORAGE.json')
        case = 'HS4_' + label.replace('-', '_')
        profile.update(authority=h['authority'], authority_canonical_sha256=hashlib.sha256(
            json.dumps(h['authority'], sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
            allowed_cases=[case], scope='Owned HS4 response CPU case, same numeric ceiling')
        capacity = run_dir / 'HS4_RESPONSE_STORAGE.json'
        atomic_json(capacity, profile)
        h['diagnostic_storage_profile'] = ref(capacity)
        roster = read_json(verify(protocol['source_roster']))
        files = {f.relative_to(ROOT).as_posix(): f for f in (ROOT / 'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
        references = [h['authority'], h['protocol'], protocol['source_roster'], protocol['card_metadata']]
        names = ['scripts/hs4_register.py', 'scripts/hs4_diagnostic.py', 'scripts/hs4_diagnostic_worker.py',
                 'scripts/hs4_response_fit.py']
        if pressure:
            references.extend([protocol['development_cohort'], protocol['response_model'], protocol['repair_protocol'],
                               roster['HS3_search_schedule'], roster['HS2_predictor'], roster['linux_native']])
        else:
            references.extend([protocol['component_sources'], protocol['exclusion_index']])
        if forward:
            references.append(h['forward_contract'])
        if mode == 'pfit':
            references.extend([run_contract['component_sources'], run_contract['exclusion_index'], run_contract['training']['initialize_from']])
        if mode == 'source':
            references.append(run_contract['fresh_schedule'])
            schedule = read_json(verify(run_contract['fresh_schedule']))
            for spec in [schedule['A'], *(row['policy'] for row in schedule['opponents'])]:
                for name, digest in spec['files'].items():
                    path = spec['path'] + '/' + name
                    files[path] = verify({'path': path, 'sha256': digest})
        worker = 'scripts/hs4_' + label.replace('-', '_') + '.py'
        if worker not in names:
            names.append(worker)
        if mode in ('holdout', 'pholdout'):
            fitted = 'pfit_metrics' if mode == 'pholdout' else 'fit_metrics'
            trained = read_json(verify(h[fitted]))
            if not trained['cold_reload_exact_tuning'] or not trained['optimizer_steps'] or trained['component_holdout_reads']:
                raise ValueError('Unverified or contaminated prior fit')
            acceptance = read_json(verify(h['native_acceptance']))
            if acceptance['holdout_sources_opened'] or acceptance['selected_model'] != trained['selected']['checkpoint']:
                raise ValueError('Native acceptance does not bind the selected original model')
            for frozen_runtime in acceptance['runtime']:
                verify(frozen_runtime)
            references.extend([trained['selected']['checkpoint'], trained['corpus'], protocol['repair_protocol'],
                roster['protocol'], roster['HS3_search_schedule'], roster['HS2_predictor'], roster['linux_native']])
            if mode == 'pholdout':
                new_sources = read_json(verify(h['source_metrics']))
                if not new_sources['complete'] or not new_sources['fresh_sources_only'] or new_sources['schedule'] != run_contract['fresh_schedule']:
                    raise ValueError('Fresh independent pressure sources are not sealed')
                references.extend([run_contract['fresh_schedule'], new_sources['slot_manifest'], run_contract['exclusion_index'],
                    run_contract['original_fit_corpus'], run_contract['response_model'], run_contract['base_diagnostic_protocol']])
                names.append('scripts/hs4_response_holdout.py')
            for name, digest in roster['A']['files'].items():
                path = roster['A']['path'] + '/' + name
                files[path] = verify({'path': path, 'sha256': digest})
        for item in references:
            files[item['path']] = verify(item)
        files.update({name: ROOT / name for name in names})
        cache = read_json(ROOT / 'runs' / PRIOR_RUN / 'SOURCE_INPUTS.json')['files']
        cache = [{'run_id': PRIOR_RUN, 'file_map': [item for item in cache if item['path'] in files]}]
        if mode == 'source':
            archive_source = '20261122T041111Z_ac1-eval_A_2bbe6c'
            refs = read_json(ROOT/'runs'/archive_source/'SOURCE_INPUTS.json')['files']
            cache.append({'run_id': archive_source, 'file_map': [item for item in refs if item['path'] in files]})
        parameters = {'case': case, 'forward_phase': 'HS4', 'compute_kind': 'cpu', 'CPU_cores': 2 if mode=='source' else 1,
            'project_root': ACTIVE, 'project_id': PROJECT, 'job_seconds_max': deadline_seconds,
            'work_deadline_unix': deadline - (1200 if mode=='source' else 600),
            'download_seconds_max': 1000 if mode=='source' else 450, 'poll_seconds': 30,
            'reserved_future_bytes': growth, 'total_staging_growth_bytes': growth,
            'artifact_bytes_max': 1024 * 2**20 if mode=='source' else 128 * 2**20,
            'hs1_storage_profile': profile, 'output': output, 'response_protocol': h['protocol']}
        if mode == 'source':
            parameters['fresh_schedule'] = run_contract['fresh_schedule']
        if forward:
            parameters['worker_contract'] = h['forward_contract']
        if mode in ('holdout', 'pholdout'):
            parameters.update(selected_checkpoint=trained['selected']['checkpoint'], trained_corpus=trained['corpus'])
        if mode == 'pholdout':
            source_archive = ROOT/'runs'/h['runs']['source']/'artifacts.zip'
            download = read_json(source_archive.with_name('ARTIFACT_DOWNLOAD.json'))
            if download['exit_code'] != 0 or source_archive.stat().st_size != download['bytes']:
                raise ValueError('Fresh source archive transfer did not pass')
            parameters.update(fresh_slot_manifest=new_sources['slot_manifest'], archive_references=[
                {'path': source_archive.relative_to(ROOT).as_posix(), 'sha256': download['sha256'], 'bytes': download['bytes']}])
        identity = {'run_id': run_id, 'pid': os.getpid(), 'created': psutil.Process().create_time(), 'compute_kind': 'cpu',
                    'limit_seconds': deadline_seconds, 'job_kind': case}
        os.environ['PTCG_PB2_DEADLINE'] = str(deadline)
        with lock.open('x', encoding='utf-8') as stream:
            json.dump(identity, stream)
        atomic_json(run_dir / 'REGISTRATION.json', {'at': utcnow(), 'identity': identity, 'deadline_unix': deadline,
            'protocol': h['protocol'], 'authority': h['authority'], 'output': output,
            'source_worker': ref(ROOT / worker)})
        h['runs'][mode] = run_id
        h['status'] = mode + '_active'
        used['executed_research_experiments'] += 1
        state['research_stage']['regular_raw_runs'] += 1
        state.update(active_run_id=run_id, active_job=identity, current_phase='HS4_' + label.replace('-', '_').upper(),
                     next_action='Running the frozen response ' + mode + ' job')
        save(state)
        print(json.dumps(identity), flush=True)
        try:
            config = read_json(ROOT / 'configs/ac1-native-ppo-003.json')
            result = execute(ROOT, run_dir, config, parameters, files, worker, [output], cache)
        except Exception as exc:
            atomic_json(run_dir / 'CONTROL_ERROR.json', {'at': utcnow(), 'error_type': type(exc).__name__, 'error': str(exc),
                        'needs_verified_terminal_reconciliation': True})
            raise
        elapsed = time.monotonic() - started
        attempts = run_dir / 'attempts.json'
        atomic_json(attempts, [{'attempt': 1, 'result': 'completed', 'counted_execution_seconds': elapsed, 'GPU_seconds': 0}])
        used['cpu_job_wall_hours'] += elapsed / 3600
        used['new_workspace_artifacts_gib'] += sum(path.stat().st_size for parent in (run_dir, ROOT / output)
            for path in parent.rglob('*') if path.is_file()) / 2**30
        h.update(status=mode + '_archived', **{mode+'_metrics': ref(run_dir / 'metrics.json'), mode+'_attempt': ref(attempts)})
        state.update(active_run_id=None, active_job=None, current_phase='HS4_' + label.replace('-', '_').upper() + '_ARCHIVED',
                     last_run_id=run_id, next_action='Proceed through the registered response component gates.')
        save(state)
        if read_json(lock) != identity:
            raise ValueError('Local job identity changed before archival')
        lock.unlink()
        print(json.dumps({'mode': mode, 'run_id': run_id, 'counted_CPU_seconds': elapsed,
                          'optimizer_steps': result.get('optimizer_steps', 0)}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('fit', 'holdout', 'probe', 'pfit', 'source', 'pholdout', 'admit-pholdout'))
    mode = parser.parse_args().mode
    if mode == 'admit-pholdout':
        admit_holdout()
    else:
        run(mode)
