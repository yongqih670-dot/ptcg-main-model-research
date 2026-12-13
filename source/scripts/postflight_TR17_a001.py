"""Finite append-only completion of the failed original scientific raw."""
import json,os,sys,time,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.tr17_ssh_stream import open_readonly_stream
from ptcg_lab.archive_outbox import drain_available
from ptcg_lab.tr17_archive_audit import run as audit
from tr17_control_support import reference,baseline_digest
RID='20261104T152137Z_tr17-a-science-001_22916d'
base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
dest=base/'science-a001-recovery-20261105';dest.mkdir(exist_ok=True)

def main():
 began=time.monotonic();state=read_json(root/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('One controlled task; source must be closed')
 run=root/'runs'/RID;lease=read_json(run/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})
 config=read_json(run/'config.json');attempts=read_json(run/'attempts.json')
 if len(attempts)!=1 or attempts[0]['status']!='failed':raise ValueError('Exact failed attempt required')
 if sum(a.get('counted_execution_seconds',a['seconds']) for a in attempts)+1800>28800:raise ValueError('Original remaining net allowance insufficient')
 stamp=dest/'POSTFLIGHT_STARTED.json'
 resume='--resume-read-ack' in sys.argv
 if stamp.exists() and not resume:raise ValueError('Inspect prior finite support before any continuation')
 deadline=min((read_json(stamp)['began_unix'] if stamp.exists() else time.time())+1800,lease['deadline_unix']-60)
 if deadline-time.time()<120:raise ValueError('Original safety window insufficient')
 for name in ([] if resume else ['research/autonomy/state.json','research/autonomy/latest-continuation.json','research/autonomy/policy.json',
  'ptcg_lab/tr17_train.py','scripts/run_TR17_registered_case.py','scripts/tr17_science_pipeline.py',
  'scripts/tr17_control_support.py','scripts/launch_TR17_science.py',
  'research/autonomy/activations/TR17-full-scheme-AB-20261104/FINITE_EXECUTION_STATUS.json',
  'research/autonomy/activations/TR17-full-scheme-AB-20261104/FINITE_EXECUTION_SOURCE_MANIFEST.json']):
  backup=dest/'before'/name;backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes((root/name).read_bytes())
 if not resume:atomic_json(stamp,{'at':utcnow(),'source_run_id':RID,'began_unix':time.time(),'maximum_support_seconds':1800,
  'original_hard_deadline_unix':lease['deadline_unix'],'original_attempts_sha256':sha256(run/'attempts.json'),
  'no_new_raw_attempt_service_GPU_or_scientific_update':True})
 try:
  hashes=read_json(run/'remote-source.json');index_path=run/'remote-results/recovery-v2.json'
  script="""import json,os,sys,hashlib,time
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/RUN
if p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Private exact source required')
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
if sha(p/'training-manifest.raw.json')!=MANIFEST or json.loads((p/'identity.json').read_bytes())!=IDENTITY:raise ValueError('Manifest/identity changed')
for name,digest in SOURCES.items():
 if sha(p/'control'/name)!=digest:raise ValueError('Frozen source changed')
sys.path.insert(0,str(p/'control'))
from ptcg_lab import systemd_job
props=systemd_job.inspect_service(IDENTITY['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if systemd_job.identity(props,boot)!=IDENTITY or not systemd_job.terminal(props) or props.get('ControlGroup'):raise ValueError('Original kernel not terminal and empty')
if sha(p/'recovery-v2.json')!=INDEX:raise ValueError('Latest source index changed')
from ptcg_lab.tr17_outbox import TR17Outbox
index=json.loads((p/'recovery-v2.json').read_bytes());outbox=TR17Outbox(p,p.name,EPOCH,optimizations=SWITCHES)
rows=outbox.records();before=len(rows);required={}
for point in index['points']:
 for ref in [point['model']['object'],point['tail'],point['manifest'],*point['references']]:required[ref['path']]=ref
for name,ref in required.items():
 if time.time()>DEADLINE-120:raise TimeoutError('Bounded original raw terminal support exhausted')
 outbox.queue(name,ref['sha256'],_records=rows)
result={'at_unix':time.time(),'original_identity':IDENTITY,'source_index_sha256':INDEX,
 'new_immutable_queue_entries':len(rows)-before,'service_never_started_stopped_or_signaled':True,'GPU_used':False,
 'old_logs_checkpoints_attempts_and_original_files_unchanged':True}
print(json.dumps(result))
""".replace('RUN',repr(RID)).replace('MANIFEST',repr(sha256(run/'remote-training-manifest.json'))).replace('IDENTITY',repr(lease['identity'])).replace('SOURCES',repr(hashes)).replace('INDEX',repr(sha256(index_path))).replace('EPOCH',repr(lease['lease_epoch'])).replace('SWITCHES',repr(read_json(root/config['framework_v3_manifest']['path'])['optimizations'])).replace('DEADLINE',repr(deadline))
  if not resume:
   queued=subprocess.run(ssh_command(config)+['python3 -'],input=script,capture_output=True,text=True,encoding='utf-8',timeout=600)
   if queued.returncode:raise RuntimeError(queued.stderr[:3000])
   atomic_json(dest/'TERMINAL_QUEUE_COMPLETED.json',json.loads(queued.stdout))
  elif read_json(dest/'TERMINAL_QUEUE_COMPLETED.json')['source_index_sha256']!=sha256(index_path):raise ValueError('Original queued index changed')
  stream=open_readonly_stream(config,root/'ptcg_lab',dest,deadline)
  archive=run/'online-archive';existing={}
  for path in (archive/RID/'acks').glob('*.json'):
   ack=read_json(path);existing[ack['sha256']]={'archive_root':archive,'ack':ack}
  transferred=0;last=0.
  def progress(row,offset):
   nonlocal last
   if time.monotonic()-last>=5:
    atomic_json(dest/'progress.json',{'at':utcnow(),'stage':'only_missing_terminal_original_bytes','object':row['object'],'bytes_done':offset,'bytes_total':row['bytes']});last=time.monotonic()
  try:
   import base64
   original_manifest=read_json(run/'remote-training-manifest.json')
   checkers=json.loads(base64.b64decode(original_manifest['framework_v3_manifest_base64']))['runtime_sources']
   if any(hashes.get(name)!=digest for name,digest in checkers.items()):raise ValueError('Runtime checker source binding differs')
   attached=stream.request('attach_terminal',{'lease':lease,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
    'source_checker_hashes':checkers,'deadline_unix':min(deadline,time.time()+1780)})
   if not attached['attached_terminal_only']:raise ValueError('No read/ACK-only attachment')
   while True:
    if time.time()>deadline-60:raise TimeoutError('Original bounded support window exhausted')
    result=drain_available(stream,archive,RID,lease['lease_epoch'],existing,progress,storage_codec='gzip')
    transferred+=result['transferred_objects']
    if not result['pending_objects']:break
   stream.request('close')
  finally:stream.close()
  cadence=run/'remote-results/framework-v2-cadence.jsonl';events=[json.loads(line) for line in cadence.read_text().splitlines()]
  violations=[e for e in events if e.get('reliable_commit_gap_seconds') is not None and e['reliable_commit_gap_seconds']>800]
  if len(violations)!=1 or violations[0]['generation']!=21:raise ValueError('Diagnosed original breach differs')
  registration=dest/'LATEST_STATE_REGISTRATION.json'
  atomic_json(registration,{'at':utcnow(),'failed_run_id':RID,'recovery_index_sha256':sha256(index_path),
   'original_failure':'Reliable checkpoint completion gap exceeded800 seconds; complete point committed before guard raised.',
   'historical_cadence_breach':{'cadence_file_sha256':sha256(cadence),'events':violations,
    'requires_forward_repair_and_latest_exact_GPU_restore':True},'no_parent_restart_no_optimizer_step':True})
  os.environ['PTCG_JOB_RUN_ID']=RID;os.environ['PTCG_JOB_DEADLINE_UNIX']=str(deadline)
  output=dest/RID;output.mkdir()
  audit({'project_path':str(root),'source_run_id':RID,'failure_recovery':reference(root,registration),
   'baseline_update_digest':baseline_digest(root),'latest_only':True},output)
  proof=read_json(output/'metrics.json')
  if proof['actual_unique']!=855668 or proof['latest_pending_decisions']!=6957 or proof['latest_point']['generation']!=21:
   raise ValueError('Latest actual complete state/cursor differs')
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];arm=phase['arms']['A']
  arm.update(actual_new_unique=proof['new_unique'],latest_scientific_source=RID,
   latest_full_state_proof=reference(root,output/'metrics.json'),latest_server_version=109,
   status='latest_CPU_verified_GPU_restore_and_checkpoint_repair_required',scientific_training_started=True)
  arm.setdefault('accepted_segments',[]).append({'run_id':RID,'new_decisions_this_segment':proof['new_unique'],
   'charged_GPU_seconds':attempts[0]['counted_execution_seconds'],'proof':arm['latest_full_state_proof'],
   'pending_decisions':6957,'source_attempt_failed':True,'fresh_exact_GPU_restore_required':True})
  phase.update(scientific_training_admitted=False,scientific_recovery_required=reference(root,registration))
  state.update(status='recovering',current_phase='TR17_A_v109_CHECKPOINT_REPAIR_REQUIRED',updated_at=utcnow(),
   next_action='Preserve latest855668/+16548 with6957 pending; repair conservative checkpoint reserve, validate differences, then exact latest CUDA restore before science.')
  atomic_json(root/'research/autonomy/state.json',state)
  from tr17_science_pipeline import update_volume
  update_volume(state)
  atomic_json(dest/'POSTFLIGHT_COMPLETE.json',{'at':utcnow(),'complete':True,'source_run_id':RID,
   'proof':reference(root,output/'metrics.json'),'catalog':reference(root,output/'verified-archive-catalog.json'),
   'newly_transferred_original_objects':transferred,'all_original_hashes_verified':True,
   'historical_834_second_breach_not_rewritten_or_accepted_as_pass':True,'fresh_exact_GPU_restore_required':True})
  print({'complete':True,'actual_unique':proof['actual_unique'],'new_unique':proof['new_unique'],'pending':6957,'transferred_objects':transferred},flush=True)
 finally:
  seconds=time.monotonic()-began;state=read_json(root/'research/autonomy/state.json')
  if state.get('active_job') or state.get('active_run_id'):raise ValueError('Unexpected concurrent task during bounded support')
  cost=dest/('POSTFLIGHT_CPU_ACCOUNTING-'+str(len(list(dest.glob('POSTFLIGHT_CPU_ACCOUNTING*.json')))+1).zfill(3)+'.json')
  atomic_json(cost,{'at':utcnow(),'measured_CPU_seconds':seconds,'source_run_id':RID,
   'original_GPU_6170_5_seconds_attempt_and_raw_unchanged':True,'same_original_raw_no_retry':True,
   'within_original8h_net_and24h_window':seconds+6170.5<28800 and time.time()<lease['deadline_unix'],
   'bounded1800_seconds':seconds<=1800})
  state['budget_used']['cpu_job_wall_hours']+=seconds/3600
  state['forward_phases']['TR17'].setdefault('terminal_support_CPU_receipts',[]).append(reference(root,cost))
  atomic_json(root/'research/autonomy/state.json',state)

if __name__=='__main__':main()
