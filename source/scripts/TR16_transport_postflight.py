"""Complete only the stopped second raw's archive and latest-state audit."""
from pathlib import Path
import os,sys,time,json
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr13_terminal_archive import complete
from ptcg_lab.tr16_archive_audit import run as audit
from ptcg_lab.tr16_acceptance_reuse import scientific_sources
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/transport-recovery-20261103'
RID='20261102T234335Z_tr16-s002_45497b';source=R/'runs'/RID
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 began=time.monotonic();s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR16']
 assert not s.get('active_job') and not s.get('active_run_id') and len(phase['training_run_ids'])==2
 validate_no_unreconciled_remote(R,s)
 lease=read_json(source/'remote-job.json');clock=read_json(source/'remote-results/active-clock-server.json')
 assert clock['counted_execution_seconds']+1800<28800
 first=read_json(D/'POSTFLIGHT_CPU_ACCOUNTING.json')
 import datetime
 first_begin=datetime.datetime.fromisoformat(first['at']).timestamp()-first['CPU_support_seconds']
 deadline=min(first_begin+1800,lease['deadline_unix']-60);assert deadline-time.time()>100
 cost=D/'POSTFLIGHT_CPU_ACCOUNTING_metadata120.json';assert not cost.exists()
 out=D/'v68';out.mkdir(exist_ok=True)
 os.environ.update(PTCG_JOB_DEADLINE_UNIX=str(deadline),PTCG_JOB_RUN_ID=out.name)
 try:
  complete(R,{'source_run_id':RID,'prior_archive_catalogs':[phase['latest_archive_catalog']],
   'terminal_metadata_timeout_seconds':120},out)
  registration={'at':utcnow(),'source_run_id':RID,'basis_certificate':phase['acceptance_reuse']['reference'],
   'allowed_core_changes':[],'new_scientific_sources':scientific_sources(R),'new_runtime_sources':{},
   'recovery_index_sha256':sha256(source/'remote-results/recovery-v2.json'),
   'scope':'Latest positive v68, complete pending in native checkpoint; exact GPU restore remains mandatory inline.'}
  atomic_json(D/'LATEST_STATE_REGISTRATION.json',registration)
  audit({'project_path':str(R),'source_run_id':RID,'baseline_update_digest':phase['baseline_update_digest'],
   'acceptance_reuse':phase['acceptance_reuse'],'failure_recovery':ref(D/'LATEST_STATE_REGISTRATION.json')},out)
  proof=read_json(out/'metrics.json');assert (proof['actual_unique'],proof['new_unique'],proof['latest_pending_decisions'])==(520633,113481,6430)
  assert proof['latest_point']['generation']==27 and not proof['checked_points'][-1]['partial_PPO']
  assert read_json(D/'REMOTE_TERMINAL_EVIDENCE.json')['postcheckpoint_series']==[]
  atomic_json(D/'FULL_v68_CPU_ACCEPTED.json',proof)
  s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR16']
  phase.update(latest_full_state_source=RID,latest_full_state_audit=ref(D/'FULL_v68_CPU_ACCEPTED.json'),
   latest_archive_catalog=ref(out/'verified-archive-catalog.json'),actual_unique=520633,
   actual_additional_unique=113481,latest_pending_decisions=6430,
   recovery_required_from_positive_updates={'run_id':RID,'status':'verified','local_recovery_proof':ref(D/'FULL_v68_CPU_ACCEPTED.json'),
    'fresh_exact_GPU_restore_required_before_any_science':True,'no_previous_parent_restart':True})
  phase.pop('continuation_complete_tail',None)
  phase['accepted_sources'].append({'run_id':RID,'proof':phase['latest_full_state_audit'],'catalog_reference':phase['latest_archive_catalog']})
  s.update(updated_at=utcnow(),current_phase='TR16_v68_transport_repair_and_budget_review',
   next_action='Latest v68 full archive/CPU state verified. Prepare bounded transport repair and measured capacity/throughput report; no next training raw until current hard limits admit the fixed endpoint or direct quota revision.')
  atomic_json(R/'research/autonomy/state.json',s)
  import execute_TR16
  execute_TR16.publish_volume(proof)
  print(json.dumps({'complete':True,'actual_unique':520633,'pending':6430,'ACKs':proof['archive_ACKs'],
   'new_updates':proof['new_PPO_updates'],'maximum_commit_gap':proof['maximum_reliable_commit_gap_seconds']}))
 finally:
  elapsed=time.monotonic()-began;s=read_json(R/'research/autonomy/state.json')
  assert not s.get('active_job') and not s.get('active_run_id')
  atomic_json(cost,{'at':utcnow(),'same_scientific_raw':RID,'CPU_support_seconds':elapsed,
   'original_attempt_unchanged':True,'old_net_plus_postflight_seconds':clock['counted_execution_seconds']+first['CPU_support_seconds']+elapsed,
   'within_original8h_net':clock['counted_execution_seconds']+first['CPU_support_seconds']+elapsed<=28800,
   'within_original_hard_window':time.time()<lease['deadline_unix'],'no_new_raw_attempt_or_engineering_ticket':True})
  s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
  phase=s['forward_phases']['TR16'];phase.setdefault('terminal_recovery_postflight_CPU_history',[]).append(ref(cost))
  atomic_json(R/'research/autonomy/state.json',s)
  latest=read_json(R/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],budget_snapshot=s['budget_used'],TR16=phase)
  atomic_json(R/'research/autonomy/latest-continuation.json',latest)
if __name__=='__main__':main()
