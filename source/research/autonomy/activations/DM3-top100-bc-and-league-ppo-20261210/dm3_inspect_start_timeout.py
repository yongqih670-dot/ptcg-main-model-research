"""Inspect the exact owned PPO service after a lost startup response."""
import json
import re
import subprocess
import sys
import time

from dm3_common import AUTONOMY, KEY, ROOT, load, ref, save, utcnow
from ptcg_lab.pb2_server_agent import DM3_AUTH


REMOTE = r'''
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time

signal.alarm(45)
run, unit, epoch = (expected[k] for k in ('run_id', 'unit', 'lease_epoch'))
assert re.fullmatch(r'[A-Za-z0-9_-]{12,100}', run)
assert re.fullmatch(r'ptcg-hybrid-trial-[a-f0-9]+-[0-9]+\.service', unit)
root = Path('/srv/storage4/project_user/ptcg-hybrid-v3')
job = root / 'jobs' / run
for p in (root, root / 'jobs', job):
    assert p.resolve() == p and p.stat().st_uid == os.getuid() == 1005
assert json.loads((root / '.ptcg-owner.json').read_text()) == {'uid': 1005, 'root': str(root), 'project_id': project}
ticket_path = job / 'ticket.json'
ticket = json.loads(ticket_path.read_text())
manifest = (job / 'training-manifest.raw.json').read_bytes()
assert (ticket['run_id'], ticket['unit'], ticket['lease_epoch']) == (run, unit, epoch)
assert ticket['manifest_sha256'] == hashlib.sha256(manifest).hexdigest() == expected_manifest
assert json.loads(manifest)['TR13_runtime_scope']['authorization'] == authority
result = subprocess.run(['systemctl','--user','show',unit,'--no-pager','-p',
    'LoadState,ActiveState,SubState,MainPID,ControlGroup,Result,ExecMainCode,ExecMainStatus,InvocationID,ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic'],
    capture_output=True, text=True, timeout=10)
properties = dict(row.split('=',1) for row in result.stdout.splitlines() if '=' in row)
assert properties.get('LoadState') in ('loaded', 'not-found')
properties['unit'] = unit
markers = {n:(job/n).exists() for n in ('DM3-service-start-intent.json','gpu-start-probe.json','identity.json',
    'progress.json','checkpoint.pt','recovery-v2.json','checkpoint-commits','series','rollouts','training-updates.json')}
owned = json.loads(subprocess.check_output(['systemctl','--user','list-units','--all','--type=service',
    '--no-pager','--output=json','ptcg-hybrid-*.service'], text=True,timeout=10))
lease_path = root / 'control/lease.json'
parent_lease = json.loads(lease_path.read_text()) if lease_path.exists() else {}
latest = {}
for n in ('identity.json','progress.json','failure.json','latest-exact-GPU-restore.json',
          'complete-inherited-state-restore.json','PB2-real-input-parity.json'):
    if (job/n).is_file():
        data = (job/n).read_bytes()
        assert len(data) < 512*1024
        latest[n] = {'SHA256': hashlib.sha256(data).hexdigest(), 'body': json.loads(data)}
runtime_files = {n:(job/n).stat().st_size for n in ('checkpoint-commits/index.json','active-clock-server.json',
    'latest-exact-GPU-restore.json','complete-inherited-state-restore.json','DM3-own-deck-binding.json',
    'framework-v2-cadence.jsonl','phase-timing-train.json','logs/payload.log','transport-attachment.json','stderr.log',
    'checkpoint.pt','payload-config.json','derived-inheritance.json','framework-v3-native-manifest.json') if (job/n).is_file()}
cadence = None
if (job/'framework-v2-cadence.jsonl').is_file():
    with (job/'framework-v2-cadence.jsonl').open('rb') as log:
        log.seek(max(0, runtime_files['framework-v2-cadence.jsonl']-4096))
        last = log.read().splitlines()[-1:]
    if last:
        cadence = json.loads(last[0])
receiver = subprocess.check_output(['ps','-u',str(os.getuid()),'-o','pid=,args='],text=True,timeout=8)
receiver_pids = [int(line.split()[0]) for line in receiver.splitlines()
    if str(job) in line and ('training_worker.py' in line or 'training_agent.py' in line)]
processes = []
group = properties.get('ControlGroup')
if group:
    assert group.endswith('/'+unit)
    pids = (Path('/sys/fs/cgroup') / group.lstrip('/') / 'cgroup.procs').read_text().split()
    for pid in pids:
        process = Path('/proc') / str(int(pid))
        if not process.exists():
            continue
        assert process.stat().st_uid == 1005
        io = dict(line.split(': ',1) for line in (process/'io').read_text().splitlines())
        processes.append({'pid':int(pid),'comm':(process/'comm').read_text().strip(),
                          'io':{k:int(io[k]) for k in ('read_bytes','write_bytes','rchar','wchar')}})
print(json.dumps({'observed_unix': time.time(), 'run_id': run, 'unit': unit, 'lease_epoch': epoch,
    'host_boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
    'service_properties': properties, 'run_markers': markers, 'status_metadata': latest,
    'runtime_files': runtime_files, 'latest_reliable_cadence': cadence, 'processes': processes,
    'root_lease_run_id': parent_lease.get('run_id'), 'owned_receiver_pids': receiver_pids,
    'nonterminal_owned_units': [row['unit'] for row in owned if row.get('active') in (
        'active','activating','deactivating','reloading') and row.get('sub') != 'exited'],
    'manifest_sha256': expected_manifest, 'ticket_sha256': hashlib.sha256(ticket_path.read_bytes()).hexdigest()}))
'''


def main():
    began = time.monotonic()
    state = load(AUTONOMY / 'state.json')
    run = state['forward_phases'][KEY]['training_run_ids'][-1]
    folder = ROOT / 'runs' / run
    config = load(folder / 'config.json')
    lease = load(folder / 'remote-job.json')
    if (config['PB2_authorization'] != DM3_AUTH or config['PB2_learning_role'] != 'D'
            or lease['run_id'] != run or lease['identity'] is not None
            or load(folder / 'attempts.json')[0]['status'] != 'failed'
            or 'SSH response deadline for start' not in load(folder / 'terminal-reconciliation-failure.json')['error']):
        raise ValueError('Require the exact unreconciled DM3 PPO startup timeout')
    sys.path.insert(0, str(ROOT / 'scripts'))
    from ac1_register import approved_ssh_command
    prefix = '\n'.join((f'expected = {lease!r}', f'project = {config["project_id"]!r}',
                        f'authority = {DM3_AUTH!r}',
                        f'expected_manifest = {ref(folder / "remote-training-manifest.json")["sha256"]!r}')) + '\n'
    result = subprocess.run(approved_ssh_command(config), input=prefix + REMOTE,
                            text=True, capture_output=True, timeout=55, check=True)
    observation = json.loads(result.stdout)
    label = sys.argv[1] if len(sys.argv) == 2 else 'OBSERVATION'
    if not re.fullmatch(r'[A-Z][A-Z0-9_]{2,24}', label):
        raise ValueError('Unknown observation label')
    path = folder / f'DM3_START_TIMEOUT_{label}.json'
    if path.exists():
        raise FileExistsError(path)
    save(path, {'at': utcnow(), 'CPU_seconds': time.monotonic()-began, 'original_intent': ref(folder / 'remote-job.json'),
                'original_attempt': ref(folder / 'attempts.json'), 'remote': observation})
    print(json.dumps(observation), flush=True)


if __name__ == '__main__':
    main()
