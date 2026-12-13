"""Prove that an interrupted input transfer never issued a service start."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from dm3_common import AUTONOMY, KEY, ROOT, STAGE, exclusive, idle, load, publish, ref, save, utcnow, verify
from ptcg_lab.pb2_server_agent import DM3_AUTH


REMOTE = r'''
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess

signal.alarm(90)
def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(1024**2):
            digest.update(chunk)
    return digest.hexdigest()

root = Path('/srv/storage4/project_user/ptcg-hybrid-v3')
assert root.resolve() == root and root.stat().st_uid == os.getuid() and not root.stat().st_mode & 0o077
assert json.loads((root / '.ptcg-owner.json').read_text()) == {'uid': os.getuid(), 'root': str(root), 'project_id': EXPECTED['project']}
run = EXPECTED['run']
assert re.fullmatch(r'[A-Za-z0-9_-]{12,100}', run)
job = root / 'jobs' / run
assert job.resolve() == job and job.stat().st_uid == os.getuid()
manifest_path = job / 'training-manifest.raw.json'
assert sha256(manifest_path) == EXPECTED['manifest']
manifest = json.loads(manifest_path.read_text())
ticket = json.loads((job / 'ticket.json').read_text())
assert manifest['TR13_runtime_scope']['authorization'] == EXPECTED['authority']
assert ticket['manifest_sha256'] == EXPECTED['manifest']
assert (ticket['unit'], ticket['run_id'], ticket['lease_epoch']) == (EXPECTED['unit'], run, EXPECTED['epoch'])
assert not any((job / name).exists() for name in ('identity.json','gpu-start-probe.json','DM3-service-start-intent.json','progress.json','checkpoint.pt','recovery-v2.json','series','rollouts'))
assert json.loads((root / 'control/lease.json').read_text())['run_id'] != run
params = ['systemctl', '--user', 'show', EXPECTED['unit'], '--no-pager', '-p', 'LoadState,ActiveState,SubState,ControlGroup,InvocationID,MainPID']
process = subprocess.run(params, capture_output=True, text=True, timeout=10)
props = dict(line.split('=', 1) for line in process.stdout.splitlines() if '=' in line)
assert props['LoadState'] == 'not-found' and not props.get('ControlGroup')
assert props.get('MainPID', '0') == '0' and not props.get('InvocationID', '').strip('0')
running = subprocess.check_output(['systemctl','--user','list-units','--all','--type=service','--state=running','--plain','--no-pager','--no-legend','ptcg-hybrid-*'], text=True, timeout=10)
assert not running.strip()
rows = []
for index, item in enumerate(manifest['files']):
    assert item['file'] == item['sha256'] + '.blob' and re.fullmatch(r'[0-9a-f]{64}\.blob', item['file'])
    for complete, suffix in ((True, ''), (False, '.partial')):
        path = job / 'stage' / (item['file'] + suffix)
        if path.exists():
            assert path.resolve() == path and path.stat().st_uid == os.getuid()
            size = path.stat().st_size
            if not size:
                continue
            assert 0 < size <= item['bytes']
            digest = sha256(path)
            assert not complete or size == item['bytes'] and digest == item['sha256']
            rows.append(dict(index=index, bytes=size, sha256=digest, complete=complete))
            break
assert shutil.disk_usage(root).free >= 20 * 2**30
print(json.dumps({'unit': EXPECTED['unit'], 'properties': props, 'stage_rows': rows, 'free_bytes': shutil.disk_usage(root).free}))
'''


def main():
    began = time.monotonic()
    sys.path.insert(0, str(ROOT / 'scripts'))
    from ac1_register import approved_ssh_command
    from ptcg_lab.dm3_staging import verify_prefix

    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        state = idle()
        phase = state['forward_phases'][KEY]
        run = state['last_run_id']
        path = ROOT / 'runs' / run
        config = load(path / 'config.json')
        attempts = load(path / 'attempts.json')
        if (run != phase['training_run_ids'][-1] or config['PB2_authorization'] != DM3_AUTH
                or len(attempts) != 1 or attempts[0]['status'] != 'failed' or (path / 'remote-job.json').exists()
                or not (path / 'server-preparation.json').exists()
                or load(path / 'progress.json')['stage'] != 'uploading_training_inputs'):
            raise ValueError('Only the failed original DM3 pre-service input-transfer raw can be reconciled')
        manifest = ref(path / 'remote-training-manifest.json')
        epoch = load(path / 'experiment.json')['remote_lease_epoch']
        unit = f"ptcg-hybrid-trial-{run.rsplit('_', 1)[1]}-{epoch}.service"
        values = {'manifest': manifest['sha256'], 'unit': unit, 'run': run, 'epoch': epoch,
                  'authority': DM3_AUTH, 'project': config['project_id']}
        script = 'EXPECTED = ' + repr(values) + '\n' + REMOTE
        result = subprocess.run(approved_ssh_command(config), input=script, text=True, capture_output=True,
                                timeout=95, check=True)
        observation = json.loads(result.stdout)
        expected = load(verify(manifest))['files']
        delivery = load(verify(config['PB2_input_bundle_delivery']))
        shards = {row['sha256']: verify(row) for row in delivery['local_shards']}
        for row in observation['stage_rows']:
            item = expected[row['index']]
            with shards[item['sha256']].open('rb') as stream:
                verify_prefix(stream, row['bytes'], row['sha256'])
        receipt = path / 'PRE_SERVICE_TRANSPORT_RECONCILED.json'
        if receipt.exists():
            raise FileExistsError(receipt)
        save(receipt, {'at': utcnow(), 'original_failed_attempt': ref(path / 'attempts.json'),
                       'original_failure': ref(path / 'terminal-reconciliation-failure.json'),
                       'original_ssh_error': ref(path / 'ssh-stream-errors.log'),
                       'GPU_service_started': False, 'PPO_effective_unique_credit': 0,
                       'original_charges_preserved': True, 'terminal_server_observation': observation,
                       'prior_staged_inputs': {'run_id': run, 'manifest_sha256': manifest['sha256'],
                                               'rows': observation['stage_rows']},
                       'CPU_seconds': time.monotonic()-began})
        state['budget_used']['cpu_job_wall_hours'] += load(receipt)['CPU_seconds'] / 3600
        phase['original_pre_service_termination'] = ref(receipt)
        phase.setdefault('support_CPU_receipts', []).append(ref(receipt))
        publish(state, 'First BC staging failure preserved and no GPU service verified. Reuse only original byte prefixes.')
        print({'proof': ref(receipt), 'reusable_input_bytes': sum(r['bytes'] for r in observation['stage_rows'])}, flush=True)


def reconcile_cursor_initialization():
    from ptcg_lab.pb2_bc_cursor import begin, next_batch, validate
    from ptcg_lab.remote_lease import validate_no_unreconciled_remote

    began=time.monotonic()
    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        state=idle()
        phase=state['forward_phases'][KEY]
        run=state['last_run_id']
        path=ROOT / 'runs' / run
        config=load(path / 'config.json')
        attempts=load(path / 'attempts.json')
        lease=load(path / 'remote-job.json')
        terminal=load(verify({'path': lease['terminal_receipt_path'], 'sha256': lease['terminal_receipt_sha256']}))
        validate_no_unreconciled_remote(ROOT, {'remote_job': lease})
        evidence=path / 'remote-results/payload.log'
        if (run!=phase['training_run_ids'][-1] or config['PB2_authorization']!=DM3_AUTH
                or len(attempts)!=1 or attempts[0]['status']!='failed'
                or not lease['actual_gpu_start_probe']['no_existing_compute_users']
                or terminal['service_properties']['ControlGroup']
                or terminal['service_properties']['ExecMainStatus']!='1'
                or 'state = saved.get(\'supervised_state\') or cursor.begin' not in evidence.read_text(encoding='utf-8')
                or 'A training BO3 contains missing, mixed or validation games' not in evidence.read_text(encoding='utf-8')
                or phase['arms']['OPPONENT_BC']['positive_optimizer_state_exists']):
            raise ValueError('Require the exact original DM3 zero-update cursor initialization failure')
        attach=path / 'remote-results/PB2-input-bundle-materialization.json'
        original=load(attach)
        bundle=load(verify(config['PB2_input_bundle_delivery']))
        actual_original={x['sha256']:x['bytes'] for x in bundle['spec']['original_files']}
        manifest=path / 'remote-training-manifest.json'
        mapped={x['sha256']:x['bytes'] for x in load(manifest)['file_map']}
        if (not original['complete'] or not original['all_original_bytes_and_full_SHA256_verified']
                or original['original_files']!=len(actual_original) or actual_original!=mapped):
            raise ValueError('Second raw did not complete the same hash-bound input capsule')
        recipe=load(verify(phase['BC_recipe']))
        dataset=load(verify(phase['compiled_supervised_dataset']))
        groups=dataset['train_groups']
        prepared=begin(groups, recipe['seed'], recipe['bc']['target_nonforced_per_batch'], dm3_source=True)
        validate(prepared, groups)
        first=next_batch(prepared, groups, recipe['BC_stop_after_training_BO3'])
        try:
            begin(groups, recipe['seed'], recipe['bc']['target_nonforced_per_batch'])
        except ValueError:
            pass
        else:
            raise ValueError('DM3 dataset leaked into legacy cursor authority')
        receipt=path / 'CPU_CURSOR_ADMISSION_FIX_AND_INPUT_CACHE.json'
        save(receipt, {'at': utcnow(), 'original_failed_attempt': ref(path / 'attempts.json'),
                       'original_exception': ref(evidence), 'original_terminal': ref(path / 'remote-terminal.json'),
                       'original_complete_input_materialization': ref(attach),
                       'cursor_input_rows': len(groups), 'cursor_first_frozen_batch': first,
                       'exact_same_input_order_hash': prepared['input_identity_sha256'],
                       'private_test_set_opened': False, 'original_zero_model_fork': phase['arms']['OPPONENT_BC']['initial_CPU_origin'],
                       'original_GPU_optimizer_steps': 0, 'PPO_effective_unique_credit': 0,
                       'cached_inputs': {'run_id': run, 'manifest_sha256': ref(manifest)['sha256']},
                       'CPU_seconds': time.monotonic()-began})
        phase['BC_verified_input_capsule']=ref(receipt)
        phase.setdefault('support_CPU_receipts', []).append(ref(receipt))
        state['budget_used']['cpu_job_wall_hours']+=load(receipt)['CPU_seconds']/3600
        publish(state, 'Preserve zero-update DM3 cursor failure and reuse exact already materialized inputs.')
        print(ref(receipt),flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--cursor-failure',action='store_true')
    args=parser.parse_args()
    if args.cursor_failure:
        reconcile_cursor_initialization()
    else:
        main()
