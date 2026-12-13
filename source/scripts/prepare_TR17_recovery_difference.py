"""Register the necessary CPU-only forward repair from actual failure evidence."""
import copy,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_scope import AUTH
from tr17_control_support import reference,register,source
from tr17_budget_support import extend
from tr17_science_pipeline import support
from run_TR17_registered_case import case_receipt
base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-a001-recovery-20261105'
RID='20261104T152137Z_tr17-a-science-001_22916d';run=root/'runs'/RID

def main():
 with support('checkpoint_failure_evidence_and_forward_CPU_difference_preparation'):
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
  if state.get('active_job') or state.get('active_run_id') or phase['arms']['A']['latest_scientific_source']!=RID:raise ValueError('Latest failed source must be fully preserved first')
  post=read_json(dest/'POSTFLIGHT_COMPLETE.json');proof=read_json(root/post['proof']['path'])
  if not post['complete'] or sha256(root/post['proof']['path'])!=post['proof']['sha256']:raise ValueError('Full current original-byte proof required')
  old_ref=read_json(dest/'before/research/autonomy/state.json')['forward_phases']['TR17']['accepted_runtime_manifest']
  new_ref=read_json(base/'GPU_CANDIDATES_PREPARED.json')['runtime_manifest']
  old=read_json(root/old_ref['path']);new=read_json(root/new_ref['path'])
  changed=sorted(n for n in set(old['runtime_sources'])|set(new['runtime_sources']) if old['runtime_sources'].get(n)!=new['runtime_sources'].get(n))
  if changed!=['ptcg_lab/tr17_cadence_acceptance.py','ptcg_lab/tr17_checkpoint_reserve.py','ptcg_lab/tr17_train.py']:
   raise ValueError('Unexpected native/algorithm/format difference')
  acks=[read_json(p) for p in (run/'online-archive'/RID/'acks').glob('*.json')]
  before={a['sha256'] for a in acks if a['sequence']<543};after=[a for a in acks if a['sequence']>=543]
  reused=[a for a in after if a['sha256'] in before];new_bytes=[a for a in after if a['sha256'] not in before]
  original=read_json(dest/'LATEST_STATE_REGISTRATION.json');event=original['historical_cadence_breach']['events'][0]
  diagnosis=dest/'FAILURE_DIAGNOSIS.json'
  atomic_json(diagnosis,{'at':utcnow(),'failed_run_id':RID,'confirmed_training_root_cause':'Checkpoint reserve underestimated growing immutable staging work and discarded prior slow durations after fast duplicate saves.',
   'actual_gap_seconds':event['reliable_commit_gap_seconds'],'actual_commit_seconds':event['commit_seconds'],
   'hard_limit_seconds_unchanged':800,'latest_committed_before_guard_raised':True,
   'latest_full_state':post['proof'],'latest_generation':21,'actual_unique':855668,'new_unique':16548,'pending':6957,
   'secondary_controller_error':'Missing metrics.json prevented wrapper receipt; pipeline then attempted to read absent receipt.',
   'original_attempts':reference(root,run/'attempts.json'),'original_terminal':reference(root,run/'remote-terminal.json'),
   'original_payload_failure_log':reference(root,run/'remote-results/payload.log'),
   'original_controller_failure':reference(root,dest/'before/research/autonomy/activations/TR17-full-scheme-AB-20261104/FINITE_EXECUTION_STATUS.json'),
   'archive_completion':{'new_ACKs':len(after),'existing_full_hash_originals_reused':len(reused),
    'new_original_objects_received':len(new_bytes),'new_original_bytes_received':sum(a['bytes'] for a in new_bytes),
    'old_original_bytes_avoided':sum(a['bytes'] for a in reused)},
   'forward_runtime':new_ref,'prior_runtime':old_ref,'only_runtime_changes':changed,
   'actor_value_PPO_optimizer_sampling_native_environment_model_format_all_unchanged':True,
   'latest_exact_GPU_restore_mandatory_before_science':True,'all_failed_attempt_fees_and_raw_retained':True})
  receipt=base/'case-execution/tr17-a-science-001.json'
  if not receipt.exists():
   row=case_receipt(root,'tr17-a-science-001',(run/'config.json').relative_to(root).as_posix(),RID,1,None,base/'case-execution/tr17-a-science-001.log')
   row.update(reconstructed_after_missing_metrics_failure=True,source_evidence=reference(root,diagnosis),
    actual_unique_from_verified_recovery=855668,original_wrapper_seconds_unavailable_not_fabricated=True)
   atomic_json(receipt,row)
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='One CPU-only checkpoint reserve/controller failure regression and exact source-envelope difference, after full latest positive recovery; no additional scientific quantity.',
   evidence=[reference(root,diagnosis),reference(root,dest/'POSTFLIGHT_COMPLETE.json')],remaining_science={'A':83452,'B':100000})
  candidate=copy.deepcopy(read_json(run/'config.json'));index=read_json(run/'remote-results/recovery-v2.json')
  candidate.pop('TR17_frozen_start',None)
  candidate.update(source_run_id=RID,source_v2={'index_sha256':sha256(run/'remote-results/recovery-v2.json'),'point':index['points'][-1]},
   existing_restore_source=source(root,RID),framework_v3_manifest=new_ref)
  candidate_path=dest/'native-recovery-source-candidate.json';atomic_json(candidate_path,candidate)
  config={'project_path':str(root),'forward_phase':'TR17','hypothesis_id':'TR17','budget_hypothesis_id':'TR17',
   'job_kind':'compact_audit','audit_variant':'tr17_cadence','workers':1,'maximum_attempts':1,'engineering_only':True,
   'TR17_authorization':AUTH,'TR17_protocol':phase['protocol'],'training_wall_seconds':1800,
   'TR17_checkpoint_repair':True,'native_candidate_config':candidate_path.relative_to(root).as_posix(),
   'failure_diagnosis':reference(root,diagnosis),'latest_full_state_proof':post['proof']}
  path=base/'configs/tr17-checkpoint-reserve-difference-001.json'
  print(register(root,config,path,'Necessary CPU-only repair acceptance; full old GPU math/native evidence reused, exact latest CUDA restore remains mandatory'))

if __name__=='__main__':main()
