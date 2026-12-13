"""Preserve the active runner and replace only its waiting finite coordinator."""
from pathlib import Path
import sys
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030'
auth=ROOT/'research/autonomy/authorizations/TR13-segment-acceptance-reuse-20261030.json'
assert not auth.exists()
atomic_json(auth,{'at':utcnow(),'source':'direct human instruction in sole controller chat',
 'user_text':'当前验收完成剩余必要项后，直接进入已经授权的 TR13；同一模型格式、训练代码和环境下，后续分段续训复用验收证据，只检查最新恢复点。',
 'scope':'Existing independent TR13 only. Reuse accepted full/native/GPU and partial-PPO evidence when model format, scientific training code and runtime environment are unchanged. Later segments check the latest complete recovery point and new archive bytes, without repeating the full acceptance suite.',
 'unchanged':['fixed100000 effective unique decisions','absolute endpoint206935','frozen2450 endpointBO3','PPO and opponents','resource/storage/budget limits','two retained recovery points','no full data GitHub upload','no new Goal/chat/agent/heartbeat']})
state=read_json(ROOT/'research/autonomy/state.json');rid=state['active_run_id']
assert rid=='20261030T060652Z_tr13-volume-segment-001_13b8ae'
lock=read_json(DEST/'executor.lock');helper=psutil.Process(lock['pid'])
assert abs(helper.create_time()-lock['created'])<.01 and any(x.endswith('execute_TR13.py') for x in helper.cmdline())
active=state['active_job'];runner=psutil.Process(active['pid'])
assert abs(runner.create_time()-active['created'])<.01 and helper.pid in [p.pid for p in runner.parents()]
assert read_json(DEST/'executor-progress.json')['stage']=='launching_registered_job'
children=[{'pid':p.pid,'created':p.create_time()} for p in helper.children(recursive=True)]
for name in ['scripts/execute_TR13.py','ptcg_lab/server_trial.py','ptcg_lab/server_trial_worker.py','ptcg_lab/tr13_cold_recovery.py','ptcg_lab/tr13_source.py','ptcg_lab/tr13_archive_audit.py','ptcg_lab/tr13_scope.py']:
    p=ROOT/name;q=DEST/'before-segment-reuse'/name;q.parent.mkdir(parents=True,exist_ok=True)
    with q.open('xb') as f:f.write(p.read_bytes())
for name,new in [('executor-source-manifest.json','executor-source-manifest-v3.json')]:
    q=DEST/new
    with q.open('xb') as f:f.write((DEST/name).read_bytes())
helper.terminate();helper.wait(timeout=10) # Exactly this coordinator; never terminate its children.
assert runner.is_running() and abs(runner.create_time()-active['created'])<.01
for row in children:
    p=psutil.Process(row['pid']);assert p.is_running() and abs(p.create_time()-row['created'])<.01
old_lock=DEST/'executor-v3-handoff-lock.json';assert not old_lock.exists()
(DEST/'executor.lock').rename(old_lock)
atomic_json(DEST/'segment-reuse-handoff.json',{'at':utcnow(),'authority':{'path':auth.relative_to(ROOT).as_posix(),'sha256':sha256(auth)},
 'adopt_run':rid,'stopped_only_waiting_coordinator':lock,'active_runner_preserved':active,'children_preserved':children,
 'original_lease_and_attempt_unchanged':True,'next_action':'One replacement finite coordinator waits for the current runner, verifies remaining first-run proof, then reuses acceptance at subsequent segment boundaries.'})
print('Owned coordinator handed off; active TR13 runner and all descendants preserved. Authority SHA256='+sha256(auth))
