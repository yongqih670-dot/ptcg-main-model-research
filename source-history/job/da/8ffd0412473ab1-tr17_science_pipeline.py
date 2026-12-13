"""Finite, serial, source-bound TR17 execution after real two-arm admission."""
import copy,hashlib,json,math,os,shutil,subprocess,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_scope import AUTH
from tr17_control_support import register,scientific_segment,reference
from tr17_budget_support import extend

def execute(config,label,seconds,research,hypothesis):
 state=read_json(root/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('One heavy controlled task only')
 command=[sys.executable,'-X','utf8',str(root/'scripts/run_TR17_registered_case.py'),'--config',str(Path(config).relative_to(root)),
  '--label',label,'--wall-seconds',str(seconds),'--hypothesis',hypothesis]
 if research:command.append('--research')
 result=subprocess.run(command,cwd=root)
 receipt=read_json(root/f'research/autonomy/activations/TR17-full-scheme-AB-20261104/case-execution/{label}.json')
 if result.returncode or not receipt.get('run_id'):raise RuntimeError('Controlled case needs evidence-based diagnosis: '+str(receipt))
 return receipt['run_id']

def record_segment(arm,run_id):
 state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];entry=phase['arms'][arm]
 if state.get('active_job'):raise ValueError('Segment must be fully closed first')
 run=root/'runs'/run_id;receipt=read_json(run/'postflight-receipt.json');proof=read_json(root/receipt['proof']['path'])
 if sha256(root/receipt['proof']['path'])!=receipt['proof']['sha256'] or not proof['local_and_server_full_recovery_verified'] or not proof['all_full_original_hashes_verified']:
  raise ValueError('Latest scientific full original-byte state not accepted')
 config=read_json(run/'config.json')
 if config['engineering_only'] or config['TR17_arm']!=arm:raise ValueError('Wrong scientific source arm/role')
 actual=proof['actual_unique'];new=actual-839120
 if new<entry['actual_new_unique']:raise ValueError('Accepted scientific decision counter regressed')
 attempts=read_json(run/'attempts.json');seconds=sum(a.get('counted_execution_seconds',a['seconds']) for a in attempts)
 entry.setdefault('accepted_segments',[]).append({'run_id':run_id,'new_decisions_this_segment':new-entry['actual_new_unique'],
  'charged_GPU_seconds':seconds,'proof':receipt['proof'],'pending_decisions':proof['latest_pending_decisions']})
 entry.update(actual_new_unique=new,latest_scientific_source=run_id,latest_full_state_proof=receipt['proof'],
  scientific_training_started=True,status='training_checkpointed',latest_server_version=proof['latest_point']['cursor']['version'])
 phase['scientific_training_started']=True
 if new>=100000:
  if not proof['endpoint_model'] or proof['checked_points'][-1]['partial_PPO']:raise ValueError('Fixed endpoint not sealed')
  folder=root/f'agents/learned/tr17-{arm.lower()}-endpoint';initial=root/f'agents/learned/tr17-{arm.lower()}-fork-v107'
  folder.mkdir(parents=True,exist_ok=True)
  for path in initial.rglob('*'):
   if path.is_file() and '__pycache__' not in path.parts and path.suffix!='.pyc' and path.name not in ('model.pt','spec.json','provenance.json'):
    dest=folder/path.relative_to(initial);dest.parent.mkdir(parents=True,exist_ok=True)
    if not dest.exists():shutil.copyfile(path,dest)
    if sha256(dest)!=sha256(path):raise ValueError('Endpoint inference asset changed')
  model=root/proof['endpoint_model']['path'];dest=folder/'model.pt'
  if not dest.exists():shutil.copyfile(model,dest)
  if sha256(dest)!=proof['endpoint_model']['sha256']:raise ValueError('Exact endpoint model bytes differ')
  spec=copy.deepcopy(read_json(initial/'spec.json'));spec.update(id=f'tr17-{arm.lower()}-endpoint',path=folder.relative_to(root).as_posix(),
   model_sha256=sha256(dest),training_run_id=run_id,checkpoint_version=entry['latest_server_version'],
   lineage_effective_unique=actual,stage_effective_unique=new,scientific_training_decisions=new)
  atomic_json(folder/'spec.json',spec);entry.update(training_finished=True,status='endpoint_sealed',endpoint_spec=reference(root,folder/'spec.json'))
  protocol=read_json(root/phase['protocol']['path']);phase.setdefault('endpoints',{'C':protocol['candidate_specs']['C']})[arm]=spec
 state.update(updated_at=utcnow(),next_action='Continue only latest same-arm accepted state; after both fixed endpoints run frozen9750BO3.')
 atomic_json(root/'research/autonomy/state.json',state)
 update_volume(state)
 return proof

def update_volume(state):
 path=root/'research/autonomy/CURRENT_VOLUME.json';volume=read_json(path);phase=state['forward_phases']['TR17']
 base_ref='research/autonomy/activations/TR17-full-scheme-AB-20261104/before-activation/CURRENT_VOLUME.json'
 baseline=read_json(root/base_ref)
 for arm in ('A','B'):
  entry=phase['arms'][arm];key='TR17-'+arm
  volume['families']=[f for f in volume['families'] if f['hypothesis_id']!=key]
  if entry['actual_new_unique']:
   volume['families'].append({'hypothesis_id':key,'trained_unique_decisions':entry['actual_new_unique'],
    'scope':'new effective unique only; inherited839120 not added again','scientific_status':'endpoint_sealed_awaiting_fixed_evaluation' if entry.get('training_finished') else 'active',
    'source':entry['latest_full_state_proof'],'lineage_parent':'TR16-v107','lineage_actual':839120+entry['actual_new_unique'],
    'training_target_completed':entry.get('training_finished',False),'promotion_eligible':False})
 volume.update(at=utcnow(),scope='Through accepted TR17 scientific branches; each branch adds only newly covered unique decisions.',
  actual_unique_training_decisions=baseline['actual_unique_training_decisions']+sum(phase['arms'][a]['actual_new_unique'] for a in ('A','B')),
  pre_TR17_ledger_preserved={'path':base_ref,'sha256':sha256(root/base_ref)},
  TR17_branch_lineages_must_not_be_added_together=True)
 volume['remaining_unique_training_decisions']=max(0,volume['goal_unique_actual_PPO_training_decisions']-volume['actual_unique_training_decisions'])
 atomic_json(path,volume)

def evaluation_config(role,purpose,sequence):
 state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
 if not all(phase['arms'][a].get('training_finished') for a in ('A','B')):raise ValueError('Both endpoints must be sealed first')
 protocol=read_json(root/phase['protocol']['path']);candidate=phase['endpoints'][role]
 cells=[c for c in protocol['cells'] if c['role']==role and c['purpose']==purpose]
 if not cells:raise ValueError('Frozen evaluation cells absent')
 matchups=[{k:copy.deepcopy(c[k]) for k in ('cell_id','series_count','reference')} for c in cells]
 config={'project_path':str(root),'forward_phase':'TR17','hypothesis_id':'TR17','budget_hypothesis_id':'TR17',
  'job_kind':'evaluation','engineering_only':False,'workers':8,'maximum_attempts':1,'training_wall_seconds':21600,
  'TR17_authorization':AUTH,'TR17_protocol':phase['protocol'],'TR17_eval_role':role,'TR17_eval_purpose':purpose,
  'candidate':candidate,'reference':matchups[0]['reference'],'matchups':matchups,'series_count':sum(c['series_count'] for c in cells),
  'policy_seed':2026110400,'TR17_frozen_policy_seed_rule':True,'stop_on_internal_fallback':True,
  'save_replays_first':2,'primary_change':'frozen TR17 endpoint evaluation only; no model selection or extra samples'}
 path=root/f'research/autonomy/activations/TR17-full-scheme-AB-20261104/configs/tr17-eval-{sequence:02d}-{role}-{purpose}.json'
 return register(root,config,path,'Frozen new TR17 BO3 cells, seats, model hashes and literal SHA256 policy seeds')

def remaining_forecast(phase):
 report_ref=phase['engineering_cost_forecast'];report=read_json(root/report_ref['path'])
 if sha256(root/report_ref['path'])!=report_ref['sha256']:raise ValueError('Measured engineering forecast changed')
 gpu=0.;raw_add={}
 for arm in ('A','B'):
  entry=phase['arms'][arm];remaining=max(0,100000-entry['actual_new_unique']);segments=entry.get('accepted_segments',[])
  covered=sum(s['new_decisions_this_segment'] for s in segments);spent=sum(s['charged_GPU_seconds'] for s in segments)
  hours=remaining/(covered/spent)/3600 if covered>0 and spent>0 else remaining*report['arms'][arm]['forecast_seconds_per_effective_decision']/3600
  if remaining:hours+=report['per_future_segment_restore_archive_seconds']/3600
  gpu+=hours
  slots=phase['raw_limits'][arm+'_training_run_ids']-len(phase[arm+'_training_run_ids'])
  needed=math.ceil(1.3*hours/8) if remaining else 0
  if needed>slots:raw_add[arm+'_training_run_ids']=4*math.ceil((needed-slots)/4)
 return gpu,16.,raw_add

def main():
 state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
 if not phase.get('both_arm_acceptance_complete') or not phase.get('scientific_training_admitted'):raise ValueError('Real two-arm admission required')
 if (root/'research/autonomy/STOP').exists():raise ValueError('User stop applies')
 for arm in ('A','B'):
  while True:
   state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
   if phase['arms'][arm].get('training_finished'):break
   if state.get('active_job') or phase.get('user_stop') or (root/'research/autonomy/STOP').exists():raise ValueError('Stop or another active job applies')
   gpu,cpu,raw_add=remaining_forecast(phase)
   extend(root,remaining_GPU_hours=gpu,remaining_CPU_hours=cpu,raw_additions=raw_add,
    reason='Measured remaining fixed scientific volume plus frozen endpoint evaluation, with30percent forecast margin.',
    evidence=[phase['engineering_cost_forecast'],phase['both_arm_acceptance']],
    remaining_science={a:max(0,100000-phase['arms'][a]['actual_new_unique']) for a in ('A','B')})
   state=read_json(root/'research/autonomy/state.json');state['current_phase']='TR17_'+arm+'_SCIENTIFIC_TRAINING';atomic_json(root/'research/autonomy/state.json',state)
   sequence=len(state['forward_phases']['TR17'][arm+'_training_run_ids'])+1
   config=scientific_segment(root,arm,sequence)
   run_id=execute(config,f'tr17-{arm.lower()}-science-{sequence:03d}',28800,True,'TR17 fixed +100000 effective unique '+arm+' fork')
   record_segment(arm,run_id)
   subprocess.run([sys.executable,'-X','utf8',str(root/'scripts/refresh_TR17_continuation.py')],cwd=root,check=True)
 evaluations={};sequence=0
 for purpose in ('reliability','primary_panel','auxiliary_ppo'):
  for role in ('C','A','B'):
   sequence+=1;config=evaluation_config(role,purpose,sequence)
   run_id=execute(config,f'tr17-eval-{sequence:02d}-{role.lower()}-{purpose}',21600,True,'TR17 frozen9750BO3 '+role+' '+purpose)
   metrics=read_json(root/'runs'/run_id/'metrics.json')
   if not metrics.get('complete') or metrics.get('errors') or metrics.get('invalid_actions') or metrics.get('internal_random_fallbacks'):
    raise ValueError('Fixed evaluation incomplete or invalid; retain all rows and diagnose, never silently add samples')
   evaluations[role+'-'+purpose]=run_id
   state=read_json(root/'research/autonomy/state.json');state['forward_phases']['TR17']['completed_evaluation_groups']=evaluations
   atomic_json(root/'research/autonomy/state.json',state)
 from ptcg_lab.tr17_analysis import finish
 result=finish(root,evaluations)
 subprocess.run([sys.executable,'-X','utf8',str(root/'scripts/refresh_TR17_continuation.py')],cwd=root,check=True)
 print(json.dumps({'complete':True,'classification':result['classification'],'new_BO3':9750,'further_science':False}),flush=True)

if __name__=='__main__':main()
