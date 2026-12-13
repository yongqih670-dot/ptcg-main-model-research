"""Run one registered native single-card timing pilot within the current budget."""
import json
import os
import math
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]

from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pf1_background import SERVER_SCHEMA, verify_bundle, verify_rollout
from ptcg_lab.pf1_regular_return import COMPACT_PROTOCOL, restore_original_representations
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from scripts.pb2_remote_transport import download_archive, render, upload_inputs
from scripts.pf1_parallel_acceptance import REMOTE_CONTROL, REMOTE_CONTROL_IMPORTS, REMOTE_SETUP
from scripts.pf1_e2e_worker import FIRST_SERIES, REGULAR_MINIMUM, REGULAR_SERIES_LIMIT, REGULAR_UPDATE, coverage_report
from scripts.ptcg_ssh_transfer import approved_ssh_command

SRC_RUN = ROOT / 'runs/20261119T051802Z_pf1-train_S4_003_455d97'
PRIOR_ENGINEERING = ROOT / 'runs/20261120T091820Z_pf1-cpu-topology_056111/RESULT.json'
FIRST_STARTUP_FAILURE = ROOT / 'runs/20261120T102752Z_pf1-native-timing_3f9204/RESULT.json'
PREPARED = ROOT / 'runs/20261120T102924Z_pf1-native-timing_2cd752'
BASELINE_PILOT = ROOT / 'runs/20261120T103213Z_pf1-native-timing_55074a'
BASELINE_ARCHIVE = BASELINE_PILOT / 'TERMINAL_ARCHIVE_RECOVERED.json'
CENSUS_COMPARISON = BASELINE_PILOT / 'CENSUS_READ_ONLY_COMPARISON.json'
REGULAR_BASELINE = BASELINE_PILOT / 'S4_REPRESENTATIVE_HISTORICAL_BASELINE.json'
COMPACT_SOURCE = 'ptcg_lab/pf1_regular_return.py'
SERVICE_SOURCE = 'ptcg_lab/pf1_parallel_service.py'
OVERLAY_FILES = ('scripts/pf1_e2e_worker.py', 'ptcg_lab/pf1_capacity_scan.py', COMPACT_SOURCE, SERVICE_SOURCE)
STATE = ROOT / 'research/autonomy/state.json'
LOCK = STATE.parent / 'job.lock'
GPU_SECONDS = 900
WALL_SECONDS = 1500
GIB = 2**30


def need(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}


def select_sources(state):
    phase = state['forward_phases']['PF1']
    protocol = read_json(ROOT / phase['protocol']['path'])
    path = protocol['training']['frozen_opponents']['path']
    opponents = read_json(ROOT / path)['opponents']
    refs = [phase['protocol'], phase['feature_schema'], protocol['authority'], protocol['D_model'],
            protocol['predictor'], protocol['training_prior'], protocol['predictor_card_protocol'],
            protocol['training']['frozen_opponents']]
    x = read_json(SRC_RUN / 'SOURCE_INPUTS.json')
    refs.append(x['parameters']['engine_manifest_binding'])
    projections = ROOT / 'research/autonomy/activations/PF1-prediction-input-20261118/FIXED_PROJECTIONS.pt'
    refs.append(ref(projections))
    refs.append(ref(ROOT / 'ptcg_lab/public_cg/metadata.json'))
    expected = {r['path']: r['sha256'] for r in refs}
    for opponent in opponents:
        for name, digest in opponent['files'].items():
            expected[opponent['path'] + '/' + name] = digest
    bundle_prefix = protocol['D_bundle'] + '/'
    rows = [r for r in x['files'] if r['path'].startswith(bundle_prefix) or r['path'] in expected]
    mapped = {r['path']: r['sha256'] for r in rows}
    need(all(mapped.get(path) == digest for path, digest in expected.items()), 'Original immutable capsule is incomplete')
    old = SRC_RUN / 'prediction-recovery/000036/state.pt'
    ack = read_json(old.parent / 'LOCAL_FULL_ACK.json')
    need(sha256(old) == ack['full_state']['sha256'], 'S4 endpoint original SHA differs')
    rows = [{'path': r['path'], 'source_path': 'control/' + r['path'], 'bytes': r['bytes'],
             'sha256': r['sha256']} for r in rows]
    origin = {'path': 'frozen-e2e-origin.pt', 'sha256': ack['full_state']['sha256']}
    rows.append({**origin, 'source_path': 'prediction-checkpoints/000036.pt', 'bytes': old.stat().st_size})
    return rows, {'protocol': phase['protocol'], 'feature_schema': phase['feature_schema'],
                  'engine_manifest_binding': x['parameters']['engine_manifest_binding'], 'initial_origin': origin}


def prepare_inputs(state, *, reuse_prepared, census_profile):
    rows, bindings = select_sources(state)
    sources = {file.relative_to(ROOT).as_posix(): file for file in (ROOT/'ptcg_lab').rglob('*.py')}
    for name in ('ptcg_lab/fixed_cuda_arena.cpp', 'scripts/hs1_prediction_worker.py', 'scripts/pf1_e2e_worker.py'):
        sources[name] = ROOT/name
    source_refs = {name: {'bytes': path.stat().st_size, 'sha256': sha256(path)} for name, path in sources.items()}
    measured = read_json(CENSUS_COMPARISON)
    baseline = read_json(BASELINE_ARCHIVE)
    census = 'ptcg_lab/pf1_capacity_scan.py'
    need(census_profile in ('legacy', 'one_stat_scandir_v1'), 'Unknown census profile')
    need(measured['all_logical_byte_counts_equal'] and
         measured['candidate_SHA'] == source_refs[census]['sha256'] and
         measured['baseline_SHA'] == source_refs['ptcg_lab/server_workspace.py']['sha256'] and
         baseline['checkpoint_and_rollout_full_SHA_verified'], 'Census comparison proof does not cover these sources')
    parameters = {**bindings, 'capacity_census_profile': census_profile}
    if census_profile == 'one_stat_scandir_v1':
        parameters['capacity_census_source'] = {'path': census, 'sha256': measured['candidate_SHA']}
    protocol = {'schema': 'PF1_native_end_to_end_timing_pilot_v2', 'role': 'engineering', 'new_scientific_decisions': 0,
                'existing_costs_retained': ref(PRIOR_ENGINEERING), 'archived_native_baseline': ref(BASELINE_ARCHIVE),
                'measured_census': ref(CENSUS_COMPARISON), 'capacity_census_profile': census_profile,
                'GPU_device_seconds_max': GPU_SECONDS, 'wall_seconds_max': WALL_SECONDS,
                'rows_from_original_capsule': rows, 'bound_runtime': bindings, 'sources': source_refs,
                'steps': '6 original-protocol native BO3 plus one disposable 2-epoch PPO exercise with full archive',
                'not_the_representative_8192_rollout_volume': True, 'fault_injection_seconds': 0, 'formal_enablement': False}
    if FIRST_STARTUP_FAILURE.exists():
        protocol['retained_failed_startup'] = ref(FIRST_STARTUP_FAILURE)
    if reuse_prepared:
        old_protocol = read_json(PREPARED/'PROTOCOL.json')
        old_stop = read_json(PREPARED/'POSTFAIL_CAPACITY_AND_LAUNCH_RECONCILIATION.json')
        retirement = FIRST_STARTUP_FAILURE.parent/'STAGING_LINK_RETIREMENT.json'
        old_retire = read_json(retirement)
        old_sources = old_protocol['sources']
        changed = {name for name in old_sources.keys() | source_refs.keys() if old_sources.get(name) != source_refs.get(name)}
        need(changed <= set(OVERLAY_FILES) and old_protocol['rows_from_original_capsule'] == rows and
             old_protocol['bound_runtime'] == bindings and old_stop['job_exists'] is False and
             'LoadState=not-found' in old_stop['unit_properties'] and old_retire['unique_checkpoint_and_result_files_removed'] == 0,
             'Frozen prepared capsule may not be reused')
        protocol['reused_prepared_inputs'] = {'capsule': PREPARED.name, 'old_failure': ref(PREPARED/'RESULT.json'),
             'launch_never_occurred': ref(PREPARED/'POSTFAIL_CAPACITY_AND_LAUNCH_RECONCILIATION.json'), 'retirement': ref(retirement),
             'original_inventory': ref(PREPARED/'PROTOCOL.json'), 'isolated_replacements': {name: source_refs[name] for name in OVERLAY_FILES}}
        parameters['native_timing_overlays'] = {name: {'sha256': source_refs[name]['sha256'],
                                                 'utf8': sources[name].read_bytes().decode('utf-8')} for name in OVERLAY_FILES}
        for name, item in parameters['native_timing_overlays'].items():
            data = item['utf8'].encode('utf-8')
            need(len(data) < 32768 and len(data) == source_refs[name]['bytes'], 'Isolated replacement exceeds size bound')
            compile(data, name, 'exec')
    return sources, parameters, protocol


def freeze_local(state, output, *, regular):
    began = time.monotonic()
    profiles = {}
    for label, profile in (('baseline', 'legacy'), ('candidate', 'one_stat_scandir_v1')):
        _, parameters, protocol = prepare_inputs(state, reuse_prepared=True, census_profile=profile)
        parameters.pop('native_timing_overlays')
        if regular:
            parameters['workload'] = REGULAR_UPDATE
            parameters['compact_return_source'] = {'path': COMPACT_SOURCE, 'sha256': protocol['sources'][COMPACT_SOURCE]['sha256']}
            parameters['return_archive_max_bytes'] = 136 * 2**20
            protocol.update(schema='PF1_representative_native_comparison_draft_v1',
                            steps='Complete native BO3 to 8192 decisions, one ordinary PPO update, two cold restores and original archive',
                            archive_protocol=COMPACT_PROTOCOL)
            for field in ('GPU_device_seconds_max', 'wall_seconds_max', 'not_the_representative_8192_rollout_volume'):
                protocol.pop(field)
        profiles[label] = {'protocol': protocol, 'parameters': parameters}
    need(profiles['baseline']['protocol']['sources'] == profiles['candidate']['protocol']['sources'],
         'Baseline and candidate must use the same worker bytes')
    record = {'at': utcnow(), 'profiles': profiles, 'GPU_device_seconds': 0, 'server_contact': False,
              'real_pilot_launch_authorized_by_receipt': False}
    if regular:
        historical = read_json(REGULAR_BASELINE)
        record.update(workload=REGULAR_UPDATE, minimum_complete_BO3_decisions=REGULAR_MINIMUM,
                      maximum_complete_BO3_per_attempt=REGULAR_SERIES_LIMIT, first_series=FIRST_SERIES,
                      cases=['baseline', 'candidate', 'candidate', 'baseline'], only_changed_factor='logical_byte_census',
                      historical_baseline=ref(REGULAR_BASELINE), one_serial_attempt_per_case_first_failure_stops=True,
                      current_engineering_job_seconds_cap=1800, native_seed_control_available=False,
                      historical_ACK_wall_plus30_seconds=math.ceil(historical['maximum_ACK_wall_seconds'] * 1.3),
                      no_runnable_GPU_ticket=True)
    need(not output.exists(), 'Local freeze receipt already exists')
    record['controller_wall_seconds'] = time.monotonic() - began
    atomic_json(output, record)
    print(output)


def verify_regular_return(originals, expected_identity, *, maximum_service_seconds=1800):
    import torch

    metrics = read_json(originals / 'metrics.json')
    lifecycle = read_json(originals / 'REGULAR_LIFECYCLE.json')
    terminal = read_json(originals / 'terminal-return.json')
    properties = terminal['properties']
    timing = read_json(originals / 'phase-timing-main.json')
    need(terminal['terminal_and_empty'] and terminal['identity'] == metrics['service_identity'] == lifecycle['identity'] == expected_identity
         and properties['Result'] == 'success' and properties['ExecMainStatus'] == '0', 'Representative worker did not exit cleanly')
    need(metrics['scope'] == REGULAR_UPDATE and metrics['complete'] and metrics['science_credit'] == 0
         and lifecycle['complete'] and lifecycle['GPU_workload_has_scientific_credit'] is False
         and lifecycle['native_pid'] == timing['pid'] and abs(timing['exclusive_partition_residual_seconds']) < 1e-4,
         'Invalid representative lifecycle or clock partition')
    generations = metrics['cold_recovery_generations']
    cold = lifecycle['cold_restores']
    need(len(generations) == len(cold) == 2 and generations[0] < generations[1] == metrics['checkpoint_generations']
         and [item['generation'] for item in cold] == generations
         and len({timing['pid'], *(item['pid'] for item in cold)}) == 3, 'Two cold recovery processes are required')
    restore_original_representations(originals)
    states = {}
    for generation in range(1, metrics['checkpoint_generations']+1):
        receipt = read_json(originals / 'prediction-server-receipts' / f'{generation:06}.json')
        bundle = receipt['bundle']
        descriptor = bundle['descriptor']
        need(receipt['schema'] == SERVER_SCHEMA and receipt['identity'] == expected_identity and receipt['local_ACK_created'] is False
             and bundle['generation'] == descriptor['generation'] == generation
             and bundle['relative_path'] == f'prediction-checkpoints/{generation:06}.zip'
             and descriptor['binding']['scope'] == REGULAR_UPDATE
             and descriptor['binding']['capacity_census_profile'] == metrics['capacity_census_profile'],
             'Wrong representative checkpoint identity, generation, or binding')
        package = originals / bundle['relative_path']
        path = package.with_suffix('.pt')
        verify_bundle(package, bundle, path)
        if generation in generations:
            item = cold[generations.index(generation)]
            row = read_json(originals / f'cold-restore-{generation:06}.json')
            need(item == row and row['identity'] == expected_identity and row['model_Adam_all_RNG_exact']
                 and row['state_sha256'] == descriptor['checkpoint_sha256'], 'Cold restore evidence differs from archived state')
            payload = torch.load(path, map_location='cpu', weights_only=False)
            need(payload['binding'] == descriptor['binding'] and payload['generation'] == generation
                 and payload['sampling_active_partial_BO3_not_adopted'] is False, 'Checkpoint payload binding differs')
            states[generation] = payload['state']
    before, after = (states[generation] for generation in generations)
    update = after['updates'][-1]
    rows = metrics['archive_rows']
    identities = update['first_epoch_successful_unique_identities']
    need(len(rows) == metrics['completed_BO3'] <= REGULAR_SERIES_LIMIT
         and before['rollouts_manifest'] == after['rollouts_manifest'] == rows
         and before['cursor'] == after['cursor'] == FIRST_SERIES + len(rows)
         and before['partial_PPO'] is None and after['partial_PPO'] is None
         and len(before['pending']) == metrics['complete_decisions'] and not after['pending']
         and before['effective_unique'] == 0 and after['effective_unique'] == len(identities)
         and after['version'] == before['version'] + 1
         and cold[0]['full_input_parity'] == metrics['input_parity'] and cold[1]['full_input_parity'] is None
         and metrics['input_parity']['decisions'] == len(before['pending']) and metrics['input_parity']['tolerance'] == 1e-4,
         'Representative coverage or cold boundary accounting differs')
    need(update['logs'] == metrics['PPO_steps'] and update['early_KL_stop'] == metrics['KL_stop'], 'PPO step record differs')
    expected = [item['PF1_unique_identity'] for item in before['pending']]
    first_epoch = sum(step['decisions'] for step in update['logs'] if step['epoch'] == 0 and not step['skipped_for_kl'])
    positive = sum(not step['skipped_for_kl'] for step in update['logs'])
    need(set(identities) <= set(expected) and len(identities) == first_epoch
         and len(set(expected)) == len(expected) and after['optimizer_steps'] - before['optimizer_steps'] == positive,
         'Positive optimizer steps and first-epoch identities disagree')
    coverage = coverage_report(rows, identities, REGULAR_MINIMUM)
    need(all(metrics[key] == value for key, value in coverage.items()), 'Reported overshoot or effective coverage disagrees')
    archived = []
    for row in rows:
        sid = row['series_id']
        receipt = read_json(originals / 'rollout-server-receipts' / f'{sid:06}.json')
        need(row['arm'] == 'S4' and row['relative_path'] == f'control/native-pilot-output/rollouts/{sid:06}.pt.gz'
             and row['original_source_relative_path'] == f'rollouts-original/{sid:06}.pt'
             and receipt['schema'] == SERVER_SCHEMA and receipt['identity'] == expected_identity
             and receipt['rollout_object'] == row and receipt['local_ACK_created'] is False,
             'Unbound complete BO3 original or receipt')
        path = originals / row['original_source_relative_path']
        verify_rollout(originals / row['relative_path'], row, path)
        original = torch.load(path, map_location='cpu', weights_only=False)
        pending = [d['PF1_unique_identity'] for t in original['trajectories'] for d in t['decisions']]
        need(original['series_id'] == sid and len(pending) == row['complete_decisions'], 'BO3 decoded decision count differs')
        archived.extend(pending)
    need(archived == expected, 'Original BO3 and pre-update pending sequence differ')
    gpu_seconds = (int(properties['ExecMainExitTimestampMonotonic']) - int(properties['ExecMainStartTimestampMonotonic'])) / 1e6
    cpu_seconds = lifecycle['CPU_process_and_child_seconds']
    need(0 < gpu_seconds <= maximum_service_seconds and 0 < cpu_seconds <= gpu_seconds * 2 + 1, 'Implausible service GPU/CPU accounting')
    return {**coverage, 'complete_BO3': len(rows), 'positive_PPO_steps': positive, 'cold_generations': generations,
            'GPU_device_seconds': gpu_seconds, 'CPU_process_and_child_seconds': cpu_seconds, 'full_original_SHA_verified': True}


ATTACH_FROZEN_INPUTS = r'''
import os,hashlib,pathlib,json
root=pathlib.Path(ROOT_PATH); common=root/'jobs'/RUN; source=root/'jobs'/ORIGINAL
assert {root.resolve()==root, common.resolve()==common, source.resolve()==source}=={True}
uid=os.getuid(); assert uid==root.stat().st_uid==common.stat().st_uid==source.stat().st_uid==1005
control=common/'control'; verified={}
for row in ROWS:
    relative=pathlib.Path(row['path']); original=pathlib.Path(row['source_path'])
    assert not relative.is_absolute() and not original.is_absolute() and '..' not in relative.parts+original.parts
    parent=source/original; assert parent.resolve()==parent and parent.stat().st_uid==uid
    st=parent.stat(); assert st.st_size==row['bytes']
    key=(st.st_dev,st.st_ino); digest=verified.get(key)
    if digest is None:
        with parent.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
        verified[key]=digest
    assert digest==row['sha256']
    target=control/relative; target.parent.mkdir(parents=True,exist_ok=True,mode=0o700);os.link(parent,target)
print(json.dumps({'original_snapshot_files':len(ROWS),'all_source_bytes_verified':True,'no_original_rewrites':True}))
'''


def main():
    start = time.monotonic()
    state = read_json(STATE)
    if sys.argv[1] in ('--freeze-only', '--freeze-regular-only'):
        freeze_local(state, Path(sys.argv[2]), regular=sys.argv[1]=='--freeze-regular-only')
        return
    if sys.argv[1] == '--verify-regular-return':
        originals, identity_path, output = map(Path, sys.argv[2:5])
        need(not output.exists(), 'Representative validation receipt already exists')
        identity = read_json(identity_path)
        result = verify_regular_return(originals, identity)
        atomic_json(output, {'at': utcnow(), 'result': result, 'service_identity': identity,
                     'verified_terminal': sha256(originals/'terminal-return.json'),
                     'verified_worker_metrics': sha256(originals/'metrics.json'),
                     'archive_verification_wall_seconds': time.monotonic()-start})
        print(json.dumps(result))
        return
    policy = read_json(STATE.parent / 'policy.json')
    need(state['current_phase'] == 'PF1_COMPLETE' and not (state['active_run_id'] or state['active_job'] or LOCK.exists()),
         'Current scientific stage does not admit this independent pilot')
    prior = read_json(PRIOR_ENGINEERING)['combined_GPU_device_seconds'] + read_json(BASELINE_ARCHIVE)['GPU_device_seconds']
    reuse_prepared = '--reuse-prepared' in sys.argv[2:]
    census_profile = 'one_stat_scandir_v1' if '--candidate' in sys.argv[2:] else 'legacy'
    if FIRST_STARTUP_FAILURE.is_file():
        failed = read_json(FIRST_STARTUP_FAILURE)
        need(failed['status'] == 'NATIVE_TIMING_FAILED' and not failed['GPU_charge_pending'] and
             failed['terminal']['terminal_and_empty'], 'Original failed startup is unresolved')
        prior += failed['GPU_device_seconds']
    budget = policy['budget']
    need(prior + GPU_SECONDS < 2700 and state['budget_used']['gpu_job_wall_hours'] + (prior + GPU_SECONDS)/3600 <=
         budget['gpu_job_wall_hours_max'] - budget['gpu_job_wall_hours_reserved_final'], 'GPU budget does not admit this pilot')
    need(state['budget_used']['cpu_job_wall_hours'] + WALL_SECONDS/3600 <= budget['cpu_job_wall_hours_max'] -
         budget['cpu_job_wall_hours_reserved_final'] and shutil.disk_usage(ROOT).free >= 21*GIB, 'CPU or disk budget does not admit this pilot')
    observed = read_json(Path(sys.argv[1]))
    need(observed['exact'] and observed['terminal'] and observed['cgroup_populated'] == '0' and not observed['active_project_services'],
         'Original service terminal identity is absent')
    gpu = next(g for g in observed['gpus'] if int(g['index']) == 4)
    need(gpu['compute_processes'] == 0 and gpu['utilization'] == '0', 'Baseline GPU4 is not idle')
    card = {'index': 4, 'uuid': gpu['uuid'], 'arena_mib': 4096}
    run = ROOT / 'runs' / (time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '_pf1-native-timing_' + uuid.uuid4().hex[:6])
    run.mkdir()
    common_name = PREPARED.name if reuse_prepared else run.name
    deadline = time.time() + WALL_SECONDS
    os.environ['PTCG_PB2_DEADLINE'] = str(deadline)
    cfg = read_json(ROOT / 'configs/pb2-opponent-bc-science-012.json')
    p = {'project_root': ACTIVE, 'project_id': PROJECT, 'comparison_mode': 'native_e2e', 'CPU_cores': 2,
         'engineering_only': True, 'job_seconds_max': GPU_SECONDS, 'series_count': 6, 'arm': 'S4',
         'forward_phase': 'PF1', 'case': 'PF1_GPU_difference', 'gpu_uuid': card['uuid'], 'parallel_gpus': [card],
         'hs1_storage_profile': read_json(ROOT / state['forward_phases']['PF1']['prediction_storage_profile']['path'])}
    original_remote = SRC_RUN.name
    previous = read_json(ROOT / 'runs/20261120T040158Z_pf1-eval_S4_002_faa754/remote-job.json')
    arm = run.name + '_pilot_' + uuid.uuid4().hex[:6]
    unit = 'ptcg-hybrid-prepare-cpu-' + arm.rsplit('_', 1)[-1] + '.service'
    handle = None
    launch_attempted = False
    result = {'status': 'NATIVE_TIMING_FAILED', 'science_credit': 0, 'GPU_device_seconds': None}

    def rpc(code, timeout=45, retry_safe=False):
        left = deadline - time.time()
        need(left > 5, 'Native timing pilot deadline reached')
        o = subprocess.run(approved_ssh_command(cfg), input=code, text=True, encoding='utf-8', errors='replace',
                           capture_output=True, timeout=min(timeout, left-2))
        if o.returncode:
            with (run/'rpc-errors.log').open('a', encoding='utf-8') as f:
                f.write(o.stderr+'\n')
            raise RuntimeError(f'Remote pilot action exited {o.returncode}; see RPC log')
        return json.loads(o.stdout)

    def remote(mode, timeout=45):
        code = render(REMOTE_CONTROL, SERVER=ACTIVE, PROJECT_ID=PROJECT, RUN=common_name, ARM=arm, UNIT=unit,
                      MODE=mode, PARAMETERS=p, EXPECTED_IDENTITY=handle, PREVIOUS_HANDLE=previous)
        python = ACTIVE + '/.venv/bin/python'
        return rpc(f'import os\nos.execv({python!r}, [{python!r}, "-B", "-c", {code!r}])\n', timeout)

    def seal():
        began = time.monotonic()
        archive = remote('archive', 150)
        props = archive['terminal']['properties']
        measured = (int(props['ExecMainExitTimestampMonotonic'])-int(props['ExecMainStartTimestampMonotonic']))/1e6
        need(0 < measured <= GPU_SECONDS, 'Missing or invalid terminal service clock')
        result.update(GPU_device_seconds=measured, terminal=archive['terminal'])
        atomic_json(run/'REMOTE_RETURN_IDENTITY.json', archive)
        bundle = run/'acceptance-return.zip'
        need(0 < archive['bytes'] < 256*2**20,'Native timing return exceeds approved package size')
        download_archive(cfg, ROOT, run, f'{ACTIVE}/jobs/{arm}/acceptance-return.zip', bundle, archive, deadline, 480)
        need(sha256(bundle)==archive['sha256'], 'Native timing archive hash differs')
        originals=run/'originals'
        with zipfile.ZipFile(bundle) as z:
            need(z.namelist()==archive['files'] and len(z.namelist())==len(set(z.namelist())), 'Archive inventory differs')
            for name in z.namelist():
                relative=Path(name)
                need(not relative.is_absolute() and '..' not in relative.parts, 'Unsafe returned pathname')
                path=originals/relative
                path.parent.mkdir(parents=True,exist_ok=True)
                with z.open(name) as src,path.open('xb') as dst:
                    shutil.copyfileobj(src,dst,262144)
        result['post_terminal_archive_seconds'] = time.monotonic() - began
        need(props['Result']=='success' and props['ExecMainStatus']=='0', 'Native pilot service failed; originals saved')
        metrics=read_json(originals/'metrics.json')
        timing=read_json(originals/'phase-timing-main.json')
        need(metrics['complete'] and metrics['science_credit']==0 and metrics['service_identity']==handle and
             metrics['completed_BO3']==6 and metrics['unique_first_epoch_decisions']==metrics['complete_decisions']>0 and
             metrics['checkpoint_generations']>=2 and metrics['capacity_census_profile']==census_profile,
             'Incorrect native or first-epoch coverage')
        for generation in range(1,metrics['checkpoint_generations']+1):
            receipt=read_json(originals/'prediction-server-receipts'/f'{generation:06}.json')
            pth=originals/receipt['bundle']['relative_path']
            need(receipt['identity']==handle and receipt['local_ACK_created'] is False, 'Receipt belongs to the wrong service')
            verify_bundle(pth,receipt['bundle'],pth.with_suffix('.pt'))
        for row in metrics['archive_rows']:
            verify_rollout(originals/row['relative_path'],row,originals/row['original_source_relative_path'])
        need(abs(timing['exclusive_partition_residual_seconds']) < 1e-4, 'Native phase timer did not reconcile')
        result.update(status='NATIVE_TIMING_PILOT_PASS', metrics=metrics, phase_timing=timing,
                      archive_SHA_verified=True, no_stable_end_to_end_claim=True)

    with LOCK.open('x') as f:
        json.dump({'run_id':run.name,'pid':os.getpid(),'role':'bounded_native_timing_pilot'},f)
    try:
        sources, bindings, protocol = prepare_inputs(state, reuse_prepared=reuse_prepared, census_profile=census_profile)
        p.update(bindings)
        protocol.update(direct_human_message='00000000-0000-0000-0000-a214174bc21e', single_GPU4_two_CPU=card)
        atomic_json(run/'PROTOCOL.json',protocol)
        atomic_json(run/'PREVIOUS_SERVER_IDLE.json',observed)
        print(f'{run.name}: frozen six complete BO3 plus disposable PPO and archive.',flush=True)
        if reuse_prepared:
            old_intent = read_json(PREPARED/'LAUNCH_INTENT.json')
            p['parallel_arena_library']=old_intent['parameters']['parallel_arena_library']
            atomic_json(run/'SOURCE_BINDINGS.json',{'reused':ref(PREPARED/'SOURCE_BINDINGS.json'),'capsule':common_name})
        else:
            bundle=run/'inputs.zip'
            with zipfile.ZipFile(bundle,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
                for name,path in sources.items():z.write(path,name)
                z.write(run/'PROTOCOL.json','PROTOCOL.json')
            upload_inputs(cfg,run,bundle,ACTIVE,PROJECT,rpc)
            staged=rpc(render(REMOTE_SETUP,SERVER=ACTIVE,RUN=run.name,INPUT_SHA=sha256(bundle),SOURCES=protocol['sources']),95)
            p['parallel_arena_library']={'path':'fixed_cuda_arena.so','sha256':staged['arena_sha256']}
            atomic_json(run/'SOURCE_BINDINGS.json',rpc(render(ATTACH_FROZEN_INPUTS,ROOT_PATH=ACTIVE,RUN=run.name,
                                                             ORIGINAL=original_remote,ROWS=protocol['rows_from_original_capsule']),120))
        imports = render(REMOTE_CONTROL_IMPORTS, SERVER=ACTIVE, RUN=common_name, ARM=arm, PARAMETERS={})
        python = ACTIVE + '/.venv/bin/python'
        code = imports + '\nprint(json.dumps({"controller_imported_from_capsule":True}))'
        atomic_json(run/'STATIC_CONTROL_PREFLIGHT.json',
                    rpc(f'import os\nos.execv({python!r}, [{python!r}, "-I", "-B", "-c", {code!r}])\n', 45))
        result['admission_and_setup_seconds']=time.monotonic()-start
        atomic_json(run/'LAUNCH_INTENT.json',{'unit':unit,'job':arm,'parameters':p})
        launch_attempted=True
        handoff=remote('launch',140)
        handle=handoff['identity']
        atomic_json(run/'SERVICE_IDENTITY.json',handoff)
        while True:
            status=remote('observe')
            atomic_json(run/'OBSERVED_SERVICE.json',status['observation'])
            if status['observation']['terminal_and_empty']:break
            need(time.time()<handoff['deadline_unix'],'Pilot reached hard deadline')
            time.sleep(12)
        seal()
    except BaseException as exc:
        result['failure']=f'{type(exc).__name__}: {exc}'
        if handle is not None and result['GPU_device_seconds'] is None:
            try:
                status=remote('observe')
                if not status['observation']['terminal_and_empty']:remote('stop',60)
                seal()
            except BaseException as sealing:
                result['terminal_return_error']=f'{type(sealing).__name__}: {sealing}'
        raise
    finally:
        result.update(end_to_end_seconds=time.monotonic()-start, at=utcnow(), previous_GPU_device_seconds=prior,
                      GPU_charge_pending=launch_attempted and result['GPU_device_seconds'] is None)
        atomic_json(run/'RESULT.json',result)
        if read_json(LOCK)['run_id']==run.name:LOCK.unlink()
        print(json.dumps({'run':run.name,'status':result['status'],'GPU_device_seconds':result['GPU_device_seconds']}),flush=True)


if __name__=='__main__':
    main()
