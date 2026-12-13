"""Record reviewable recovery, staged repair and an UNACTIVATED quota proposal."""
from pathlib import Path
import base64,hashlib,json,sys,time,shutil
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.tr16_acceptance_reuse import scientific_sources
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.tr16_transport import SPEC
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/transport-recovery-20261103'
RID='20261102T234335Z_tr16-s002_45497b';source=R/'runs'/RID
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR16'];validate_no_unreconciled_remote(R,s)
 assert not s.get('active_job') and not s.get('active_run_id') and len(phase['training_run_ids'])==2 and len(phase['engineering_run_ids'])==3
 assert phase['actual_unique']==520633 and phase['latest_pending_decisions']==6430
 assert scientific_sources(R)==phase['acceptance_reuse']['document']['scientific_sources']
 proof=read_json(R/phase['latest_full_state_audit']['path']);assert proof['all_full_original_hashes_verified'] and proof['local_full_state_recovery_verified']
 assert not (D.parent/'executor.lock').exists()
 before=D/'before-review';before.mkdir(exist_ok=True)
 changed=['ptcg_lab/server_trial.py','ptcg_lab/server_trial_agent.py','ptcg_lab/tr13_terminal_archive.py']
 for name in changed:
  old=source/'source'/name;target=before/name;target.parent.mkdir(parents=True,exist_ok=True)
  if not target.exists():shutil.copyfile(old,target)
 for name in ['research/autonomy/state.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md']:
  target=before/name;target.parent.mkdir(parents=True,exist_ok=True)
  if not target.exists():shutil.copyfile(R/name,target)
 cfg=read_json(source/'config.json');files=trial_source_files(R,R,cfg)
 wrapper=b'from ptcg_lab.server_trial_worker import main\nmain()\n';files.update({'training_check.py':wrapper,'training_worker.py':wrapper})
 payload={k:{'base64':base64.b64encode(v).decode(),'sha256':hashlib.sha256(v).hexdigest()} for k,v in files.items()}
 manifest=read_json(source/'remote-training-manifest.json');manifest['TR16_transport_reconnect']=SPEC
 raw=json.dumps(manifest,separators=(',',':')).encode()
 packet_upper=len(json.dumps(payload,separators=(',',':')).encode())+len(base64.b64encode(raw))+4096
 assert packet_upper<2**20
 runtime_names=changed+['ptcg_lab/tr16_transport.py','tests/test_tr16_transport.py']
 candidate={'at':utcnow(),'status':'staged_local_checks_passed_not_activated','scientific_sources_unchanged':True,
  'runtime_sources':{n:sha256(R/n) for n in runtime_names},'latest_recovery':phase['latest_full_state_audit'],
  'local_targeted_tests':{'passed':16,'failed':0,'suites':['tests.test_tr16_transport','tests.test_ssh_stream']},
  'new_server_acceptance_passed':False,'new_service_started':False,'config_opt_in_enabled':False,
  'initialization_frame_upper_bytes':packet_upper,'initialization_frame_limit_bytes':2**20,
  'original_net_and_hard_limits_unchanged':True,'wait_credit_unchanged':True,'only_same_invocation_reattach':True,
  'bounded_reconnect_attempts':3,'bounded_disconnect_grace_seconds':180,'disconnect_grace_is_execution_not_exempt_wait':True,
  'pending_acceptance':'One finite CPU case: chunk EOF, ACK response loss, lost attachment response, stale/changed lease and identity, original deadline, explicit stop and exhausted disconnect grace; then actual new capacity gate. No scientific updates or AMP.',
  'activation_requires_direct_quota_confirmation_and_successful_server_difference_acceptance':True}
 atomic_json(D/'TRANSPORT_CANDIDATE_REVIEW.json',candidate)
 cost=D/'PREPARATION_CPU_ACCOUNTING.json';assert not cost.exists()
 start=(R/'scripts/TR16_transport_terminal.py').stat().st_ctime
 support=sum(read_json(R/v['path'])['CPU_support_seconds'] for v in phase['terminal_recovery_postflight_CPU_history'] if read_json(R/v['path'])['same_scientific_raw']==RID)
 elapsed=max(0,time.time()-start-support)
 atomic_json(cost,{'at':utcnow(),'CPU_seconds_conservatively_charged':elapsed,'method':'controller wall since first repair script creation minus separately charged terminal CPU support',
  'began_unix':start,'terminal_support_seconds_excluded':support,'research_raw_added':0,'engineering_raw_added':0})
 s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
 inventory=read_json(D/'FRESH_CAPACITY.json');s['budget_used']['new_workspace_artifacts_gib']=inventory['local_project_GiB']
 review=read_json(D/'QUOTA_AND_CAPACITY_REVIEW.json')
 review['forecast']['project_ordinary_remaining_CPU_hours']=60-12-s['budget_used']['cpu_job_wall_hours']
 review['stage_CPU_remaining_hours']=13-(s['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])
 review['preparation_CPU_posted']=ref(cost);review['updated_at']=utcnow();atomic_json(D/'QUOTA_AND_CAPACITY_REVIEW.json',review)
 assert review['forecast']['project_ordinary_remaining_CPU_hours']>=2 and review['stage_CPU_remaining_hours']>=2
 phase.update(transport_candidate=ref(D/'TRANSPORT_CANDIDATE_REVIEW.json'),quota_review=ref(D/'QUOTA_AND_CAPACITY_REVIEW.json'),
  transport_preparation_CPU=ref(cost),next_segment_admission='blocked_by_measured_raw_compute_and_capacity_forecast',
  quota_proposal_activated=False,require_exact_restored_GPU_state=True)
 s.update(status='awaiting_quota_confirmation',updated_at=utcnow(),current_phase='TR16_v68_FULL_RECOVERY_VERIFIED_AWAITING_QUOTA_CONFIRMATION',
  actual_project_unique_PPO_trained_decisions=read_json(R/'research/autonomy/CURRENT_VOLUME.json')['actual_unique_training_decisions'],
  next_action='Direct confirmation needed for concrete quota proposal: +19 project/stage GPU hours, TR16 train raw6->9, project research raw70->73, one CPU engineering raw3->4, server240/200GiB. Existing limits stay active. From latest v68 only after transport/capacity difference acceptance and inline exact CUDA/RNG restore; no old-parent restart.')
 atomic_json(R/'research/autonomy/state.json',s)
 latest=read_json(R/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),current_phase=s['current_phase'],
  next_action=s['next_action'],active_run_id=None,active_exec_session_id=None,active_job_identity=None,
  budget_snapshot=s['budget_used'],TR16=phase,remote_job=s['remote_job'],
  scale_ledger=ref(R/'research/autonomy/CURRENT_VOLUME.json'))
 atomic_json(R/'research/autonomy/latest-continuation.json',latest)
 goal=R/'research/autonomy/CURRENT_GOAL.md'
 paragraph='\n\nTR16 2026-11-03 second-segment recovery: raw002 failed after a truncated SSH archive response/connection reset; exact same invocation is terminal and empty. Latest v68/generations26-27 contains520633 effective unique (TR16+113481),6430 unoptimized pending,cursor3087,no partial PPO.1041 original-byte ACKs and latest CPU semantic state verified;799.040415s maximum completed-commit gap. Preserve failed attempt, append964.568737s stopping-tail GPU debit and286.780s terminal CPU support. Exact v68 CUDA/RNG recovery remains mandatory before any science. New transport is opt-in/staged only,16 local checks passed; remote disconnect/capacity acceptance pending. Measured remaining486519 needs50.97h point estimate versus4raw/32h available; original15percent compute margin yields18.43GPUh stage deficit. Concrete UNACTIVATED proposal: projectGPU139/stageGPU70+CPU13=83h,train9/eval3/engineering4raw,projectresearchraw73,server240/200GiB; local240/200/free20,final8GPU/12CPU/6raw and original8h-net/24h safety unchanged. No next segment or quota change before direct confirmation. Receipts: activations/TR16-volume-600000-20261102/transport-recovery-20261103/.\n'
 with goal.open('a',encoding='utf-8') as f:f.write(paragraph)
 print(json.dumps({'latest_unique':phase['actual_unique'],'pending':phase['latest_pending_decisions'],
  'local_tests':16,'new_remote_acceptance_pending':True,'training_active':False,
  'current_budget':s['budget_used'],'candidate':review['candidate'],'review':ref(D/'QUOTA_AND_CAPACITY_REVIEW.json')}))
if __name__=='__main__':main()
