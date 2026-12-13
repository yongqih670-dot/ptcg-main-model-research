"""Read-only identity audit, then seal the old controller's finite handoff.

This script cannot start/stop remote work, claim NT1, or launch experiments.
"""
from pathlib import Path
import copy,hashlib,json,math,os,shutil,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

DEST=ROOT/'research/autonomy/handoffs/NT1-controller-transfer-20261109'
REMOTE=r'''
import json,os,subprocess,sys,time,signal
from pathlib import Path
signal.alarm(50)
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
owner=json.loads((root/'.ptcg-owner.json').read_text())
assert owner=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
lease=json.loads((root/'control/lease.json').read_text());job=root/'jobs'/lease['run_id']
identity=json.loads((job/'identity.json').read_text())
props=dict(x.split('=',1) for x in subprocess.run(['systemctl','--user','show',lease['unit'],
 '--property=LoadState,ActiveState,SubState,ControlGroup,InvocationID,ExecMainStartTimestampMonotonic,ExecMainCode,ExecMainStatus,Result'],
 capture_output=True,text=True,check=True,timeout=12).stdout.splitlines() if '=' in x)
now=time.time();boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
journal=None;positive=None
if props['LoadState']=='not-found':
 sys.path.insert(0,str(job/'control'))
 from ptcg_lab.terminal_journal import read_journal,journal_terminal
 journal=read_journal(identity);positive=journal_terminal(journal,identity,1005,now)
else:
 assert props['InvocationID']==identity['invocation_id']
 assert props['ExecMainStartTimestampMonotonic']==identity['start_monotonic'] and boot==identity['host_boot_id']
 assert props['ActiveState'] in ('failed','inactive') or props['ActiveState']=='active' and props['SubState']=='exited'
 assert not props['ControlGroup']
units=json.loads(subprocess.run(['systemctl','--user','list-units','--all','--type=service','--no-pager','--output=json','ptcg-hybrid-*.service'],
 capture_output=True,text=True,check=True,timeout=12).stdout)
active=[u for u in units if u.get('active') in ('active','activating','reloading','deactivating') and u.get('sub')!='exited']
jobs=[p.name for p in (root/'jobs').iterdir() if p.is_dir() and 'tr18' in p.name.lower()]
processes=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=1005:continue
  args=(p/'cmdline').read_bytes().replace(b'\0',b' ').decode('utf-8',errors='replace')
  # Output only identities and matched role names, never environment/secrets.
  roles=[s for s in ['tr18_train','tr18_server_worker','tr18_server_agent','tr17_train','tr17_server_worker','tr17_server_agent','rl_engine_worker'] if s in args]
  if roles and str(root) in args:processes.append({'pid':int(p.name),'roles':roles})
 except (FileNotFoundError,PermissionError,ProcessLookupError):pass
print(json.dumps({'server_unix':now,'owner':owner,'lease':lease,'identity':identity,'host_boot_id':boot,
 'service_properties':props,'terminal_journal':journal,'positive_terminal_proof':positive,
 'owned_user_project_units':units,'live_service_candidates':active,'TR18_job_directories':jobs,
 'project_training_process_candidates':processes,'read_only_no_start_stop_or_signal':True}))
'''

def inspect():
 DEST.mkdir(parents=True,exist_ok=True)
 assert not (DEST/'RELEASE.json').exists(),'Handoff already sealed; preserve immutable receipt'
 config=read_json(ROOT/'runs/20261104T053354Z_tr16-s008_3c5203/config.json')
 result=subprocess.run(ssh_command(config),input=REMOTE,capture_output=True,text=True,timeout=60)
 if result.returncode:raise RuntimeError('Read-only terminal audit failed: '+result.stderr[-1200:])
 evidence=json.loads(result.stdout);evidence['observed_at']=utcnow()
 path=DEST/'SERVER_TERMINAL_OBSERVATION.json';assert not path.exists();atomic_json(path,evidence)
 state=read_json(ROOT/'research/autonomy/state.json');lease=state['remote_job']
 assert evidence['lease']['run_id']==lease['run_id'] and evidence['lease']['lease_epoch']==lease['lease_epoch']
 assert evidence['identity']==lease['identity']
 assert not evidence['live_service_candidates'] and not evidence['project_training_process_candidates']
 assert not evidence['TR18_job_directories']
 print(json.dumps({'remote_terminal_verified':True,'identity':evidence['identity'],'service':evidence['service_properties'],
 'active_owned_units':0,'TR18_remote_jobs':0,'project_training_processes':0,'evidence':str(path)},ensure_ascii=False))

def seal():
 import msvcrt,psutil
 assert not (DEST/'RELEASE.json').exists(),'Preserve sealed handoff'
 started=1794208988.5021017 # First read-only audit process create_time, observed this turn.
 sp=ROOT/'research/autonomy/state.json';cp=ROOT/'research/autonomy/latest-continuation.json'
 state=read_json(sp);oldhash=sha256(sp);oldstate=copy.deepcopy(state);phase=state['forward_phases']['TR18']
 assert state['controller_thread_id']=='00000000-0000-0000-0000-eae5e339ca7f'
 assert not state.get('active_job') and not state.get('active_run_id')
 assert phase['status']=='preparing' and not phase['scientific_training_started'] and not phase['scientific_training_admitted']
 for k in ['training_run_ids','D0_training_run_ids','D1_training_run_ids','engineering_run_ids','evaluation_run_ids']:assert not phase[k]
 from ptcg_lab.remote_lease import validate_no_unreconciled_remote
 validate_no_unreconciled_remote(ROOT,state)
 server=read_json(DEST/'SERVER_TERMINAL_OBSERVATION.json')
 assert time.time()-server['server_unix']<1800
 assert server['identity']==state['remote_job']['identity']
 assert not server['TR18_job_directories'] and not server['live_service_candidates'] and not server['project_training_process_candidates']
 locks=[]
 for rel in ['research/autonomy/job.lock',
  'research/autonomy/activations/TR18-tactical-D0D1-20261106/executor.lock',
  'research/autonomy/activations/TR18-tactical-D0D1-20261106/finite-execution.lock',
  'research/autonomy/activations/TR17-full-scheme-AB-20261104/executor.lock',
  'research/autonomy/activations/TR17-full-scheme-AB-20261104/finite-execution.lock']:
  p=ROOT/rel;row={'path':rel,'exists':p.exists()}
  if p.exists():
   assert p.name=='finite-execution.lock', 'Existing job/metadata lock requires independent reconciliation'
   with p.open('r+b') as f:
    f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
    f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
   row.update(OS_lock_available=True,file_not_deleted=True)
  locks.append(row)
 candidates=[]
 roles=['tr18_science_pipeline.py','run_TR18_registered_case.py','run_experiment.py','ptcg_lab.server_trial',
  'tr17_science_pipeline.py','run_TR17_registered_case.py','ptcg_lab.tr18_train','ptcg_lab.tr17_train']
 for p in psutil.process_iter(['pid','name','create_time','cmdline']):
  try:
   args=p.info['cmdline'] or [];command=' '.join(args)
   if p.info['name'].lower() in ('python.exe','pythonw.exe') and any(x in command for x in roles):
    candidates.append({'pid':p.pid,'created':p.info['create_time'],'roles':[x for x in roles if x in command]})
  except (psutil.NoSuchProcess,psutil.AccessDenied):pass
 assert not candidates,'Do not release while a matching executor is live'
 localruns=[p.name for p in (ROOT/'runs').iterdir() if p.is_dir() and 'tr18' in p.name.lower()]
 assert not localruns
 registry=read_json(ROOT/'research/autonomy/TR18-approved-configurations.json');assert not registry['configs']
 proposal=ROOT/'research/proposals/NT1_TR17B_tactical_20261109'
 assert sha256(proposal/'PLAN_MANIFEST.json')=='adced442ebcd4e703265cffcc90ff2604e54fe82ce16c040673b44ae20d21801'
 checks=[]
 for row in read_json(proposal/'INPUT_BINDINGS.json')['files']:
  q=ROOT/row['path'];ok=q.is_file() and sha256(q)==row['sha256'];checks.append({'path':row['path'],'sha256_matches':ok})
 assert all(r['sha256_matches'] for r in checks),'NT1 input changed; preserve and report before release'
 auth=read_json(proposal/'USER_AUTHORIZATION.json')
 assert auth['source_message_id']=='00000000-0000-0000-0000-34287f7a260a'
 evidence={'at':utcnow(),'tool':'mcp__codex_app__read_thread','independently_read_back_by_old_controller':True,
  'source_thread_id':auth['source_thread_id'],'turn_id':auth['source_turn_id'],'user_message_id':auth['source_message_id'],
  'exact_user_text':auth['verbatim_user_text']+'\n','turn_started_unix':1794208249,
  'scope_of_this_old_controller_turn':'Only release old TR18 and hand off; no training, new engineering raw, new chat or NT1 claim.'}
 atomic_json(DEST/'SOURCE_AUTHORIZATION_READBACK.json',evidence)
 atomic_json(DEST/'NT1_INPUT_HASH_CHECK.json',{'at':utcnow(),'checked':len(checks),'all_match':True,'checks':checks})
 def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
 keep=['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json',
  'research/autonomy/CURRENT_GOAL.md','AGENTS.md']
 keep+=list(read_json(ROOT/'research/autonomy/activations/TR18-tactical-D0D1-20261106/DERIVED_ROUTES.json')['sources'])
 keep+=['ptcg_lab/tr18_tactics.py','ptcg_lab/tr18_policy.py','ptcg_lab/tr18_features.py','scripts/build_TR18_routes.py','scripts/activate_TR18.py']
 copies={}
 for rel in sorted(set(keep)):
  p=ROOT/rel;q=DEST/'before-release'/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q)
  assert sha256(p)==sha256(q);copies[rel]=ref(q)
 atomic_json(DEST/'PRESERVED_UNFINISHED_TR18_SOURCES.json',{'at':utcnow(),'original_bytes':copies,
  'incomplete_unaccepted_prototypes_not_NT1_runtime':True,'no_feature_contract_frozen':True,
  'no_new_module_CPU_native_GPU_or_cold_acceptance_executed':True,
  'known_unfinished_items':['TR18 namespace copies still contain unadapted TR17 architecture/parent gates; not runnable accepted NT1 code',
   'tactical rules and residual prototypes have not passed CPU/native/GPU parity or restore acceptance',
   'no inference adapters, scientific fork origins or frozen runtime admitted'],
  'requires_NT1_controller_implementation_review_and_fresh_relevant_difference_acceptance':True})
 # Retain the original301.125s charge. Append only the bounded, previously
 # unposted preparation window and this measured handoff interval. The three
 # intervening unattended days are not execution and are not charged.
 activation=read_json(ROOT/'research/autonomy/activations/TR18-tactical-D0D1-20261106/ACTIVATION_RECEIPT.json')
 from datetime import datetime
 a=datetime.fromisoformat(activation['at']).timestamp()
 oldpaths=[ROOT/p for p in copies if 'tr18' in p.lower() or 'TR18' in p]
 oldtimes=[p.stat().st_mtime for p in oldpaths if p.stat().st_mtime<1794182400]
 latest=max(oldtimes);historical=math.ceil(max(0,latest-a))
 handoff=math.ceil(max(0,time.time()-started));addition=historical+handoff
 cost={'at':utcnow(),'original_preparation_CPU_seconds_retained':301.125,
  'historical_postactivation_window_start_unix':a,'last_original_source_write_unix':latest,
  'historical_unposted_CPU_seconds_conservative_upper_bound':historical,
  'current_handoff_first_audit_process_create_time':started,'current_handoff_elapsed_CPU_seconds_conservative':handoff,
  'additional_CPU_seconds_charged_once':addition,'GPU_seconds_added':0,'new_run_raw_or_attempt':False,
  'three_day_unattended_interval_not_charged':True,'basis':'Conservative finite preparation/control wall time, not claimed CPU utilization measurement'}
 atomic_json(DEST/'SUPPLEMENTAL_CPU_ACCOUNTING.json',cost)
 oldphases=copy.deepcopy(state['forward_phases'])
 phase.update(status='superseded',superseded_at=utcnow(),superseded_by='NT1',no_further_training=True,
  scientific_training_started=False,scientific_training_admitted=False,both_arm_acceptance_complete=False,
  superseding_authority=ref(DEST/'SOURCE_AUTHORIZATION_READBACK.json'),
  close_reason='User changed parent to TR17-B and requested a new GPT-6.1 Sol xhigh sole controller for NT1.',
  unaccepted_sources_preserved=ref(DEST/'PRESERVED_UNFINISHED_TR18_SOURCES.json'),
  supplemental_CPU_accounting=ref(DEST/'SUPPLEMENTAL_CPU_ACCOUNTING.json'),
  actual_GPU_seconds=0,actual_new_effective_unique=0,
  next_action='No further TR18 execution. Future NT1 execution belongs only to the new controller after its bound claim.')
 for arm in phase['arms'].values():arm.update(status='superseded_without_training',actual_new_unique=0,scientific_training_started=False)
 state['budget_used']['cpu_job_wall_hours']+=addition/3600
 state.setdefault('engineering_accounting',[]).append({'at':utcnow(),'event':'TR18_interrupted_preparation_and_NT1_controller_release',
  'cpu_seconds_conservatively_charged':addition,'receipt':ref(DEST/'SUPPLEMENTAL_CPU_ACCOUNTING.json'),'new_scientific_raw':False})
 state.update(status='awaiting_controller_claim',current_phase='NT1_CONTROLLER_TRANSFER_RELEASED',controller_thread_id=None,
  updated_at=utcnow(),next_action='Old controller released. New user-requested NT1 controller must bind its thread ID in CLAIM.json before implementation/acceptance/training; no old TR18 work.')
 state['controller_handoff_receipt']={'path':(DEST/'RELEASE.json').relative_to(ROOT).as_posix(),
  'old_controller_thread_id':'00000000-0000-0000-0000-eae5e339ca7f','status':'released_awaiting_new_controller_claim',
  'new_controller_thread_id':None,'requested_model':'gpt-6.1-sol','requested_reasoning_effort':'xhigh',
  'sole_future_phase':'NT1','new_thread_not_created_by_old_controller':True}
 assert all(state['forward_phases'][k]==v for k,v in oldphases.items() if k!='TR18')
 assert state['budget_used']['gpu_job_wall_hours']==oldstate['budget_used']['gpu_job_wall_hours']
 assert state['budget_used']['executed_research_experiments']==oldstate['budget_used']['executed_research_experiments']
 assert sha256(sp)==oldhash and not (ROOT/'research/autonomy/job.lock').exists(),'Concurrent state/worker change; do not write'
 atomic_json(sp,state)
 c=read_json(cp);c.update(at=utcnow(),current_phase=state['current_phase'],TR18=phase,active_run_id=None,
  active_exec_session_id=None,active_job_identity=None,budget_snapshot=state['budget_used'],next_action=state['next_action'],
  controller_handoff=state['controller_handoff_receipt']);atomic_json(cp,c)
 note='\n\n2026-11-09 direct newer user instruction supersedes future TR18 execution with NT1 from TR17-Bv120/939244, requests a new GPT-6.1 Sol/xhigh sole-controller chat. Old controller independently read userMessage00000000-0000-0000-0000-34287f7a260a. TR18 closed as superseded: zero registered engineering/training/evaluation runs, zero scientific decisions/GPU work, prototypes unaccepted and original preparation costs/source preserved. Exact owned latest service lease129/invocationcb24d0abe1694b8ea9ff496caaf19f23 verified successful exited/emptycgroup; no local executor/held job lock or active project service/TR18 remote job. Old controller relinquishes future NT1 execution, will not create chat/Goal or start work. New thread ID must be bound by the new controller CLAIM; global owner cleared pending that claim. Release: research/autonomy/handoffs/NT1-controller-transfer-20261109/RELEASE.json. Old TR16/TR17 remain closed and originalGoal paused.\n'
 for p in [ROOT/'AGENTS.md',ROOT/'research/autonomy/CURRENT_GOAL.md']:
  with p.open('a',encoding='utf-8') as f:f.write(note)
 local={'at':utcnow(),'job_and_executor_locks':locks,'matching_live_local_executors':candidates,
  'TR18_local_run_directories':localruns,'TR18_registered_configs':len(registry['configs']),
  'no_matching_live_heavy_task':True,'no_process_stopped_or_lock_deleted':True}
 atomic_json(DEST/'LOCAL_TERMINAL_OBSERVATION.json',local)
 receipt={'schema_version':1,'at':utcnow(),'complete':True,'release_kind':'old_controller_relinquishes_NT1_future_execution',
  'old_controller_thread_id':'00000000-0000-0000-0000-eae5e339ca7f','new_controller_thread_id':None,
  'new_controller_must_bind_thread_id_in_claim':True,'requested_model':'gpt-6.1-sol','requested_reasoning_effort':'xhigh',
  'NT1_plan_manifest':ref(proposal/'PLAN_MANIFEST.json'),'source_authorization':ref(DEST/'SOURCE_AUTHORIZATION_READBACK.json'),
  'old_TR18_status':'superseded_without_scientific_training','registered_training_engineering_evaluation_runs':[0,0,0],
  'actual_new_effective_unique':0,'old_TR18_new_GPU_seconds':0,
  'server_terminal_evidence':ref(DEST/'SERVER_TERMINAL_OBSERVATION.json'),
  'local_process_lock_evidence':ref(DEST/'LOCAL_TERMINAL_OBSERVATION.json'),
  'NT1_input_hash_audit':ref(DEST/'NT1_INPUT_HASH_CHECK.json'),
  'preserved_original_source_bytes':ref(DEST/'PRESERVED_UNFINISHED_TR18_SOURCES.json'),
  'original_TR18_activation':ref(ROOT/'research/autonomy/activations/TR18-tactical-D0D1-20261106/ACTIVATION_RECEIPT.json'),
  'supplemental_CPU_accounting':ref(DEST/'SUPPLEMENTAL_CPU_ACCOUNTING.json'),
  'budget_used_before':oldstate['budget_used'],'budget_used_after':state['budget_used'],
  'project_caps_and_final_reserves_not_changed':True,'TR16_TR17_closed_results_and_original_fees_retained':True,
  'no_active_project_heavy_task_verified':True,'no_remote_mutation_no_new_engineering_or_science':True,
  'no_local_or_server_recovery_data_deleted':True,'original_Goal_remains_paused':state.get('goal_status')=='paused',
  'state_after':ref(sp),'continuation_after':ref(cp),
  'old_controller_will_not_continue_TR18_or_claim_NT1':True}
 atomic_json(DEST/'RELEASE.json',receipt)
 print(json.dumps({'released':True,'release':ref(DEST/'RELEASE.json'),'TR18_status':phase['status'],
  'additional_CPU_seconds':addition,'new_controller_pending_claim':True,'no_active_heavy_task':True},ensure_ascii=False))

if __name__=='__main__':
 if '--seal' in sys.argv:seal()
 else:inspect()
