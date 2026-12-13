"""Confirm latest B CUDA/RNG restore and genuinely new, durably saved BO3 sampling."""
import datetime,hashlib,io,sys,time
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
 if sha256(root/source_ref['path'])!=source_ref['sha256']:raise ValueError('Original latest full source changed')
 if cfg['engineering_only'] or cfg['TR17_arm']!='B' or cfg['source_run_id']!=source:raise ValueError('Latest same-arm scientific continuation required')
 if cfg['framework_v3_manifest']!=phase['accepted_runtime_manifest'] or not phase['scientific_training_admitted'] or not phase['arms']['A']['training_finished']:raise ValueError('Unchanged accepted runtime/sealed A required')
 finite=read_json(base/'FINITE_EXECUTION_STATUS.json');process=psutil.Process(finite['pid'])
 if finite['status']!='running' or not any(Path(a).name=='tr17_science_pipeline.py' for a in process.cmdline()[1:]) or sha256(root/'scripts/tr17_science_pipeline.py')!=finite['script_sha256']:raise ValueError('Exact sole finite executor not live')
 observed_path=max((run/'diagnostics').glob('read-*.json'),key=lambda p:p.stat().st_mtime)
 clock_path=max((run/'diagnostics').glob('live-clock-*.json'),key=lambda p:p.stat().st_mtime)
 observed=read_json(observed_path);clock=read_json(clock_path)
 for item in (observed,clock):
  age=time.time()-datetime.datetime.fromisoformat(item['at']).timestamp()
  if item['run_id']!=rid or not 0<=age<=120:raise ValueError('Fresh exact run-bound observations required')
 props=clock['observation']['service_properties'];identity=lease['identity']
 if (props['unit'],props['InvocationID'],str(props['ExecMainStartTimestampMonotonic']))!=(identity['unit'],identity['invocation_id'],identity['start_monotonic']):raise ValueError('Active service identity differs')
 if props['ActiveState']!='active' or clock['observation']['live_age_seconds']>30:raise ValueError('Clock/service unhealthy')
 obs=observed['observation'];exact=obs['latest-exact-GPU-restore.json'];whole=obs['complete-inherited-state-restore.json'];expected=saved['latest_point']
 unique=saved['actual_unique'];pending=saved['latest_pending_decisions'];cursor=expected['cursor']['next_series_id']
 if not exact['complete'] or not exact['model_optimizer_all_RNG_exact'] or (exact['source_run_id'],exact['version'],exact['actual_unique'],exact['model_revision'])!=(source,expected['cursor']['version'],unique,expected['model']['state_revision']):raise ValueError('Latest original CUDA model/Adam/all RNG restore differs')
 if not whole['complete'] or not whole['all_rng_and_CPU_sampler_exact'] or (whole['source_run_id'],whole['pending_decisions'],whole['next_series_id'])!=(source,pending,cursor):raise ValueError('Complete original pending/CPU sampler/cursor differs')
 index=obs['recovery-v2.json'];point=index['points'][-1]
 if (index['run_id'],index['epoch'])!=(rid,lease['lease_epoch']) or len(index['points'])!=2 or index['points'][0]['generation']+1!=point['generation']:raise ValueError('Two consecutive reliable points/owner required')
 for p in index['points']:
  body={k:v for k,v in p.items() if k not in ('commit_id','manifest')}
  if hashlib.sha256(canonical(body)).hexdigest()!=p['commit_id']:raise ValueError('Actual reliable commit digest differs')
 cadence=obs['reliable_checkpoint_cadence']
 if not cadence['all_gaps_within800'] or not any(row.get('generation')==point['generation'] for row in cadence['latest_records']):raise ValueError('Latest reliable checkpoint cadence not healthy')
 if point['cursor']['next_series_id']<=cursor:raise ValueError('Restoration alone insufficient: new completed BO3 must be durably committed')
 progress=obs['progress.json'];current=progress.get('unique_PPO_trained_decisions',unique)
 if current<unique or progress.get('next_series_id',cursor)<=cursor:raise ValueError('New scientific sampling progress regressed')
 # An in-flight BO3 can advance the restart cursor. Require complete new BO3
 # summaries in the committed tail, rather than treating that cursor as data.
 from ptcg_lab.archive_compressed import verify_archive
 from ptcg_lab.archive_ack import validate_ack
 import torch
 archive=run/'online-archive';acks={}
 for p in (archive/rid/'acks').glob('*.json'):
  ack=read_json(p);acks[ack['object']]=ack
 def payload(ref):
  ack=acks.get(ref['path'])
  if not ack or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Reliable new data must have full local archive ACKs')
  validate_ack(ack,rid,lease['lease_epoch'],ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
  return verify_archive(archive,ack,collect=True)
 tail=torch.load(io.BytesIO(payload(point['tail'])),map_location='cpu',weights_only=False)
 completed=[]
 for row in tail['archive_state']['live_expected']:
  if row['series_id']<cursor:continue
  name=f"series/{row['series_id']:06d}.json";ref=tail['v2_reference_map'][name]
  summary=__import__('json').loads(payload(ref))
  if summary['statuses']!=['DONE','DONE'] or summary['trajectory_sha256']!=row['trajectory_sha256']:raise ValueError('Incomplete or changed newly committed BO3')
  if not any((r['path'],r['sha256'],r['bytes'])==(ref['path'],ref['sha256'],ref['bytes']) for r in point['references']):raise ValueError('New BO3 summary not bound into reliable graph')
  completed.append({'series_id':row['series_id'],'learner_decisions':summary['learner_decisions'],'summary_sha256':ref['sha256']})
 if not completed:
  parity=obs.get('TR17-real-input-parity.json',{})
  if not (point['model']['state_revision']>expected['model']['state_revision'] and current>unique and parity.get('complete')):raise ValueError('New completed BO3 or completed positive PPO coverage must be durably preserved')
 dest=(root/source_ref['path']).parent.parent;path=dest/'LIVE_RECOVERY_AND_SAMPLING_CONFIRMED.json'
 if path.exists():raise ValueError('Never overwrite observed sampling confirmation')
 actor={'pid':process.pid,'created':process.create_time()}
 report={'at':utcnow(),'complete':True,'active_scientific_run_id':rid,'actual_executor':actor,'actual_service_identity':identity,
  'original_latest_scientific_source':source,'original_full_source_proof':source_ref,'unchanged_accepted_runtime':phase['accepted_runtime_manifest'],
  'latest_exact_GPU_restore':exact,'complete_inherited_state_restore':whole,'actual_reliable_checkpoint':point,'actual_checkpoint_cadence':cadence,
  'read_only_actual_progress':reference(root,observed_path),'actual_live_clock':reference(root,clock_path),'actual_progress':progress,
  'new_reliable_cursor_increment':point['cursor']['next_series_id']-cursor,'new_durably_committed_completed_BO3':completed,
  'effective_unique_before_resume':unique,'effective_unique_current':current,'pending_samples_not_counted_as_PPO_coverage':True,
  'PPO_parity_still_required_inline_before_next_optimizer':True,'engineering_checkpoints_not_adopted':True,
  'fixed_B_target_new_decisions':100000,'remaining_B_unique_at_resume':100000-entry['actual_new_unique'],
  'follow_after_B_seal':'Frozen9750BO3 then report and stop','one_controller_no_Goal_chat_agent_heartbeat':True,'full_data_local_server_only':True}
 atomic_json(path,report)
 atomic_json(base/'OBSERVED_FINITE_EXECUTION.json',{'at':utcnow(),'actual_executor':actor,'active_run_id':rid,'status':'running_new_scientific_sampling_checkpointed',
  'source_manifest_sha256':sha256(base/'FINITE_EXECUTION_SOURCE_MANIFEST.json'),'latest_exact_GPU_restore_confirmed':True,
  'scientific_sampling_started_in_current_attempt':True,'new_optimizer_step_confirmed_in_current_attempt':point['model']['state_revision']>expected['model']['state_revision'],
  'live_recovery_evidence':reference(root,path),'actual_progress':progress,'actual_reliable_checkpoint':{'generation':point['generation'],'model_state_revision':point['model']['state_revision'],'commit_id':point['commit_id']},
  'one_controller_no_Goal_chat_agent_heartbeat':True,'all_full_data_local_and_server_only':True})
 print({'recovered':True,'run':rid,'effective_unique':current,'committed_cursor':point['cursor']['next_series_id'],'proof':reference(root,path)})

if __name__=='__main__':main()
