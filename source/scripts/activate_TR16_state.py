"""Compare-and-swap direct TR16 authority into policy/state after storage proof."""
from pathlib import Path
import copy,json,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.tr16_scope import AUTH
D=R/'research/autonomy/activations/TR16-volume-600000-20261102'
P=R/'research/autonomy/preparations/TR16-volume-600000-20261102'
def ref(p):return {'path':Path(p).relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 before=read_json(D/'PREPARATION_STARTED.json');frozen=read_json(D/'FROZEN_BINDINGS.json')
 for name in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md']:
  assert sha256(R/name)==before['before'][name],name
 storage=read_json(D/'SERVER_STORAGE_ACTIVATED.json');assert storage['complete'] and storage['old_ticket_80GiB_limit_preserved']
 assert sha256(D/'SERVER_STORAGE_PROFILE.json')==storage['active_profile_sha256']
 assert sha256(R/'ptcg_lab/storage_profile.py')==storage['validator_sha256']
 s=read_json(R/'research/autonomy/state.json');validate_no_unreconciled_remote(R,s)
 assert not s.get('active_job') and not s.get('active_run_id') and 'TR16' not in s['forward_phases']
 p=read_json(R/'research/autonomy/policy.json');baseline=copy.deepcopy(s['budget_used']);old=s['forward_phases']['TR15']
 assert old['status']=='complete' and old['actual_unique']==407152
 # Charge conservative preparation120s exactly once, and this activation's
 # elapsed preparation separately. Old phase fees and raw counters are intact.
 elapsed=max(0,time.time()-before['started_unix'])
 cost={'at':utcnow(),'prior_preparation_pending_CPU_seconds':120,'current_preparation_elapsed_CPU_job_seconds':elapsed,
  'CPU_job_seconds':120+elapsed,'method':'conservative finite preparation wall duration; no controlled job overlaps',
  'posted_once':True,'original_pending_preparation':ref(P/'PREPARATION_CPU_ACCOUNTING.json')}
 atomic_json(D/'PREPARATION_CPU_POSTED.json',cost)
 s['budget_used']['cpu_job_wall_hours']+=(120+elapsed)/3600
 p['policy_version']='2026-11-02-TR16-direct-volume600000'
 p['forward_authorizations']['TR16_volume_capacity']=AUTH
 p['budget'].update(executed_research_experiments_max=70,new_workspace_artifacts_gib_max=240,new_workspace_artifacts_warning_gib=200)
 p['execution']['local_capacity'].update(authority=AUTH,hard_GiB=240,warning_GiB=200)
 h=p['execution']['hybrid'];h.update(server_workspace_hard_max_gib=192,server_workspace_warning_gib=160,server_workspace_target_gib=160)
 h['TR16_storage_scope']={'hard_GiB':192,'warning_GiB':160,'authority':AUTH,'actual_difference_acceptance':ref(D/'SERVER_STORAGE_ACTIVATED.json')}
 phase={'authority':AUTH,'status':'preparing','activated_at':utcnow(),'baseline_budget_used':baseline,
  'protocol':ref(R/'research/autonomy/TR16_PROTOCOL.json'),'evaluation_protocol':ref(R/'research/autonomy/TR16_EVALUATION_FROZEN.json'),
  'GPU_hours_max':51,'CPU_hours_max':13,'combined_hours_max':64,
  'raw_limits':{'training_run_ids':6,'evaluation_run_ids':3,'engineering_run_ids':3},
  'training_run_ids':[],'evaluation_run_ids':[],'engineering_run_ids':[],
  'latest_full_state_source':old['latest_full_state_source'],'latest_full_state_audit':old['latest_full_state_audit'],
  'latest_archive_catalog':old['latest_archive_catalog'],'accepted_sources':[{
   'run_id':old['latest_full_state_source'],'proof':old['latest_full_state_audit'],'catalog_reference':old['latest_archive_catalog']}],
  'actual_unique':407152,'actual_additional_unique':0,'latest_pending_decisions':0,
  'native_GPU_acceptance':old['native_GPU_acceptance'],'framework_v3_native_acceptance':old['framework_v3_native_acceptance'],
  'GPU_cursor_difference':old['GPU_cursor_difference'],'acceptance_reuse':frozen['acceptance_reuse'],
  'baseline_update_digest':frozen['parent_baseline_update_digest'],'remote_configuration_template':frozen['template'],
  'native_zero_run_id':old['native_zero_run_id'],'resource_authority':old['resource_authority'],
  'resource_profile':old['resource_profile'],'active_clock_authorization':old['active_clock_authorization'],
  'require_exact_restored_GPU_state':True,'scientific_training_started':False,'latest_parent_acceptance_pending':True,
  'storage_activation':ref(D/'SERVER_STORAGE_ACTIVATED.json'),'preparation_CPU_accounting':ref(D/'PREPARATION_CPU_POSTED.json'),
  'source_phase_TR15_closed':True,'original_Goal_not_resumed':True}
 s['forward_phases']['TR16']=phase
 s.update(status='active',current_phase='TR16_latest_parent_acceptance',updated_at=utcnow(),
  next_action='Run latest complete v54 zero-update GPU difference; after proof launch six bounded raw maximum to1007152 and fixed2450BO3 endpoint evaluation.')
 goal=R/'research/autonomy/CURRENT_GOAL.md'
 goal.write_text(goal.read_text(encoding='utf-8-sig')+'\n\n## 23. 2026-11-02 Directly confirmed TR16 fixed +600000 stage\n\n'
  'Direct primary-chat confirmation authorizes complete TR15 v54/407152/pending0 plus600000 effective unique first-epoch decisions, fixed1007152 endpoint, then frozen2450BO3 vs reused2400 TR15 parent. Same PPO/deck/precision/latest frozen-self opponent; refresh after whole PPO commits only. No AMP, intermediate selection, extra samples, final pool, promotion or submission.\n\n'
  'At most6 training/3 evaluation/3 necessary engineering raw, one attempt each; no failed-science spare or automatic seventh raw. Train28800s net, evaluation21600s, latest GPU acceptance3600s, CPU engineering1800s, hard safety86400s. Only measured identity-bound shared waits exempt. GPU51/CPU13/combined64h maximum allocated inside original project120/60h; final8GPU/12CPU/6raw remain protected. Recompute throughput, remaining raw, compute and capacity from every actual terminal/ACK/two-point receipt; stop at full latest state if no longer fits.\n\n'
  'Prospective local240/200GiB, server192/160GiB, free20GiB. Actual ownership/mount/retained HDD1/old80GiB-ticket difference proof required and passed. Only original HDD2 root writable. SingleGPU4-7, original shared protection and dynamic4/2/1CPU/48GiB. Reuse native/PPO/format/environment proof; check only latest complete parent plus exact CUDA/RNG and current forward stage/storage differences. Preserve two points and800second reliable completed commits. Old stages remain closed; full data local/server only; no Goal/chat/subagent/heartbeat. Activation: activations/TR16-volume-600000-20261102/.\n',encoding='utf-8')
 agents=R/'AGENTS.md';agents.write_text(agents.read_text(encoding='utf-8-sig')+'\n2026-11-02 forward entry: direct primary-chat TR16 confirmation/CURRENT_GOAL section23 authorizes fixed+600000 from TR15v54/407152 to1007152, six controlled training raw maximum plus fixed endpoint evaluation after latest-only recovery difference acceptance. Prospective local240/200/server192/160/free20GiB; original compute/final reserves and sole-controller restrictions persist. Prior stages stay closed.\n',encoding='utf-8')
 atomic_json(R/'research/autonomy/policy.json',p);atomic_json(R/'research/autonomy/state.json',s)
 c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],active_run_id=None,TR16=phase,budget_snapshot=s['budget_used'],next_action=s['next_action'])
 atomic_json(R/'research/autonomy/latest-continuation.json',c)
 atomic_json(D/'ACTIVATION_RECEIPT.json',{'at':utcnow(),'authority':AUTH,'storage':ref(D/'SERVER_STORAGE_ACTIVATED.json'),
  'preparation_CPU_cost':ref(D/'PREPARATION_CPU_POSTED.json'),'before':before['before'],
  'after':{n:sha256(R/n) for n in ['research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md']},
  'old_TR15_phase_unchanged':old==s['forward_phases']['TR15'],'research_raw_count_preserved':s['budget_used']['executed_research_experiments']==55,
  'scientific_training_started':False,'latest_parent_difference_pending':True})
 print(json.dumps({'activated':True,'preparation_CPU_seconds_posted':cost['CPU_job_seconds'],'budget_used':s['budget_used']}))
if __name__=='__main__':main()
