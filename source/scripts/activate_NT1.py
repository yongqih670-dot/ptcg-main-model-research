"""Claim sole NT1 control after independently verified terminal handoff."""
from pathlib import Path
import copy, json, math, os, shutil, sys, time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
THREAD='00000000-0000-0000-0000-fcbc2c63864c'
HAND=ROOT/'research/autonomy/handoffs/NT1-controller-transfer-20261109'
PLAN=ROOT/'research/proposals/NT1_TR17B_tactical_20261109'
DEST=ROOT/'research/autonomy/activations/NT1-TR17B-tactical-20261109'

def main():
 import msvcrt, psutil
 assert not (HAND/'CLAIM.json').exists() and not DEST.exists()
 sp=ROOT/'research/autonomy/state.json';pp=ROOT/'research/autonomy/policy.json';cp=ROOT/'research/autonomy/latest-continuation.json'
 state=read_json(sp);policy=read_json(pp);before_hash=sha256(sp)
 release=read_json(HAND/'RELEASE.json');server=read_json(HAND/'NEW_CONTROLLER_SERVER_OBSERVATION.json');threads=read_json(HAND/'NEW_CONTROLLER_THREAD_READBACK.json')
 assert release['complete'] and release['old_controller_will_not_continue_TR18_or_claim_NT1']
 assert state['status']=='awaiting_controller_claim' and state['controller_thread_id'] is None
 assert not state.get('active_job') and not state.get('active_run_id') and state['goal_status']=='paused'
 assert threads['old_thread_status']['type']=='idle' and threads['old_last_turn']['status']=='completed'
 assert threads['old_last_turn']['id']=='00000000-0000-0000-0000-e54cca02e060'
 auth=read_json(PLAN/'USER_AUTHORIZATION.json')
 assert threads['user_message']['id']==auth['source_message_id']
 assert threads['user_message']['content'][0]['text'].strip()==auth['verbatim_user_text'].strip()
 assert server['identity']==state['remote_job']['identity'] and time.time()-server['server_unix']<1800
 assert not server['live_service_candidates'] and not server['project_training_process_candidates'] and not server['TR18_job_directories']
 validate_no_unreconciled_remote(ROOT,state)
 locks=[]
 for rel in ['research/autonomy/job.lock','research/autonomy/activations/TR18-tactical-D0D1-20261106/executor.lock','research/autonomy/activations/TR17-full-scheme-AB-20261104/executor.lock','research/autonomy/activations/TR17-full-scheme-AB-20261104/finite-execution.lock']:
  path=ROOT/rel
  if path.exists():
   assert path.name=='finite-execution.lock'
   with path.open('r+b') as f:
    msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1);f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
  locks.append({'path':rel,'exists':path.exists(),'unheld':True})
 roles=['tr18_science_pipeline.py','run_TR18_registered_case.py','run_experiment.py','ptcg_lab.server_trial','tr17_science_pipeline.py','run_TR17_registered_case.py','ptcg_lab.tr18_train','ptcg_lab.tr17_train']
 candidates=[]
 for proc in psutil.process_iter(['pid','name','cmdline']):
  try:
   if proc.info['name'].lower() in ('python.exe','pythonw.exe') and any(r in ' '.join(proc.info['cmdline'] or []) for r in roles):candidates.append(proc.pid)
  except (psutil.NoSuchProcess,psutil.AccessDenied):pass
 assert not candidates
 assert sha256(PLAN/'PLAN_MANIFEST.json')=='adced442ebcd4e703265cffcc90ff2604e54fe82ce16c040673b44ae20d21801'
 for item in read_json(PLAN/'PLAN_MANIFEST.json')['files']:assert sha256(ROOT/item['path'])==item['sha256'],item['path']
 changed=[]
 expected_changed={'AGENTS.md','research/autonomy/CURRENT_GOAL.md','research/autonomy/state.json','research/autonomy/latest-continuation.json'}
 for item in read_json(PLAN/'INPUT_BINDINGS.json')['files']:
  path=ROOT/item['path']
  if sha256(path)!=item['sha256']:
   assert item['path'] in expected_changed,item['path'];changed.append(item['path'])
 assert sha256(sp)==release['state_after']['sha256'] and sha256(cp)==release['continuation_after']['sha256']
 DEST.mkdir()
 def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
 before={}
 for rel in ['AGENTS.md','research/autonomy/CURRENT_GOAL.md','research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/latest-continuation.json','scripts/run_experiment.py']:
  src=ROOT/rel;dst=DEST/'before-activation'/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst);before[rel]=ref(dst)
 for src in PLAN.iterdir():
  if src.is_file():
   dst=DEST/'frozen-design'/src.name;dst.parent.mkdir(exist_ok=True);shutil.copyfile(src,dst);assert sha256(src)==sha256(dst)
 audit={'at':utcnow(),'locks':locks,'live_executor_candidates':candidates,'all_191_inputs_reviewed':True,'changed_only_by_verified_release':changed,'server':ref(HAND/'NEW_CONTROLLER_SERVER_OBSERVATION.json'),'threads':ref(HAND/'NEW_CONTROLLER_THREAD_READBACK.json')}
 atomic_json(DEST/'HANDOFF_AUDIT.json',audit)
 ap=ROOT/'research/autonomy/authorizations/NT1-tactical-TR17B-confirmed-20261109.json';assert not ap.exists()
 atomic_json(ap,{**auth,'at':utcnow(),'source_readback':ref(HAND/'NEW_CONTROLLER_THREAD_READBACK.json'),'plan_manifest':ref(PLAN/'PLAN_MANIFEST.json'),'final_reserves':[8,12,6],'sole_controller_thread_id':THREAD,'one_authorized_new_chat_already_created':True,'no_additional_Goal_chat_agent_heartbeat':True})
 authorization=ref(ap);baseline=copy.deepcopy(state['budget_used']);oldphases=copy.deepcopy(state['forward_phases'])
 phase={'authority':authorization,'status':'preparing','activated_at':utcnow(),'controller_thread_id':THREAD,'baseline_budget_used':baseline,'protocol':ref(DEST/'frozen-design/protocol.json'),'budget_policy':ref(DEST/'frozen-design/budget_policy.json'),'arm_designs':{arm:ref(DEST/'frozen-design'/f'arm_{arm}.json') for arm in ['D0','D1']},'parent_source_run_id':'20261106T023603Z_tr17-b-science-006_fd494d','parent_version':120,'parent_effective_unique':939244,'parent_binding':ref(DEST/'frozen-design/PARENT_BINDING.json'),'GPU_hours_max':48,'CPU_hours_max':24,'combined_hours_max':72,'GPU_engineering_job_seconds_max':5400,'raw_limits':{'D0_training_run_ids':4,'D1_training_run_ids':4,'engineering_run_ids':12,'evaluation_run_ids':9},'training_run_ids':[],'D0_training_run_ids':[],'D1_training_run_ids':[],'engineering_run_ids':[],'evaluation_run_ids':[],'arms':{arm:{'status':'engineering_pending','new_unique_target':100000,'parent_effective_unique':939244,'nominal_lineage_endpoint':1039244,'actual_new_unique':0,'scientific_training_started':False,'runtime_and_start_state_not_frozen':True} for arm in ['D0','D1']},'scientific_training_started':False,'scientific_training_admitted':False,'both_arm_acceptance_complete':False,'automatic_budget_amendments_authorized':True,'budget_amendments':[],'resource_authority':state['forward_phases']['TR17']['resource_authority'],'resource_profile':state['forward_phases']['TR17']['resource_profile'],'physical_free_GiB_min':20,'original_Goal_not_resumed':True,'prior_stages_remain_closed':True,'next_action':'Implement B-compatible equal-capacity tactical modules and validate both real forks before scientific training.'}
 policy['budget'].update(gpu_job_wall_hours_max=math.ceil(max(policy['budget']['gpu_job_wall_hours_max'],baseline['gpu_job_wall_hours']+48+8)),cpu_job_wall_hours_max=max(policy['budget']['cpu_job_wall_hours_max'],math.ceil(baseline['cpu_job_wall_hours']+24+12)),executed_research_experiments_max=max(policy['budget']['executed_research_experiments_max'],baseline['executed_research_experiments']+8+9+6))
 policy.update(policy_version='2026-11-09-NT1-TR17B-tactical',updated_at=utcnow());policy['forward_authorizations']['NT1_tactical']=authorization
 state['forward_phases']['NT1']=phase;state.update(controller_thread_id=THREAD,status='active',current_phase='NT1_IMPLEMENTATION_AND_DIFFERENCE_ACCEPTANCE',updated_at=utcnow(),next_action=phase['next_action'])
 state['controller_handoff_receipt']={'path':(HAND/'CLAIM.json').relative_to(ROOT).as_posix(),'status':'claimed','old_controller_thread_id':release['old_controller_thread_id'],'new_controller_thread_id':THREAD,'requested_model':'gpt-6.1-sol','requested_reasoning_effort':'xhigh'}
 claim={'at':utcnow(),'complete':True,'sole_controller_thread_id':THREAD,'release':ref(HAND/'RELEASE.json'),'audit':ref(DEST/'HANDOFF_AUDIT.json'),'activation_receipt_path':(DEST/'ACTIVATION_RECEIPT.json').relative_to(ROOT).as_posix(),'activation_required_for_execution':True,'original_Goal_remains_paused':True}
 assert sha256(sp)==before_hash and not (ROOT/'research/autonomy/job.lock').exists()
 with (HAND/'CLAIM.json').open('x',encoding='utf-8') as f:json.dump(claim,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
 atomic_json(ROOT/'research/autonomy/NT1-approved-configurations.json',{'authority':authorization,'configs':{},'only_existing_sole_controller_may_register':True})
 atomic_json(pp,policy);atomic_json(sp,state)
 cont=read_json(cp);cont.update(at=utcnow(),current_phase=state['current_phase'],NT1=phase,controller_handoff=state['controller_handoff_receipt'],active_run_id=None,active_exec_session_id=None,active_job_identity=None,budget_snapshot=state['budget_used'],next_action=state['next_action']);atomic_json(cp,cont)
 note='\n\n2026-11-09 NT1 sole controller CLAIM accepted: chat '+THREAD+' (user-requested GPT-6.1 Sol/xhigh). Direct source userMessage00000000-0000-0000-0000-34287f7a260a supersedes future TR18 only. Parent ORIGINAL TR17-B v120/939244/gen46/rev657/pending0; two equal-capacity B recurrent tactical branches D0 zero/D1 public, each +100000 then frozen24150BO3. Full inherited B/Adam/GRU/all-sequence PPO and accepted canonical CPU trunk retained; both-arm real engineering acceptance required before science. Initial48GPU/24CPU/train8/engineering12/eval9, measured remaining+30pct automatic forward amendments, final8GPU/12CPU/6raw protected. Single GPU4-7/shared protections/owned HDD2/free20GiB/two recovery points/800s reliable gaps unchanged. Old TR16/TR17/TR18 closed, originalGoal paused; no additionalGoal/chat/agent/heartbeat/finalpool/champion/submission. Authority: research/autonomy/authorizations/NT1-tactical-TR17B-confirmed-20261109.json. NT1 scientific training has NOT started.\n'
 for path in [ROOT/'AGENTS.md',ROOT/'research/autonomy/CURRENT_GOAL.md']:
  with path.open('a',encoding='utf-8') as f:f.write(('\n## 29. NT1 TR17-B tactical information comparison\n' if path.name=='CURRENT_GOAL.md' else '')+note)
 assert all(state['forward_phases'][key]==value for key,value in oldphases.items())
 atomic_json(DEST/'ACTIVATION_RECEIPT.json',{'at':utcnow(),'complete':True,'authority':authorization,'claim':ref(HAND/'CLAIM.json'),'before':before,'old_phases_unchanged':True,'budget_used_unchanged_pending_finite_preparation_accounting':True,'science_admitted':False,'both_arm_acceptance_passed':False,'controller_thread_id':THREAD})
 print(json.dumps({'claimed':True,'controller':THREAD,'phase':state['current_phase'],'science_started':False,'budget_caps':policy['budget']}))

if __name__=='__main__':main()
