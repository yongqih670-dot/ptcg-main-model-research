"""Identity-bound read-only terminal capture and append-only fee reconciliation."""
from pathlib import Path
import base64, hashlib, json, subprocess, sys, time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
from ptcg_lab.terminal_journal import journal_failed_exit
RID='20261102T234335Z_tr16-s002_45497b';run=R/'runs'/RID
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/transport-recovery-20261103'
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 D.mkdir(exist_ok=True);lease=read_json(run/'remote-job.json');cfg=read_json(run/'config.json')
 p={'lease':lease,'manifest':sha256(run/'remote-training-manifest.json'),
    'checker':read_json(run/'remote-source.json')['ptcg_lab/systemd_job.py']}
 code='P='+repr(p)+r'''
import os,json,hashlib,base64,sys,time,signal
from pathlib import Path
signal.alarm(45)
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/P['lease']['run_id']
for f in [r,r/'jobs',j,j/'control',j/'control/ptcg_lab',j/'control/ptcg_lab/systemd_job.py']:
 assert not f.is_symlink() and f.resolve()==f and f.stat().st_uid==os.getuid()==1005
assert hashlib.sha256((j/'training-manifest.raw.json').read_bytes()).hexdigest()==P['manifest']
assert hashlib.sha256((j/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()==P['checker']
assert json.loads((j/'identity.json').read_text())==P['lease']['identity']
sys.path.insert(0,str(j/'control'))
from ptcg_lab import systemd_job,terminal_journal
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(P['lease']['unit'])
assert systemd_job.identity(props,boot)==P['lease']['identity'] and systemd_job.terminal(props) and not props['ControlGroup']
names=['failure.json','progress.json','recovery-v2.json','active-clock-server.json','active-clock-settings.json',
 'resource-training-control.json','manual-control.json','resources.json','inflight.json','framework-v2-cadence.jsonl',
 'phase-timing-worker.json','phase-timing-driver.json','phase-timing.json','logs/payload.log',
 'complete-inherited-state-restore.json','latest-exact-GPU-restore.json']
clock=json.loads((j/'active-clock-server.json').read_text());names.extend(v['path'] for v in clock.get('wait_records',[]))
files={}
for name in names:
 f=j/name
 if not f.exists():continue
 assert f.resolve().is_relative_to(j) and not f.is_symlink() and f.stat().st_uid==1005 and f.stat().st_size<=2**20
 raw=f.read_bytes();files[name]={'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest(),'mtime_ns':f.stat().st_mtime_ns}
index=json.loads((j/'recovery-v2.json').read_text());next_series=index['points'][-1]['cursor']['next_series_id'];tail=[]
for f in sorted((j/'series').glob('[0-9]'*6+'.json')):
 if int(f.stem)>=next_series:
  raw=f.read_bytes();tail.append({'series_id':int(f.stem),'sha256':hashlib.sha256(raw).hexdigest(),'summary':json.loads(raw)})
print(json.dumps({'at_unix':time.time(),'boot':boot,'identity':P['lease']['identity'],'service_properties':props,
 'journal':terminal_journal.read_journal(dict(P['lease']['identity'],unit=P['lease']['unit'])),
 'files':files,'postcheckpoint_series':tail}))
'''
 out=D/'REMOTE_TERMINAL_EVIDENCE.json'
 if out.exists():actual=read_json(out)
 else:
  result=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=55)
  if result.returncode:raise RuntimeError(result.stderr[-1500:])
  actual=json.loads(result.stdout);atomic_json(out,actual)
 for name,item in actual['files'].items():
  raw=base64.b64decode(item['base64'],validate=True);assert hashlib.sha256(raw).hexdigest()==item['sha256']
  target=run/'remote-results'/name;target.parent.mkdir(parents=True,exist_ok=True)
  if target.exists():assert target.read_bytes()==raw
  else:target.write_bytes(raw)
 handle=dict(lease['identity'],unit=lease['unit'])
 journal_path=D/'JOURNAL_IDENTITY_EVIDENCE.json'
 if not journal_path.exists():
  journal_code='P='+repr(p)+r'''
import json,subprocess,os
from pathlib import Path
j=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/P['lease']['run_id']
assert j.resolve()==j and j.stat().st_uid==os.getuid()==1005 and json.loads((j/'identity.json').read_text())==P['lease']['identity']
args=['journalctl','--user','USER_UNIT='+P['lease']['unit'],'USER_INVOCATION_ID='+P['lease']['identity']['invocation_id']]
args+=['MESSAGE_ID='+v for v in ['39f53479d3a045ac8e11786248231fbf','98e322203f7a4ed290d09fe03c09fe15','d9b373ed55a64feb8242e02dbe79a49c','9d1aaa27d60140bd96365438aad20286']]
x=subprocess.run(args+['-n','20','--no-pager','-o','json'],capture_output=True,text=True,timeout=12,check=True)
assert len(x.stdout)<256*1024
print(json.dumps([json.loads(line) for line in x.stdout.splitlines() if line.startswith('{')]))
'''
  x=subprocess.run(ssh_command(cfg),input=journal_code,text=True,capture_output=True,timeout=30)
  if x.returncode:raise RuntimeError(x.stderr[-1500:])
  atomic_json(journal_path,json.loads(x.stdout))
 events=read_json(journal_path)
 for e in events:
  assert e['USER_UNIT']==lease['unit'] and e['USER_INVOCATION_ID']==handle['invocation_id']
  assert e['_UID']=='1005' and e['_COMM']=='systemd' and e['_BOOT_ID']==handle['host_boot_id'].replace('-','')
  assert e['_EXE'] in ('/usr/lib/systemd/systemd','/lib/systemd/systemd')
  assert int(e['__REALTIME_TIMESTAMP'])/1e6<=actual['at_unix']+5
 assert [e['MESSAGE_ID'] for e in events]==['39f53479d3a045ac8e11786248231fbf','98e322203f7a4ed290d09fe03c09fe15','d9b373ed55a64feb8242e02dbe79a49c','9d1aaa27d60140bd96365438aad20286']
 start,exit,failed,stopped=events
 kernel_start=int(actual['service_properties']['ExecMainStartTimestampMonotonic'])
 kernel_exit=int(actual['service_properties']['ExecMainExitTimestampMonotonic'])
 assert kernel_start==int(handle['start_monotonic']) and kernel_start<=int(start['__MONOTONIC_TIMESTAMP'])<kernel_exit
 assert abs(int(exit['__MONOTONIC_TIMESTAMP'])-kernel_exit)<10000 and exit['EXIT_STATUS']=='1'
 assert [int(e['__MONOTONIC_TIMESTAMP']) for e in events]==sorted(int(e['__MONOTONIC_TIMESTAMP']) for e in events)
 proof={'identity':handle,'kernel_start_monotonic':kernel_start,'kernel_exit_monotonic':kernel_exit,
  'manager_started_delay_seconds':(int(start['__MONOTONIC_TIMESTAMP'])-kernel_start)/1e6,
  'exact_kernel_identity_and_manager_exit_verified':True,'original_manager_events':ref(journal_path),
  'legacy_one_second_started_notification_assumption_used':False}
 atomic_json(D/'MANAGER_FAILED_EXIT.json',proof)
 terminal=run/'remote-terminal.json';assert not terminal.exists()
 atomic_json(terminal,dict(lease,at=utcnow(),host_boot_id=actual['boot'],server_unix=actual['at_unix'],service_properties=actual['service_properties']))
 lease.update(terminal_receipt_path=ref(terminal)['path'],terminal_receipt_sha256=sha256(terminal));atomic_json(run/'remote-job.json',lease)
 clock=read_json(run/'remote-results/active-clock-server.json')
 assert (clock['run_id'],clock['lease_epoch'])==(RID,lease['lease_epoch']) and not clock.get('failure')
 for row in clock['wait_records']:
  assert sha256(run/'remote-results'/row['path'])==row['sha256']
 attempts=read_json(run/'attempts.json');assert len(attempts)==1 and attempts[0]['status']=='failed'
 old=attempts[0];assert abs(old['verified_shared_wait_seconds']-clock['verified_wait_seconds'])<1e-7
 assert abs(clock['gross_seconds']-clock['verified_wait_seconds']-clock['counted_execution_seconds'])<1e-6
 assert clock['observed_monotonic']<=int(actual['service_properties']['ExecMainExitTimestampMonotonic'])/1e6+1
 extra=clock['counted_execution_seconds']-old['counted_execution_seconds'];assert 0<=extra<1800
 fee=D/'STOP_TAIL_GPU_ACCOUNTING.json';assert not fee.exists()
 atomic_json(fee,{'at':utcnow(),'run_id':RID,'identity':lease['identity'],'immutable_attempt':ref(run/'attempts.json'),
  'final_clock':ref(run/'remote-results/active-clock-server.json'),'manager_failed_exit':ref(D/'MANAGER_FAILED_EXIT.json'),
  'original_counted_seconds':old['counted_execution_seconds'],'final_clock_counted_seconds':clock['counted_execution_seconds'],
  'additional_GPU_seconds':extra,'wait_credit_already_applied_no_duplicate':True,
  'final_publication_to_main_exit_seconds_conservatively_added':max(0,int(actual['service_properties']['ExecMainExitTimestampMonotonic'])/1e6-clock['observed_monotonic'])})
 feevalue=read_json(fee);extra+=feevalue['final_publication_to_main_exit_seconds_conservatively_added']
 s=read_json(R/'research/autonomy/state.json');assert not s.get('active_job') and not s.get('active_run_id')
 s['budget_used']['gpu_job_wall_hours']+=extra/3600
 phase=s['forward_phases']['TR16'];phase.setdefault('terminal_GPU_adjustments',[]).append(ref(fee))
 sync_remote_intent(R,s,RID);validate_no_unreconciled_remote(R,s)
 phase.update(recovery_required_from_positive_updates={'run_id':RID,'status':'terminal_archive_pending','no_previous_parent_restart':True})
 s.update(updated_at=utcnow(),current_phase='TR16_v68_terminal_archive_pending',next_action='Complete latest v68 archive and exact state proof; reconcile throughput/remaining raw and budget before any continuation.')
 atomic_json(R/'research/autonomy/state.json',s)
 latest=read_json(R/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],budget_snapshot=s['budget_used'],remote_job=s['remote_job'],TR16=phase)
 atomic_json(R/'research/autonomy/latest-continuation.json',latest)
 print(json.dumps({'terminal':True,'extra_GPU_seconds_charged':extra,'clock_net_seconds':clock['counted_execution_seconds'],
  'tail_complete_BO3':len(actual['postcheckpoint_series']),'points':[(v['generation'],v['cursor']) for v in read_json(run/'remote-results/recovery-v2.json')['points']]}))
if __name__=='__main__':main()
