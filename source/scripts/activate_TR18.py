"""Activate only the independently read-back, fixed-science TR18 task."""
from pathlib import Path
import copy,json,math,shutil,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
PLAN=ROOT/'research/proposals/TR18_tactical_features_20261106'
DEST=ROOT/'research/autonomy/activations/TR18-tactical-D0D1-20261106'

def main():
 assert not DEST.exists(), 'Preserve existing activation; do not reactivate'
 s=read_json(ROOT/'research/autonomy/state.json');p=read_json(ROOT/'research/autonomy/policy.json')
 validate_no_unreconciled_remote(ROOT,s)
 assert not s.get('active_run_id') and not s.get('active_job') and 'TR18' not in s['forward_phases']
 assert s['forward_phases']['TR17']['status']=='complete'
 assert not (ROOT/'research/autonomy/job.lock').exists()
 assert not (ROOT/'research/autonomy/activations/TR17-full-scheme-AB-20261104/executor.lock').exists()
 assert sha256(PLAN/'PLAN_MANIFEST.json')=='271e09dccc37d96370f05476cd1a6887c6a47aa892ad8240402e92291d949d85'
 for item in read_json(PLAN/'PLAN_MANIFEST.json')['files']:
  q=ROOT/item['path'];assert sha256(q)==item['sha256'] and q.stat().st_size==item['bytes']
 for item in read_json(PLAN/'INPUT_BINDINGS.json')['files']:
  q=ROOT/item['path'];assert sha256(q)==item['sha256'],item['path']
 DEST.mkdir();start=time.monotonic();oldphases=copy.deepcopy(s['forward_phases']);baseline=copy.deepcopy(s['budget_used'])
 names=['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json',
 'research/autonomy/CURRENT_VOLUME.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md','scripts/run_experiment.py']
 names += [q.relative_to(ROOT).as_posix() for q in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in q.parts]
 before={}
 for n in names:
  a=ROOT/n;b=DEST/'before-activation'/n;b.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(a,b);assert sha256(a)==sha256(b);before[n]=sha256(b)
 def ref(q):return {'path':q.relative_to(ROOT).as_posix(),'sha256':sha256(q)}
 evidence={'at':utcnow(),'independently_read_back_by_main_controller':True,'tool':'mcp__codex_app__read_thread',
 'thread_id':'00000000-0000-0000-0000-16c7880f7f8d','turn_id':'00000000-0000-0000-0000-1cce43f29019',
 'turn_started_unix':1793976324,'message_id':'00000000-0000-0000-0000-d11d7c95be2a','message_type':'userMessage',
 'exact_user_text':'根据方案设计完整实验任务，让主训练进程推进训练，时间限制等预算按实际需求自行增加\n',
 'old_TR17_completed_at':s['forward_phases']['TR17']['completed_at'],'new_authority_postdates_old_closure':True}
 atomic_json(DEST/'SOURCE_AUTHORIZATION_READBACK.json',evidence)
 a=ROOT/'research/autonomy/authorizations/TR18-tactical-confirmed-20261106.json';assert not a.exists()
 atomic_json(a,{'at':utcnow(),'source':ref(DEST/'SOURCE_AUTHORIZATION_READBACK.json'),'plan_manifest':ref(PLAN/'PLAN_MANIFEST.json'),
 'scope':'Independent D0/D1 equal-capacity tactical residual branches from TR16v107/839120, +100000 effective unique each, then fixed24150BO3; implement and real difference acceptance first.',
 'automatic_prospective_compute_raw_capacity_and_bounded_new_ticket_increases':True,'measured_remaining_margin':1.3,
 'initial_GPU_CPU_hours':[48,24],'initial_training_engineering_evaluation_raw':[8,12,9],
 'fixed_science_no_extra_seed':True,'final_GPU_CPU_raw_reserves':[8,12,6],
 'single_controller_single_GPU4_7_original_shares_shared_protection':True,'maximum_reliable_checkpoint_gap_seconds':800,
 'no_new_Goal_chat_agent_heartbeat_paid_cloud_final_pool_champion_submission':True,'old_phases_remain_closed':True})
 auth=ref(a)
 for q in PLAN.iterdir():
  if q.is_file():
   b=DEST/'frozen-design'/q.name;b.parent.mkdir(exist_ok=True);shutil.copyfile(q,b);assert sha256(q)==sha256(b)
 p['budget'].update(gpu_job_wall_hours_max=math.ceil(max(p['budget']['gpu_job_wall_hours_max'],baseline['gpu_job_wall_hours']+48+8)),
 cpu_job_wall_hours_max=math.ceil(max(p['budget']['cpu_job_wall_hours_max'],baseline['cpu_job_wall_hours']+24+12)),
 executed_research_experiments_max=max(p['budget']['executed_research_experiments_max'],baseline['executed_research_experiments']+17+6))
 p['policy_version']='2026-11-06-TR18-tactical-D0D1';p['updated_at']=utcnow();p.setdefault('forward_authorizations',{})['TR18_tactical']=auth
 parent=s['forward_phases']['TR16'];prior=s['forward_phases']['TR17']
 phase={'authority':auth,'status':'preparing','activated_at':utcnow(),'baseline_budget_used':baseline,
 'protocol':ref(DEST/'frozen-design/protocol.json'),'budget_policy':ref(DEST/'frozen-design/budget_policy.json'),
 'arm_designs':{k:ref(DEST/'frozen-design'/f'arm_{k}.json') for k in ('D0','D1')},
 'parent_source_run_id':parent['latest_full_state_source'],'parent_version':107,'parent_effective_unique':839120,
 'parent_full_state_audit':parent['latest_full_state_audit'],'parent_archive_catalog':parent['latest_archive_catalog'],
 'excluded_preserved_parent_pending':4174,'GPU_hours_max':48,'CPU_hours_max':24,'combined_hours_max':72,
 'GPU_engineering_job_seconds_max':5400,'raw_limits':{'D0_training_run_ids':4,'D1_training_run_ids':4,'engineering_run_ids':12,'evaluation_run_ids':9},
 'training_run_ids':[],'D0_training_run_ids':[],'D1_training_run_ids':[],'engineering_run_ids':[],'evaluation_run_ids':[],
 'arms':{k:{'status':'engineering_pending','new_unique_target':100000,'parent_effective_unique':839120,'nominal_lineage_endpoint':939120,
 'actual_new_unique':0,'scientific_training_started':False,'runtime_and_start_state_not_frozen':True} for k in ('D0','D1')},
 'scientific_training_started':False,'scientific_training_admitted':False,'both_arm_acceptance_complete':False,
 'automatic_budget_amendments_authorized':True,'budget_amendments':[],'resource_authority':prior['resource_authority'],
 'resource_profile':prior['resource_profile'],'physical_free_GiB_min':20,'original_Goal_not_resumed':True,
 'prior_stages_remain_closed':True,'controller_thread_id':'00000000-0000-0000-0000-eae5e339ca7f',
 'next_action':'Implement exact public tactical features and equal residual D0/D1; freeze contract; complete both-arm real CPU/native/CUDA/Adam/partial-PPO/cold recovery acceptance before science.'}
 s['forward_phases']['TR18']=phase;s.update(status='active',current_phase='TR18_IMPLEMENTATION_AND_DIFFERENCE_ACCEPTANCE',updated_at=utcnow(),next_action=phase['next_action'])
 # Conservative initial allowance covers this turn's finite read-only verification.
 cost=DEST/'INITIAL_CPU_ACCOUNTING.json';sec=300+time.monotonic()-start
 atomic_json(cost,{'at':utcnow(),'CPU_job_seconds_conservative':sec,'prior_readonly_preparation_allowance_seconds':300,'no_new_raw':True,'posted_once':True})
 s['budget_used']['cpu_job_wall_hours']+=sec/3600;phase['initial_preparation_CPU']=ref(cost)
 assert all(s['forward_phases'][k]==v for k,v in oldphases.items())
 atomic_json(ROOT/'research/autonomy/TR18-approved-configurations.json',{'authority':auth,'configs':{},'only_existing_sole_controller_may_register':True})
 atomic_json(ROOT/'research/autonomy/policy.json',p);atomic_json(ROOT/'research/autonomy/state.json',s)
 c=read_json(ROOT/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],TR18=phase,active_run_id=None,active_job_identity=None,active_exec_session_id=None,budget_snapshot=s['budget_used'],next_action=s['next_action']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',c)
 text='\n\n2026-11-06 TR18 new direct human authority independently read back from side thread00000000-0000-0000-0000-16c7880f7f8d, message00000000-0000-0000-0000-d11d7c95be2a at14:45:24UTC, after TR17 closure. Authorizes new independent D0/D1 equal-capacity tactical residual from TR16v107/839120, each+100000 then frozen24150BO3, implementation/real difference acceptance first. Initial48GPU/24CPU/train8/engineering12/eval9raw; prospective measured remaining+30pct compute/raw/capacity/bounded-new-ticket amendments authorized, final8GPU/12CPU/6raw protected. Single original controller/GPU4-7/ownedHDD2/shared protection/800s reliable checkpoint/free20GiB; no newGoal/chat/agent/heartbeat/paidcloud/finalpool/champion/submission. Old TR16/TR17 stay closed, originalGoal paused. Source: authorizations/TR18-tactical-confirmed-20261106.json. No scientific training admitted yet.\n'
 for q in [ROOT/'AGENTS.md',ROOT/'research/autonomy/CURRENT_GOAL.md']:
  with q.open('a',encoding='utf-8') as f:f.write(('\n## 28. TR18 tactical D0/D1\n' if q.name=='CURRENT_GOAL.md' else '')+text)
 atomic_json(DEST/'ACTIVATION_RECEIPT.json',{'at':utcnow(),'authority':auth,'complete':True,'old_bytes':before,'old_phases_unchanged':True,
 'scientific_training_started':False,'acceptance_passed':False,'project_caps':p['budget'],'CPU_preparation':ref(cost)})
 print(json.dumps({'activated':True,'project_caps':[p['budget'][k] for k in ['gpu_job_wall_hours_max','cpu_job_wall_hours_max','executed_research_experiments_max']],'science_admitted':False,'authority':auth}))

if __name__=='__main__':main()
