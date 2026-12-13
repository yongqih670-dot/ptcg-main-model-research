"""Reconcile the missing local B004 controller against its exact stopped server."""
import json, pathlib, subprocess, sys, time
import psutil
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
from tr17_control_support import reference
RID='20261105T222604Z_tr17-b-science-004_87dc1a'
BASE=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
DEST=BASE/'science-b004-recovery-20261106'

def main():
 state=read_json(root/'research/autonomy/state.json');job=state.get('active_job')
 if not job or job['run_id']!=RID or state.get('active_run_id')!=RID:raise ValueError('Exact stale source only')
 observed=read_json(BASE/'OBSERVED_FINITE_EXECUTION.json');actors=[job,observed['actual_executor']]
 lock=read_json(root/'research/autonomy/job.lock');actors.extend([lock,lock['child']])
 for actor in actors:
  try:
   p=psutil.Process(actor['pid'])
   if abs(p.create_time()-actor['created'])<.01:raise ValueError('Original local process still exists; never duplicate')
  except psutil.NoSuchProcess:pass
 run=root/'runs'/RID;cfg=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
 if (run/'attempts.json').exists():raise ValueError('Preserve any existing attempt; inspect first')
 DEST.mkdir(exist_ok=True)
 for name in ['research/autonomy/state.json','research/autonomy/latest-continuation.json','research/autonomy/job.lock',
  'research/autonomy/activations/TR17-full-scheme-AB-20261104/FINITE_EXECUTION_STATUS.json',
  'research/autonomy/activations/TR17-full-scheme-AB-20261104/OBSERVED_FINITE_EXECUTION.json']:
  p=DEST/'before'/name
  if not p.exists():p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((root/name).read_bytes())
 params={'lease':lease,'manifest':sha256(run/'remote-training-manifest.json'),
  'checker':read_json(run/'remote-source.json')['ptcg_lab/systemd_job.py']}
 code='P='+repr(params)+r'''
import os,sys,json,time,hashlib,subprocess
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/P['lease']['run_id'];sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
for x in [p,p/'control',p/'control/ptcg_lab/systemd_job.py']:
 if x.is_symlink() or x.resolve()!=x or x.stat().st_uid!=os.getuid():raise ValueError('Source owner/path differs')
if sha(p/'training-manifest.raw.json')!=P['manifest'] or sha(p/'control/ptcg_lab/systemd_job.py')!=P['checker'] or json.loads((p/'identity.json').read_bytes())!=P['lease']['identity']:raise ValueError('Identity/checker/manifest differs')
sys.path.insert(0,str(p/'control'))
from ptcg_lab import systemd_job
props=systemd_job.inspect_service(P['lease']['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if systemd_job.identity(props,boot)!=P['lease']['identity'] or not systemd_job.terminal(props) or props.get('ControlGroup'):raise ValueError('Exact source not terminal/empty')
files={}
for name in ['active-clock-server.json','manual-training-control.json','transport-attachment.json','resource-training-control.json']:
 q=p/name
 if q.exists():
  if q.is_symlink() or q.stat().st_uid!=os.getuid() or q.stat().st_size>512*1024:raise ValueError('Small owned metadata only')
  raw=q.read_bytes();files[name]={'sha256':hashlib.sha256(raw).hexdigest(),'data':json.loads(raw)}
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(os.getuid()),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(os.getuid())+'/bus')
j=subprocess.run(['journalctl','--user','-u',P['lease']['unit'],'-n','20','--no-pager','-o','json'],env=env,capture_output=True,text=True,timeout=12)
if len(j.stdout)>128*1024:raise ValueError('Owned journal envelope exceeded')
print(json.dumps({'service_properties':props,'host_boot_id':boot,'server_unix':time.time(),'files':files,
 'owned_journal':[json.loads(l) for l in j.stdout.splitlines() if l.startswith('{')],'journal_returncode':j.returncode}))
'''
 result=subprocess.run(ssh_command(cfg),input=code,capture_output=True,text=True,encoding='utf-8',timeout=60)
 if result.returncode:raise RuntimeError(result.stderr[-2000:])
 actual=json.loads(result.stdout);evidence=DEST/'READONLY_TERMINAL_AND_CLOCK.json'
 if evidence.exists():raise ValueError('Never overwrite terminal observation')
 atomic_json(evidence,{'at':utcnow(),'run_id':RID,'read_only_server':True,**actual})
 clock=actual['files']['active-clock-server.json']['data'];props=actual['service_properties']
 if (clock['run_id'],clock['lease_epoch'])!=(RID,lease['lease_epoch']) or clock['verified_wait_seconds']!=0:raise ValueError('Exact zero-wait final clock required')
 end=int(props['ExecMainExitTimestampMonotonic'])/1e6;residual=max(0.,end-clock['observed_monotonic'])
 full=clock['counted_execution_seconds']+residual;booked=job['accounted_seconds']
 if not 0<=booked<=full<=28800:raise ValueError('Measured original net charge outside original ticket')
 terminal=run/'remote-terminal.json'
 if terminal.exists():raise ValueError('Preserve existing terminal receipt')
 atomic_json(terminal,{**lease,'at':utcnow(),**{k:actual[k] for k in ['service_properties','host_boot_id','server_unix']}})
 lease.update(terminal_receipt_path=terminal.relative_to(root).as_posix(),terminal_receipt_sha256=sha256(terminal));atomic_json(run/'remote-job.json',lease)
 attempt={'attempt':1,'at':utcnow(),'seconds':full,'counted_execution_seconds':full,'verified_shared_wait_seconds':0.,
  'exit_code':None,'original_local_process_exit_code_unknown':True,'status':'failed','compute_kind':'gpu',
  'time_basis':'identity_bound_terminal_clock_plus_unrecorded_service_exit_residual','fixed_hard_safety_window_seconds':86400,
  'reconciled_after_abrupt_local_controller_loss':True,'terminal_evidence':reference(root,evidence)}
 atomic_json(run/'attempts.json',[attempt])
 cost=DEST/'CONTROLLER_LOSS_RECONCILIATION.json'
 atomic_json(cost,{'at':utcnow(),'source_run_id':RID,'original_local_process_identities':actors,'original_processes_independently_absent':True,
  'abrupt_local_process_loss_cause_unknown':True,'last_known_local_state':reference(root,DEST/'before/research/autonomy/state.json'),
  'terminal_evidence':reference(root,evidence),'previously_booked_GPU_seconds':booked,'final_clock_counted_seconds':clock['counted_execution_seconds'],
  'last_clock_to_actual_exit_seconds':residual,'full_actual_GPU_seconds':full,'additional_GPU_seconds':full-booked,
  'new_scientific_run_or_attempt_started':False,'original_raw_and_partial_updates_preserved':True,'charged_exactly_once':True})
 state['budget_used']['gpu_job_wall_hours']+=(full-booked)/3600
 state['forward_phases']['TR17'].setdefault('postcontroller_GPU_receipts',[]).append(reference(root,cost))
 sync_remote_intent(root,state,RID);validate_no_unreconciled_remote(root,state)
 state.update(active_run_id=None,active_job=None,last_run_id=RID,status='recovering',current_phase='TR17_B_v115_PARTIAL_ORPHAN_RECOVERY',updated_at=utcnow(),
  next_action='Verify full latest B004 generation10/rev457 partial PPO, then exact same-arm partial continuation. Do not repeat completed optimizer steps.')
 atomic_json(root/'research/autonomy/state.json',state)
 case=BASE/'case-execution/tr17-b-science-004.json'
 if case.exists():raise ValueError('Preserve existing case receipt')
 atomic_json(case,{'at':utcnow(),'label':'tr17-b-science-004','config':'research/autonomy/activations/TR17-full-scheme-AB-20261104/configs/tr17-b-science-004.json',
  'run_id':RID,'exit_code':1,'exit_code_source':'reconciler_failed_outcome_marker_not_original_process_exit_code','original_local_process_exit_code':None,
  'wrapper_seconds':None,'engineering_only':False,'status':'failed','charged_seconds':full,'complete':False,'actual_unique':None,
  'metrics_missing':True,'attempts_sha256':sha256(run/'attempts.json'),'reconciliation':reference(root,cost)})
 finite=read_json(BASE/'FINITE_EXECUTION_STATUS.json');finite.update(status='needs_diagnosis',at=utcnow(),error='Original local finite executor/runner disappeared without an exit receipt; exact terminal source and original fee reconciled.',reconciliation=reference(root,cost))
 atomic_json(BASE/'FINITE_EXECUTION_STATUS.json',finite)
 print({'exact_terminal_empty':True,'service_exit_code':props['ExecMainStatus'],'service_result':props['Result'],
  'full_GPU_seconds':full,'additional_GPU_seconds':full-booked,'original_raw_and_attempt_preserved':True,
  'journal_messages':[r.get('MESSAGE') for r in actual['owned_journal']]})

if __name__=='__main__':main()
