"""Seal a fresh, exact-process observation only after real resumed B PPO work."""
import datetime,hashlib,sys,time
from pathlib import Path
import psutil
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.fo_v2.durable import canonical
from tr17_control_support import reference

def main():
 base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-b001-recovery-20261105'
 state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];rid=state['active_run_id']
 run=root/'runs'/rid;cfg=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
 if cfg.get('engineering_only') is not False or cfg['TR17_arm']!='B' or cfg['source_run_id']!='20261105T035922Z_tr17-b-science-001_fe278e':
  raise ValueError('Actual next B scientific continuation from its originalv108 required')
 if not phase['scientific_training_admitted'] or not phase['arms']['A']['training_finished']:
  raise ValueError('Forward admission and sealed A required')
 finite=read_json(base/'FINITE_EXECUTION_STATUS.json');process=psutil.Process(finite['pid'])
 if finite['status']!='running' or not any(Path(a).name=='tr17_science_pipeline.py' for a in process.cmdline()[1:]):
  raise ValueError('Exact sole finite executor is not live')
 if sha256(root/'scripts/tr17_science_pipeline.py')!=finite['script_sha256']:
  raise ValueError('Finite executor source differs')
 diagnostics=run/'diagnostics'
 observed_path=max(diagnostics.glob('read-*.json'),key=lambda p:p.stat().st_mtime)
 clock_path=max(diagnostics.glob('live-clock-*.json'),key=lambda p:p.stat().st_mtime)
 observed=read_json(observed_path);clock=read_json(clock_path)
 for item in (observed,clock):
  age=time.time()-datetime.datetime.fromisoformat(item['at']).timestamp()
  if item['run_id']!=rid or not 0<=age<=120:raise ValueError('Fresh run-bound observations required')
 live=clock['observation'];props=live['service_properties']
 if (props['unit'],props['InvocationID'],str(props['ExecMainStartTimestampMonotonic']))!=(lease['identity']['unit'],lease['identity']['invocation_id'],lease['identity']['start_monotonic']):
  raise ValueError('Actual active service identity differs')
 if props['ActiveState']!='active' or live['live_age_seconds']>30:raise ValueError('Live exact-unit clock is not healthy')
 obs=observed['observation'];exact=obs['latest-exact-GPU-restore.json'];whole=obs['complete-inherited-state-restore.json']
 if not exact['complete'] or not exact['model_optimizer_all_RNG_exact'] or exact['version']!=108 or exact['actual_unique']!=847482:
  raise ValueError('Latest complete model/Adam/all-RNG restore incomplete')
 if not whole['complete'] or not whole['all_rng_and_CPU_sampler_exact'] or whole['pending_decisions']!=8402 or whole['next_series_id']!=88:
  raise ValueError('Original full pending/CPU sampler/cursor restore incomplete')
 parity=obs['TR17-real-input-parity.json']
 if not parity['complete'] or parity['real_decisions']!=8402:raise ValueError('Actual resumed full input parity incomplete')
 index=obs['recovery-v2.json'];point=index['points'][-1]
 if (index['run_id'],index['epoch'])!=(rid,lease['lease_epoch']):raise ValueError('Actual checkpoint owner differs')
 body={k:v for k,v in point.items() if k not in ('commit_id','manifest')}
 if hashlib.sha256(canonical(body)).hexdigest()!=point['commit_id']:raise ValueError('Actual reliable commit digest differs')
 progress=obs['progress.json']
 if point['model']['state_revision']<=57 and progress.get('unique_PPO_trained_decisions',847482)<=847482:
  raise ValueError('Restore/optimizing alone is insufficient; actual new positive PPO commit required')
 path=dest/'LIVE_RECOVERY_AND_TRAINING_CONFIRMED.json'
 if path.exists():raise ValueError('Existing recovery confirmation must not be overwritten')
 report={'at':utcnow(),'complete':True,'active_scientific_run_id':rid,
  'actual_executor':{'pid':process.pid,'created':process.create_time()},'actual_service_identity':lease['identity'],
  'accepted_numeric_difference':phase['forward_numerical_repair_acceptance'],
  'read_only_actual_progress':reference(root,observed_path),'actual_live_clock':reference(root,clock_path),
  'latest_exact_GPU_restore':exact,'complete_inherited_state_restore':whole,'actual_full_input_parity':parity,
  'actual_positive_scientific_reliable_commit':point,'actual_progress':progress,
  'partial_successful_steps_are_not_yet_full_update_unique_credit':True,
  'scientific_original_v108_state_source_not_engineering_clone':True,
  'sealed_A_unique':phase['arms']['A']['actual_new_unique'],'fixed_B_target_new_decisions':100000,
  'remaining_B_unique_from_original_v108':91638,
  'follow_after_B_sealed':'Frozen9750BO3 then report and stop; no additional science.',
  'one_controller_no_Goal_chat_agent_heartbeat':True,'all_full_data_local_and_server_only':True}
 atomic_json(path,report)
 atomic_json(base/'OBSERVED_FINITE_EXECUTION.json',{'at':utcnow(),'actual_executor':report['actual_executor'],
  'active_run_id':rid,'status':'running','source_manifest_sha256':sha256(base/'FINITE_EXECUTION_SOURCE_MANIFEST.json'),
  'scientific_training_started_in_current_attempt':True,'latest_exact_GPU_restore_confirmed':True,
  'live_recovery_evidence':reference(root,path),'actual_progress':progress,
  'one_controller_no_Goal_chat_agent_heartbeat':True,'all_full_data_local_and_server_only':True})
 print({'recovered':True,'scientific_run':rid,'positive_model_revision':point['model']['state_revision'],
  'progress':progress,'proof':reference(root,path)})

if __name__=='__main__':main()
