"""Finite, serial, source-bound NT1 execution after real two-arm admission."""
import copy,hashlib,json,math,os,shutil,subprocess,sys,time,traceback,contextlib
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.nt1_scope import AUTH
from nt1_control_support import register,scientific_segment,reference
from nt1_budget_support import extend
BASE=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109'

def verify_delivery():
 phase=read_json(root/'research/autonomy/state.json')['forward_phases']['NT1'];reference=phase['finite_execution_manifest'];path=root/reference['path']
 if sha256(path)!=reference['sha256']:raise ValueError('Finite execution source manifest changed')
 bound=read_json(path)
 if bound['authority']!=AUTH:raise ValueError('Finite execution authority differs')
 for name,digest in bound['files'].items():
  if sha256(root/name)!=digest:raise ValueError('Frozen finite execution delivery changed: '+name)

@contextlib.contextmanager
def support(label):
 started=time.monotonic()
 try:yield
 finally:
  seconds=time.monotonic()-started;state=read_json(root/'research/autonomy/state.json')
  if state.get('active_job') or state.get('active_run_id'):raise ValueError('Support ledger may only post between reconciled jobs')
  used=state['budget_used']['cpu_job_wall_hours'];state['budget_used']['cpu_job_wall_hours']+=seconds/3600
  folder=BASE/'finite-support-accounting';folder.mkdir(exist_ok=True)
  path=folder/f'{time.time_ns()}-{os.getpid()}.json'
  atomic_json(path,{'at':utcnow(),'label':label,'measured_CPU_job_seconds':seconds,
   'cpu_job_wall_hours_before':used,'cpu_job_wall_hours_after':state['budget_used']['cpu_job_wall_hours'],
   'excludes_child_scientific_jobs':True,'charged_exactly_once':True})
  state['forward_phases']['NT1'].setdefault('finite_support_CPU_receipts',[]).append(reference(root,path))
  atomic_json(root/'research/autonomy/state.json',state)

def execute(config,label,seconds,research,hypothesis):
 verify_delivery()
 state=read_json(root/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('One heavy controlled task only')
 record=BASE/f'case-execution/{label}.json'
 if record.exists():
  receipt=read_json(record)
  if receipt['exit_code'] or not receipt.get('run_id'):raise RuntimeError('Existing failed case requires diagnosis; no automatic retry')
  if read_json(root/'runs'/receipt['run_id']/'config.json')!=read_json(config):raise ValueError('Existing execution config differs')
  return receipt['run_id']
 command=[sys.executable,'-X','utf8',str(root/'scripts/run_NT1_registered_case.py'),'--config',str(Path(config).relative_to(root)),
  '--label',label,'--wall-seconds',str(seconds),'--hypothesis',hypothesis]
 if research:command.append('--research')
 result=subprocess.run(command,cwd=root)
 receipt_path=root/f'research/autonomy/activations/NT1-TR17B-tactical-20261109/case-execution/{label}.json'
 if not receipt_path.exists():raise RuntimeError('Runner exited'+str(result.returncode)+' without a case receipt; inspect original attempt and server logs, never retry automatically')
 receipt=read_json(receipt_path)
 if result.returncode or not receipt.get('run_id'):raise RuntimeError('Controlled case needs evidence-based diagnosis: '+str(receipt))
 return receipt['run_id']

def record_segment(arm,run_id):
 state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['NT1'];entry=phase['arms'][arm]
 if state.get('active_job'):raise ValueError('Segment must be fully closed first')
 run=root/'runs'/run_id;receipt=read_json(run/'postflight-receipt.json');proof=read_json(root/receipt['proof']['path'])
 if sha256(root/receipt['proof']['path'])!=receipt['proof']['sha256'] or not proof['local_and_server_full_recovery_verified'] or not proof['all_full_original_hashes_verified']:
  raise ValueError('Latest scientific full original-byte state not accepted')
 config=read_json(run/'config.json')
 if config['engineering_only'] or config['NT1_arm']!=arm:raise ValueError('Wrong scientific source arm/role')
 actual=proof['actual_unique'];new=actual-939244
 if any(s['run_id']==run_id for s in entry.get('accepted_segments',[])):return proof
 if new<entry['actual_new_unique']:raise ValueError('Accepted scientific decision counter regressed')
 attempts=read_json(run/'attempts.json');seconds=sum(a.get('counted_execution_seconds',a['seconds']) for a in attempts)
 entry.setdefault('accepted_segments',[]).append({'run_id':run_id,'new_decisions_this_segment':new-entry['actual_new_unique'],
  'charged_GPU_seconds':seconds,'proof':receipt['proof'],'pending_decisions':proof['latest_pending_decisions']})
 entry.update(actual_new_unique=new,latest_scientific_source=run_id,latest_full_state_proof=receipt['proof'],
  scientific_training_started=True,status='training_checkpointed',latest_server_version=proof['latest_point']['cursor']['version'])
 phase['scientific_training_started']=True
 if new>=100000:
  if not proof['endpoint_model'] or proof['checked_points'][-1]['partial_PPO']:raise ValueError('Fixed endpoint not sealed')
  folder=root/f'agents/learned/nt1-{arm.lower()}-endpoint';initial=root/f'agents/learned/nt1-{arm.lower()}-fork-v120'
  folder.mkdir(parents=True,exist_ok=True)
  for path in initial.rglob('*'):
   if path.is_file() and '__pycache__' not in path.parts and path.suffix!='.pyc' and path.name not in ('model.pt','spec.json','provenance.json'):
    dest=folder/path.relative_to(initial);dest.parent.mkdir(parents=True,exist_ok=True)
    if not dest.exists():shutil.copyfile(path,dest)
    if sha256(dest)!=sha256(path):raise ValueError('Endpoint inference asset changed')
  model=root/proof['endpoint_model']['path'];dest=folder/'model.pt'
  if not dest.exists():shutil.copyfile(model,dest)
  if sha256(dest)!=proof['endpoint_model']['sha256']:raise ValueError('Exact endpoint model bytes differ')
  spec=copy.deepcopy(read_json(initial/'spec.json'));spec.update(id=f'nt1-{arm.lower()}-endpoint',path=folder.relative_to(root).as_posix(),
   model_sha256=sha256(dest),training_run_id=run_id,training_config_sha256=sha256(run/'config.json'),checkpoint_version=entry['latest_server_version'],
   lineage_effective_unique=actual,stage_effective_unique=new,scientific_training_decisions=new)
  atomic_json(folder/'spec.json',spec);entry.update(training_finished=True,status='endpoint_sealed',endpoint_spec=reference(root,folder/'spec.json'))
  protocol=read_json(root/phase['protocol']['path']);phase.setdefault('endpoints',{'C':protocol['candidate_specs']['C']})[arm]=spec
 state.update(updated_at=utcnow(),next_action='Continue only latest same-arm accepted state; after both fixed endpoints run frozen24150BO3.')
 atomic_json(root/'research/autonomy/state.json',state)
 update_volume(state)
 return proof

def update_volume(state):
 path=root/'research/autonomy/CURRENT_VOLUME.json';volume=read_json(path);phase=state['forward_phases']['NT1']
 base_ref='research/autonomy/activations/NT1-TR17B-tactical-20261109/before-activation/research/autonomy/CURRENT_VOLUME.json'
 baseline=read_json(root/base_ref)
 for arm in ('D0','D1'):
  entry=phase['arms'][arm];key='NT1-'+arm
  volume['families']=[f for f in volume['families'] if f['hypothesis_id']!=key]
  if entry['actual_new_unique']:
   volume['families'].append({'hypothesis_id':key,'trained_unique_decisions':entry['actual_new_unique'],
    'scope':'new effective unique only; inherited939244 not added again','scientific_status':'endpoint_sealed_awaiting_fixed_evaluation' if entry.get('training_finished') else 'active',
    'source':entry['latest_full_state_proof'],'lineage_parent':'TR17-B-v120','lineage_actual':939244+entry['actual_new_unique'],
    'training_target_completed':entry.get('training_finished',False),'promotion_eligible':False})
 volume.update(at=utcnow(),scope='Through accepted NT1 scientific branches; each branch adds only newly covered unique decisions.',
  actual_unique_training_decisions=baseline['actual_unique_training_decisions']+sum(phase['arms'][a]['actual_new_unique'] for a in ('D0','D1')),
  total_committed_PPO_updates=baseline['total_committed_PPO_updates']+sum(max(0,phase['arms'][a].get('latest_server_version',120)-120) for a in ('D0','D1')),
  pre_NT1_ledger_preserved={'path':base_ref,'sha256':sha256(root/base_ref)},
  NT1_branch_lineages_must_not_be_added_together=True)
 volume['remaining_unique_training_decisions']=max(0,volume['goal_unique_actual_PPO_training_decisions']-volume['actual_unique_training_decisions'])
 volume['known_PPO_updates_lower_bound']=volume['total_committed_PPO_updates']
 atomic_json(path,volume)
 current=read_json(root/'research/autonomy/state.json')
 if current.get('active_job'):raise ValueError('Volume pointer update only between closed jobs')
 current['scale_ledger']={'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
 current['legacy_actual_project_fields_scope']='Historical snapshot fields retained; current accepted cumulative volume is the hash-bound scale_ledger and NT1 arm records.'
 atomic_json(root/'research/autonomy/state.json',current)

def evaluation_config(role,purpose,sequence):
 state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
 if not all(phase['arms'][a].get('training_finished') for a in ('D0','D1')):raise ValueError('Both endpoints must be sealed first')
 protocol=read_json(root/phase['protocol']['path']);candidate=phase['endpoints'][role]
 cells=[c for c in protocol['cells'] if c['role']==role and c['purpose']==purpose]
 if not cells:raise ValueError('Frozen evaluation cells absent')
 matchups=[{k:copy.deepcopy(c[k]) for k in ('cell_id','series_count','reference')} for c in cells]
 config={'project_path':str(root),'forward_phase':'NT1','hypothesis_id':'NT1','budget_hypothesis_id':'NT1',
  'job_kind':'evaluation','engineering_only':False,'workers':8,'maximum_attempts':1,'training_wall_seconds':21600,
  'NT1_authorization':AUTH,'NT1_protocol':phase['protocol'],'NT1_eval_role':role,'NT1_eval_purpose':purpose,
  'candidate':candidate,'reference':matchups[0]['reference'],'matchups':matchups,'series_count':sum(c['series_count'] for c in cells),
  'policy_seed':2026110901,'NT1_frozen_policy_seed_rule':True,'stop_on_internal_fallback':True,
  'save_replays_first':2,'primary_change':'frozen NT1 endpoint evaluation only; no model selection or extra samples'}
 path=root/f'research/autonomy/activations/NT1-TR17B-tactical-20261109/configs/nt1-eval-{sequence:02d}-{role}-{purpose}.json'
 return register(root,config,path,'Frozen new NT1 BO3 cells, seats, model hashes and literal SHA256 policy seeds')

def remaining_forecast(phase):
 report_ref=phase['engineering_cost_forecast'];report=read_json(root/report_ref['path'])
 if sha256(root/report_ref['path'])!=report_ref['sha256']:raise ValueError('Measured engineering forecast changed')
 gpu=0.;raw_add={}
 for arm in ('D0','D1'):
  entry=phase['arms'][arm];remaining=max(0,100000-entry['actual_new_unique']);segments=entry.get('accepted_segments',[])
  covered=sum(s['new_decisions_this_segment'] for s in segments);spent=sum(s['charged_GPU_seconds'] for s in segments)
  hours=remaining/(covered/spent)/3600 if covered>0 and spent>0 else remaining*report['arms'][arm]['forecast_seconds_per_effective_decision']/3600
  if remaining:hours+=report['per_future_segment_restore_archive_seconds']/3600
  gpu+=hours
  slots=phase['raw_limits'][arm+'_training_run_ids']-len(phase[arm+'_training_run_ids'])
  needed=math.ceil(1.3*hours/8) if remaining else 0
  if needed>slots:raw_add[arm+'_training_run_ids']=4*math.ceil((needed-slots)/4)
 completed=phase.get('completed_evaluation_groups',{})
 protocol=read_json(root/phase['protocol']['path'])
 remaining_rows=sum(c['series_count'] for c in protocol['cells'] if c['role']+'-'+c['purpose'] not in completed)
 return gpu,report['CPU_evaluation_forecast_hours']*remaining_rows/24150,raw_add

def next_training_sequence(phase,arm,base=None):
 # Controller preflight may fail before a run ID is registered. Preserve its
 # immutable failed receipt and allocate a fresh label on continuation.
 folder=(BASE if base is None else Path(base))/'case-execution'
 numbers=[int(path.stem.rsplit('-',1)[1]) for path in folder.glob(f'nt1-{arm.lower()}-science-[0-9][0-9][0-9].json')]
 return max([len(phase[arm+'_training_run_ids']),*numbers])+1

def main():
 state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
 if not phase.get('both_arm_acceptance_complete') or not phase.get('scientific_training_admitted'):raise ValueError('Real two-arm admission required')
 if (root/'research/autonomy/STOP').exists():raise ValueError('User stop applies')
 for arm in ('D0','D1'):
  while True:
   state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
   if phase['arms'][arm].get('training_finished'):break
   if state.get('active_job') or phase.get('user_stop') or (root/'research/autonomy/STOP').exists():raise ValueError('Stop or another active job applies')
   with support('next_same_arm_scientific_ticket_preparation'):
    gpu,cpu,raw_add=remaining_forecast(phase)
    extend(root,remaining_GPU_hours=gpu,remaining_CPU_hours=cpu,raw_additions=raw_add,
     reason='Measured remaining fixed scientific volume plus frozen endpoint evaluation, with30percent forecast margin.',
     evidence=[phase['engineering_cost_forecast'],phase['both_arm_acceptance']],
     remaining_science={a:max(0,100000-phase['arms'][a]['actual_new_unique']) for a in ('D0','D1')})
    state=read_json(root/'research/autonomy/state.json');state.update(current_phase='NT1_'+arm+'_SCIENTIFIC_TRAINING',
     next_action='Execute fixed '+arm+' training only from its latest accepted full state; fixed endpoint then stop.')
    atomic_json(root/'research/autonomy/state.json',state)
    sequence=next_training_sequence(state['forward_phases']['NT1'],arm)
    config=scientific_segment(root,arm,sequence)
   run_id=execute(config,f'nt1-{arm.lower()}-science-{sequence:03d}',28800,True,'NT1 fixed +100000 effective unique '+arm+' fork')
   with support('terminal_scientific_segment_registration'):record_segment(arm,run_id)
   subprocess.run([sys.executable,'-X','utf8',str(root/'scripts/refresh_NT1_continuation.py')],cwd=root,check=True)
 evaluations=copy.deepcopy(read_json(root/'research/autonomy/state.json')['forward_phases']['NT1'].get('completed_evaluation_groups',{}));sequence=0
 for purpose in ('reliability','primary_panel','auxiliary_ppo'):
  for role in ('C','D0','D1'):
   sequence+=1
   if role+'-'+purpose in evaluations:continue
   with support('frozen_evaluation_ticket_preparation'):
    phase=read_json(root/'research/autonomy/state.json')['forward_phases']['NT1']
    _,cpu,_=remaining_forecast(phase)
    extend(root,remaining_GPU_hours=0,remaining_CPU_hours=cpu,
     reason='Measured remaining frozen evaluation cost plus30percent margin before each new ticket.',
     evidence=[phase['engineering_cost_forecast'],phase['both_arm_acceptance']])
    config=evaluation_config(role,purpose,sequence)
    state=read_json(root/'research/autonomy/state.json');state.update(current_phase='NT1_FIXED_ENDPOINT_EVALUATION',
     next_action='Complete only frozen24150BO3 after both endpoints; no further training or added samples.')
    atomic_json(root/'research/autonomy/state.json',state)
   run_id=execute(config,f'nt1-eval-{sequence:02d}-{role.lower()}-{purpose}',21600,True,'NT1 frozen24150BO3 '+role+' '+purpose)
   metrics=read_json(root/'runs'/run_id/'metrics.json')
   if not metrics.get('complete') or metrics.get('errors') or metrics.get('invalid_actions') or metrics.get('internal_random_fallbacks'):
    raise ValueError('Fixed evaluation incomplete or invalid; retain all rows and diagnose, never silently add samples')
   evaluations[role+'-'+purpose]=run_id
   state=read_json(root/'research/autonomy/state.json');state['forward_phases']['NT1']['completed_evaluation_groups']=evaluations
   atomic_json(root/'research/autonomy/state.json',state)
 from ptcg_lab.nt1_analysis import finish
 with support('fixed_BO3_bootstrap_and_final_analysis'):result=finish(root,evaluations)
 subprocess.run([sys.executable,'-X','utf8',str(root/'scripts/refresh_NT1_continuation.py')],cwd=root,check=True)
 print(json.dumps({'complete':True,'classification':result['classification'],'new_BO3':24150,'further_science':False}),flush=True)

def controlled_main():
 # OS file lock is automatically released after a crash, preventing competing
 # local executors without creating another research controller or scheduler.
 import msvcrt
 lock_path=BASE/'finite-execution.lock';status_path=BASE/'FINITE_EXECUTION_STATUS.json'
 with lock_path.open('a+b') as lock:
  if lock.tell()==0:lock.write(b'0');lock.flush()
  lock.seek(0)
  try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
  except OSError:raise RuntimeError('The finite NT1 executor is already running')
  identity={'pid':os.getpid(),'started_at':utcnow(),'script_sha256':sha256(Path(__file__)),
   'authority':AUTH,'finite_scope':'D0+100000 then D1+100000 then fixed24150BO3 and report; no further science'}
  atomic_json(status_path,{**identity,'status':'running'})
  try:
   main();atomic_json(status_path,{**identity,'status':'complete','finished_at':utcnow()})
  except BaseException as exc:
   atomic_json(status_path,{**identity,'status':'needs_diagnosis','at':utcnow(),
    'error':type(exc).__name__+': '+str(exc),'traceback':traceback.format_exc(),
    'do_not_restart_failed_case_or_rewind_positive_state':True})
   raise
  finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)

if __name__=='__main__':controlled_main()
