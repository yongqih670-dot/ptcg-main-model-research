"""One finite single-card TR14 protocol with independent durable log handles."""
from pathlib import Path
import os,runpy,sys,psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,utcnow
if Path(sys.prefix).resolve()!=(ROOT/'.venv').resolve():raise RuntimeError('Private environment required')
D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031'
sys.stdout=(D/'detached-executor.stdout.log').open('x',encoding='utf-8',buffering=1)
sys.stderr=(D/'detached-executor.stderr.log').open('x',encoding='utf-8',buffering=1)
os.chdir(ROOT)
atomic_json(D/'detached-executor-identity.json',{'at':utcnow(),'pid':os.getpid(),'created':psutil.Process().create_time(),
 'private_prefix':sys.prefix,'ancestors':[{'pid':p.pid,'name':p.name()} for p in psutil.Process().parents()],
 'finite_existing_project_budget_only':True,'new_Goal_or_recurring_task':False})
sys.argv=[str(ROOT/'scripts/execute_TR14.py'),'--parent-source','20261030T142634Z_tr13-volume-segment-004_53eca8']
runpy.run_path(sys.argv[0],run_name='__main__')
