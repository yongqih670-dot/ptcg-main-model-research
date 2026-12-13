"""Persist observed service liveness, distinct from committed decision credit."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr15_framework import validate_report
from ptcg_lab.tr15_acceptance_reuse import validate_local
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101';F=D/'recovery-20261102'
s=read_json(R/'research/autonomy/state.json');p=s['forward_phases']['TR15'];rid=s['active_run_id'];run=R/'runs'/rid
cfg=read_json(run/'config.json');lease=read_json(run/'remote-job.json');obs=read_json(D/'remote-peek-latest.json')
assert rid in p['training_run_ids'] and cfg['engineering_only'] is False and cfg['TR15_native_acceptance'] is False
assert cfg['source_run_id']=='20261031T111127Z_tr14-volume-segment-001_e112d1' and cfg['source_v2']['point']['cursor']['version']==41
assert lease['identity'] and obs['run_id']==rid and 'ActiveState=active' in obs['service'] and 'SubState=running' in obs['service']
assert not obs.get('failure.json') and not obs.get('active-clock-server.json',{}).get('failure')
assert sha256(R/p['native_GPU_acceptance']['path'])==p['native_GPU_acceptance']['sha256']
native=validate_report(read_json(R/p['native_GPU_acceptance']['path']));validate_local(R,p['acceptance_reuse'])
snapshot=F/'SCIENCE_START_SERVER_OBSERVATION.json';assert not snapshot.exists();snapshot.write_bytes((D/'remote-peek-latest.json').read_bytes())
def ref(path):return {'path':path.relative_to(R).as_posix(),'sha256':sha256(path)}
storage=read_json(R/'runs/20261102T040211Z_tr15-storage-reserve-gap_396c52/metrics.json')
status={'at':utcnow(),'native_acceptance_passed':True,'scientific_service_started':True,
 'scientific_numerical_work_observed':bool(obs.get('progress.json',{}).get('stage') in ('collecting','series_committed','optimizing','update_committed')),
 'stage':'complete_original_parent_state_restore_in_progress','active_run_id':rid,'actual_GPU':obs['ticket_GPU'],
 'service_identity':lease['identity'],'server_observation':ref(snapshot),'native_acceptance':p['native_GPU_acceptance'],
 'full_native_archive_acceptance':p['engineering_archive_evidence'],'acceptance_reuse':p['acceptance_reuse']['reference'],
 'scientific_parent_run_id':cfg['source_run_id'],'scientific_parent_version':41,'scientific_parent_unique':307037,
 'fixed_target_unique':407037,'current_committed_additional_unique':p['actual_additional_unique'],
 'native_numerical_max_resume_abs':native['numerical_comparison']['numerical_comparison']['maximum_resume_abs'],
 'storage_files_archived':storage['files'],'storage_net_GiB_released':storage['actual_net_logical_bytes_released']/2**30,
 'server_project_GiB_after_archival':storage['logical_after_bytes']/2**30,
 'CPU_duplicate_seconds_corrected_total':3420.14+73.203,'all_original_failed_raw_attempts_and_GPU_fees_preserved':True,
 'one_finite_controller_no_new_Goal_chat_subagent_heartbeat':True,'AMP_enabled':False,
 'full_training_and_recovery_data_local_server_only':True,
 'legacy_state_boolean_is_not_used_as_a_liveness_signal':True}
path=F/'SCIENCE_STARTED_CONFIRMED.json';atomic_json(path,status)
# The sole runner owns state.json while active. Only refresh the derived handoff.
c=read_json(R/'research/autonomy/latest-continuation.json')
c.update(at=utcnow(),active_run_id=rid,current_phase='TR15_scientific_training_parent_restore',TR15=p,
    budget_snapshot=s['budget_used'],TR15_current_status=ref(path),active_cost_not_finalized=True,
    next_action='Continue the active second/final authorized scientific raw from original TR14v41 to407037, then unchanged fixed2450BO3 endpoint evaluation. Reuse accepted evidence and check latest point only.')
atomic_json(R/'research/autonomy/latest-continuation.json',c)
old=F/'before-next-launch/executor-CPU-accounting.json'
atomic_json(F/'ORIGINAL_CPU_RECEIPT_RELOCATION.json',{'at':utcnow(),
 'original_mutable_path':(D/'executor-CPU-accounting.json').relative_to(R).as_posix(),'original_receipt_immutable_copy':ref(old),
 'referenced_by':ref(F/'CPU_DUPLICATE_CORRECTION.json'),'original_bytes_preserved':True})
print({'native_passed':True,'science_service_started':True,'run_id':rid,'actual_GPU':obs['ticket_GPU'],
 'stage':status['stage'],'committed_additional_unique':p['actual_additional_unique']})
