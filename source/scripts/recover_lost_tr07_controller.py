"""Record the dead controller, conservatively charge its cap, keep remote lock."""
from pathlib import Path
import hashlib,json,os,sys
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.local_cache_retirement import windows_security
from ptcg_lab.evidence_tiering import owned_path
from scripts.run_experiment import is_same_process,acquire_lock

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';lock=p/'research/autonomy/job.lock'
state=read_json(sp);previous=state.get('active_job');rid='20261025T235005Z_tr07-original-second-CPU-sampling_0611aa';run=p/'runs'/rid
if not previous or previous['run_id']!=rid:raise ValueError('Only the exact unrecorded secondTR07 controller can recover here')
holder=read_json(lock)
if holder.get('child')!={'pid':previous['pid'],'created':previous['created']}:
    raise ValueError('Local job-lock child differs from the recorded attempted job')
if is_same_process(previous['pid'],previous['created']) or is_same_process(holder['pid'],holder['created']):
    raise RuntimeError('An original process is still alive; no recovery or new controller')
if (run/'attempts.json').exists():raise RuntimeError('Do not overwrite recorded attempt costs')
sid,owner=windows_security();runs_owner=read_json(p/'research/autonomy/engineering/local-sandbox-runs-owner-20261026.json')['owner_sid_sha256']
tokens={'desktop':hashlib.sha256(sid.encode()).hexdigest(),'current_Codex_sandbox':runs_owner}
owned_path(p,lock,tokens,owner)
history=run/'controller-failure-history';history.mkdir(exist_ok=True)
for src in [sp,lock,p/'research/autonomy'/f"state.json.{holder['pid']}.tmp"]:
    if not src.exists():continue
    owned_path(p,src,tokens,owner);digest=sha256(src);dst=history/(src.name+'.'+digest+'.json')
    if not dst.exists():
        with dst.open('xb') as f:f.write(src.read_bytes());f.flush();os.fsync(f.fileno())
    elif sha256(dst)!=digest:raise ValueError('Recovery evidence already conflicts')
recovery=run/'controller-failure-local.json'
atomic_json(recovery,{'at':utcnow(),'run_id':rid,'original_runner':holder,'last_published_active_job':previous,
    'both_original_processes_missing_or_creation_identity_no_longer_matches':True,
    'captured_exec_session':97678,'captured_exit_code':1,
    'observed_errors':['PermissionError WinError5 replacing state.json.254972.tmp with state.json',
        'FileExistsError reusing state.json.254972.tmp during cleanup'],
    'actual_handle_owner_not_identified':True,'transient_reader_conflict_reproduced_in_real_Windows_test':True,
    'last_recorded_actual_seconds':previous['accounted_seconds'],
    'accounting_rule':'Existing runner recovery reserves the entire unaccounted authorized cap; never credit this back.',
    'scientific_second_attempt_consumed':True,'remote_termination_not_claimed_here':True,
    'actual_fix_test':{'path':'research/autonomy/engineering/windows-atomic-json-actual-sharing-tests-20261026.v2.log',
        'sha256':sha256(p/'research/autonomy/engineering/windows-atomic-json-actual-sharing-tests-20261026.v2.log')}})
current=acquire_lock(lock)
try:
    latest=read_json(sp)
    if latest.get('active_job')!=previous:raise RuntimeError('Another writer changed active state before reconciliation')
    extra=max(0,previous['limit_seconds']-previous.get('accounted_seconds',0))
    latest['budget_used'][previous.get('compute_kind','gpu')+'_job_wall_hours']+=extra/3600
    latest.setdefault('recovery_accounting',[]).append({'at':utcnow(),'previous':previous,'charged_extra_seconds':extra,
        'cause':'Windows atomic state publication failed; original controller/child exited; exact remote terminal pending'})
    atomic_json(run/'attempts.json',[{'attempt':1,'at':utcnow(),'seconds':previous['limit_seconds'],'exit_code':1,'status':'failed',
        'compute_kind':'gpu','seconds_basis':'conservative_full_authorized_cap_after_unrecorded_controller_exit',
        'last_recorded_actual_seconds':previous['accounted_seconds'],'scientific_attempt_index':2}])
    latest.update(active_run_id=None,active_job=None,updated_at=utcnow(),last_run_id=rid,
        current_phase='TR07_CONTROLLER_EXITED_REMOTE_TERMINAL_UNRECONCILED',
        next_action='Read exact remote terminal evidence first. Remote lease remains locked; no restart or thirdTR07 attempt. Preserve full checkpoints/completeBO3 then closeinvalid if targetincomplete. Local atomic write repair actual17tests passed.')
    latest['research_stage']['hypotheses']['TR07'].update(original_training_attempts_consumed=2,remaining_original_training_attempts=0,
        local_controller_failure_evidence={'path':recovery.relative_to(p).as_posix(),'sha256':sha256(recovery)})
    atomic_json(sp,latest)
finally:
    if lock.exists() and read_json(lock)==current:lock.unlink()
print({'run_id':rid,'conservatively_charged_second_seconds':previous['limit_seconds'],
    'additional_seconds':extra,'remote_lease_still_unreconciled':True,'third_training_attempt_allowed':False})
