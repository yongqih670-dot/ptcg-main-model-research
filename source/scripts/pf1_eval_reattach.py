"""Reconnect one registered PF1 evaluation without staging or relaunching it."""

from datetime import datetime
from pathlib import Path
import argparse
import json
import os
import re
import sys
import time
import traceback

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, read_series, sha256, utcnow
from ptcg_lab.pf1_local_storage import book_and_admit
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from pb2_hdd4_artifact_job import collect, inspect_existing_job
from pb2_remote_transport import bounded_rpc, render
from scripts.pf1_sequence import LP, SP, evaluate_all, ref, save, state

JOB_LOCK = ROOT / 'research/autonomy/job.lock'
REATTACH_LOCK = JOB_LOCK.with_name('pf1-evaluation-reattach.lock')
REATTACH_SOURCES = {'scripts/pf1_eval_reattach.py', 'scripts/pb2_hdd4_artifact_job.py', 'scripts/pf1_sequence.py'}


def assert_exited(identity):
    if not identity:
        return
    pid = identity.get('pid', identity.get('child_pid'))
    try:
        birth = psutil.Process(pid).create_time()
    except psutil.NoSuchProcess:
        return
    if abs(birth - identity['created']) < .01:
        raise RuntimeError(f'The original controller process {pid} is still present')


def bind_existing(run, parameters, handle, config, audit):
    script = render('''import json,os,pathlib
job=pathlib.Path(JOB);assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
assert json.loads((job/'parameters.json').read_bytes())==PARAMETERS
print(json.dumps({'parameters_exact':True}))
''', JOB=parameters['job'], PARAMETERS=parameters)
    assert bounded_rpc(config, script, audit, parameters['deadline_unix'], 35, True)['parameters_exact']
    return inspect_existing_job(config, audit, parameters, handle)


def close_original(run, registration, metrics, identity):
    s, phase = state()
    rid = run.name
    assert s['active_run_id'] == rid and phase['finite_executor'] == identity
    arm = registration['operation_config']['arm']
    folder = ROOT / registration['operation_config']['output_folder']
    assert metrics['schedule'] == phase['evaluation_schedule'] and metrics['arm'] == arm
    assert len(read_series(folder/'series.jsonl')) == metrics['series_returned']
    prior = phase['evaluation_progress'][arm]
    assert prior['series_returned'] <= metrics['series_returned']
    path = run/'attempts.json'
    if path.exists():
        attempt, = read_json(path)
        assert attempt['reconciled_from_existing_service'] and attempt['result'] == 'completed'
        elapsed = attempt['counted_execution_seconds']
    else:
        elapsed = time.time() - datetime.fromisoformat(registration['at']).timestamp()
        assert 0 < elapsed <= s['active_job']['limit_seconds']
        atomic_json(path, [{
            'attempt': 1, 'seconds': elapsed, 'verified_shared_wait_seconds': 0,
            'counted_execution_seconds': elapsed, 'exit_code': None,
            'original_local_exit_code_unknown': True, 'server_exit_code': 0,
            'result': 'completed', 'reconciled_from_existing_service': True,
            'time_basis': 'Original registration UTC through verified artifact return, including controller absence',
            'all_original_failed_costs_retained': True,
        }])
    phase['CPU_seconds_charged'] += elapsed
    s['budget_used']['cpu_job_wall_hours'] += elapsed / 3600
    phase['last_evaluation_run_id'] = rid
    phase['evaluation_progress'][arm] = {
        'last_run_id': rid, 'raw_count': int(registration['key'].rsplit('_',1)[1]),
        'series_returned': metrics['series_returned'], 'complete': metrics['complete'],
        'CPU_seconds': prior.get('CPU_seconds',0) + elapsed, 'metrics': ref(run/'metrics.json'),
    }
    # Bind future jobs to the repaired collector only after the sealed job has
    # returned under its original input capsule.
    by_path = {row['path']: row for row in phase['source_hashes']}
    for name in sorted(REATTACH_SOURCES):
        by_path[name] = ref(ROOT/name)
    phase['source_hashes'] = list(by_path.values())
    s.update(active_run_id=None, active_job=None, next_action='Finish the remaining frozen PF1 evaluations and archive their comparison.')
    save(s)
    latest = read_json(LP)
    latest['active_cost_not_finalized'] = False
    atomic_json(LP, latest)
    assert read_json(JOB_LOCK)['run_id'] == rid
    JOB_LOCK.unlink()
    book_and_admit(ROOT)
    print(json.dumps({'run_id':rid,'returned_BO3':metrics['series_returned'],'CPU_seconds':elapsed}), flush=True)


def reattach():
    s, phase = state()
    rid = s['active_run_id']
    assert re.fullmatch(r'\d{8}T\d{6}Z_pf1-eval_(D|S3|S4)_\d+_[0-9a-f]{6}', rid or '')
    assert rid in phase['evaluation_run_ids'] and s['controller_thread_id'] == phase['controller_thread_id']
    run = ROOT/'runs'/rid
    previous = phase['finite_executor']
    active = s['active_job']
    lock = read_json(JOB_LOCK)
    for old in [previous, active, lock, read_json(run/'process.json')]:
        assert_exited(old)
    assert active['run_id'] == lock['run_id'] == rid and active['compute_kind'] == 'cpu'

    registration = read_json(run/'config.json')
    capsule = read_json(run/'SOURCE_INPUTS.json')
    parameters = capsule['parameters']
    assert registration['role'] == 'evaluation' and registration['authority'] == phase['authority']
    assert parameters['case'] == 'PF1_evaluation' and parameters['forward_phase'] == 'PF1'
    assert parameters['job'] == ACTIVE + '/jobs/' + rid and parameters['project_id'] == PROJECT
    assert parameters['schedule'] == phase['evaluation_schedule']
    arm = registration['operation_config']['arm']
    assert arm in ('D','S3','S4') and parameters['arm'] == arm
    assert parameters['output_folder'] == registration['operation_config']['output_folder']
    assert sha256(run/'frozen-inputs.zip') == capsule['zip_sha256']

    deadline = parameters['deadline_unix']
    outer = active.get('reattached_outer_deadline') or (previous or {})['deadline_unix']
    assert time.time()+120 < deadline <= outer
    handle = read_json(run/'remote-job.json')
    assert handle['unit'] == f"ptcg-hybrid-prepare-cpu-{rid.rsplit('_',1)[1]}.service"
    config = {**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'), 'PF1_live_control_retry':True}
    audit = run/'evaluation-reattach'/str(time.time_ns())
    audit.mkdir(parents=True)
    observation = bind_existing(run, parameters, handle, config, audit)
    for name, path in [('state-before.json',SP),('continuation-before.json',LP),('lock-before.json',JOB_LOCK),('poll-before.json',run/'progress.json')]:
        if path.exists(): (audit/name).write_bytes(path.read_bytes())

    identity = {'pid':os.getpid(),'created':psutil.Process().create_time(),'deadline_unix':outer,
                'kind':'PF1_single_local_finite_sequence','no_offline_delegation':True}
    local = {**active,'pid':identity['pid'],'created':identity['created'],'reattached_outer_deadline':outer}
    proof = audit/'ATTACHMENT.json'
    atomic_json(proof, {'at':utcnow(),'run_id':rid,'prior_local_processes_absent':True,
        'original_handle':handle,'original_source_inputs':ref(run/'SOURCE_INPUTS.json'),
        'original_job_deadline_unix':deadline,'old_finite_deadline_unix':outer,
        'attached_without_starting_another_service':True,'first_observation':observation,'local':identity})
    phase['finite_executor'] = identity
    phase.setdefault('evaluation_control_attachments',[]).append(ref(proof))
    phase['evaluation_live_progress'] = {'run_id':rid,**observation.get('progress',{})}
    s.update(active_job=local, next_action=f'Monitor and archive the existing {arm} evaluation, then continue the frozen comparison.')
    save(s)
    atomic_json(JOB_LOCK, local)
    print(json.dumps({'run_id':rid,'reattached':True,'same_service':handle,'BO3':observation.get('progress',{}).get('series_returned')}), flush=True)
    try:
        metrics = collect(ROOT,run,config,parameters,handle,[parameters['output_folder']],audit=audit)
        close_original(run, registration, metrics, identity)
        if metrics['summary']['errors']:
            raise RuntimeError('The original evaluation returned an error. Keep all returned evidence for diagnosis.')
        evaluate_all(outer)
        from scripts.pf1_report import main as report
        report()
    except BaseException:
        atomic_json(audit/'LOCAL_CONTROLLER_ERROR.json', {'at':utcnow(),'run_id':rid,'traceback':traceback.format_exc()})
        raise
    finally:
        s, phase = state()
        # Leave the original ticket and the owner identity recoverable if the
        # transfer or control channel fails before this job has been closed.
        if phase['finite_executor'] == identity and not s['active_run_id']:
            phase['finite_executor'] = None
            save(s)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    with exclusive(REATTACH_LOCK):
        reattach()


if __name__ == '__main__':
    main()
