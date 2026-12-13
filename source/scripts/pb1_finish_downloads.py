"""Finite serial executor for exactly three frozen PB1 download batches."""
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

folder = ROOT / 'research/autonomy/activations/PB1-public-replay-20261109/finish-downloads'
folder.mkdir(exist_ok=False)
files = ['scripts/pb1_data_job.py', 'scripts/pb1_download.py', 'ptcg_lab/io.py', 'ptcg_lab/processes.py']
fixed = {name: sha256(ROOT / name) for name in files}
configs = [f'configs/pb1-development-download-{i:03d}.json' for i in (3, 4, 5)]
fixed.update({name: sha256(ROOT / name) for name in configs})
atomic_json(folder / 'FIXED_EXECUTION.json', {'at': utcnow(), 'pid': os.getpid(), 'exact_configs': configs, 'source_hashes': fixed, 'maximum_wall_seconds': 5610, 'no_science_GPU_or_research_controller_created': True})
started = time.monotonic()
steps = []
for config in configs:
    if time.monotonic() - started > 5610 - 1850:
        raise TimeoutError('Finite executor safety deadline')
    if any(sha256(ROOT / name) != digest for name, digest in fixed.items()):
        raise ValueError('Frozen download program/config changed')
    state = read_json(ROOT / 'research/autonomy/state.json')
    if state['active_run_id'] is not None or state['controller_thread_id'] != '00000000-0000-0000-0000-30dcab3ff823':
        raise RuntimeError('Another job/controller must be reconciled')
    job = KillOnCloseJob()
    try:
        child = subprocess.Popen([str(ROOT / '.venv/Scripts/python.exe'), '-B', str(ROOT / 'scripts/pb1_data_job.py'), 'download', '--config', str(ROOT / config), '--seconds', '1800'], cwd=ROOT)
        job.assign(child.pid)
        code = child.wait(timeout=1850)
    finally:
        job.close()
    steps.append({'config': config, 'exit_code': code, 'at': utcnow()})
    atomic_json(folder / 'PROGRESS.json', {'steps': steps, 'wall_seconds': time.monotonic()-started})
    if code:
        raise SystemExit(code)
atomic_json(folder / 'COMPLETE.json', {'at': utcnow(), 'steps': steps, 'wall_seconds': time.monotonic()-started, 'download_only_no_BC_PPO_started': True})
print(json.dumps({'fixed_three_batches_completed': True}), flush=True)
