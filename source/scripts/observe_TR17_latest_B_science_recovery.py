"""Bind fresh exact latest-source B restoration to a genuine scientific commit."""
import datetime,hashlib,sys,time
from pathlib import Path
import psutil
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.fo_v2.durable import canonical
from tr17_control_support import reference

def main():
 base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
 state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];entry=phase['arms']['B']
 rid=state['active_run_id'];run=root/'runs'/rid;cfg=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
 source=entry['latest_scientific_source'];source_ref=entry['latest_full_state_proof'];saved=read_json(root/source_ref['path'])
 if sha256(root/source_ref['path'])!=source_ref['sha256']:raise ValueError('Latest full original source proof changed')
 source_cfg=read_json(root/'runs'/source/'config.json')
 if source_cfg['engineering_only'] or cfg['engineering_only'] or cfg['TR17_arm']!='B' or cfg['source_run_id']!=source:
  raise ValueError('Scientific continuation must use the latest original same-arm scientific state')
 if not phase['scientific_training_admitted'] or not phase['arms']['A']['training_finished']:raise ValueError('Accepted delta/sealed A required')
 repair=phase['forward_numerical_repair_acceptance'];dest=(root/repair['path']).parent
 if sha256(root/repair['path'])!=repair['sha256']:raise ValueError('Forward numerical acceptance changed')
 finite=read_json(base/'FINITE_EXECUTION_STATUS.json');process=psutil.Process(finite['pid'])
 if finite['status']!='running' or not any(Path(a).name=='tr17_science_pipeline.py' for a in process.cmdline()[1:]) or sha256(root/'scripts/tr17_science_pipeline.py')!=finite['script_sha256']:
  raise ValueError('Exact sole finite executor not live/source-bound')
 observed_path=max((run/'diagnostics').glob('read-*.json'),key=lambda p:p.stat().st_mtime)
 clock_path=max((run/'diagnostics').glob('live-clock-*.json'),key=lambda p:p.stat().st_mtime)
 observed=read_json(observed_path);clock=read_json(clock_path)
 for item in (observed,clock):
  age=time.time()-datetime.datetime.fromisoformat(item['at']).timestamp()
  if item['run_id']!=rid or not 0<=age<=120:raise ValueError('Fresh run-bound observations required')
 props=clock['observation']['service_properties'];identity=lease['identity']
 if (props['unit'],props['InvocationID'],str(props['ExecMainStartTimestampMonotonic']))!=(identity['unit'],identity['invocation_id'],identity['start_monotonic']):raise ValueError('Active service identity differs')
 if props['ActiveState']!='active' or clock['observation']['live_age_seconds']>30:raise ValueError('Active clock not healthy')
 obs=observed['observation'];exact=obs['latest-exact-GPU-restore.json'];whole=obs['complete-inherited-state-restore.json']
 expected=saved['latest_point'];version=expected['cursor']['version'];unique=saved['actual_unique'];pending=saved['latest_pending_decisions']
 cursor=expected['cursor']['next_series_id'];interrupted=entry.get('failed_source_interruption')
 if interrupted and interrupted['source_run_id']==source:cursor=interrupted['next_series_id_after_exclusion']
 if not exact['complete'] or not exact['model_optimizer_all_RNG_exact'] or exact['source_run_id']!=source or exact['version']!=version or exact['actual_unique']!=unique:
  raise ValueError('Latest original model/Adam/allRNG CUDA restore differs')
 if not whole['complete'] or not whole['all_rng_and_CPU_sampler_exact'] or whole['source_run_id']!=source or whole['pending_decisions']!=pending or whole['next_series_id']!=cursor:raise ValueError('Complete original pending/CPU sampler/cursor restore differs')
 parity=obs['TR17-real-input-parity.json']
 if not parity['complete'] or parity['real_decisions']!=pending:raise ValueError('Actual full original-input parity not passed')
 index=obs['recovery-v2.json'];point=index['points'][-1];progress=obs['progress.json']
 if (index['run_id'],index['epoch'])!=(rid,lease['lease_epoch']):raise ValueError('Reliable checkpoint owner differs')
 body={k:v for k,v in point.items() if k not in ('commit_id','manifest')}
 if hashlib.sha256(canonical(body)).hexdigest()!=point['commit_id']:raise ValueError('Actual commit digest differs')
 if point['model']['state_revision']<=expected['model']['state_revision'] and progress.get('unique_PPO_trained_decisions',unique)<=unique:
  raise ValueError('Restore or optimizing alone is insufficient; actual new positive scientific commit required')
 path=dest/'LIVE_RECOVERY_AND_TRAINING_CONFIRMED.json'
 if path.exists():raise ValueError('Never overwrite an existing recovery confirmation')
 actor={'pid':process.pid,'created':process.create_time()}
 report={'at':utcnow(),'complete':True,'active_scientific_run_id':rid,'actual_executor':actor,'actual_service_identity':identity,
  'original_latest_scientific_source':source,'original_full_source_proof':source_ref,'accepted_numeric_difference':repair,
  'latest_exact_GPU_restore':exact,'complete_inherited_state_restore':whole,'actual_full_input_parity':parity,
  'read_only_actual_progress':reference(root,observed_path),'actual_live_clock':reference(root,clock_path),
  'actual_positive_scientific_reliable_commit':point,'actual_progress':progress,
  'partial_positive_steps_not_yet_full_update_unique_credit':True,'engineering_checkpoints_not_adopted':True,
  'fixed_B_target_new_decisions':100000,'remaining_B_unique_from_current_full_source':100000-entry['actual_new_unique'],
  'sealed_A_unique':phase['arms']['A']['actual_new_unique'],'follow_after_B_seal':'Frozen9750BO3 then report and stop',
  'one_controller_no_Goal_chat_agent_heartbeat':True,'all_full_data_local_and_server_only':True}
 atomic_json(path,report)
 atomic_json(base/'OBSERVED_FINITE_EXECUTION.json',{'at':utcnow(),'actual_executor':actor,'active_run_id':rid,'status':'running',
  'source_manifest_sha256':sha256(base/'FINITE_EXECUTION_SOURCE_MANIFEST.json'),'scientific_training_started_in_current_attempt':True,
  'latest_exact_GPU_restore_confirmed':True,'live_recovery_evidence':reference(root,path),'actual_progress':progress,
  'actual_positive_scientific_checkpoint':{'generation':point['generation'],'model_state_revision':point['model']['state_revision'],'commit_id':point['commit_id']},
  'one_controller_no_Goal_chat_agent_heartbeat':True,'all_full_data_local_and_server_only':True})
 print({'recovered':True,'scientific_run':rid,'positive_model_revision':point['model']['state_revision'],
  'base_unique':unique,'pending':pending,'proof':reference(root,path)})

if __name__=='__main__':main()
