"""Bounded append-only archive completion/accounting of the stopped partial B004 raw."""
import base64, json, os, subprocess, sys, time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.tr17_ssh_stream import open_readonly_stream
from ptcg_lab.archive_outbox import drain_available
from ptcg_lab.tr17_archive_audit import run as audit
from tr17_control_support import reference,baseline_digest
from tr17_science_pipeline import update_volume

RID='20261105T222604Z_tr17-b-science-004_87dc1a'
BASE=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
DEST=BASE/'science-b004-recovery-20261106'

def main():
 began=time.monotonic();state=read_json(root/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('One idle reconciled controller required')
 run=root/'runs'/RID;cfg=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
 validate_no_unreconciled_remote(root,{'remote_job':lease})
 attempts=read_json(run/'attempts.json');original=attempts[0]['counted_execution_seconds']
 if len(attempts)!=1 or attempts[0]['status']!='failed':raise ValueError('Original failed attempt retained')
 terminal=read_json(DEST/'READONLY_TERMINAL_AND_CLOCK.json');clock=terminal['files']['active-clock-server.json']['data']
 if clock['run_id']!=RID or clock['lease_epoch']!=lease['lease_epoch'] or clock['verified_wait_seconds']!=0:raise ValueError('Actual zero-wait terminal clock required')
 end=int(terminal['service_properties']['ExecMainExitTimestampMonotonic'])/1e6
 residual=max(0.,end-clock['observed_monotonic'])
 full_charge=max(original,clock['counted_execution_seconds']+residual)
 if full_charge+1800>28800:raise ValueError('Original8h net support bound insufficient')
 started=DEST/'POSTFLIGHT_STARTED.json';resume='--resume-read-ack' in sys.argv
 if started.exists() and not resume:raise ValueError('Inspect previous bounded support; never silently repeat')
 deadline=min((read_json(started)['began_unix'] if started.exists() else time.time())+1800,lease['deadline_unix']-60)
 if deadline-time.time()<120:raise ValueError('Original finite support/safety window insufficient')
 if not resume:
  for name in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json','AGENTS.md','research/autonomy/CURRENT_GOAL.md']:
   p=DEST/'before'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((root/name).read_bytes())
  atomic_json(started,{'at':utcnow(),'began_unix':time.time(),'maximum_support_seconds':1800,'source_run_id':RID,
   'original_attempts':reference(root,run/'attempts.json'),'full_original_GPU_seconds':full_charge,
   'no_new_raw_attempt_GPU_service_or_science':True})
 try:
  supplement=DEST/'CONTROLLER_LOSS_RECONCILIATION.json'
  if not supplement.exists():
   extra=full_charge-original
   cost={'at':utcnow(),'source_run_id':RID,'original_attempts':reference(root,run/'attempts.json'),
    'terminal_clock_evidence':reference(root,DEST/'READONLY_TERMINAL_AND_CLOCK.json'),
    'original_booked_GPU_seconds':original,'final_clock_counted_seconds':clock['counted_execution_seconds'],
    'last_clock_to_actual_service_exit_seconds':residual,'full_actual_GPU_seconds':full_charge,
    'additional_GPU_seconds':extra,'original_attempt_and_failed_case_unchanged':True,'charged_exactly_once':True}
   atomic_json(supplement,cost)
   state=read_json(root/'research/autonomy/state.json');state['budget_used']['gpu_job_wall_hours']+=extra/3600
   state['forward_phases']['TR17'].setdefault('postcontroller_GPU_receipts',[]).append(reference(root,supplement))
   atomic_json(root/'research/autonomy/state.json',state)
  else:
   if read_json(supplement)['full_actual_GPU_seconds']!=full_charge:raise ValueError('Immutable accounting differs')
  queue_proof=DEST/'TERMINAL_QUEUE_COMPLETED.json';hashes=read_json(run/'remote-source.json');index_path=run/'remote-results/recovery-v2.json'
  if not queue_proof.exists():
   params={'run':RID,'manifest':sha256(run/'remote-training-manifest.json'),'identity':lease['identity'],
    'hashes':hashes,'index':sha256(index_path),'epoch':lease['lease_epoch'],
    'switches':read_json(root/cfg['framework_v3_manifest']['path'])['optimizations'],'deadline':deadline}
   code='P='+repr(params)+r'''
import json,os,sys,time,hashlib
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/P['run'];sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
if p.resolve()!=p or p.stat().st_uid!=os.getuid() or sha(p/'training-manifest.raw.json')!=P['manifest'] or json.loads((p/'identity.json').read_bytes())!=P['identity']:raise ValueError('Owner/manifest/identity differs')
for name,digest in P['hashes'].items():
 if sha(p/'control'/name)!=digest:raise ValueError('Frozen source changed')
sys.path.insert(0,str(p/'control'))
from ptcg_lab import systemd_job
props=systemd_job.inspect_service(P['identity']['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if systemd_job.identity(props,boot)!=P['identity'] or not systemd_job.terminal(props) or props.get('ControlGroup'):raise ValueError('Original source not terminal/empty')
if sha(p/'recovery-v2.json')!=P['index']:raise ValueError('Latest source index changed')
from ptcg_lab.tr17_outbox import TR17Outbox
index=json.loads((p/'recovery-v2.json').read_bytes());outbox=TR17Outbox(p,p.name,P['epoch'],optimizations=P['switches'])
rows=outbox.records();before=len(rows);required={}
for point in index['points']:
 for ref in [point['model']['object'],point['tail'],point['manifest'],*point['references']]:required[ref['path']]=ref
for name,ref in required.items():
 if time.time()>P['deadline']-120:raise TimeoutError('Original finite support exhausted')
 outbox.queue(name,ref['sha256'],_records=rows)
print(json.dumps({'at_unix':time.time(),'source_index_sha256':P['index'],'required_graph_objects':len(required),
 'new_immutable_queue_entries':len(rows)-before,'GPU_used':False,'service_never_started_stopped_or_signaled':True}))
'''
   queued=subprocess.run(ssh_command(cfg),input=code,capture_output=True,text=True,encoding='utf-8',timeout=min(600,deadline-time.time()-90))
   if queued.returncode:raise RuntimeError(queued.stderr[-3000:])
   atomic_json(queue_proof,json.loads(queued.stdout))
  if read_json(queue_proof)['source_index_sha256']!=sha256(index_path):raise ValueError('Queued source changed')
  archive=run/'online-archive';existing={}
  for path in (archive/RID/'acks').glob('*.json'):
   ack=read_json(path);existing[ack['sha256']]={'archive_root':archive,'ack':ack}
  for catalog_ref in [read_json(root/'research/autonomy/state.json')['forward_phases']['TR17']['arms']['B']['latest_full_state_proof']]:
   proof_path=root/catalog_ref['path'];catalog=proof_path.with_name('verified-archive-catalog.json')
   if sha256(proof_path)!=catalog_ref['sha256']:raise ValueError('Original accepted source changed')
   for item in read_json(catalog)['objects']:existing.setdefault(item['sha256'],{'archive_root':root/item['archive_root'],'ack':item['ack']})
  stream=open_readonly_stream(cfg,root/'ptcg_lab',DEST,deadline);transferred=0;last=0.
  def progress(row,offset):
   nonlocal last
   if time.monotonic()-last>=5:
    atomic_json(DEST/'progress.json',{'at':utcnow(),'stage':'only_missing_terminal_original_bytes','object':row['object'],'bytes_done':offset,'bytes_total':row['bytes']});last=time.monotonic()
  try:
   manifest=read_json(run/'remote-training-manifest.json');checkers=json.loads(base64.b64decode(manifest['framework_v3_manifest_base64']))['runtime_sources']
   if any(hashes.get(name)!=digest for name,digest in checkers.items()):raise ValueError('Original runtime differs')
   attached=stream.request('attach_terminal',{'lease':lease,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
    'source_checker_hashes':checkers,'deadline_unix':deadline})
   if not attached['attached_terminal_only']:raise ValueError('Read/ACK-only attachment required')
   while True:
    if time.time()>deadline-60:raise TimeoutError('Bounded terminal archive support exhausted')
    result=drain_available(stream,archive,RID,lease['lease_epoch'],existing,progress,storage_codec='gzip');transferred+=result['transferred_objects']
    if not result['pending_objects']:break
   stream.request('close')
  finally:stream.close()
  registration=DEST/'LATEST_STATE_REGISTRATION.json'
  atomic_json(registration,{'at':utcnow(),'failed_run_id':RID,'recovery_index_sha256':sha256(index_path),
   'root_cause':'Original local controller/runner abruptly disappeared without exit receipts; exact owned service stopped after EOF grace and its45s stop bound. Latest partial model/Adam/RNG/cursor retained. Numerical and cadence gates passed; cause of local process-tree loss remains unknown.',
   'original_failure_and_charges_retained':True,'fresh_exact_latest_GPU_restore_required_before_science':True,
   'unchanged_accepted_runtime':cfg['framework_v3_manifest']})
  output=DEST/RID
  if output.exists():raise ValueError('Never overwrite completed original-source audit')
  output.mkdir();os.environ['PTCG_JOB_RUN_ID']=RID;os.environ['PTCG_JOB_DEADLINE_UNIX']=str(deadline)
  audit({'project_path':str(root),'source_run_id':RID,'failure_recovery':reference(root,registration),'baseline_update_digest':baseline_digest(root),'latest_only':True},output)
  proof=read_json(output/'metrics.json')
  if (proof['actual_unique'],proof['new_unique'],proof['latest_pending_decisions'],proof['latest_point']['generation'])!=(905302,66182,8332,10) or not proof['within_800_seconds']:raise ValueError('Actual full latest state differs')
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];entry=phase['arms']['B']
  if any(x['run_id']==RID for x in entry['accepted_segments']):raise ValueError('No duplicate scientific credit')
  delta=proof['new_unique']-entry['actual_new_unique']
  if delta!=0 or not proof['checked_points'][-1]['partial_PPO']:raise ValueError('Partial optimizer steps must not receive premature full-update unique credit')
  entry['accepted_segments'].append({'run_id':RID,'new_decisions_this_segment':delta,'charged_GPU_seconds':full_charge,
   'original_attempt_GPU_seconds':original,'additional_GPU_accounting':reference(root,supplement),'proof':reference(root,output/'metrics.json'),
   'pending_decisions':8332,'source_attempt_failed':True,'positive_partial_PPO_preserved':True,'fresh_exact_GPU_restore_required':True})
  entry.update(actual_new_unique=66182,latest_scientific_source=RID,latest_full_state_proof=reference(root,output/'metrics.json'),
   latest_server_version=115,status='latest_v115_partial_rev457_full_CPU_verified_inline_exact_GPU_restore_required',fresh_exact_GPU_restore_required=True)
  phase.update(scientific_recovery_required=reference(root,registration),scientific_training_admitted=True,
   next_action='Only latest B004 v115/905302/+66182/rev457/gen10/full8332PPOinput/cursor407; exact model/Adam/allRNG/partial cursor restore and continue uncompleted optimizer steps to fixed Btarget939120. A sealed then9750BO3.')
  state.update(updated_at=utcnow(),next_action=phase['next_action']);atomic_json(root/'research/autonomy/state.json',state);update_volume(state)
  atomic_json(DEST/'POSTFLIGHT_COMPLETE.json',{'at':utcnow(),'complete':True,'source_run_id':RID,'proof':reference(root,output/'metrics.json'),
   'catalog':reference(root,output/'verified-archive-catalog.json'),'newly_transferred_original_objects':transferred,
   'all_original_hashes_verified':True,'latest_unique':905302,'stage_unique':66182,'pending':8332,'cursor':407,'partial_PPO_preserved':True,
   'same_runtime_acceptance_reused':True,'fresh_exact_GPU_restore_required':True,'no_new_scientific_quantity':True})
  print({'complete':True,'B_stage_unique':66182,'B_remaining_unique':33818,'latest_unique':905302,'pending':8332,'partial_PPO_preserved':True,'transferred_objects':transferred},flush=True)
 finally:
  seconds=time.monotonic()-began;state=read_json(root/'research/autonomy/state.json')
  if state.get('active_job') or state.get('active_run_id'):raise ValueError('No concurrent task during support')
  path=DEST/('POSTFLIGHT_CPU_ACCOUNTING-'+str(len(list(DEST.glob('POSTFLIGHT_CPU_ACCOUNTING-*.json')))+1).zfill(3)+'.json')
  atomic_json(path,{'at':utcnow(),'measured_CPU_seconds':seconds,'source_run_id':RID,'same_original_raw_no_retry':True,
   'bounded1800_seconds':seconds<=1800,'within_original8h_net_and24h_window':full_charge+seconds<=28800 and time.time()<lease['deadline_unix']})
  state['budget_used']['cpu_job_wall_hours']+=seconds/3600;state['forward_phases']['TR17'].setdefault('terminal_support_CPU_receipts',[]).append(reference(root,path));atomic_json(root/'research/autonomy/state.json',state)

if __name__=='__main__':main()
