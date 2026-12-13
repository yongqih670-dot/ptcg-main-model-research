"""One serial single/dual engineering comparison. A failure ends the comparison."""
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]

import numpy as np
import torch

from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pf1_background import verify_bundle, verify_rollout
from ptcg_lab.pf1_cpu_quota import MEMORY_MAX_BYTES, PER_GPU_QUOTA
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from ptcg_lab.tr17_policy_extensions import sequence_batch_size, sequence_order
from ptcg_lab.tr17_rl_core import gae
from scripts.pb2_remote_transport import download_archive, render, upload_inputs
from scripts.pf1_parallel_acceptance_worker import maximum_difference, need
from scripts.ptcg_ssh_transfer import approved_ssh_command, fatal_ssh_kind

STATE = ROOT / 'research/autonomy/state.json'
LOCK = STATE.parent / 'job.lock'
SOURCE = ROOT / 'runs/20261119T051802Z_pf1-train_S4_003_455d97/prediction-recovery/000034'
PREVIOUS = ROOT / 'runs/20261120T040158Z_pf1-eval_S4_002_faa754/remote-job.json'
GIB = 2**30
GPU_TIME_LIMIT = 720
SMOKE_LIMIT = 180
ROUND_SECONDS = 2700
GPU_DEVICE_SECONDS_CEILING = 2700
PREVIOUS_ROUND = ROOT / 'runs/20261120T081750Z_pf1-parallel-check_91ca23/RESULT.json'
REPAIR_ROUND = ROOT / 'runs/20261120T084120Z_pf1-parallel-pool-repair_842df2/RESULT.json'
TRIPLE_LIMIT = 600
RECHECK_GPU_LIMIT = 480
RECHECK_WALL_LIMIT = 1800
RECHECK_GROWTH = 384 * 2**20  # per arm, rounded above the same fixture's observed high-water + 30%
RECHECK_PRIOR = ROOT / 'runs/20261120T091820Z_pf1-cpu-topology_056111/RESULT.json'
RECHECK_NATIVE = ROOT / 'runs/20261120T103213Z_pf1-native-timing_55074a/ACTUAL_GPU_CHARGE.json'
RECHECK_FAILED = ROOT / 'runs/20261120T102752Z_pf1-native-timing_3f9204/RESULT.json'


def recheck_protocol(run, cards):
    archived = read_json(REPAIR_ROUND.parent / 'PROTOCOL.json')
    stage = read_json(REPAIR_ROUND.parent / 'STAGED_SOURCE.json')
    need(read_json(REPAIR_ROUND)['status'] == 'ENGINEERING_PASS_NO_ACTIVATION' and
         stage['source_hashes_verified'] and archived['dual_cards'] == cards,
         'The sealed same-input fixture or GPU binding differs')
    old_bytes = {}
    source_bytes = sum(row['bytes'] for row in archived['sources'].values())
    for arm in ('single', 'dual'):
        path = REPAIR_ROUND.parent / arm / 'acceptance-return.zip'
        receipt = read_json(path.with_name('REMOTE_RETURN_IDENTITY.json'))
        need(sha256(path) == receipt['sha256'], 'Prior sealed archive differs')
        with zipfile.ZipFile(path) as archive:
            old_bytes[arm] = source_bytes + path.stat().st_size + sum(entry.file_size for entry in archive.infolist())
    need(1.3 * max(old_bytes.values()) <= RECHECK_GROWTH, 'The measured storage envelope is insufficient')
    prior_costs = [RECHECK_PRIOR, RECHECK_NATIVE, RECHECK_FAILED]
    protocol = {**archived, 'schema': 'PF1_FIXED_GPU_SINGLE_DUAL_RECHECK_v1',
                'control_order': ['single', 'dual'], 'GPU_seconds_per_arm_limit': RECHECK_GPU_LIMIT,
                'smoke_limit_seconds': None, 'GPU_device_seconds_reserved': 3 * RECHECK_GPU_LIMIT,
                'whole_round_wall_limit_seconds': RECHECK_WALL_LIMIT,
                'scope': 'five PPO minibatches from eight complete original BO3; no fresh self-play',
                'comparison_clock': 'per-arm launch request through byte-exact local verification, including intentional SSH gap',
                'GPU_cost_clock': 'verified systemd service start to exit times physical GPU count',
                'deliberate_SSH_disconnection_seconds': 38, 'CPU_cores_both_arms': 2,
                'archive_connections_per_arm_max': 3, 'archive_reconnect_delays_seconds': [15, 30],
                'staging_reused': REPAIR_ROUND.parent.name, 'previous_measured_logical_bytes': old_bytes,
                'new_growth_bytes_per_arm': RECHECK_GROWTH,
                'prior_costs': [{'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)} for path in prior_costs]}
    protocol.pop('direct_human_message')
    atomic_json(run / 'PROTOCOL.json', protocol)
    return protocol, stage


VERIFY_STAGED_RECHECK = r'''
import hashlib,json,os,pathlib,shutil
root=pathlib.Path(SERVER); common=root/'jobs'/RUN; control=common/'control'
assert root.resolve()==root and common.resolve()==common and control.resolve()==control
assert root.stat().st_uid==control.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':PROJECT_ID,'uid':1005,'root':str(root)}
expected={**SOURCES,'fixed_cuda_arena.so':{'sha256':ARENA_SHA},'PROTOCOL.json':{'sha256':ORIGINAL_PROTOCOL_SHA}}
assert {p.relative_to(control).as_posix() for p in control.rglob('*') if p.is_file()}==set(expected)
for name,row in expected.items():
    path=control/name; assert path.resolve()==path and path.stat().st_uid==os.getuid()
    if 'bytes' in row: assert path.stat().st_size==row['bytes']
    with path.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==row['sha256'],name
from sys import path as modules
modules.insert(0,str(control))
from ptcg_lab.server_workspace import observed_bytes
used,retained,_=observed_bytes(root,PROFILE,completion_cache=True)
free=shutil.disk_usage(root).free
print(json.dumps({'source_hashes_verified':True,'source_count':len(expected),'conservative_used_bytes':used,
                  'retained_bytes':retained,'free_bytes':free}))
'''


def freeze(run, cards, *, quota_verification=False):
    source = SOURCE / 'state.pt'
    ack = read_json(SOURCE / 'LOCAL_FULL_ACK.json')
    need(sha256(source) == ack['full_state']['sha256'], 'Frozen archive source does not match the original full ACK')
    checkpoint = torch.load(source, map_location='cpu', weights_only=False)
    state = checkpoint['state']
    selected = sorted({d['series_id'] for d in state['pending']})[:8]
    inputs = [d for d in state['pending'] if d['series_id'] in selected]
    rows = [state['rollouts_manifest'][sid] for sid in selected]
    for row in rows:
        path = ROOT / row['canonical_path']
        verify_rollout(path, row)
        with gzip.open(path, 'rb') as stream:
            original = torch.load(__import__('io').BytesIO(stream.read()), map_location='cpu', weights_only=False)
        series = [d for tr in original['trajectories'] for d in tr['decisions']]
        matches = [d for d in inputs if d['series_id'] == row['series_id']]
        need(semantic_digest(series) == semantic_digest(matches), 'Archived BO3 and pending PPO inputs differ')
    need(len(inputs) == 1333 and state['partial_PPO'] is None, 'Unexpected frozen replay source')
    order = sequence_order(inputs, np.random.default_rng(1212))
    offset, batches = 0, []
    while offset < len(order):
        size = sequence_batch_size(inputs, order[offset:], state['minibatch_budget'])
        batches.append(order[offset:offset + size])
        offset += size
    need(len(batches) == 5, 'Unexpected frozen complete-game minibatch schedule')
    advantages, returns = gae(inputs, gamma=1., lam=1.)
    replay = {'pending': inputs, 'optimizer_steps': state['optimizer_steps'], 'replay_offset': 0,
              'effective_unique': 0, 'version': state['version'], 'cursor': len(rows), 'partial_PPO': None,
              'rollouts_manifest': rows}
    rng = {**checkpoint['RNG'], 'cuda': []}
    width = int(checkpoint['model']['_pf1_schema'][1])
    fixture = run / 'fixture.pt'
    torch.save({'schema': 'PF1_parallel_acceptance_fixture_v1', 'prediction_width': width, 'state': replay,
                'RNG': rng, 'CPU_sampler_RNG': checkpoint['CPU_sampler_RNG'], 'model': checkpoint['model'],
                'optimizer': checkpoint['optimizer'], 'rollouts': rows, 'batches': batches,
                'advantages': advantages, 'returns': returns}, fixture)
    files = {path.relative_to(ROOT).as_posix(): path for path in (ROOT / 'ptcg_lab').rglob('*.py')}
    for name in ['scripts/hs1_prediction_worker.py', 'scripts/pf1_parallel_acceptance_worker.py',
                 'ptcg_lab/fixed_cuda_arena.cpp']:
        files[name] = ROOT / name
    files['acceptance-input/fixture.pt'] = fixture
    for row in rows:
        files[f"acceptance-input/{row['series_id']:06}.pt.gz"] = ROOT / row['canonical_path']
    freeze_record = {'schema': 'PF1_ONE_SINGLE_DUAL_ENGINEERING_COMPARISON_v2', 'engineering_only': True,
                     'formal_enablement': False, 'one_attempt_each_baseline_then_candidate': True,
                     'direct_human_message': '00000000-0000-0000-0000-5ed9789a4c3a',
                     'control_order': ['smoke', 'single', 'dual'],
                     'previous_round': {'path': PREVIOUS_ROUND.relative_to(ROOT).as_posix(),
                                        'sha256': sha256(PREVIOUS_ROUND)},
                     'source_checkpoint': str(source.relative_to(ROOT)), 'source_sha256': sha256(source),
                     'batch_counts': [len(x) for x in batches], 'complete_original_BO3': selected,
                     'decisions': len(inputs), 'shadow_steps_per_arm': 2, 'global_KL_max': .02,
                     'cold_and_cross_arm_model_Adam_abs_max': 5e-6, 'input_parity_abs_max': 1e-4,
                     'comparison_holds_service_memory_input_and_archive_constant': True,
                     'single_cards': cards[:1], 'dual_cards': cards,
                     'GPU_seconds_per_arm_limit': GPU_TIME_LIMIT, 'smoke_limit_seconds': SMOKE_LIMIT,
                     'GPU_device_seconds_reserved': 3 * GPU_TIME_LIMIT + 2 * SMOKE_LIMIT,
                     'combined_GPU_device_seconds_ceiling': GPU_DEVICE_SECONDS_CEILING,
                     'whole_round_wall_limit_seconds': ROUND_SECONDS, 'first_failure_stops': True,
                     'sources': {key: {'sha256': sha256(path), 'bytes': path.stat().st_size} for key, path in files.items()}}
    if quota_verification:
        freeze_record.update(schema='PF1_CPU_TOPOLOGY_DIFFERENCE_v1', control_order=['dual8', 'triple12'],
                             direct_human_message='00000000-0000-0000-0000-468c3ab1308e',
                             prior_repair_round={'path': REPAIR_ROUND.relative_to(ROOT).as_posix(), 'sha256': sha256(REPAIR_ROUND)},
                             dual_cards=cards[:2], triple_cards=cards, total_cpu_logical_cores={'dual8': 8, 'triple12': 12},
                             GPU_seconds_per_arm_limit={'dual8': SMOKE_LIMIT, 'triple12': TRIPLE_LIMIT},
                             GPU_device_seconds_reserved=2 * SMOKE_LIMIT + 3 * TRIPLE_LIMIT,
                             comparison_holds_service_memory_input_and_archive_constant=False,
                             one_attempt_each_baseline_then_candidate=False,
                             records_inherited_single_dual_results_without_speed_attribution=True)
    atomic_json(run / 'PROTOCOL.json', freeze_record)
    with zipfile.ZipFile(run / 'inputs.zip', 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for name, path in files.items():
            archive.write(path, name)
        archive.write(run / 'PROTOCOL.json', 'PROTOCOL.json')
    return freeze_record


REMOTE_SETUP = r'''
import hashlib,json,os,pathlib,shutil,subprocess,sys,zipfile
root=pathlib.Path(SERVER); common=root/'jobs'/RUN
assert common.resolve()==common and common.stat().st_uid==os.getuid()==1005
bundle=common/'inputs.zip'
with bundle.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==INPUT_SHA
control=common/'control';control.mkdir(mode=0o700)
with zipfile.ZipFile(bundle) as z:
    names=z.namelist();assert set(names)==set(SOURCES)|{'PROTOCOL.json'} and len(names)==len(set(names))
    for name in names:
        rel=pathlib.Path(name);assert not rel.is_absolute() and '..' not in rel.parts
        p=control/rel;p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        expected=SOURCES.get(name)
        if expected:assert z.getinfo(name).file_size==expected['bytes']
        with z.open(name) as src,p.open('xb') as out:shutil.copyfileobj(src,out,262144)
        if expected:
            with p.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==expected['sha256']
os.nice(10)
lib=control/'fixed_cuda_arena.so'
compile_job=subprocess.run(['c++','-std=c++17','-O2','-shared','-fPIC','-pthread',str(control/'ptcg_lab/fixed_cuda_arena.cpp'),'-o',str(lib)],capture_output=True,text=True,timeout=30)
(common/'compile.log').write_text(compile_job.stdout+compile_job.stderr)
compile_job.check_returncode()
with lib.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
print(json.dumps({'arena_sha256':digest,'source_hashes_verified':True}))
'''


REMOTE_CONTROL_IMPORTS = r'''
import hashlib,json,os,pathlib,shutil,subprocess,sys,time,zipfile
root=pathlib.Path(SERVER);common=root/'jobs'/RUN;job=root/'jobs'/ARM
sys.path.insert(0,str(common/'control'))
from ptcg_lab.fixed_cuda import probe
from ptcg_lab.io import read_json,sha256
from ptcg_lab.pf1_background import durable_json
from ptcg_lab.pf1_parallel_service import read_handle,service_command
from ptcg_lab.server_workspace import inside,observed_bytes,owned_root
from ptcg_lab.systemd_job import inspect_service,stop_verified,user_manager_environment,identity
if PARAMETERS.get('parallel_cpu_profile') is not None:
    from ptcg_lab.pf1_cpu_quota import check_cpu_headroom
'''


REMOTE_CONTROL = REMOTE_CONTROL_IMPORTS + r'''
root=owned_root(root,PROJECT_ID)
assert common.resolve()==common and common.stat().st_uid==os.getuid()==1005
def own_services():
    rows=subprocess.run(['systemctl','--user','list-units','ptcg-*.service','--state=active,activating,deactivating','--plain','--no-legend'],capture_output=True,text=True,check=True,timeout=12,env=user_manager_environment()).stdout.splitlines()
    return [r for r in rows if len(r.split())>=4 and r.split()[3]!='exited']
if MODE=='launch':
    assert not own_services(),'Project service still active'
    prior=inspect_service(PREVIOUS_HANDLE['unit'])
    assert prior['InvocationID']==PREVIOUS_HANDLE['invocation_id'] and prior['ExecMainStartTimestampMonotonic']==PREVIOUS_HANDLE['start_monotonic']
    assert prior['SubState']=='exited' and prior['Result']=='success' and prior['ControlGroup']==''
    linger=subprocess.run(['loginctl','show-user',str(os.getuid()),'-p','Linger','--value'],capture_output=True,text=True,check=True,timeout=10).stdout.strip();assert linger=='yes'
    profile=PARAMETERS['hs1_storage_profile'];base=read_json(root/'.ptcg-storage.json')
    assert profile['root']==str(root) and profile['project_id']==PROJECT_ID and profile['retained_roots']==base['retained_roots'] and profile['free_reserve_bytes']==20*2**30
    assert hashlib.sha256(json.dumps(base,sort_keys=True,separators=(',',':')).encode()).hexdigest()==profile['base_profile_canonical_sha256']
    used,_,_=observed_bytes(root,profile,completion_cache=True)
    growth=2**30
    if PARAMETERS.get('workload')=='regular_8192_one_update_v1':
        import types
        key='ptcg_lab/pf1_parallel_service.py'; item=PARAMETERS['native_timing_overlays'][key]
        raw=item['utf8'].encode('utf-8')
        assert len(raw)<32768 and hashlib.sha256(raw).hexdigest()==item['sha256']
        assert item['sha256']==PARAMETERS['representative_runtime_service_sha256']
        overlay=types.ModuleType('ptcg_lab._representative_service_overlay')
        exec(compile(raw,key,'exec'),overlay.__dict__)
        overlay.representative_limits(PARAMETERS)
        service_command=overlay.service_command
        per_case=PARAMETERS['representative_case_growth_bytes']
        assert type(per_case) is int and 2**30<per_case<=3*2**30
        growth=(5-PARAMETERS['representative_ordinal'])*per_case
    if PARAMETERS.get('bounded_recheck'):
        assert PARAMETERS['engineering_only'] is True and PARAMETERS['comparison_mode'] in ('single','dual')
        assert PARAMETERS['job_seconds_max']==480 and PARAMETERS['CPU_cores']==2
        growth=(2 if PARAMETERS['comparison_mode']=='single' else 1)*384*2**20
    assert used+growth<=profile['hard_max_bytes'] and shutil.disk_usage(root).free>=21*2**30
    probe(PARAMETERS['parallel_gpus'])
    if PARAMETERS.get('parallel_cpu_profile') is not None:
        check_cpu_headroom(PARAMETERS)
    job.mkdir(mode=0o700)
    shutil.copytree(common/'control',job/'control',copy_function=os.link)
    if PARAMETERS.get('native_timing_overlays'):
        assert PARAMETERS['comparison_mode']=='native_e2e' and PARAMETERS['engineering_only'] is True
        assert set(PARAMETERS['native_timing_overlays']) in (
            {'ptcg_lab/pf1_capacity_scan.py','scripts/pf1_e2e_worker.py'},
            {'ptcg_lab/pf1_capacity_scan.py','scripts/pf1_e2e_worker.py','ptcg_lab/pf1_regular_return.py'},
            {'ptcg_lab/pf1_capacity_scan.py','scripts/pf1_e2e_worker.py','ptcg_lab/pf1_regular_return.py','ptcg_lab/pf1_parallel_service.py'})
        for name, item in PARAMETERS['native_timing_overlays'].items():
            target=inside(job,job/'control'/name); raw=item['utf8'].encode('utf-8')
            assert len(raw)<32768 and hashlib.sha256(raw).hexdigest()==item['sha256']
            tmp=target.with_suffix('.isolated-partial')
            with tmp.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
            os.replace(tmp,target)
    (job/'tmp/home').mkdir(parents=True,mode=0o700)
    p=PARAMETERS.copy();p.pop('native_timing_overlays',None);now=time.time();limit=p['job_seconds_max'];reserve=90 if p.get('smoke_only') else 305
    deadline=now+limit
    if p.get('workload')=='regular_8192_one_update_v1':
        deadline=min(deadline,p['representative_deadline_unix'])
    p.update(job=str(job),deadline_unix=deadline,work_deadline_unix=deadline-reserve)
    durable_json(job/'parameters.json',p);unit,command=service_command(p,time.time());assert unit==UNIT
    assert inspect_service(unit)['LoadState']=='not-found'
    durable_json(job/'launch-intent.json',{'unit':unit,'job':str(job),'parameters_sha256':sha256(job/'parameters.json')})
    subprocess.run(command,check=True,capture_output=True,text=True,timeout=20,env=user_manager_environment())
    info=read_handle(unit);durable_json(job/'parallel-service-identity.json',info['identity'])
    # This very SSH connection watches for the fixture's durable pre-work point.
    end=time.monotonic()+155
    while p['comparison_mode']!='native_e2e' and not p.get('smoke_only') and not (job/'disconnect-ready.json').exists():
        if time.monotonic()>=end or read_handle(unit)['terminal_and_empty']:break
        time.sleep(1)
    ready=read_json(job/'disconnect-ready.json') if (job/'disconnect-ready.json').exists() else None
    print(json.dumps({'identity':info['identity'],'ready':ready,'ssh_reply_remote_monotonic':time.monotonic(),'deadline_unix':p['deadline_unix']}))
elif MODE=='reconcile':
    properties=inspect_service(UNIT)
    if properties['LoadState']=='not-found':
        print(json.dumps({'unit_not_found':True,'job_exists':job.exists()}))
        sys.exit(0)
    job=inside(root,job)
    local=read_json(job/'launch-intent.json')
    path=job/'parameters.json';p=read_json(path)
    assert local=={'unit':UNIT,'job':str(job),'parameters_sha256':sha256(path)}
    assert p.get('representative_case_id')==PARAMETERS['representative_case_id']
    rows=subprocess.run(['systemctl','--user','show',UNIT,'-pWorkingDirectory','-pExecStart'],check=True,
                        capture_output=True,text=True,timeout=12,env=user_manager_environment()).stdout.splitlines()
    found=dict(row.split('=',1) for row in rows)
    assert found['WorkingDirectory']==str(job/'control') and str(path) in found['ExecStart']
    info=read_handle(UNIT)
    existing=job/'parallel-service-identity.json'
    if existing.exists():assert read_json(existing)==info['identity']
    print(json.dumps({'observation':info,'identity_receipt_exists':existing.exists()}))
else:
    sampled=time.monotonic();job=inside(root,job);info=read_handle(UNIT)
    recorded=read_json(job/'parallel-service-identity.json')
    assert recorded==info['identity'] and (EXPECTED_IDENTITY is None or recorded==EXPECTED_IDENTITY)
    if MODE=='stop':
        assert EXPECTED_IDENTITY is not None
        if not info['terminal_and_empty']:
            handle=identity(info['properties'],recorded['boot_id']);stop_verified(handle)
        print(json.dumps({'stopped_owned_job':True,'identity':recorded}))
    elif MODE in ('observe','wait'):
        ready=read_json(job/'disconnect-ready.json') if (job/'disconnect-ready.json').exists() else None
        cpu_seconds=None
        if MODE=='wait':
            assert EXPECTED_IDENTITY is not None
            import resource
            def measured_cpu():
                times=[resource.getrusage(kind) for kind in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN)]
                return sum(x.ru_utime+x.ru_stime for x in times)
            p=read_json(job/'parameters.json')
            regular=p.get('workload')=='regular_8192_one_update_v1'
            end=min(time.monotonic()+(3000 if regular else 110), time.monotonic()+max(0,p['deadline_unix']-time.time()+1))
            while not info['terminal_and_empty'] and time.monotonic()<end:
                time.sleep(5 if regular else 1);info=read_handle(UNIT);assert info['identity']==recorded
            cpu_seconds=measured_cpu()
        metric=read_json(job/'segment-0.json') if (job/'segment-0.json').exists() else None
        print(json.dumps({'clock':sampled,'observation':info,'ready':ready,'first_segment':metric,'wait_CPU_seconds':cpu_seconds}))
    else:
        assert MODE=='archive' and info['terminal_and_empty']
        proof=job/'terminal-return.json';durable_json(proof,info)
        entries=[];archive=job/'acceptance-return.zip'
        contract=read_json(job/'parameters.json')
        if contract.get('workload')=='regular_8192_one_update_v1':
            import importlib.util
            reference=contract['compact_return_source']
            assert reference['path']=='ptcg_lab/pf1_regular_return.py' and 0<contract['return_archive_max_bytes']<=256*2**20
            file=inside(job,job/'control'/reference['path']);assert sha256(file)==reference['sha256']
            spec=importlib.util.spec_from_file_location('ptcg_lab.pf1_regular_return',file)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            result=module.pack_regular(job,archive,contract['return_archive_max_bytes'])
            print(json.dumps({**result,'terminal':info}))
            sys.exit(0)
        with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            for path in sorted(job.rglob('*')):
                relative=path.relative_to(job)
                if relative.parts[0]=='tmp' or path==archive or not path.is_file():continue
                if relative.parts[0]=='control' and relative.parts[:2]!=('control','native-pilot-output'):continue
                path=inside(job,path);z.write(path,relative.as_posix());entries.append(relative.as_posix())
        print(json.dumps({'sha256':sha256(archive),'bytes':archive.stat().st_size,'files':entries,'terminal':info}))
'''


def main():
    began = time.monotonic()
    quota_verification = '--cpu-topology' in sys.argv[2:]
    recheck = '--single-dual-recheck' in sys.argv[2:]
    need(not (recheck and quota_verification), 'Choose one finite acceptance scope')
    before = read_json(STATE)
    policy = read_json(STATE.parent / 'policy.json')
    need(before['current_phase'] == 'PF1_COMPLETE' and not (before['active_run_id'] or before['active_job'] or LOCK.exists()),
         'PF1 or another project task is active locally')
    budget = policy['budget']
    prior = read_json(REPAIR_ROUND) if quota_verification else None
    old_gpu_seconds = prior['combined_GPU_device_seconds'] if prior else read_json(PREVIOUS_ROUND)['GPU_device_seconds']
    reserved_gpu_seconds = (3 * TRIPLE_LIMIT if prior else 3 * GPU_TIME_LIMIT) + 2 * SMOKE_LIMIT
    if recheck:
        old_gpu_seconds = (read_json(RECHECK_PRIOR)['combined_GPU_device_seconds'] +
                           read_json(RECHECK_NATIVE)['GPU_device_seconds'] + read_json(RECHECK_FAILED)['GPU_device_seconds'])
        reserved_gpu_seconds = 3 * RECHECK_GPU_LIMIT
    need(old_gpu_seconds + reserved_gpu_seconds <= GPU_DEVICE_SECONDS_CEILING, 'Original GPU allowance would be exceeded')
    need(before['budget_used']['gpu_job_wall_hours'] + (old_gpu_seconds + reserved_gpu_seconds) / 3600 <= budget['gpu_job_wall_hours_max'] -
         budget['gpu_job_wall_hours_reserved_final'], 'GPU ordinary budget insufficient')
    need(before['budget_used']['cpu_job_wall_hours'] + .75 <= budget['cpu_job_wall_hours_max'] -
         budget['cpu_job_wall_hours_reserved_final'], 'CPU ordinary budget insufficient')
    need(shutil.disk_usage(ROOT).free >= 21 * GIB, 'Insufficient local disk reserve')
    name = 'pf1-cpu-topology' if quota_verification else 'pf1-parallel-pool-repair'
    if recheck:
        name = 'pf1-single-dual-recheck'
    run_id = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + f'_{name}_' + uuid.uuid4().hex[:6]
    run = ROOT / 'runs' / run_id
    run.mkdir()
    round_limit = ROUND_SECONDS
    if prior:
        round_limit -= math.ceil(prior['round_wall_seconds'] + read_json(PREVIOUS_ROUND)['round_wall_seconds'])
    if recheck:
        round_limit = RECHECK_WALL_LIMIT
    deadline = time.time() + round_limit
    os.environ['PTCG_PB2_DEADLINE'] = str(deadline)
    config = read_json(ROOT / 'configs/pb2-opponent-bc-science-012.json')
    previous = read_json(PREVIOUS)
    observed = read_json(Path(sys.argv[1]))
    need(observed['exact'] and observed['terminal'] and observed['cgroup_populated'] == '0' and
         not observed['active_project_services'] and observed['Linger'] == 'yes', 'Earlier server observation did not pass')
    cards = []
    expected_cards = (4, 5, 7) if prior else (4, 5)
    for i in expected_cards:
        gpu = next(g for g in observed['gpus'] if int(g['index']) == i)
        need(gpu['compute_processes'] == 0 and gpu['utilization'] == '0', 'Frozen GPU was not idle')
        cards.append({'index': i, 'uuid': gpu['uuid'], 'arena_mib': 4096})
    profile = read_json(ROOT / before['forward_phases']['PF1']['prediction_storage_profile']['path'])
    common_name = REPAIR_ROUND.parent.name if recheck else run_id
    copies = []
    charges = []
    final = {'status': 'FAILED_STOP_LOSS', 'formal_enablement': False, 'scientific_credit': 0,
             'at': utcnow(), 'GPU_device_seconds': None, 'one_round_no_retry': True}

    def validate_quota(value, cores, expected_identity):
        need(value['identity'] == expected_identity and value['effective_quota_cores'] == cores,
             'The archived kernel receipt belongs to another job or quota')
        maximum, period = map(int, value['cpu.max'].split())
        need(maximum == cores * period and value['affinity'] >= cores and value['memory.max'] == MEMORY_MAX_BYTES
             and value['memory.swap.max'] == 0, 'Archived cgroup caps differ from the approved profile')

    def rpc(code, timeout=45, retry_safe=False):
        remaining = deadline - time.time()
        need(remaining > 5, 'Whole comparison deadline reached')
        result = subprocess.run(approved_ssh_command(config), input=code, text=True, encoding='utf-8',
                                errors='replace', capture_output=True, timeout=min(timeout, remaining - 2))
        if result.returncode:
            with (run / 'rpc-errors.log').open('a', encoding='utf-8') as log:
                log.write(result.stderr + '\n')
            raise RuntimeError(f'SSH or remote control failed: {fatal_ssh_kind(result.stderr) or result.returncode}; see rpc-errors.log')
        return json.loads(result.stdout)

    arm, unit, handle, params = None, None, None, {}

    def remote(mode, timeout=45):
        operation = render(REMOTE_CONTROL, SERVER=ACTIVE, PROJECT_ID=PROJECT, RUN=common_name, ARM=arm, UNIT=unit,
                           MODE=mode, PARAMETERS=params, EXPECTED_IDENTITY=handle, PREVIOUS_HANDLE=previous)
        python = ACTIVE + '/.venv/bin/python'
        return rpc(f'import os\nos.execv({python!r}, [{python!r}, "-B", "-c", {operation!r}])\n', timeout)

    def charge_terminal(which, destination, term):
        need(term['identity']==handle and term['terminal_and_empty'], 'Terminal charge is not bound to the admitted service')
        properties = term['properties']
        seconds = (int(properties['ExecMainExitTimestampMonotonic']) -
                   int(properties['ExecMainStartTimestampMonotonic'])) / 1e6
        need(0 < seconds <= params['job_seconds_max'], 'Invalid physical service clock')
        charge = {'arm': which, 'service_seconds': seconds, 'GPU_count': len(params['parallel_gpus']),
                  'GPU_device_seconds': seconds * len(params['parallel_gpus']), 'terminal': term}
        charges.append(charge)
        atomic_json(destination / 'COST.json', charge)

    def collect(which, destination):
        receipt = remote('archive', 150)
        term = receipt['terminal']
        if not any(x['arm'] == which for x in charges):
            charge_terminal(which, destination, term)
        need(charges[-1]['terminal'] == term, 'Archive terminal identity or clock differs from the saved cost')
        atomic_json(destination / 'REMOTE_RETURN_IDENTITY.json', receipt)
        package = destination / 'acceptance-return.zip'
        need(0 < receipt['bytes'] <= 256 * 2**20, 'Return archive exceeds the frozen transfer envelope')
        download_archive(config, ROOT, destination, f'{ACTIVE}/jobs/{arm}/acceptance-return.zip', package,
                         receipt, deadline, min(360 if recheck else 240, int(deadline - time.time() - 100)),
                         attempts_max=3 if recheck else None)
        need(sha256(package) == receipt['sha256'], 'Returned archive SHA differs')
        merged = destination / 'originals'
        merged.mkdir()
        with zipfile.ZipFile(package) as archive:
            need(archive.namelist() == receipt['files'] and len(archive.namelist()) == len(set(archive.namelist())), 'Return inventory differs')
            for entry in archive.infolist():
                relative = Path(entry.filename)
                need(not relative.is_absolute() and '..' not in relative.parts, 'Unsafe return path')
                target = merged / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as source, target.open('xb') as out:
                    shutil.copyfileobj(source, out, 262144)
                    out.flush()
                    os.fsync(out.fileno())
        return merged

    with LOCK.open('x') as stream:
        json.dump({'run_id': run_id, 'pid': os.getpid(), 'role': 'one_engineering_comparison'}, stream)
    try:
        atomic_json(run / 'PREVIOUS_SERVER_IDLE.json', observed)
        if recheck:
            protocol, staged = recheck_protocol(run, cards)
            archive_protocol = REPAIR_ROUND.parent / 'PROTOCOL.json'
            operation = render(VERIFY_STAGED_RECHECK, SERVER=ACTIVE, PROJECT_ID=PROJECT, RUN=common_name,
                               SOURCES=protocol['sources'], ARENA_SHA=staged['arena_sha256'],
                               ORIGINAL_PROTOCOL_SHA=sha256(archive_protocol), PROFILE=profile)
            python = ACTIVE + '/.venv/bin/python'
            imports = render(REMOTE_CONTROL_IMPORTS, SERVER=ACTIVE, RUN=common_name, ARM=common_name, PARAMETERS={})
            check = rpc(f'import os\nos.execv({python!r}, [{python!r}, "-I", "-B", "-c", {imports + operation!r}])\n', 65)
            atomic_json(run / 'REUSED_STAGING_PREFLIGHT.json', check)
            need(check['source_hashes_verified'] and check['conservative_used_bytes'] + 2 * RECHECK_GROWTH <= profile['hard_max_bytes']
                 and check['free_bytes'] >= 21 * GIB, 'Frozen two-arm storage envelope does not fit')
        else:
            protocol = freeze(run, cards, quota_verification=quota_verification)
            upload_inputs(config, run, run / 'inputs.zip', ACTIVE, PROJECT, rpc)
            staged = rpc(render(REMOTE_SETUP, SERVER=ACTIVE, RUN=run_id, INPUT_SHA=sha256(run / 'inputs.zip'),
                                SOURCES=protocol['sources']), 95)
        print(f'Frozen {run_id}, {protocol["decisions"]} real decisions. Order: {protocol["control_order"]}.', flush=True)
        atomic_json(run / 'STAGED_SOURCE.json', staged)
        for which in protocol['control_order']:
            case_began = time.monotonic()
            arm = run_id + '_' + which + '_' + uuid.uuid4().hex[:6]
            unit = 'ptcg-hybrid-prepare-cpu-' + arm.rsplit('_', 1)[-1] + '.service'
            destination = run / which
            destination.mkdir()
            smoke = which in ('smoke', 'dual8')
            mode = {'smoke': 'dual', 'dual8': 'dual', 'triple12': 'triple'}.get(which, which)
            cores = {'dual8': 8, 'triple12': 12}.get(which, 2)
            params = {'project_root': ACTIVE, 'project_id': PROJECT,
                      'comparison_mode': mode, 'smoke_only': smoke, 'CPU_cores': cores,
                      'engineering_only': True, 'job_seconds_max': SMOKE_LIMIT if smoke else TRIPLE_LIMIT if mode == 'triple' else GPU_TIME_LIMIT,
                      'hs1_storage_profile': profile, 'parallel_gpus': cards[:{'single': 1, 'dual': 2, 'triple': 3}[mode]],
                      'gpu_uuid': cards[0]['uuid'],
                      'arena_sha256': staged['arena_sha256'], 'fixture_sha256': protocol['sources']['acceptance-input/fixture.pt']['sha256']}
            if prior:
                params['parallel_cpu_profile'] = PER_GPU_QUOTA
            if recheck:
                params.update(job_seconds_max=RECHECK_GPU_LIMIT, bounded_recheck=True)
            handle = None
            atomic_json(destination / 'LAUNCH_INTENT.json', {'job': arm, 'unit': unit, 'parameters': params})
            handoff = remote('launch', 220)
            connection_closed = time.monotonic()
            handle = handoff['identity']
            atomic_json(destination / 'SSH_CLOSED.json', {**handoff, 'local_observer_child_reaped_at': utcnow()})
            print(f'{which}: startup SSH closed, collection proceeds under the existing unit.', flush=True)
            reconnect = None
            if handoff['ready'] is not None:
                need(0 <= handoff['ssh_reply_remote_monotonic'] - handoff['ready']['monotonic'] < 10,
                     'SSH handoff missed the start of the frozen disconnect interval')
                time.sleep(38)
            while True:
                offline_seconds = time.monotonic() - connection_closed
                status = remote('wait', 130) if recheck else remote('observe')
                if reconnect is None:
                    reconnect = status
                    if recheck:
                        reconnect['local_offline_seconds'] = offline_seconds
                    atomic_json(destination / 'FIRST_RECONNECT.json', status)
                if status['observation']['terminal_and_empty']:
                    if recheck:
                        charge_terminal(which, destination, status['observation'])
                    break
                need(time.time() < handoff['deadline_unix'], 'Service outlived its hard deadline')
                if not recheck:
                    time.sleep(12)
            merged = collect(which, destination)
            # Make the first failure terminal before attempting the second arm.
            need(charges[-1]['terminal']['properties']['Result'] == 'success' and
                 charges[-1]['terminal']['properties']['ExecMainStatus'] == '0', 'Owned GPU service failed, original artifacts retained')
            metrics = read_json(merged / 'metrics.json')
            if smoke:
                traces = [json.loads(line) for line in (merged / 'arena-segment-0.jsonl').read_text(encoding='utf-8').splitlines()]
                registration = [row for row in traces if row['event'] == 'pool_created']
                pointers = [row for row in traces if row['event'] == 'probe_tensor']
                need(len(registration) == len(pointers) == 2 and len({tuple(row['pool_id']) for row in registration}) == 2
                     and all(row['cuda_device'] == row['registration_device'] for row in registration)
                     and all(row['arena_start'] <= row['tensor_start'] < row['tensor_end'] <= row['arena_end'] for row in pointers),
                     'Archived per-device fixed-pool addresses differ or missing')
                need(metrics['service_identity'] == handle and metrics['science_credit'] == 0 and metrics['complete']
                     and metrics['small_tensors_and_pools_verified'] and metrics['model_adam_and_cpu_rng_restored']
                     and len(metrics['positive_PPO']['parallel_decisions_per_card']) == 2, 'Bounded fixed-pool probe failed')
                final['smoke'] = {'verified': True, 'bound_device_indices': [row['gpu_index'] for row in registration],
                                  'PPO_decisions': metrics['positive_PPO']['decisions'], 'GPU_device_seconds': charges[-1]['GPU_device_seconds']}
                if prior:
                    validate_quota(metrics['kernel_quota'], cores, handle)
                    need(metrics['positive_PPO']['adam_increment'] == 1, 'Dual-card quota probe lacks a single Adam step')
                    final['smoke'].update(kernel_quota=metrics['kernel_quota'], GPU_count=2,
                                          dual8_quota_difference_verified=True)
                atomic_json(destination / 'SMOKE_PASS.json', final['smoke'])
                print('smoke: both fixed-pool tensor probes, exact model/Adam restore and one parallel PPO step verified.', flush=True)
                arm = handle = None
                continue
            points = metrics['segments']
            need(metrics['complete'] and metrics['science_credit'] == 0 and metrics['service_identity'] == handle and
                 len({p['pid'] for p in points}) == 3 and all(p['cold_exact'] and p['cold_next']['all_RNG_exact'] for p in points[1:]),
                 'Warm/cold lifecycle gates did not pass')
            first = points[0]['steps'][0]
            need(handoff['ready'] is not None and handoff['ssh_reply_remote_monotonic'] < first['began'] < first['ended'] <= reconnect['clock'],
                 'No complete optimizer step observed during the proved SSH disconnection')
            if recheck:
                need(first['began'] > reconnect['clock'] - reconnect['local_offline_seconds'] + .25,
                     'Optimizer step could precede the local start of disconnection')
                need(metrics['fixture_sha256'] == protocol['sources']['acceptance-input/fixture.pt']['sha256'],
                     'Reported fixture identity differs')
            for point in points:
                need(point['arena_observations'] and all(len(sample['cards']) == len(params['parallel_gpus']) for sample in point['arena_observations']),
                     'Missing fixed VRAM residency observations')
                if prior:
                    validate_quota(point['kernel_quota'], cores, handle)
            for generation in range(1, 5):
                server = read_json(merged / 'prediction-server-receipts' / f'{generation:06}.json')
                package = merged / server['bundle']['relative_path']
                need(server['identity'] == handle and server['local_ACK_created'] is False, 'Wrong archived receipt identity')
                verify_bundle(package, server['bundle'], package.with_suffix('.pt'))
            for sid in protocol['complete_original_BO3']:
                item = read_json(merged / 'rollout-server-receipts' / f'{sid:06}.json')
                row = item['rollout_object']
                need(item['identity'] == handle and item['local_ACK_created'] is False, 'Wrong original BO3 receipt identity')
                verify_rollout(merged / row['relative_path'], row, merged / row['original_source_relative_path'])
            records = [step for point in points for step in point['steps']]
            need([step['batch'] for step in records] == list(range(5)), 'Unequal complete update coverage')
            if prior:
                traces = [json.loads(line) for line in (merged / 'arena-segment-0.jsonl').read_text(encoding='utf-8').splitlines()]
                addresses = [r for r in traces if r['event'] == 'probe_tensor']
                need(len(addresses) == 3 and len({tuple(r['pool_id']) for r in addresses}) == 3 and
                     all(r['arena_start'] <= r['tensor_start'] < r['tensor_end'] <= r['arena_end'] for r in addresses),
                     'Missing on-device fixed-pool address evidence')
                need(all(r['adam_increment'] == 1 for r in records) and
                     [len(r['parallel_decisions_per_card']) for r in records] == [3, 3, 3, 3, 2],
                     'Three-card distribution or once-per-minibatch Adam evidence differs')
            elapsed = time.monotonic() - case_began
            row = {'at': utcnow(), 'arm': which, 'local_full_original_return': True, 'local_archive_pending': False,
                   'distinct_cold_points': 2, 'positive_steps': 5, 'fixed_vram': True,
                   'disconnected_optimizer_step': True, 'verified_rollout_files': 8, 'end_to_end_seconds': elapsed,
                   'PPO_primary_steps_seconds': sum(step['ended'] - step['began'] for step in records)}
            if prior:
                row.update(kernel_quotas=[point['kernel_quota'] for point in points],
                           decisions_per_card=[r['parallel_decisions_per_card'] for r in records],
                           adam_increments=[r['adam_increment'] for r in records],
                           GPU_device_seconds=charges[-1]['GPU_device_seconds'])
            if recheck:
                row.update(complete_BO3=len(protocol['complete_original_BO3']), decisions=sum(x['decisions'] for x in records),
                           service_seconds=charges[-1]['service_seconds'], GPU_device_seconds=charges[-1]['GPU_device_seconds'],
                           archive_bytes=(destination/'acceptance-return.zip').stat().st_size,
                           archive_transfer_seconds=read_json(destination/'RESUMED_TRANSFER.json')['seconds'],
                           proved_local_offline_seconds=reconnect['local_offline_seconds'])
                need(row['decisions']==protocol['decisions'] and all(x['adam_increment']==1 for x in records),
                     'Cross-arm input coverage differs')
            atomic_json(destination / 'LOCAL_FULL_RETURN.json', row)
            copies.append((row, merged))
            print(f'{which}: verified complete local return, {elapsed:.3f} end-to-end seconds.', flush=True)
            arm = handle = None
        folders = [folder for _, folder in copies]
        if prior:
            old_archive = REPAIR_ROUND.parent / 'single/originals/prediction-checkpoints/000004.pt'
            old_receipt = read_json(REPAIR_ROUND.parent / 'single/originals/prediction-server-receipts/000004.json')
            need(sha256(old_archive) == old_receipt['bundle']['descriptor']['checkpoint_sha256'], 'Prior single-card endpoint SHA differs')
            folders.insert(0, REPAIR_ROUND.parent / 'single/originals')
        first, second = [torch.load(folder / 'prediction-checkpoints/000004.pt', map_location='cpu', weights_only=False) for folder in folders]
        differences = {k: maximum_difference(first[k], second[k]) for k in ('model', 'optimizer')}
        final['cross_arm_max_abs'] = differences
        need(max(differences.values()) <= protocol['cold_and_cross_arm_model_Adam_abs_max'], 'Cross-arm model/Adam difference exceeds frozen gate')
        if prior:
            final.update(status='CPU_TOPOLOGIES_PASS_NO_ACTIVATION', triple12=copies[0][0], prior_comparison=prior['comparison'],
                         new_cases_change_both_cpu_quota_and_gpu_count=True, no_gpu_speed_attribution=True)
        else:
            base, candidate = [row for row, _ in copies]
            final.update(status='ENGINEERING_PASS_NO_ACTIVATION', comparison=[base, candidate],
                         end_to_end_improvement_fraction=1 - candidate['end_to_end_seconds'] / base['end_to_end_seconds'])
            if recheck:
                final.update(dual_GPU_cost_change_fraction=candidate['GPU_device_seconds']/base['GPU_device_seconds']-1,
                             scope=protocol['scope'], full_native_self_play_speed_measured=False)
    except BaseException as exc:
        final['failure'] = f'{type(exc).__name__}: {exc}'
        if arm is not None and handle is not None and not any(row['arm'] == which for row in charges):
            try:
                status = remote('observe')
                if not status['observation']['terminal_and_empty']:
                    remote('stop', 60)
                collect(which, destination)
            except BaseException as recovery:
                final['terminal_return_error'] = f'{type(recovery).__name__}: {recovery}'
                final['owned_remote_hard_deadline'] = locals().get('handoff', {}).get('deadline_unix')
        raise
    finally:
        final.update(round_wall_seconds=time.monotonic()-began, charged_arms=charges,
                     GPU_device_seconds=sum(row['GPU_device_seconds'] for row in charges),
                     GPU_device_seconds_pending_reconciliation=bool(arm) and not any(row['arm'] == which for row in charges),
                     previous_GPU_device_seconds=old_gpu_seconds,
                     combined_GPU_device_seconds=old_gpu_seconds + sum(row['GPU_device_seconds'] for row in charges),
                     completed_local_archive=[row for row, _ in copies], no_automatic_retry=True,
                     local_controller_support_wall_seconds=time.monotonic()-began)
        atomic_json(run / 'RESULT.json', final)
        if read_json(LOCK)['run_id'] == run_id:
            LOCK.unlink()
        print(json.dumps({'run': str(run), 'status': final['status'], 'GPU_device_seconds': final['GPU_device_seconds']}), flush=True)


if __name__ == '__main__':
    main()
