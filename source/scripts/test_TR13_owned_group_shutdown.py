"""Finite isolated Linux signal test; no scientific model, optimizer or service."""
import json
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
dest=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030/disconnect-recovery'
target=dest/'signal-shutdown-proof.json'
if target.exists():raise FileExistsError(target)
source=(ROOT/'ptcg_lab/cooperative_shutdown.py').read_text().replace('from .training_control import ControlledTrainingStop','class ControlledTrainingStop(Exception):pass')
child=source+'''
import subprocess,sys,time
gate=CooperativeShutdown()
helper=subprocess.Popen([sys.executable,'-c','import time;time.sleep(10)'])
print('ready',flush=True)
time.sleep(1)
assert gate.requested
try:gate.check()
except ControlledTrainingStop:
    helper.wait(timeout=3)
    print('safe_checkpoint_callback',helper.returncode,flush=True)
else:raise AssertionError('Termination was not deferred')
gate.restore()
'''
remote='''import subprocess,sys,os,signal,json
child=subprocess.Popen([sys.executable,'-B','-c',CHILD],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
assert child.stdout.readline().strip()=='ready'
assert os.getpgid(child.pid)==child.pid
os.killpg(child.pid,signal.SIGTERM)
out,err=child.communicate(timeout=8)
assert child.returncode==0,(child.returncode,out,err)
assert 'safe_checkpoint_callback -15' in out,out
print(json.dumps({'complete':True,'owned_process_group_only':True,'termination_deferred':True,'subordinate_returncode':-15,'safe_checkpoint_callback_reached':True,'production_PPO_executed':False,'unchanged_service_stop_limit_seconds':45}))
'''.replace('CHILD',repr(child))
config=read_json(ROOT/'runs/20261030T104829Z_tr13-volume-segment-003_ad9f32/config.json')
command=ssh_command(config);command[-3]='/srv/storage2/project_user/ptcg-hybrid-v3/.venv/bin/python'
started=time.monotonic();result=subprocess.run(command,input=remote,text=True,capture_output=True,timeout=30)
if result.returncode:raise RuntimeError(result.stderr)
proof=json.loads(result.stdout);elapsed=time.monotonic()-started
proof.update(at=utcnow(),actual_CPU_postflight_wall_seconds=elapsed,source_sha256=sha256(ROOT/'ptcg_lab/cooperative_shutdown.py'))
atomic_json(target,proof)
sp=ROOT/'research/autonomy/state.json';state=read_json(sp)
assert not state.get('active_job') and not state.get('active_run_id')
state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
state.setdefault('recovery_accounting',[]).append({'at':utcnow(),'event':'owned_signal_group_postflight','actual_CPU_seconds_added':elapsed,
    'run_id':'20261030T140003Z_tr13-disconnect-latest-archive-recovery_3a1d61','evidence':{'path':target.relative_to(ROOT).as_posix(),'sha256':sha256(target)}})
atomic_json(sp,state);print(proof)
