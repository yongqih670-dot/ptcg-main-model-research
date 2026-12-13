"""Confirm exact partial-B restoration and a new scientific optimizer commit."""
import datetime,hashlib,io,sys,time
from pathlib import Path
import psutil
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.fo_v2.durable import canonical
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.archive_ack import validate_ack
from ptcg_lab.ppo_accounting import checkpoint_decisions
from tr17_control_support import reference

def object_bytes(run,ref,epoch):
 archive=run/'online-archive';found=[]
 for path in (archive/run.name/'acks').glob('*.json'):
  ack=read_json(path)
  if ack['object']==ref['path']:found.append(ack)
 if len(found)!=1:raise ValueError('One complete full-hash tail ACK required')
 ack=found[0]
 if (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Tail binding differs')
 validate_ack(ack,run.name,epoch,ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
 return verify_archive(archive,ack,collect=True)

def tail(run,point,epoch):
 import torch
 return torch.load(io.BytesIO(object_bytes(run,point['tail'],epoch)),map_location='cpu',weights_only=False)

def main():
 base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';state=read_json(root/'research/autonomy/state.json')
 phase=state['forward_phases']['TR17'];entry=phase['arms']['B'];rid=state['active_run_id'];run=root/'runs'/rid
 cfg=read_json(run/'config.json');lease=read_json(run/'remote-job.json');source=entry['latest_scientific_source'];source_run=root/'runs'/source
 proof_ref=entry['latest_full_state_proof']
 if sha256(root/proof_ref['path'])!=proof_ref['sha256']:raise ValueError('Original complete source proof changed')
 saved=read_json(root/proof_ref['path']);expected=saved['latest_point']
 if not saved['checked_points'][-1]['partial_PPO'] or cfg['engineering_only'] or cfg['source_run_id']!=source or cfg['TR17_arm']!='B':raise ValueError('Latest same-arm positive partial scientific source required')
 if not phase['scientific_training_admitted'] or cfg['framework_v3_manifest']!=phase['accepted_runtime_manifest'] or not phase['arms']['A']['training_finished']:raise ValueError('Accepted unchanged runtime and sealed A required')
 finite=read_json(base/'FINITE_EXECUTION_STATUS.json');proc=psutil.Process(finite['pid'])
 if finite['status']!='running' or sha256(root/'scripts/tr17_science_pipeline.py')!=finite['script_sha256'] or not any(Path(a).name=='tr17_science_pipeline.py' for a in proc.cmdline()[1:]):raise ValueError('Exact finite executor not live')
 observed_path=max((run/'diagnostics').glob('read-*.json'),key=lambda p:p.stat().st_mtime)
 clock_path=max((run/'diagnostics').glob('live-clock-*.json'),key=lambda p:p.stat().st_mtime)
 observed=read_json(observed_path);clock=read_json(clock_path)
 for x in (observed,clock):
  age=time.time()-datetime.datetime.fromisoformat(x['at']).timestamp()
  if x['run_id']!=rid or not 0<=age<=120:raise ValueError('Fresh exact run-bound observations required')
 props=clock['observation']['service_properties'];identity=lease['identity']
 if (props['unit'],props['InvocationID'],str(props['ExecMainStartTimestampMonotonic']))!=(identity['unit'],identity['invocation_id'],identity['start_monotonic']) or props['ActiveState']!='active' or clock['observation']['live_age_seconds']>30:raise ValueError('Owned service identity/clock differs')
 obs=observed['observation'];exact=obs['latest-exact-GPU-restore.json'];whole=obs['complete-inherited-state-restore.json']
 if not exact['complete'] or not exact['model_optimizer_all_RNG_exact'] or (exact['source_run_id'],exact['version'],exact['actual_unique'],exact['model_revision'])!=(source,expected['cursor']['version'],saved['actual_unique'],expected['model']['state_revision']):raise ValueError('Original partial model/Adam/allRNG restore differs')
 if not whole['complete'] or not whole['all_rng_and_CPU_sampler_exact'] or (whole['source_run_id'],whole['pending_decisions'],whole['next_series_id'])!=(source,saved['latest_pending_decisions'],expected['cursor']['next_series_id']):raise ValueError('Original full input/CPU sampler/cursor differs')
 index=obs['recovery-v2.json'];point=index['points'][-1]
 if (index['run_id'],index['epoch'])!=(rid,lease['lease_epoch']) or len(index['points'])!=2 or index['points'][0]['generation']+1!=point['generation']:raise ValueError('Two consecutive reliable owned points required')
 for p in index['points']:
  body={k:v for k,v in p.items() if k not in ('commit_id','manifest')}
  if hashlib.sha256(canonical(body)).hexdigest()!=p['commit_id']:raise ValueError('Actual reliable commit digest differs')
 if point['model']['state_revision']<expected['model']['state_revision']:raise ValueError('Original positive model revision regressed')
 cadence=obs['reliable_checkpoint_cadence']
 if not cadence['all_gaps_within800'] or not any(r.get('generation')==point['generation'] for r in cadence['latest_records']):raise ValueError('Actual latest reliable cadence differs')
 original=tail(source_run,expected,read_json(source_run/'remote-job.json')['lease_epoch']);current=tail(run,point,lease['lease_epoch'])
 import torch,json
 model=torch.load(io.BytesIO(object_bytes(run,point['model']['object'],lease['lease_epoch'])),map_location='cpu',weights_only=False)
 full={**model,**current};mapping=full.pop('v2_reference_map');expected_semantic=full.pop('state_semantic_sha256')
 if semantic_digest(full)!=expected_semantic:raise ValueError('New complete model/Adam/RNG/tail semantic binding differs')
 descriptor=json.loads(object_bytes(run,point['manifest'],lease['lease_epoch']))
 if descriptor!={'schema':3,'run_id':rid,'epoch':lease['lease_epoch'],'point':{k:v for k,v in point.items() if k!='manifest'}}:raise ValueError('New complete checkpoint descriptor differs')
 known={(r['sha256'],r['bytes']) for r in [expected['model']['object'],expected['tail'],expected['manifest'],*expected['references']]}
 acks={}
 for path in (run/'online-archive'/rid/'acks').glob('*.json'):
  a=read_json(path);acks[a['object']]=a
 reused=0;new_hashes=0
 for ref in point['references']:
  ack=acks.get(ref['path'])
  if not ack or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Complete latest graph ACK missing')
  validate_ack(ack,rid,lease['lease_epoch'],ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
  if (ref['sha256'],ref['bytes']) in known:reused+=1
  else:verify_archive(run/'online-archive',ack);new_hashes+=1
 old=original['partial_ppo'];new=current.get('partial_ppo')
 if original['decision_namespace']!=current['decision_namespace']:raise ValueError('Scientific input namespace changed')
 old_logs=old['logs']
 if new is not None:
  if old['decision_identity_sha256']!=new['decision_identity_sha256'] or old['decision_count']!=new['decision_count'] or new['positive_optimizer_steps']<=old['positive_optimizer_steps']:raise ValueError('Original partial input or optimizer cursor regressed')
  logs=new['logs'];completed_update=False
 else:
  if current['version']!=original['version']+1 or len(current['updates'])!=len(original['updates'])+1:raise ValueError('One original partial update must complete before new sampling')
  logs=current['updates'][-1]['steps'];completed_update=True
 if len(logs)<=len(old_logs) or semantic_digest(logs[:len(old_logs)])!=semantic_digest(old_logs):raise ValueError('Original positive optimizer log prefix was changed/restarted')
 actual_unique=checkpoint_decisions(current)
 if point['model']['state_revision']==expected['model']['state_revision'] and not (completed_update and actual_unique>saved['actual_unique']):raise ValueError('Restoration alone insufficient: require a new positive optimizer commit or completion of the preserved positive partial update')
 parity_path=source_run/'remote-results/TR17-real-input-parity.json';parity=read_json(parity_path)
 if not parity['complete'] or parity['version']!=original['version'] or parity['real_decisions']!=old['decision_count'] or any(parity[k]>1e-4 for k in ['selected_logp_max_abs','all_action_probability_max_abs','value_max_abs']):raise ValueError('Original full-input pre-update parity not accepted')
 dest=(root/proof_ref['path']).parent.parent;path=dest/'LIVE_PARTIAL_RECOVERY_AND_TRAINING_CONFIRMED.json'
 if path.exists():raise ValueError('Never overwrite a recovery confirmation')
 actor={'pid':proc.pid,'created':proc.create_time()};progress=obs['progress.json']
 report={'at':utcnow(),'complete':True,'active_scientific_run_id':rid,'actual_executor':actor,'actual_service_identity':identity,
  'original_latest_scientific_source':source,'original_full_source_proof':proof_ref,'unchanged_accepted_runtime':phase['accepted_runtime_manifest'],
  'latest_exact_GPU_restore':exact,'complete_inherited_state_restore':whole,'actual_positive_reliable_checkpoint':point,'actual_checkpoint_cadence':cadence,
  'read_only_actual_progress':reference(root,observed_path),'actual_live_clock':reference(root,clock_path),'actual_progress':progress,
  'original_preupdate_full_input_parity':reference(root,parity_path),'original_positive_optimizer_steps':old['positive_optimizer_steps'],
  'original_partial_log_count':len(old_logs),'current_update_log_count':len(logs),'original_log_prefix_semantically_exact':True,
  'original_partial_input_identity_sha256':old['decision_identity_sha256'],'original_partial_epoch':old['epoch'],'original_partial_offset':old['offset'],
  'original_partial_update_completed':completed_update,'effective_unique_at_source':saved['actual_unique'],'effective_unique_current':actual_unique,
  'new_optimizer_steps_since_source':point['model']['state_revision']-expected['model']['state_revision'],
  'complete_latest_model_Adam_RNG_tail_semantic_verified':True,'latest_state_semantic_sha256':expected_semantic,
  'all_latest_reference_ACKs_verified':True,'reused_original_full_hash_references':reused,'new_reference_hashes_verified':new_hashes,
  'pending_or_partial_steps_not_credited_as_completed_unique':True,'engineering_checkpoints_not_adopted':True,
  'managed_execution':read_json(base/'FINITE_EXECUTION_LAUNCHED.json'),'fixed_B_target':939120,'follow_after_B_seal':'Frozen9750BO3 then report and stop',
  'one_controller_no_Goal_chat_agent_heartbeat':True,'full_data_local_server_only':True}
 atomic_json(path,report)
 atomic_json(base/'OBSERVED_FINITE_EXECUTION.json',{'at':utcnow(),'actual_executor':actor,'active_run_id':rid,'status':'running_partial_scientific_PPO_continuation_confirmed',
  'source_manifest_sha256':sha256(base/'FINITE_EXECUTION_SOURCE_MANIFEST.json'),'latest_exact_GPU_restore_confirmed':True,
  'scientific_training_started_in_current_attempt':True,'live_recovery_evidence':reference(root,path),'actual_progress':progress,
  'actual_positive_scientific_checkpoint':{'generation':point['generation'],'model_state_revision':point['model']['state_revision'],'commit_id':point['commit_id']},
  'one_controller_no_Goal_chat_agent_heartbeat':True,'all_full_data_local_and_server_only':True})
 print({'recovered':True,'run':rid,'positive_revision':point['model']['state_revision'],'original_steps_preserved':old['positive_optimizer_steps'],'current_log_count':len(logs),'original_update_completed':completed_update,'proof':reference(root,path)})

if __name__=='__main__':main()
