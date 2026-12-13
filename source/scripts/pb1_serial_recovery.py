"""Exactly eight fixed, serial, paced PB1 batches; stop on first failure."""
from pathlib import Path
import json
import os
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.processes import KillOnCloseJob

plan_path = ROOT / 'research/autonomy/activations/PB1-public-replay-20261109/SERIAL_RECOVERY_FIXED_BATCHES.json'
plan = read_json(plan_path)
folder = plan_path.parent / 'serial-recovery-executor'
folder.mkdir(exist_ok=False)
programs = ['scripts/pb1_data_job.py', 'scripts/pb1_download.py', 'ptcg_lab/io.py', 'ptcg_lab/processes.py']
hashes = {p: sha256(ROOT / p) for p in programs}
hashes.update({r['path']: r['sha256'] for r in plan['configs']})
deadline = time.time() + 8*1850+60
atomic_json(folder / 'FIXED_EXECUTION.json', {'at': utcnow(), 'pid': os.getpid(), 'plan_sha256': sha256(plan_path), 'source_hashes': hashes, 'deadline_unix': deadline, 'no_new_controller_Goal_chat_heartbeat_or_science': True})
steps = []
for config in plan['configs']:
    if time.time() > deadline-1850:
        raise TimeoutError('Finite data executor safety window')
    if any(sha256(ROOT / p) != digest for p, digest in hashes.items()):
        raise ValueError('Pinned transport program or source list changed')
    state = read_json(ROOT / 'research/autonomy/state.json')
    if state['active_run_id'] is not None or state['controller_thread_id'] != '00000000-0000-0000-0000-30dcab3ff823':
        raise RuntimeError('Existing job/controller must be reconciled')
    command = [str(ROOT / '.venv/Scripts/python.exe'), '-B', str(ROOT / 'scripts/pb1_data_job.py'), 'download', '--config', str(ROOT / config['path']), '--seconds', '1800']
    job = KillOnCloseJob()
    try:
        child = subprocess.Popen(command, cwd=ROOT)
        job.assign(child.pid)
        code = child.wait(timeout=1850)
    finally:
        job.close()
    steps.append({'config': config['path'], 'at': utcnow(), 'exit_code': code})
    atomic_json(folder / 'PROGRESS.json', {'steps': steps})
    if code:
        atomic_json(folder / 'STOPPED_ON_FAILURE.json', {'at': utcnow(), 'steps': steps, 'remaining_batches_not_started': len(plan['configs'])-len(steps)})
        raise SystemExit(code)
atomic_json(folder / 'COMPLETE.json', {'at': utcnow(), 'steps': steps, 'scientific_updates': 0})
print(json.dumps({'exact_eight_paced_batches_complete': True}), flush=True)
