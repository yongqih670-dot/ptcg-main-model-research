"""Publish archival/recovery facts without authorizing or launching training."""
import os,sys,time,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from scripts.run_experiment import acquire_lock,artifact_gib

root=Path(__file__).resolve().parents[1];start=time.perf_counter()
sp=root/'research/autonomy/state.json';lock=root/'research/autonomy/job.lock'
s=read_json(sp)
if s.get('active_job') or s.get('active_run_id') or lock.exists():raise RuntimeError('Collect live runner before ledger publication')
validate_no_unreconciled_remote(root,s)
ar='20261028T093017Z_tr12-terminal-missing-archive_8f7625';au='20261028T093904Z_tr12-full-state-tail_e16975'
source='20261028T060043Z_tr12-volume-segment-001_a709d8'
def ref(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
am=read_json(root/'runs'/ar/'metrics.json');m=read_json(root/'runs'/au/'metrics.json')
attempts={rid:read_json(root/'runs'/rid/'attempts.json') for rid in (ar,au)}
if not am['complete'] or not m['complete'] or any(len(a)!=1 or a[0]['status']!='completed' for a in attempts.values()):raise ValueError('Actual engineering completion missing')
if m['total_complete_outbox_ACKs']!=302 or m['pending_decisions']!=104 or m['TR12_new_unique_PPO_decisions']!=24727 or m['optimizer_steps_executed']!=0:raise ValueError('Recovery facts differ')
if s['forward_phases']['TR12']['training_run_ids']!=[source]:raise ValueError('Concurrent scientific continuation detected')
dest=root/'research/autonomy/engineering/TR12-archive-full-state-completion-20261028.json'
if dest.exists():raise RuntimeError('Existing immutable completion receipt must be reused')
latest_path=root/'research/autonomy/latest-continuation.json';latest=read_json(latest_path)
pipeline_path=root/'research/autonomy/engineering/TR12-fixed-completion-pipeline.json'
history=root/'research/autonomy/engineering/TR12-recovery-publication-originals';history.mkdir(exist_ok=True)
backups=[]
for path in (sp,latest_path,pipeline_path):
    digest=sha256(path);backup=history/(path.name+'.'+digest+'.json')
    if backup.exists():assert sha256(backup)==digest
    else:
        with backup.open('xb') as f:f.write(path.read_bytes());f.flush();os.fsync(f.fileno())
    backups.append({'source':path.relative_to(root).as_posix(),**ref(backup)})
owner=acquire_lock(lock)
try:
    if read_json(sp)!=s:raise RuntimeError('Concurrent state writer')
    working=artifact_gib();free=shutil.disk_usage(root).free/2**30
    if working>=120 or free<20:raise RuntimeError('Physical/workset reserve violated')
    # Exact observed command/verification costs not already charged by a runner.
    observation_seconds=1.7468109+2.4200614+0.3361041+0.2884491999866441
    event='TR12_TERMINAL_ARCHIVE_RECOVERY_PUBLICATION'
    if any(x.get('event')==event for x in s.get('engineering_events',[])):raise ValueError('Publication accounting already applied')
    publication_seconds=time.perf_counter()-start
    s['budget_used']['cpu_job_wall_hours']+=(observation_seconds+publication_seconds)/3600
    s['budget_used']['new_workspace_artifacts_gib']=working
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':event,'budget_hypothesis_id':'TR12',
        'CPU_seconds':observation_seconds+publication_seconds,'observation_seconds':observation_seconds,
        'publication_seconds':publication_seconds,'runner_job_seconds_already_charged_separately':True})
    next_action='Archive and full CPU recovery audit complete. Before any new scientific segment, bind verified complete series471 tail and exclude unfinished472 in segment transfer; run current-endpoint zero-update GPU difference acceptance under shared protection. No new training was started by this task.'
    s.update(status='ready',current_phase='TR12_ARCHIVE_AND_FULL_CPU_RECOVERY_VERIFIED',active_run_id=None,active_job=None,
        updated_at=utcnow(),next_action=next_action)
    for key,rid in [('TR12_TERMINAL_ARCHIVE_001',ar),('TR12_INTERRUPTED_FULL_STATE_001',au)]:
        s['research_stage']['engineering_tasks'][key].update(status='completed',completed_at=utcnow(),metrics=ref(root/'runs'/rid/'metrics.json'))
    reportref=ref(root/'runs'/au/'verified-recovery-report.json')
    recovery={'source_run_id':source,'archive_complete':True,'full_CPU_recovery_passed':True,'GPU_difference_acceptance_pending':True,
        'report':reportref,'complete_ACKs':302,'retained_generations':[11,12],'pending_decisions':104,
        'interrupted_series_excluded':472,'next_series_id':473,'latest_checkpoint':m['source_point']['checkpoint'],
        'training_route_ready':False,'new_training_started':False}
    s['forward_phases']['TR12']['interruption_recovery']=recovery
    s['forward_phases']['TR12']['verified_partial_volume']={
        'new_unique_PPO_decisions':24727,'new_PPO_updates':3,'new_complete_BO3':142,'new_complete_games':361,
        'new_sampled_decisions':24831,'lineage_unique_PPO_decisions':73900,
        'not_yet_appended_to_final_volume_ledger':True,'report':reportref}
    base=s['forward_phases']['TR12']['baseline_budget_used'];used=s['budget_used']
    phase_remaining={'GPU_hours':84-(used['gpu_job_wall_hours']-base['gpu_job_wall_hours']),
        'CPU_hours':12-(used['cpu_job_wall_hours']-base['cpu_job_wall_hours']),
        'training_raws':15,'evaluation_raws':4}
    receipt={'at':utcnow(),'complete':True,'scope':'archival_and_full_CPU_state_recovery_only','source_run_id':source,
        'terminal_archive':ref(root/'runs'/ar/'metrics.json'),'full_recovery_audit':reportref,
        'completed_archive_index':ref(root/'runs'/au/'completed-archive-index.json'),
        'actual_archive_job_seconds':attempts[ar][0]['seconds'],'actual_recovery_audit_job_seconds':attempts[au][0]['seconds'],
        'original_ACKs_reused':298,'new_ACKs':m['new_ACKs'],'total_complete_ACKs':302,
        'remote_originals_retained':True,'source_terminal_file_count':951,'raw_network_bytes_avoided':261180010,
        'local_working_set_GiB':working,'local_physical_free_GiB':free,
        'budget_used':used,'TR12_remaining':phase_remaining,'prior_raw_attempt_deadline_costs_preserved':True,
        'source_run_failed_cap_charged_GPU_hours':8,'original_controller_exit_root_cause':'unknown',
        'scientific_unique_increment':24727,'untrained_tail_decisions':104,'trained_increment_changed_during_audit':False,
        'no_scientific_or_evaluation_job_started':True,'platform_original_Goal_stays_paused_incomplete':True,
        'remaining_before_training':['complete-tail handoff integration','current-endpoint zero-update GPU recovery difference acceptance'],
        'backups':backups,'next_action':next_action}
    atomic_json(dest,receipt);s['forward_phases']['TR12']['interruption_recovery']['completion_receipt']=ref(dest)
    atomic_json(sp,s)
    latest.update(at=utcnow(),current_phase=s['current_phase'],active_run_id=None,exec_session_id=None,
        budget_snapshot=used,budget_note='All completed archive/audit jobs charged actual elapsed time. Lost original scientific controller retains its conservative full8h cap.',
        latest_checkpoint_archive_incomplete=False,newest_complete_untrained_tail_decisions=104,
        TR12_archive_and_recovery=recovery,TR12_archive_completion_receipt=ref(dest),TR12_remaining=phase_remaining,
        recorded_state_active_job_is_stale=False,TR12_training_route_ready=False,
        TR12_verified_new_actual_unique_decisions=24727,TR12_verified_new_PPO_updates=3,
        TR12_verified_lineage_actual_unique_decisions=73900,
        TR12_partial_volume_not_yet_in_final_project_ledger=True,
        local_working_set_GiB=working,local_physical_free_GiB=free,next_action=next_action)
    atomic_json(latest_path,latest)
    pipeline=read_json(pipeline_path);pipeline.update(status='interrupted_archive_and_CPU_recovery_verified',
        recovery_completion=ref(dest),automatic_restart_performed=False)
    atomic_json(pipeline_path,pipeline)
finally:
    if lock.exists() and read_json(lock)==owner:lock.unlink()
print({'receipt':str(dest),'local_working_set_GiB':working,'local_free_GiB':free,'remaining':phase_remaining,'budgets':used,'training_started':False})
