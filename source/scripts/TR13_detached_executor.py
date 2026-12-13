"""One finite authorized executor, launched independently with durable log handles."""
from pathlib import Path
import os
import runpy
import sys
import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,utcnow

if Path(sys.prefix).resolve()!=(ROOT/'.venv').resolve():
    raise RuntimeError('The private project environment is required')
dest=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030/disconnect-recovery'
sys.stdout=(dest/'detached-executor.stdout.log').open('x',encoding='utf-8',buffering=1)
sys.stderr=(dest/'detached-executor.stderr.log').open('x',encoding='utf-8',buffering=1)
os.chdir(ROOT)
atomic_json(dest/'detached-executor-identity.json',{'at':utcnow(),'pid':os.getpid(),
    'created':psutil.Process().create_time(),'private_prefix':sys.prefix,
    'ancestors':[{'pid':p.pid,'name':p.name()} for p in psutil.Process().parents()],
    'finite_existing_TR13_protocol_only':True,'recurring_or_new_Goal':False})
sys.argv=[str(ROOT/'scripts/execute_TR13.py'),'--resume-registered-run','20261030T142634Z_tr13-volume-segment-004_53eca8']
runpy.run_path(sys.argv[0],run_name='__main__')
