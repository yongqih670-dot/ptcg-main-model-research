"""Reconcile one dead local controller against its exact terminal remote lease."""
import base64
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.systemd_job import identity,terminal
from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
ROOT=Path(__file__).resolve().parents[1];RID='20261030T104829Z_tr13-volume-segment-003_ad9f32';run=ROOT/'runs'/RID
DEST=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030/disconnect-recovery';DEST.mkdir(exist_ok=True)
state_path=ROOT/'research/autonomy/state.json';state=read_json(state_path);cfg=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
assert state['active_run_id']==RID and not (run/'attempts.json').exists() and not (run/'remote-terminal.json').exists()
locks=[ROOT/'research/autonomy/job.lock',DEST.parent/'executor.lock'];observed=[]
for old in [state['active_job']]+[read_json(p) for p in locks if p.exists()]:
    try:same=abs(psutil.Process(old['pid']).create_time()-old['created'])<.01
    except psutil.NoSuchProcess:same=False
    assert not same,'A controller is still live'
    observed.append(old)
code=r'''
import base64,hashlib,json,os,sys,time,subprocess
from pathlib import Path
job=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/RUN
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
assert json.loads((job/'identity.json').read_text())==IDENTITY
sys.path.insert(0,str(job/'control'));from ptcg_lab.systemd_job import inspect_service,identity,terminal
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=inspect_service(IDENTITY['unit'])
assert identity(props,boot)==IDENTITY and terminal(props) and props['ControlGroup']==''
names=['recovery-v2.json','payload-config.json','league.json','framework-v2-cadence.jsonl','training-updates.json','progress.json',
 'derived-GPU-acceptance-reuse.json','derived-inheritance.json','inflight.json','engine-manifest.json','failure.json','phase-timing-train.json',
 'checkpoint-commits/index.json','logs/payload.log','active-clock-server.json']
clock=json.loads((job/'active-clock-server.json').read_text());names += [r['path'] for r in clock['wait_records']]
files={}
for name in names:
 p=job/name
 if p.exists():
  data=p.read_bytes();assert len(data)<2**21
  files[name]={'sha256':hashlib.sha256(data).hexdigest(),'base64':base64.b64encode(data).decode()}
print(json.dumps({'service_properties':props,'host_boot_id':boot,'server_unix':time.time(),'files':files}))
'''.replace('RUN',repr(RID)).replace('IDENTITY',repr(lease['identity']))
response=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,check=True,timeout=45);actual=json.loads(response.stdout)
assert identity(actual['service_properties'],actual['host_boot_id'])==lease['identity'] and terminal(actual['service_properties'])
for path in [state_path,ROOT/'research/autonomy/latest-continuation.json',run/'remote-job.json']+locks:
 if not path.exists():continue
 q=DEST/'before'/path.relative_to(ROOT);q.parent.mkdir(parents=True,exist_ok=True)
 with q.open('xb') as f:f.write(path.read_bytes())
for name,row in actual['files'].items():
 data=base64.b64decode(row['base64']);assert hashlib.sha256(data).hexdigest()==row['sha256']
 p=run/'remote-results'/name;p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():assert p.read_bytes()==data
 else:
  with p.open('xb') as f:f.write(data)
receipt={**lease,'at':utcnow(),**{k:actual[k] for k in ['service_properties','host_boot_id','server_unix']},'local_controller_exit_cause':'unknown; both local runner and coordinator disappeared, causing the endpoint to stop its owned service'}
atomic_json(run/'remote-terminal.json',receipt);lease.update(terminal_receipt_path=(run/'remote-terminal.json').relative_to(ROOT).as_posix(),terminal_receipt_sha256=sha256(run/'remote-terminal.json'));atomic_json(run/'remote-job.json',lease)
clock=read_json(run/'remote-results/active-clock-server.json')
for row in clock['wait_records']:
 assert sha256(run/'remote-results'/row['path'])==row['sha256']
gross=math.ceil(clock['gross_seconds']+max(0,float(actual['service_properties']['ExecMainExitTimestampMonotonic'])/1e6-clock['observed_monotonic']))
wait=clock['verified_wait_seconds'];net=gross-wait;old=state['active_job'];assert net>=old['accounted_seconds']-1
state['budget_used']['gpu_job_wall_hours']+=max(0,net-old['accounted_seconds'])/3600
support=DEST.parent/'timeout-repair/support-CPU-separate-ledger.json';support_row=read_json(support)
if not support_row['included_in_root_budget_aggregate']:
 state['budget_used']['cpu_job_wall_hours']+=support_row['conservative_upper_CPU_seconds']/3600
 support_row.update(included_in_root_budget_aggregate=True,aggregation_required_at_next_idle_boundary=False,aggregated_at=utcnow());atomic_json(support,support_row)
atomic_json(run/'attempts.json',[{'attempt':1,'at':utcnow(),'seconds':gross,'exit_code':1,'status':'failed','compute_kind':'gpu',
 'counted_execution_seconds':net,'verified_shared_wait_seconds':wait,'time_basis':'execution_excluding_proven_shared_wait',
 'seconds_basis':'ceil of signed server active clock plus exact same-invocation exit-monotonic interval','fixed_hard_safety_window_seconds':86400}])
sync_remote_intent(ROOT,state,RID);validate_no_unreconciled_remote(ROOT,state)
idx=read_json(run/'remote-results/recovery-v2.json');state.update(active_run_id=None,active_job=None,status='recovering',last_run_id=RID,current_phase='TR13_CONTROLLER_DISCONNECT_RECOVERY',updated_at=utcnow())
state['forward_phases']['TR13']['recovery_required_from_positive_updates']={'run_id':RID,'index_sha256':sha256(run/'remote-results/recovery-v2.json'),'latest_point':idx['points'][-1],'status':'pending','no_parent_restart':True}
for p in locks:
 if p.exists():p.rename(DEST/(p.name+'.stale-preserved'))
atomic_json(state_path,state)
atomic_json(DEST/'reconciliation.json',{'at':utcnow(),'source_run_id':RID,'dead_process_identities':observed,'same_remote_terminal_verified':True,
 'gross_seconds_upper':gross,'verified_wait_seconds':wait,'net_execution_seconds_charged':net,'prior_accounted_seconds':old['accounted_seconds'],
 'latest_point':idx['points'][-1],'support_CPU_cost_aggregated_once':True,'all_original_counts_preserved':True})
atomic_json(DEST/'current-resume-authorization.json',{'at':utcnow(),'source':'direct current user message','user_text':'TR13 已中断，请检查原因并恢复训练',
 'effect':'Resume the existing authorized TR13 from its latest full positive state, overriding stale no-scientific-training entry snapshots for this explicit request only; no new phase, goal or larger numeric budgets.'})
print(json.dumps({'terminal_reconciled':RID,'gross':gross,'net':net,'version':idx['points'][-1]['cursor']['version'],'generation':idx['points'][-1]['generation']}))
