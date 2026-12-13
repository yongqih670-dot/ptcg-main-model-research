"""Recover original S0 result bytes; never start an engine, policy or training."""
from pathlib import Path
import argparse
import collections
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, read_series, sha256, utcnow
from scripts.ptcg_ssh_transfer import approved_ssh_command, resume_archive


def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}


def absent_original_process(identity):
    if not identity or not psutil.pid_exists(identity['pid']):
        return True
    return abs(psutil.Process(identity['pid']).create_time()-identity['created']) >= 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    args = parser.parse_args()
    assert os.environ['PTCG_HS1_RUN'] == args.run
    run = ROOT/'runs'/args.run
    cfg = read_json(run/'config.json')['operation_config']
    original = ROOT/'runs'/cfg['source_run']
    repair = ROOT/cfg['repair_folder']
    assert cfg['source_run'] == '20261116T133728Z_hs1-search_native_5454c4'
    expected = read_json(original/'ARTIFACT_SOURCE_IDENTITY.json')
    terminal = read_json(original/'remote-terminal.json')
    handle = read_json(original/'remote-job.json')
    assert terminal['terminal'] and terminal['properties']['Result'] == 'success'
    assert terminal['properties']['ExecMainStatus'] == '0'
    assert terminal['metrics']['complete'] and terminal['metrics']['candidate_id'] == 'S0'
    source_attempt_hash = sha256(original/'attempts.json')
    source_error_hash = sha256(original/'stderr.log')
    package = original/'artifacts.zip'
    prefix_bytes = package.stat().st_size
    prefix_hash = sha256(package)
    atomic_json(run/'ORIGINAL_FAILURE_AND_PREFIX.json', {'at': utcnow(), 'original_run': cfg['source_run'],
        'original_attempts': ref(original/'attempts.json'), 'original_error': ref(original/'stderr.log'),
        'initial_archive_prefix_bytes': prefix_bytes, 'initial_archive_prefix_sha256': prefix_hash,
        'expected_complete_archive': expected, 'no_original_failure_or_fee_rewritten': True})
    configuration = read_json(ROOT/'configs/pb2-opponent-bc-science-012.json')
    remote = '/srv/storage4/project_user/ptcg-hybrid-v3/jobs/'+cfg['source_run']+'/artifacts.zip'
    parameters = {'handle': handle, 'path': remote, 'expected': expected, 'prefix_bytes': prefix_bytes,
                  'prefix_sha256': prefix_hash}
    probe = r'''import pathlib,json,os,hashlib,subprocess,signal
signal.alarm(45);p=PARAMETERS;h=p['handle'];path=pathlib.Path(p['path'])
assert path.resolve()==path and path.stat().st_uid==os.getuid()==1005
x=subprocess.run(['systemctl','--user','show',h['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10)
d=dict(v.split('=',1) for v in x.stdout.splitlines() if '=' in v)
assert d['InvocationID']==h['invocation_id'] and d['ExecMainStartTimestampMonotonic']==h['start_monotonic']
assert d['Result']=='success' and d['ExecMainStatus']=='0' and d['SubState']=='exited'
if d.get('ControlGroup'):
 cg=pathlib.Path('/sys/fs/cgroup')/d['ControlGroup'].lstrip('/');assert not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
full=hashlib.sha256();prefix=hashlib.sha256();n=0
with path.open('rb') as f:
 for block in iter(lambda:f.read(4*1024*1024),b''):
  full.update(block)
  if n<p['prefix_bytes']:prefix.update(block[:p['prefix_bytes']-n])
  n+=len(block)
assert n==p['expected']['bytes'] and full.hexdigest()==p['expected']['sha256']
assert prefix.hexdigest()==p['prefix_sha256']
metrics=json.loads((path.parent/'metrics.json').read_text())
assert metrics['complete'] and metrics['candidate_id']=='S0' and metrics['series_returned']==410
print(json.dumps({'bytes':n,'sha256':full.hexdigest(),'prefix_bytes':p['prefix_bytes'],'prefix_sha256':prefix.hexdigest(),'service':d,'metrics':metrics,'read_only_original_source':True}))
'''.replace('PARAMETERS', repr(parameters))
    observed = subprocess.run(approved_ssh_command(configuration), input=probe, text=True,
                              encoding='utf-8', capture_output=True, timeout=55)
    assert observed.returncode == 0, observed.stderr[-2000:]
    source = json.loads(observed.stdout)
    assert source['metrics'] == terminal['metrics']
    atomic_json(run/'REMOTE_SOURCE_VERIFIED.json', source)
    deadline = float(os.environ['PTCG_PB2_DEADLINE'])
    transfer = resume_archive(configuration, ROOT, run, remote, package, expected,
                              deadline, max(1, int(deadline-time.time()-60)))
    with package.open('rb') as f:
        h = hashlib.sha256()
        remaining = prefix_bytes
        while remaining:
            block = f.read(min(1024*1024, remaining));assert block
            h.update(block);remaining -= len(block)
    assert h.hexdigest() == prefix_hash
    output_relative = cfg['output_folder']
    output = ROOT/output_relative
    stage = run/'staging'
    stage.mkdir(exist_ok=False)
    with zipfile.ZipFile(package) as archive:
        items = archive.infolist()
        assert len(items) <= 50000 and sum(v.file_size for v in items) <= 8*2**30
        assert len({v.filename for v in items}) == len(items)
        for item in items:
            relative = Path(item.filename)
            assert not relative.is_absolute() and '..' not in relative.parts
            assert relative.as_posix().startswith(output_relative.rstrip('/')+'/')
            assert (item.external_attr >> 16) & 0o170000 != 0o120000
            target = stage/relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if not item.is_dir():
                with archive.open(item) as incoming, target.open('xb') as returned:
                    shutil.copyfileobj(incoming, returned, 1024*1024)
    staged_output = stage/output_relative
    metrics = read_json(staged_output/'metrics.json')
    rows = read_series(staged_output/'series.jsonl')
    assert metrics == source['metrics'] and len(rows) == 410 and metrics['complete']
    schedule_ref = metrics['schedule']
    assert sha256(ROOT/schedule_ref['path']) == schedule_ref['sha256']
    schedule = read_json(ROOT/schedule_ref['path'])
    tasks = {r['series_id']: r for r in schedule['tasks']['S0']}
    assert len({r['series_id'] for r in rows}) == len(rows) == len(tasks)
    results = collections.Counter()
    seats = collections.Counter()
    for row in rows:
        task = tasks[row['series_id']]
        assert row['candidate_id'] == 'S0' and row['opponent_id'] == task['opponent_id']
        assert row['candidate_seat'] == row['series_id'] % 2 and row['statuses'] == ['DONE', 'DONE']
        assert row['result'] in ('win', 'draw', 'loss')
        assert not row['policy_invalid_count'] and not row['internal_random_fallback_count']
        results[row['result']] += 1;seats[row['candidate_seat']] += 1
    assert (results['win'], results['draw'], results['loss']) == (304, 0, 106)
    assert seats == {0: 205, 1: 205}
    assert all(metrics['summary'][key] == 0 for key in ('errors', 'invalid_actions', 'internal_random_fallbacks', 'timeouts'))
    existing_series = output/'series.jsonl'
    old_prefix = existing_series.read_bytes()
    assert (staged_output/'series.jsonl').read_bytes().startswith(old_prefix)
    changed = []
    for incoming in staged_output.rglob('*'):
        if not incoming.is_file():
            continue
        relative = incoming.relative_to(staged_output)
        destination = output/relative
        if destination.exists() and sha256(destination) != sha256(incoming):
            assert relative.as_posix() in ('metrics.json', 'series.jsonl')
            backup = run/'before-output'/relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(destination, backup)
            changed.append(relative.as_posix())
    for incoming in staged_output.rglob('*'):
        if not incoming.is_file():
            continue
        destination = output/incoming.relative_to(staged_output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists() and sha256(destination) == sha256(incoming):
            continue
        temporary = destination.with_name(destination.name+'.archive-recovered-incoming')
        assert not temporary.exists()
        shutil.copyfile(incoming, temporary)
        os.replace(temporary, destination)
    assert sha256(original/'attempts.json') == source_attempt_hash
    assert sha256(original/'stderr.log') == source_error_hash
    recovered = {'at': utcnow(), 'complete': True, 'accepted': True,
        'case': 'HS1_original_S0_archive_recovery_only', 'source_run': cfg['source_run'],
        'source_original_failure_preserved': True, 'source_archive': expected,
        'source_terminal': ref(original/'remote-terminal.json'), 'original_334_series_prefix_exact': True,
        'actual_complete_BO3': 410, 'new_BO3': 0, 'new_optimizer_steps': 0,
        'summary': metrics['summary'], 'transfer': ref(run/'RESUMED_TRANSFER.json'),
        'source_identity': ref(run/'REMOTE_SOURCE_VERIFIED.json'),
        'metrics': ref(output/'metrics.json'), 'series': ref(output/'series.jsonl'),
        'changed_output_files_with_original_bytes_backed_up': changed,
        'no_new_S1_S2_PPO_or_Goal_started': True}
    atomic_json(run/'metrics.json', recovered)
    atomic_json(repair/'ORIGINAL_S0_ARCHIVE_RECOVERED.json', recovered)
    state_path = ROOT/'research/autonomy/state.json'
    state = read_json(state_path)
    assert state['active_run_id'] == args.run
    phase = state['forward_phases']['HS1']
    assert phase['last_evaluation_run_id'] == cfg['source_run']
    finite = phase.get('search_finite_sequence')
    handover = phase.get('pending_search_finite_handover')
    assert absent_original_process(finite)
    assert absent_original_process((handover or {}).get('waiting_process'))
    phase.setdefault('search_completed', {})['S0'] = {'run_id': cfg['source_run'],
        'metrics': recovered['metrics'], 'series': recovered['series'],
        'archive_recovery_run_id': args.run, 'archive_recovery': ref(repair/'ORIGINAL_S0_ARCHIVE_RECOVERED.json')}
    phase.setdefault('search_finite_sequence_history', []).append({'identity': finite,
        'stopped_handover': handover, 'archive_recovery': ref(repair/'ORIGINAL_S0_ARCHIVE_RECOVERED.json'),
        'old_stopped_controller_references_retired_after_complete_original_output_recovery': True})
    phase['search_finite_sequence'] = None
    phase['pending_search_finite_handover'] = None
    phase['active_stage'] = 'S0_archived_ready_for_S1'
    phase['next_action'] = 'Original S0 full410 result and archive recovered; original controller may continue frozen S1/S2. No PPO admission.'
    phase['latest_S0_archive_recovery'] = ref(repair/'ORIGINAL_S0_ARCHIVE_RECOVERED.json')
    atomic_json(state_path, state)
    print(json.dumps({'original_S0_complete': 410, 'wins': 304, 'losses': 106,
                      'full_archive_verified': True, 'new_BO3': 0, 'new_optimizer_steps': 0}), flush=True)


if __name__ == '__main__':
    main()
