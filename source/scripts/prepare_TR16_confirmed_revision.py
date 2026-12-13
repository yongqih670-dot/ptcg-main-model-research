"""Freeze direct primary-chat quota confirmation without resetting history."""
from pathlib import Path
import copy,json,sys,time,shutil
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103'
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 D.mkdir(exist_ok=False);s=read_json(R/'research/autonomy/state.json');validate_no_unreconciled_remote(R,s)
 p=s['forward_phases']['TR16'];assert not s.get('active_job') and not s.get('active_run_id') and p['actual_unique']==520633
 names=['research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md',
  'ptcg_lab/storage_profile.py','ptcg_lab/tr16_framework.py','ptcg_lab/tr16_scope.py','ptcg_lab/tr16_transport.py','ptcg_lab/server_trial_agent.py','ptcg_lab/server_trial.py',
  'ptcg_lab/tr16_acceptance_reuse.py','scripts/TR16_recovery_preflight.py','scripts/run_experiment.py','ptcg_lab/compact_audit.py',
  'research/autonomy/activations/TR16-volume-600000-20261102/executor-source-manifest.json']
 for name in names:
  target=D/'before'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(R/name,target)
 atomic_json(D/'PREPARATION_STARTED.json',{'at':utcnow(),'started_unix':time.time(),'before':{n:sha256(R/n) for n in names},'baseline_budget_used':copy.deepcopy(s['budget_used'])})
 auth={'at':utcnow(),'scope':'TR16 only; directly confirmed bounded quota/storage revision and continuation from latest full v68',
  'source':'Direct user reply in sole primary chat to request_user_input_async call_187648dc6b9c46d38191ec84d83dd5b6',
  'user_answer':'同意上述修订并继续',
  'confirmed_question':'v68 已完整保全，TR16 已完成 113,481／600,000。按实测速度，剩余训练约需 51 小时，但现有 4 段仅容纳 32 小时；原授权要求计算总预算不变，CURRENT_GOAL 第23节要求额度不够即停。是否授权一次性修订：项目 GPU 120→139 小时，TR16 GPU 51→70 小时（CPU 仍13小时，合计83小时）；TR16 训练 raw 6→9、项目研究 raw 70→73、CPU 工程 raw 3→4；服务器硬上限/预警 192/160→240/200 GiB？本地容量、最终预留、共享保护及固定终点 1,007,152 保持原值，通过必要差异验收后从 v68 继续。',
  'base_authority':p['authority'],'quota_review':p['quota_review'],
  'project':{'GPU_hours_max':139,'CPU_hours_max':60,'research_raw_max':73},
  'TR16':{'GPU_hours_max':70,'CPU_hours_max':13,'combined_hours_max':83,'training_raw_max':9,'evaluation_raw_max':3,'engineering_raw_max':4},
  'storage':{'local_hard_GiB':240,'local_warning_GiB':200,'server_hard_GiB':240,'server_warning_GiB':200,'free_GiB_min':20,
   'only_server_writable_root':'/srv/storage2/project_user/ptcg-hybrid-v3','retained_HDD1_readonly_and_counted':True},
  'final_reserves':{'GPU_hours':8,'CPU_hours':12,'research_raw':6},
  'segment_net_seconds_max':28800,'hard_safety_seconds_max':86400,
  'scientific_parent':'20261102T234335Z_tr16-s002_45497b','latest_version':68,'actual_unique':520633,'pending':6430,'absolute_target':1007152,
  'new_science_variable':None,'no_new_attempt_retry_allowance':True,'necessary_transport_capacity_difference_before_science':True,
  'single_GPU4_to7_shared_dynamic_CPU4_2_1_48GiB':True,'no_AMP':True,'no_new_Goal_chat_agent_heartbeat':True}
 a=R/'research/autonomy/authorizations/TR16-quota-storage-recovery-20261103.json';assert not a.exists();atomic_json(a,auth)
 old=read_json(R/'research/autonomy/activations/TR16-volume-600000-20261102/SERVER_STORAGE_PROFILE.json')
 profile=copy.deepcopy(old);profile.update(schema='ptcg_HDD2_TR16_storage_v4',hard_max_bytes=240*2**30,warning_bytes=200*2**30)
 profile['authority']={'base_storage_authority':old['authority'],'direct_revision':ref(a),'server_total_project_working_set_hard_GiB':240,
  'server_warning_GiB':200,'server_free_disk_reserve_GiB':20,'authorized_target_root':old['root'],'source_root_read_only':old['retained_roots'][0]}
 from ptcg_lab.tr16_acceptance_reuse import canonical_hash
 profile['authority_canonical_sha256']=canonical_hash(profile['authority']);atomic_json(D/'SERVER_STORAGE_PROFILE.json',profile)
 plan=read_json(R/'research/autonomy/preparations/TR16-volume-600000-20261102/STAGE_PLAN.json')
 plan.update(at=utcnow(),continuation_revision=ref(a),planned_train_segments=9)
 plan['unchanged_project_compute_budget']['GPU_max_hours']=139
 plan['research_raw'].update(project_max_prepared=73,training_raw_reserved=9)
 plan['capacity']['server'].update(hard_GiB=240,warning_GiB=200)
 atomic_json(D/'STAGE_PLAN.json',plan)
 atomic_json(D/'AUTHORITY_BINDINGS.json',{'authority':ref(a),'profile':ref(D/'SERVER_STORAGE_PROFILE.json'),'profile_authority_sha256':profile['authority_canonical_sha256'],'plan':ref(D/'STAGE_PLAN.json')})
 print(json.dumps(read_json(D/'AUTHORITY_BINDINGS.json')))
if __name__=='__main__':main()
