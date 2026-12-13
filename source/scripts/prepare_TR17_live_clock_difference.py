"""Register one necessary CPU-only real-Linux clock recovery difference."""
import copy,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_scope import AUTH
from tr17_control_support import reference,register,source,freeze_runtime_candidate
from tr17_budget_support import extend
from tr17_science_pipeline import support
base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-a002-recovery-20261105'
RID='20261104T180235Z_tr17-a-science-002_fe33c2'

def main():
 with support('live_clock_failure_and_real_Linux_difference_preparation'):
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
  post=read_json(dest/'POSTFLIGHT_COMPLETE.json');proof=read_json(root/post['proof']['path'])
  if not post['complete'] or sha256(root/post['proof']['path'])!=post['proof']['sha256'] or proof['actual_unique']!=921942:raise ValueError('Exact latest full state required')
  new_ref=freeze_runtime_candidate(root)
  old_ref=read_json(dest/'before/research/autonomy/state.json')['forward_phases']['TR17']['accepted_runtime_manifest']
  old=read_json(root/old_ref['path'])['runtime_sources'];new=read_json(root/new_ref['path'])['runtime_sources']
  changed=sorted(n for n in set(old)|set(new) if old.get(n)!=new.get(n))
  expected=['ptcg_lab/active_clock.py','ptcg_lab/tr17_cadence_acceptance.py','ptcg_lab/tr17_clock_health.py',
   'ptcg_lab/tr17_live_clock.py','ptcg_lab/tr17_prepare.py','ptcg_lab/tr17_server.py','ptcg_lab/tr17_server_agent.py']
  if changed!=expected:raise ValueError('Unexpected scientific/native/model-format source difference')
  diagnosis=dest/'FAILURE_DIAGNOSIS.json';atomic_json(diagnosis,{'at':utcnow(),'failed_run_id':RID,
   'root_cause':'Synchronous fsync of the live active-clock health file blocked its producer; a31.825704second-old record was correctly rejected.',
   'maximum_actual_durable_health_publication_seconds':49.438193635083735,'stale_gate_seconds_unchanged':30,
   'maximum_actual_checkpoint_gap_seconds':677.6570448379498,'checkpoint_hard_limit_seconds_unchanged':800,
   'actual_latest_unique':921942,'actual_stage_unique':82822,'new_unique_this_failed_raw':66274,
   'original_GPU_seconds':24323.407000000007,'all1677_full_hash_ACKs_verified':True,'new_archive_bytes':0,
   'latest_recovery':post['proof'],'interrupted_BO3':post['unfinished_series_exclusion'],
   'old_runtime':old_ref,'new_runtime':new_ref,'changed_sources':changed,
   'unchanged_actor_value_PPO_optimizer_sampler_native_engine_and_model_format':True,
   'new_live_health':'Fixed-size sealed anonymous memory descriptor bound to original PID/start-ticks/unit/UID/epoch/boot, with full-record checksum and bounded reads.',
   'durable_mirror':'One bounded coalescing background writer; durable disk failures remain fatal, final flush bounded180seconds.',
   'no_clock_freezing_budget_expansion_shared_directory_write_or_checkpoint_gate_relaxation':True})
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='One CPU-only actual Linux45second slow-durable-writer/live-clock and failure-boundary acceptance; unchanged full GPU/science evidence reused.',
   evidence=[reference(root,diagnosis),reference(root,dest/'POSTFLIGHT_COMPLETE.json')],remaining_science={'A':17178,'B':100000})
  candidate=copy.deepcopy(read_json(root/'runs'/RID/'config.json'));index=read_json(root/'runs'/RID/'remote-results/recovery-v2.json')
  candidate.pop('TR17_frozen_start',None)
  candidate.update(source_run_id=RID,source_v2={'index_sha256':sha256(root/'runs'/RID/'remote-results/recovery-v2.json'),'point':index['points'][-1]},
   existing_restore_source=source(root,RID),framework_v3_manifest=new_ref,
   TR17_failed_source_interruption=phase['arms']['A']['failed_source_interruption'])
  candidate_path=dest/'native-clock-recovery-candidate.json';atomic_json(candidate_path,candidate)
  fixture=reference(root,dest/'server_clock_difference.py')
  config={'project_path':str(root),'forward_phase':'TR17','hypothesis_id':'TR17','budget_hypothesis_id':'TR17',
   'job_kind':'compact_audit','audit_variant':'tr17_cadence','workers':1,'maximum_attempts':1,'engineering_only':True,
   'TR17_authorization':AUTH,'TR17_protocol':phase['protocol'],'training_wall_seconds':1800,'TR17_clock_health_repair':True,
   'native_candidate_config':candidate_path.relative_to(root).as_posix(),'source_run_id':RID,
   'linux_clock_fixture':fixture,'latest_full_state_proof':post['proof'],'failure_diagnosis':reference(root,diagnosis)}
  path=base/'configs/tr17-live-clock-Linux-difference-001.json'
  print(register(root,config,path,'Actual CPU-only owned Linux memfd clock/slow disk and latest interrupted-cursor difference acceptance'))

if __name__=='__main__':main()
