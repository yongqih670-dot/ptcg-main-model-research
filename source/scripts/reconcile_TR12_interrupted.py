"""Reconcile only the proven terminal first TR12 segment; never signal a PID."""
import os, sys, time
from pathlib import Path
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
from ptcg_lab.systemd_job import identity,terminal
from scripts.run_experiment import acquire_lock,is_same_process

root=Path(__file__).resolve().parents[1]
rid='20261028T060043Z_tr12-volume-segment-001_a709d8';run=root/'runs'/rid
sp=root/'research/autonomy/state.json';lock=root/'research/autonomy/job.lock'
obs=sorted((run/'controller-failure-observations').glob('*.json'))[-1]
e=read_json(obs);lease=read_json(run/'remote-job.json');state=read_json(sp)
previous=state['active_job'];holder=read_json(lock)
pipeline=root/'research/autonomy/engineering/TR12-fixed-completion-pipeline.json'
latest_path=root/'research/autonomy/latest-continuation.json';latest=read_json(latest_path)
if (e['run_id']!=rid or not e['terminal_same_invocation'] or time.time()-e['server_unix']>600
        or identity(e['service_properties'],e['host_boot_id'])!=lease['identity']
        or not terminal(e['service_properties']) or e['service_properties']['ControlGroup']!=''):
    raise ValueError('Require fresh exact terminal identity and empty cgroup')
if previous['run_id']!=rid or previous['attempt']!=1 or previous['limit_seconds']!=28800:
    raise ValueError('Original first segment accounting differs')
if holder['child']!={k:previous[k] for k in ('pid','created')}:
    raise ValueError('Original lock/child identity differs')
processes=[holder,holder['child'],latest['finite_pipeline_process']]
observed=[]
for p in processes:
    if is_same_process(p['pid'],p['created']):raise RuntimeError('Original controller still alive')
    try:current=psutil.Process(p['pid']).create_time()
    except psutil.NoSuchProcess:current=None
    observed.append({'original':p,'current_creation':current,'same_original_process':False})
if (run/'attempts.json').exists() or (run/'remote-terminal.json').exists():
    raise RuntimeError('Existing reconciliation must be inspected, never overwritten')
history=run/'controller-failure-history';history.mkdir(exist_ok=True)
backup=[]
for src in [sp,lock,latest_path,pipeline,run/'remote-job.json']:
    digest=sha256(src);dest=history/(src.name+'.'+digest+'.json')
    if dest.exists():assert sha256(dest)==digest
    else:
        with dest.open('xb') as f:f.write(src.read_bytes());f.flush();os.fsync(f.fileno())
    backup.append({'source':src.relative_to(root).as_posix(),'backup':dest.relative_to(root).as_posix(),'sha256':digest})
owner=acquire_lock(lock)
try:
    current=read_json(sp)
    if current!=state:raise RuntimeError('Concurrent state writer detected')
    receipt={**lease,'at':utcnow(),**{k:e[k] for k in ['service_properties','host_boot_id','server_unix']},
        'terminal_journal':e['journal'],'observation':{'path':obs.relative_to(root).as_posix(),'sha256':sha256(obs)},
        'terminal_outcome':'failed','local_controller_exit_cause':'unknown'}
    rp=run/'remote-terminal.json';atomic_json(rp,receipt)
    lease.update(terminal_receipt_path=rp.relative_to(root).as_posix(),terminal_receipt_sha256=sha256(rp))
    atomic_json(run/'remote-job.json',lease)
    sync_remote_intent(root,current,rid);validate_no_unreconciled_remote(root,current)
    extra=max(0,previous['limit_seconds']-previous['accounted_seconds'])
    current['budget_used']['gpu_job_wall_hours']+=extra/3600
    current.setdefault('recovery_accounting',[]).append({'at':utcnow(),'previous':previous,
        'charged_extra_seconds':extra,'cause':'Original local controller exited; exact remote invocation failed. Existing conservative full-cap recovery accounting retained.'})
    atomic_json(run/'attempts.json',[{'attempt':1,'at':utcnow(),'seconds':28800.,'exit_code':1,'status':'failed',
        'compute_kind':'gpu','seconds_basis':'conservative_full_authorized_cap_after_unrecorded_controller_exit',
        'last_recorded_actual_seconds':previous['accounted_seconds'],'original_deadline_unix':lease['deadline_unix']}])
    atomic_json(run/'metrics.json',{'at':utcnow(),'complete':False,'classification':'interrupted_positive_update_full_state_recovery_required',
        'remote_terminal_verified':True,'unique_PPO_trained_decisions_observed':73900,'new_decisions_observed':24727,
        'new_PPO_updates_observed':3,'full_recovery_audit_pending':True,'promotion_eligible':False})
    current.update(active_run_id=None,active_job=None,status='ready',updated_at=utcnow(),last_run_id=rid,
        current_phase='TR12_TERMINAL_ARCHIVE_AND_FULL_RECOVERY_AUDIT',
        next_action='Complete missing archives and audit both full checkpoints plus complete post-checkpoint tail; no new training in this task.')
    evidence=run/'controller-failure-local.json'
    atomic_json(evidence,{'at':utcnow(),'run_id':rid,'process_identity_checks':observed,'backups':backup,
        'conservative_charged_seconds':28800,'additional_charged_seconds':extra,'remote_terminal':receipt['observation'],
        'original_deadline_unchanged':lease['deadline_unix'],'no_process_signals_sent':True,
        'raw_and_attempt_counts_not_reset':True,'local_exit_cause_unknown':True})
    atomic_json(sp,current)
    pp=read_json(pipeline);pp.update(status='interrupted',interruption_observed_at=utcnow(),
        original_controller_alive=False,actual_interrupted_run_id=rid,reconciliation=evidence.relative_to(root).as_posix())
    atomic_json(pipeline,pp)
    latest.update(at=utcnow(),current_phase=current['current_phase'],budget_snapshot=current['budget_used'],
        recorded_state_active_job_is_stale=False,remote_terminal_receipt={'path':rp.relative_to(root).as_posix(),'sha256':sha256(rp)},
        budget_note='Original segment conservatively charged its full 8-hour cap; no historical credit or count reset.',next_action=current['next_action'])
    atomic_json(latest_path,latest)
finally:
    if lock.exists() and read_json(lock)==owner:lock.unlink()
print({'run_id':rid,'terminal_reconciled':True,'additional_GPU_seconds':extra,'budgets':current['budget_used'],'no_signals_or_training':True})
