"""Estimate remaining fixed work from genuine engineering measurements only."""
import gzip,json,math,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from nt1_control_support import reference

def forecast(root,runs):
 root=Path(root);state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
 if state.get('active_job') or not phase.get('both_arm_acceptance_complete'):raise ValueError('Measure after both actual acceptances')
 arms={};refs=[];overheads=[]
 for arm in ('D0','D1'):
  origin=root/'runs'/runs[arm+'_origin'];finish=root/'runs'/runs[arm+'_finish'];partial=root/'runs'/runs[arm+'_partial']
  def evidence(path):refs.append(reference(root,path));return read_json(path)
  acknowledgements=[evidence(p) for p in sorted((origin/'online-archive'/origin.name/'acks').glob('*.json'))]
  summaries=[json.loads(gzip.decompress((origin/'online-archive'/a['archive_relative']).read_bytes()))
   for a in acknowledgements if a['object'].startswith('series/') and a['object'].endswith('.json')]
  sampled=sum(s['learner_decisions'] for s in summaries);native_seconds=sum(s['seconds'] for s in summaries)
  raw_bytes=sum(a['bytes'] for a in acknowledgements if a['object'].startswith('rollouts/'))
  fm=evidence(finish/'metrics.json');pm=evidence(partial/'metrics.json');timing=evidence(finish/'remote-results/phase-timing-train.json')
  effective=fm['disposable_engineering_unique']
  if not 0<effective<=sampled:raise ValueError('Actual engineering coverage required')
  steps=fm['optimizer_step_host_seconds_this_attempt']+pm.get('optimizer_step_host_seconds_this_attempt',0)
  # Original A partial check has no optimizer timing field. Its final five real
  # steps supply an actual per-step mean for the one earlier committed step.
  if not pm.get('optimizer_step_host_seconds_this_attempt'):
   calls=timing['calls']['PPO_forward_backward_step_host_elapsed']
   steps+=fm['optimizer_step_host_seconds_this_attempt']/calls
  index=evidence(finish/'remote-results/recovery-v2.json');model_bytes=index['points'][-1]['model']['object']['bytes']
  config=evidence(finish/'config.json');template=evidence(root/phase['arms'][arm]['training_template']['path'])
  update_size=template['ppo']['rollout_complete_learner_decisions']
  coverage=effective/sampled
  # Sum native+PPO+raw-byte archive floor conservatively rather than assume
  # overlap. Two complete model/Adam publications and one actor per full update
  # budget both checkpoint retention and changing frozen opponent snapshots.
  archive_per_sample=(raw_bytes/sampled+3*model_bytes/update_size)/(128*1024)
  components={'native_collection':native_seconds/effective,'actual_PPO':steps/effective,
   'raw_archive_and_model_publication_floor':archive_per_sample/coverage}
  seconds_per=sum(components.values())
  duration=sum(a.get('counted_execution_seconds',a['seconds']) for a in evidence(finish/'attempts.json'))
  overheads.append(duration)
  arms[arm]={'sampled_decisions':sampled,'actual_effective_engineering_decisions':effective,
   'first_epoch_coverage_fraction':coverage,'native_complete_BO3':len(summaries),'native_collection_seconds':native_seconds,
   'native_seconds_per_sampled_decision':native_seconds/sampled,'rollout_original_bytes':raw_bytes,
   'full_model_Adam_bytes':model_bytes,'measured_GPU_step_host_seconds':steps,
   'forecast_components_seconds_per_effective_decision':components,
   'forecast_seconds_per_effective_decision':seconds_per,'forecast_100000_hours':100000*seconds_per/3600}
 old=state['forward_phases']['TR17']['completed_evaluation_groups'];old_rates=[]
 for key,run_id in old.items():
  if not key.startswith('B-'):continue
  run=root/'runs'/run_id;m=evidence(run/'metrics.json');attempts=evidence(run/'attempts.json')
  seconds=sum(a.get('counted_execution_seconds',a['seconds']) for a in attempts)
  old_rates.append(seconds/m['series_count'])
 if not old_rates:raise ValueError('Actual accepted TR17-B recurrent evaluation throughput is required')
 parent_catalog=read_json(root/phase['parent_archive_catalog']['path'])
 prior=[]
 for row in parent_catalog['objects']:
  if row['ack']['object'].startswith('series/') and row['ack']['object'].endswith('.json'):
   # Use only recorded timing and count, never prior strength outcomes.
   from ptcg_lab.archive_compressed import verify_archive
   verify_archive(root/row['archive_root'],row['ack'])
   record=json.loads(gzip.decompress((root/row['archive_root']/row['ack']['archive_relative']).read_bytes()))
   if record.get('learner_decisions',0)>0:prior.append((record['seconds'],record['learner_decisions']))
 if not prior:raise ValueError('Parent B native timing evidence is missing')
 parent_native=sum(t for t,n in prior)/sum(n for t,n in prior)
 factors={arm:max(1.,arms[arm]['native_seconds_per_sampled_decision']/parent_native) for arm in ('D0','D1')}
 cpu_hours=max(old_rates)*8050*(1+sum(factors.values()))/3600
 result={'at':utcnow(),'basis':'Measured disposable engineering only; forecasts are not scientific results.',
  'arms':arms,'per_future_segment_restore_archive_seconds':max(overheads),
  'CPU_evaluation_forecast_hours':cpu_hours,'CPU_forecast_basis':{'worst_prior_TR17_B_job_seconds_per_BO3':max(old_rates),
   'parent_B_native_seconds_per_decision':parent_native,'current_tactical_vs_parent_recurrent_native_slowdown':factors,'new_rows_per_role':8050,'old_strength_rows_reused':0},
  'archive_rate_floor_bytes_per_second':128*1024,'additional_budget_margin_applied_by_amender':1.3,
  'evidence':refs,'uncertainty':'Limited native engineering BO3 per arm. Actual accepted scientific segment rates replace this forecast after the first segment.',
  'fixed_scientific_targets':{'D0':100000,'D1':100000},'no_strength_metrics_used':True}
 path=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109/ENGINEERING_COST_FORECAST.json'
 if path.exists():raise ValueError('Initial forecast is immutable; later forecasts use measured science segments')
 atomic_json(path,result);ref=reference(root,path);phase['engineering_cost_forecast']=ref
 atomic_json(root/'research/autonomy/state.json',state)
 return ref

if __name__=='__main__':print(forecast(root,read_json(sys.argv[1])))
