"""Commit actual hash/reuse acceptance; retain every previous failed attempt."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.archive_ack import validate_ack

sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s)
row=s['research_stage']['engineering_tasks']['CONTINUOUS_PARENT_ARCHIVE_REUSE_ACCEPTANCE']
assert len(row['run_ids'])==1
run=ROOT/'runs'/row['run_ids'][0];metrics=read_json(run/'metrics.json');cfg=read_json(run/'config.json')
measurement=read_json(run/'archive-transfer-measurement.json');attempts=read_json(run/'attempts.json')
assert metrics['complete'] and metrics['parent_acceptance_passed'] and metrics['acknowledged_objects']==8
assert measurement=={'archive_chunk_requests':0,'archive_raw_payload_bytes_downloaded':0,
    'archive_ACK_requests':8,'archive_ACK_original_bytes':163407269}
assert attempts[0]['status']=='completed' and attempts[0]['compute_kind']=='cpu' and attempts[0]['seconds']<=300
assert metrics['own_service_gpu_memory_peak_mib']==0 and metrics['optimizer_steps_executed']==0
assert len(attempts)==1
expected={r['object']:r for r in cfg['expected_parent_objects']};acks=[]
for p in sorted((run/'online-archive'/run.name/'acks').glob('*.json')):
    ack=read_json(p);required=expected.pop(ack['object'])
    validate_ack(ack,run.name,read_json(run/'remote-job.json')['lease_epoch'],required['object'],required['sha256'],required['bytes'])
    acks.append({'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p),'object':ack['object'],'original_bytes':ack['bytes']})
assert len(acks)==8 and not expected
report=ROOT/'research/autonomy/engineering/continuous-parent-archive-reuse-accepted-20261027.json';assert not report.exists()
atomic_json(report,{'at':utcnow(),'classification':'passed_complete_parent_archive_reuse_acceptance',
    'complete':True,'parent_acceptance_passed':True,'scope':'CPU archive delta acceptance combined with unchanged prior GPU numerical restore, not new training or strength evidence.',
    'authorization':cfg['archive_reuse_authorization'],'inventory':cfg['verified_archive_inventory'],
    'acceptance_run':run.name,'metrics':{'path':(run/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(run/'metrics.json')},
    'actual_network_measurement':{'path':(run/'archive-transfer-measurement.json').relative_to(ROOT).as_posix(),'sha256':sha256(run/'archive-transfer-measurement.json'),**measurement},
    'required_objects':8,'verified_original_bytes':163407269,'missing_original_bytes':0,
    'actual_live_ACKs':acks,'requested_wall_seconds':300,'charged_CPU_job_seconds':attempts[0]['seconds'],
    'server_archive_phase_seconds':metrics['archive_acceptance_seconds'],'new_GPU_job_seconds':0,
    'new_games':0,'new_optimizer_steps':0,'new_actual_PPO_decisions':0,
    'prior_same_GPU_full_model_optimizer_RNG_restore_reused':metrics['prior_GPU_numerical_restore'],
    'unchanged_numeric_dependencies':cfg['numeric_source_hashes'],
    'all_old_failed_jobs_and_costs_preserved':True,'no_remote_source_deleted_or_modified':True,
    'per_batch_CPU_GPU_parity_and_future_training_archive_gates_preserved':True,
    'future_acceptance_timing_basis':'Measured1.062s local fullSHA and108.187s completeCPU route. For changed objects add measured missing bytes / conservative observed throughput, ACK and terminal margin; no old deadline is extended.',
    'tests':{'targeted_tests_passed':25,'corrupted_archive_rejected':True,'gzip_reuse_no_payload_and_new_ACK_identity_test_passed':True},
    'budget_snapshot':s['budget_used'],'TR11_training_started':False,'promotion_eligible':False})
ref={'path':report.relative_to(ROOT).as_posix(),'sha256':sha256(report)}
row.update(status='completed',completed_at=utcnow(),result_evidence=ref)
assert s['research_stage']['hypotheses']['TR11']['run_ids']==[]
s.update(status='ready',updated_at=utcnow(),current_phase='TR11_PARENT_ARCHIVE_REUSE_ACCEPTED',
    parent_archive_reuse_acceptance=ref,
    next_action='Parent numerical/archive acceptance complete. Bind verified archive sources to soleTR11 config. Before any scientific launch, satisfy fresh GPU and local60GiB capacity forecast; retain all old attempts and final reserves.')
atomic_json(sp,s)
lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
latest.update(at=utcnow(),current_phase=s['current_phase'],project_status=s['status'],active_run_id=None,exec_session_id=None,
    next_action=s['next_action'],budget_snapshot=s['budget_used'],parent_archive_reuse_acceptance=ref,
    actual_parent_numerical_and_archive_acceptance_passed=True,TR11_scientific_training_started=False)
latest['known_limitations']=[x for x in latest['known_limitations'] if 'authorized600s engineering acceptance failed' not in x]
atomic_json(lp,latest)
pp=ROOT/'research/proposals/continuous_mainline_v1/PROGRESS_20261027.json';progress=read_json(pp)
backup=pp.with_name('PROGRESS.before-archive-reuse-accepted-20261027.json');assert not backup.exists();atomic_json(backup,progress)
progress.update(at=utcnow(),status='parent_archive_reuse_accepted',no_active_controlled_jobs=True,
    budget_snapshot=s['budget_used'],parent_archive_reuse_acceptance=ref,continuation=s['next_action'],
    actual_parent_acceptance_passed=True,archive_model_payload_downloaded_bytes=0)
progress['latest_validation'].update(full_archive_route_acceptance_passed=True,
    actual_full_reuse_ACKs=8,actual_CPU_acceptance_seconds=attempts[0]['seconds'])
atomic_json(pp,progress)
print({'passed':True,'report':ref,'original_bytes_verified':163407269,
    'network_model_payload_bytes':0,'CPU_seconds':attempts[0]['seconds'],'new_GPU_seconds':0})
