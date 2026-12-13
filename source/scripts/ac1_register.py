"""Register the exact A continuation under measured private server capacity."""
import hashlib
import inspect
import json
import math
import base64
from pathlib import Path
import shutil
import subprocess
import time

from ac1_prepare import AUTONOMY, BASE, PARENT_RUN, ROOT, ref
from ptcg_lab.active_clock import AUTH as CLOCK_AUTH
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pb2_server import input_objects, missing_cached_input_uploads, trial_source_files
from ptcg_lab.pb2_server_agent import AC1_AUTH
from ptcg_lab.server_workspace import logical_bytes
from scripts.ptcg_ssh_transfer import approved_ssh_command

GIB = 2**30


def observe(config, failed_run=None, failed_unit=None):
    remote = ('import json, os, shutil, signal, subprocess, time\nfrom pathlib import Path\nsignal.alarm(85)\n'
              + inspect.getsource(logical_bytes) + r'''
roots=[Path('/mnt/'+disk+'_3TB/project_user/ptcg-hybrid-v3') for disk in ('HDD4','HDD1','HDD2')]
for p in roots:
 assert p.resolve()==p and not p.is_symlink() and p.stat().st_uid==os.getuid()==1005 and not p.stat().st_mode&0o077
 assert json.loads((p/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(p)}
free=shutil.disk_usage(roots[0]).free
used=[logical_bytes(p) for p in roots]
live=subprocess.check_output(['systemctl','--user','list-units','--type=service','--state=running','--all','--plain','--no-pager','--no-legend','ptcg-hybrid-*'],text=True,timeout=10).splitlines()
gpu=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits'],text=True,timeout=10).splitlines()
terminal=None
if FAILED_UNIT:
 from stat import S_ISREG
 p=roots[0]/'jobs'/FAILED_RUN
 assert p.resolve()==p and p.stat().st_uid==1005
 ticket=json.loads((p/'ticket.json').read_text());assert ticket['unit']==FAILED_UNIT and ticket['run_id']==FAILED_RUN
 values=subprocess.check_output(['systemctl','--user','show',FAILED_UNIT,'--no-pager','-p','LoadState,ActiveState,SubState,MainPID,ControlGroup,Result,ExecMainStatus,InvocationID,ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic'],text=True,timeout=8)
 properties=dict(line.split('=',1) for line in values.splitlines() if '=' in line);properties['unit']=FAILED_UNIT
 assert properties['ActiveState']=='failed' and properties['MainPID']=='0' and not properties['ControlGroup']
 assert not any((p/name).exists() for name in ('progress.json','series','rollouts','recovery-v2.json','checkpoint.pt'))
 files={}
 for name in ('stderr.log','stdout.log','training-manifest.raw.json'):
  f=p/name;info=f.lstat();assert S_ISREG(info.st_mode) and info.st_uid==1005 and info.st_size<=4*2**20
  files[name]=f.read_text()
 terminal={'ticket_run_id':ticket['run_id'],'ticket_lease_epoch':ticket['lease_epoch'],'ticket_unit':ticket['unit'],
           'service_properties':properties,'host_boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
           'files':files,'scientific_decisions':0,'server_unix':time.time()}
print(json.dumps({'owned_workspace_bytes_by_root':used,'server_free_bytes':min(free,shutil.disk_usage(roots[0]).free),'owned_running_services':live,'authorized_gpu_capacity':gpu[4:8],'observed_unix':time.time(),
 'failed_job_directory':bool(FAILED_RUN and (roots[0]/'jobs'/FAILED_RUN).exists()),'failed_terminal':terminal}))
''')
    remote = remote.replace('FAILED_RUN', repr(failed_run)).replace('FAILED_UNIT', repr(failed_unit))
    result = subprocess.run(approved_ssh_command(config), input=remote, text=True,
                            capture_output=True, timeout=95, check=True)
    return json.loads(result.stdout)


def main():
    began = time.monotonic()
    state_path = AUTONOMY / 'state.json'
    state = read_json(state_path)
    phase = state['forward_phases']['AC1']
    if state['active_run_id'] or state['active_job'] or (AUTONOMY / 'job.lock').exists():
        raise ValueError('AC1 must be idle before registration')
    ids = phase['training_run_ids']
    failed_lease = None
    if not ids and phase['status']=='preparing':
        ordinal, failed_run = 1, None
    elif len(ids)==1 and phase['status']=='science':
        failed_run = ROOT/'runs'/ids[-1]
        assert state['last_run_id']==failed_run.name and not (failed_run/'remote-job.json').exists()
        assert not (failed_run/'server-preparation.json').exists()
        assert 'Initialization source envelope exceeded' in read_json(failed_run/'terminal-reconciliation-failure.json')['error']
        assert read_json(failed_run/'attempts.json')[0]['status']=='failed'
        ordinal = 2
    elif len(ids)==2 and phase['status']=='science':
        failed_run=ROOT/'runs'/ids[-1]
        failed_lease=read_json(failed_run/'remote-job.json')
        assert state['last_run_id']==failed_run.name and state['remote_job']==failed_lease
        assert read_json(failed_run/'attempts.json')[0]['status']=='failed'
        assert 'timed out after 20 seconds' in read_json(failed_run/'terminal-reconciliation-failure.json')['error']
        ordinal=3
    else:
        raise ValueError('Only initial registration or the proven zero-sample packaging repair is admitted')
    assert phase['authority'] == AC1_AUTH and ref(ROOT / AC1_AUTH['path']) == AC1_AUTH
    assert ref(ROOT / phase['parent_restore_audit']['path']) == phase['parent_restore_audit']
    protocol = read_json(ROOT / phase['protocol']['path'])
    parent = ROOT / 'runs' / PARENT_RUN
    seal_path = ROOT / protocol['parent_full_state']['path']
    seal = read_json(seal_path)
    proof_path = ROOT / seal['full_CPU_archive_proof']['path']
    proof = read_json(proof_path)
    catalog = read_json(proof_path.with_name('verified-archive-catalog.json'))
    lease = read_json(parent / 'remote-job.json')
    config = read_json(parent / 'config.json')
    previous = read_json(parent / 'remote-training-manifest.json')
    observed = observe(config, failed_run.name if failed_run else None, failed_lease['unit'] if failed_lease else None)
    if observed['owned_running_services'] or (not failed_lease and observed['failed_job_directory']):
        raise ValueError('Only one heavy job is allowed on the owned server')
    terminal=observed.pop('failed_terminal')
    if failed_lease:
        assert (terminal['ticket_run_id'],terminal['ticket_lease_epoch'],terminal['ticket_unit'])==(
            failed_lease['run_id'],failed_lease['lease_epoch'],failed_lease['unit'])
        from ptcg_lab.systemd_job import identity
        from ptcg_lab.remote_lease import validate_no_unreconciled_remote
        files=terminal.pop('files')
        assert 'bounded_io.py' in files['stderr.log'] and 'Hybrid workspace capacity reached' in files['stderr.log']
        assert hashlib.sha256(files.pop('training-manifest.raw.json').encode()).hexdigest()==sha256(failed_run/'remote-training-manifest.json')
        archive=failed_run/'remote-final-logs'
        archive.mkdir(exist_ok=True)
        for name,contents in files.items():
            path=archive/name
            if not path.exists():path.write_bytes(contents.encode())
            assert path.read_bytes()==contents.encode()
        handle=identity(terminal['service_properties'],terminal['host_boot_id'])
        result=failed_run/'remote-terminal.json'
        atomic_json(result,{**failed_lease,**terminal,'identity':handle,'failure_before_checkpoint_or_sample':True,
                           'original_worker_log':ref(archive/'stderr.log')})
        completed={**failed_lease,'identity':handle,'terminal_receipt_path':ref(result)['path'],'terminal_receipt_sha256':sha256(result)}
        state['remote_job']=completed
        validate_no_unreconciled_remote(ROOT,state)
        atomic_json(failed_run/'remote-job-terminal-reconciled.json',completed)
        atomic_json(failed_run/'remote-job.json',completed)
        atomic_json(state_path,state)
        phase['startup_storage_repair_receipt']=ref(result)
    elif failed_run:
        repair = BASE/'STARTUP_001_RECONCILIATION.json'
        atomic_json(repair, {'at':utcnow(), 'failed_run':failed_run.name,
                            'attempts':ref(failed_run/'attempts.json'),
                            'failed_pre_initialize_locally':True, 'owned_server_directory_absent':True,
                            'remote_service_created':False, 'scientific_decisions':0, 'observed':observed,
                            'repair':'Use the exact original A native source closure as the delivery allowlist.'})
        phase['packaging_repair_receipt']=ref(repair)
    gpus = {int(row.split(',')[0]): [v.strip() for v in row.split(',')] for row in observed['authorized_gpu_capacity']}
    gpu = next((gpus[i] for i in (6, 7, 4, 5) if int(gpus[i][3]) <= 512 and int(gpus[i][4]) == 0), None)
    if gpu is None:
        # Existing launch code waits on real shared resources with the finite clock.
        gpu = gpus[7]
    recipe = read_json(ROOT / protocol['parent_native_recipe']['path'])
    recipe['target_decisions'] = protocol['PPO_effective_unique_decisions_per_arm']
    recipe['league']['fixed_opponents'] = read_json(ROOT / phase['frozen_PPO_opponents']['path'])['opponents']
    suffix='' if ordinal==1 else f'_{ordinal:03d}'
    training_path = BASE / f'NATIVE_TRAINING_RECIPE{suffix}.json'
    atomic_json(training_path, recipe)
    original_runtime = config['framework_v3_manifest']
    assert ref(ROOT / original_runtime['path']) == original_runtime
    runtime = read_json(ROOT / original_runtime['path'])
    permitted = {'active_clock.py', 'pb2_clock_health.py', 'pb2_framework.py', 'pb2_prepare.py',
                 'pb2_runtime.py', 'pb2_scope.py', 'pb2_server.py', 'pb2_server_agent.py',
                 'pb2_server_worker.py', 'pb2_support.py', 'storage_profile.py', 'server_workspace.py', 'systemd_job.py',
                 'public_agent.py', 'tr17_memory_agent.py'}
    changes = {}
    for name, prior in runtime['runtime_sources'].items():
        current = sha256(ROOT / name)
        if current != prior:
            if Path(name).name not in permitted:
                raise ValueError(f'Unexpected numerical or runtime delta: {name}')
            changes[name] = {'original': prior, 'AC1': current}
            runtime['runtime_sources'][name] = current
    runtime.update(AC1_authority=AC1_AUTH, reused_numerical_runtime_sha256=original_runtime['sha256'],
                   AC1_runtime_differences=changes)
    runtime_path = BASE / f'NATIVE_RUNTIME{suffix}.json'
    atomic_json(runtime_path, runtime)
    capacity_path = BASE / f'SERVER_CAPACITY{suffix}.json'
    config.pop('PB2_input_bundle_delivery', None)
    config.pop('PB2_preview_bound_forward', None)
    index = parent / 'remote-results/recovery-v2.json'
    config.update(budget_hypothesis_id='AC1', PB2_authorization=AC1_AUTH,
                  PB2_protocol=phase['protocol'], PB2_science_protocol=phase['protocol'],
                  PB2_opponent_panel=phase['frozen_PPO_opponents'],
                  target_decisions=recipe['target_decisions'],
                  gpu_index=int(gpu[0]), gpu_uuid=gpu[1],
                  training_config_template=ref(training_path)['path'],
                  training_config_template_sha256=sha256(training_path), framework_v3_manifest=ref(runtime_path),
                  source_run_id=PARENT_RUN, TR17_lineage_parent_run_id=PARENT_RUN,
                  existing_restore_source={'run_id': PARENT_RUN, 'lease_epoch': lease['lease_epoch'],
                                           'identity': lease['identity'], 'manifest_sha256': sha256(parent / 'remote-training-manifest.json')},
                  source_v2={'index_sha256': sha256(index), 'point': proof['latest_point']},
                  PB2_latest_scientific_state_seal=ref(seal_path), local_archive_sources=catalog['objects'],
                  AC1_source_allowlist=ref(parent/'remote-source.json'),
                  primary_change='AC1 additional native PPO from exact original A with the frozen difficult-opponent weights',
                  success_criteria='3,280 new independent BO3, gain >= 0.05 and positive stratified 95% CI lower bound')
    originals, mapping, _, _ = input_objects(ROOT, ROOT, config)
    cached = {row['path']: row for row in previous['file_map']}
    if any(cached.get(row['path']) != row for row in mapping):
        raise ValueError('Every focused training input must be an exact subset of A’s original native input')
    uploads = missing_cached_input_uploads(ROOT, [{'sha256': digest, 'bytes': path.stat().st_size}
                                                 for digest, path in originals.items()], config['PB2_input_capsule'])
    needed = config['reserved_future_bytes'] + sum(row['bytes'] for row in uploads)
    actual = sum(observed['owned_workspace_bytes_by_root']) + 256*2**20
    maximum = math.ceil((actual + 1.3*needed + GIB) / GIB) * GIB
    if observed['server_free_bytes'] - (maximum - actual) < 20*GIB:
        raise OSError('Measured training growth does not fit the owned disk reserve')
    if shutil.disk_usage(ROOT).free < 20*GIB + 4*GIB:
        raise OSError('Insufficient local space for the continued training archive')
    observed.update(at=utcnow(), owned_workspace_bytes=actual, forecast_growth_bytes=needed,
                    prospective_hard_max_bytes=maximum, protected_physical_free_bytes=20*GIB)
    atomic_json(capacity_path, observed)
    config['AC1_capacity'] = {'observed_bytes': actual, 'physical_free_bytes': observed['server_free_bytes'],
                              'hard_max_bytes': maximum, 'receipt_sha256': sha256(capacity_path)}
    package = trial_source_files(ROOT, ROOT, config)
    for name, digest in runtime['runtime_sources'].items():
        if hashlib.sha256(package[name]).hexdigest() != digest:
            raise ValueError(f'Agent package did not deliver the reviewed source bytes: {name}')
    from ptcg_lab.pb2_server_agent import SOURCE_ENVELOPE_MAX
    wrapper=b'from ptcg_lab.pb2_server_worker import main\nmain()\n'
    package.update({'training_check.py':wrapper,'training_worker.py':wrapper})
    payload = {name:{'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest()}
               for name,raw in package.items()}
    source_bytes=len(json.dumps(payload,sort_keys=True,separators=(',',':')).encode())
    assert source_bytes<=SOURCE_ENVELOPE_MAX
    prior_rate = sum(a.get('counted_execution_seconds', a['seconds']) for a in read_json(parent/'attempts.json'))
    prior_delta = proof['new_unique']
    estimates = {'GPU_hours': math.ceil(8+(state['budget_used']['gpu_job_wall_hours']-phase['baseline_budget_used']['gpu_job_wall_hours'])),
                 'CPU_hours': 24, 'training_raw': len(ids)+max(2, math.ceil(1.3 * prior_rate * 32768 / prior_delta / 28800)),
                 'evaluation_raw': 6}
    before_path = BASE / 'policy-before-registration.json'
    policy_path = AUTONOMY / 'policy.json'
    policy = read_json(policy_path)
    if not before_path.exists():
        before_path.write_bytes(policy_path.read_bytes())
    budget = policy['budget']
    used = state['budget_used']
    prior_caps = dict(budget)
    for compute, reserve in [('GPU', 8), ('CPU', 12)]:
        field = compute.lower() + '_job_wall_hours'
        budget[field + '_max'] = max(budget[field + '_max'], math.ceil(used[field]+estimates[compute+'_hours']+reserve))
    budget['executed_research_experiments_max'] = max(budget['executed_research_experiments_max'],
        used['executed_research_experiments'] + estimates['training_raw'] - len(ids) + estimates['evaluation_raw'] + 6)
    budget['new_workspace_artifacts_gib_max'] = max(budget['new_workspace_artifacts_gib_max'],
        math.ceil(used['new_workspace_artifacts_gib'] + 1.3*needed/GIB + 2))
    receipt = BASE / f'FORWARD_BUDGET{suffix}.json'
    atomic_json(receipt, {'at': utcnow(), 'authority': AC1_AUTH, 'before': prior_caps, 'after': budget,
                          'training_estimate_basis': {'reference': ref(proof_path), 'charged_seconds': prior_rate,
                                                     'new_effective_unique': prior_delta},
                          'forecast': estimates, 'storage_observation': ref(capacity_path), 'raw_source_envelope_bytes':source_bytes,
                          'final_reserve': {'GPU_hours':8, 'CPU_hours':12, 'raw':6}})
    phase['budget_amendments'].append(ref(receipt))
    phase.update(status='science', capacity=config['AC1_capacity'], capacity_receipt=ref(capacity_path),
                 scientific_training_admitted=True, PPO_acceptance_complete=True,
                 current_runtime_candidate=ref(runtime_path), real_difference_acceptance=config['PB2_acceptance_bundle'],
                 active_clock_authorization=CLOCK_AUTH, server_preparation_constraints={'prospective_new_server_growth_GiB_max':32},
                 raw_limits={'training':estimates['training_raw'], 'engineering':0, 'evaluation':estimates['evaluation_raw']},
                 GPU_hours_max=estimates['GPU_hours'], CPU_hours_max=estimates['CPU_hours'],
                 combined_hours_max=estimates['GPU_hours']+estimates['CPU_hours'])
    cp = ROOT / f'configs/ac1-native-ppo-{ordinal:03d}.json'
    atomic_json(cp, config)
    registry_path = AUTONOMY / 'AC1-approved-configurations.json'
    registry = read_json(registry_path) if registry_path.exists() else {'authority':AC1_AUTH,'configs':{}}
    registry['configs'][hashlib.sha256(json.dumps(config, sort_keys=True, separators=(',', ':')).encode()).hexdigest()]=ref(cp)
    atomic_json(registry_path, registry)
    from ptcg_lab.pb2_scope import validate_stage, validate_shared
    validate_stage(ROOT, config, policy, state, True, False)
    validate_shared(ROOT, config, state)
    phase['last_prepared_config'] = ref(cp)
    used['cpu_job_wall_hours'] += (time.monotonic()-began)/3600
    state.update(updated_at=utcnow(), current_phase='AC1_READY',
                 last_completed_action='Verified original A and registered the measured-capacity AC1 native continuation.',
                 next_action='Launch AC1 native PPO under the exact registered finite ticket.')
    atomic_json(policy_path, policy)
    atomic_json(state_path, state)
    latest_path = AUTONOMY / 'latest-continuation.json'
    latest = read_json(latest_path)
    latest.update(at=utcnow(), current_phase=state['current_phase'], AC1=phase, budget_snapshot=used, next_action=state['next_action'])
    atomic_json(latest_path, latest)
    print(f'AC1 registered for GPU {gpu[0]}; owned workspace limit {maximum/GIB:.0f} GiB; {len(uploads)} new blobs.')


if __name__ == '__main__':
    main()
