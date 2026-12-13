"""Build prospective TR16 bindings; no job launch or live state activation."""
from pathlib import Path
import copy,json,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=R/'research/autonomy/activations/TR16-volume-600000-20261102'
P=R/'research/autonomy/preparations/TR16-volume-600000-20261102'

def ref(p):
 p=Path(p);return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}

def main():
 D.mkdir(exist_ok=True)
 if (D/'PREPARED_BINDINGS.json').exists():raise RuntimeError('Bindings already prepared')
 s=read_json(R/'research/autonomy/state.json');assert not s.get('active_run_id') and not s.get('active_job')
 assert s['forward_phases']['TR15']['actual_unique']==407152 and s['forward_phases']['TR15']['status']=='complete'
 for name,item in read_json(P/'MANIFEST.json')['files'].items():assert sha256(P/name)==item['sha256'],name
 files=['research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/latest-continuation.json',
        'research/autonomy/CURRENT_GOAL.md','AGENTS.md','scripts/run_experiment.py']
 files+=['ptcg_lab/'+x+'.py' for x in ['volume_scope','shared_server_safety','server_trial','server_trial_agent',
          'server_trial_worker','systemd_job','active_clock','archive_outbox','compact_audit','storage_profile']]
 for name in files:
  target=D/'before'/name;target.parent.mkdir(parents=True,exist_ok=True)
  if target.exists():assert target.read_bytes()==(R/name).read_bytes(),name
  else:target.write_bytes((R/name).read_bytes())
 atomic_json(D/'PREPARATION_STARTED.json',{'at':utcnow(),'started_unix':time.time(),'before':{n:sha256(R/n) for n in files}})
 authority={'at':utcnow(),'phase':'TR16','source':'Direct confirmation in sole primary controller chat',
  'user_reply':'确认启动上述 TR16','question_item_id':'call_644a27156e624bfea30842d1597f8a6a/0',
  'direct_question':'从TR15 v54（407152）完整状态新增600000个有效唯一决策至1007152，约6个受控训练段后固定终点评测；项目raw70，本地240/200GiB、服务器192/160GiB，物理空闲20GiB，原计算预算/最终预留/共享保护不变。',
  'forwarded_preparation_only_provenance':ref(P/'START_DELEGATION.json'),'stage_plan':ref(P/'STAGE_PLAN.json'),
  'parent_unique':407152,'parent_version':54,'pending':0,'additional_unique':600000,'absolute_target':1007152,
  'project_raw_max':70,'training_raw_max':6,'evaluation_raw_max':3,'engineering_raw_max':3,'attempts_per_raw':1,
  'GPU_hours_max':51,'CPU_hours_max':13,'combined_hours_max':64,'GPU_engineering_net_seconds_max':3600,
  'CPU_engineering_net_seconds_max':1800,'training_net_seconds_max':28800,'evaluation_seconds_max':21600,
  'hard_safety_window_seconds':86400,'project_GPU120_CPU60_final_GPU8_CPU12_raw6_unchanged':True,
  'local_capacity_hard_warning_GiB':[240,200],'server_capacity_hard_warning_GiB':[192,160],'physical_free_GiB_min':20,
  'single_GPU4_7_dynamic4_2_1CPU_memory48GiB_shared_protection':True,'no_AMP_PPO_or_opponent_change':True,
  'reuse_accepted_evidence_check_latest_only':True,'no_new_Goal_chat_subagent_heartbeat':True,
  'old_stages_closed_full_data_local_server_only_no_promotion_submission':True}
 ap=R/'research/autonomy/authorizations/TR16-volume-600000-capacity-20261102.json';atomic_json(ap,authority);auth=ref(ap)
 modules=['scope','prepare','source','train','cold_recovery','archive_audit','analysis','acceptance_reuse','framework']
 translated={}
 for name in modules:
  old=R/f'ptcg_lab/tr15_{name}.py';new=R/f'ptcg_lab/tr16_{name}.py'
  text=old.read_text(encoding='utf-8-sig').replace('TR15','TR16').replace('tr15','tr16')
  text=text.replace('307037','407152').replace('407037','1007152').replace('100000','600000')
  text=text.replace('from .tr16_selfplay','from .tr15_selfplay')
  text=text.replace("'tr16_selfplay'","'tr15_selfplay'")
  if name in ('scope','acceptance_reuse'):
   lines=text.splitlines();lines=[('AUTH='+repr(auth)) if x.startswith('AUTH=') else x for x in lines];text='\n'.join(lines)+'\n'
  if name=='source':text=text.replace('continuous_parent_PPO_updates=41','continuous_parent_PPO_updates=54')
  if name=='archive_audit':
   text=text.replace("value['updates'][:41]","value['updates'][:54]").replace("last['updates'][41:]","last['updates'][54:]").replace("last['updates'][:41]","last['updates'][:54]").replace('Historical41','Historical54')
  if name=='scope':
   text=text.replace("and not config.get('TR16_native_acceptance')", "and not (config.get('parent_acceptance_only') and config.get('TR16_latest_acceptance'))")
   text=text.replace("if config.get('engineering_only') or config.get('GPU_cursor_difference_required'):","if (config.get('engineering_only') and not config.get('TR16_latest_acceptance')) or config.get('GPU_cursor_difference_required'):")
   text=text.replace("maximum=5400 if config.get('engineering_only') and kind=='gpu' and config.get('TR16_native_acceptance')", "maximum=3600 if config.get('engineering_only') and kind=='gpu' and config.get('TR16_latest_acceptance')")
  if name=='prepare':text=text.replace("maximum=5400 if config.get('TR16_native_acceptance') and config['engineering_only']", "maximum=3600 if config.get('TR16_latest_acceptance') and config['engineering_only']")
  if name=='acceptance_reuse':
   text=text.replace('from .tr16_framework import validate_report','from .tr15_framework import validate_report')
   text=text.replace("or manifest.get('parent_acceptance_only') or manifest.get('GPU_cursor_difference_required')", "or (manifest.get('parent_acceptance_only') and not manifest.get('engineering_only')) or manifest.get('GPU_cursor_difference_required')")
  if name=='framework':
   # Old native evidence remains byte-for-byte bound to its original manifest;
   # this prospective stage adds only an audited identity/endpoint dispatch.
   text=text.replace("engineering=manifest.get('TR16_native_acceptance') is True", "engineering=manifest.get('engineering_only') is True")
   text=text.replace("engineering=config.get('TR16_native_acceptance') is True", "engineering=ticket.get('TR16_framework_role')=='engineering'")
   text=text.replace("manifest['framework_v3_manifest_sha256']:\n            raise ValueError('Actual native acceptance uses different runtime')", "bound['basis_native_manifest_sha256']:\n            raise ValueError('Actual native acceptance basis changed')")
   text=text.replace("path=source/'TR16-native-selfplay-acceptance.json'", "path=source/'TR15-native-selfplay-acceptance.json'")
   # Keep accepted engine observer environment protocol and its unchanged helper.
   text=text.replace('PTCG_TR16_V3_ACTIVE','PTCG_TR15_V3_ACTIVE').replace('PTCG_TR16_JOB_DIRECTORY','PTCG_TR15_JOB_DIRECTORY')
  new.write_text(text,encoding='utf-8');translated[new.relative_to(R).as_posix()]={'basis':ref(old),'sha256':sha256(new)}
 # Same driver statements and constants except phase/module bindings and endpoint.
 original=(R/'ptcg_lab/tr15_train.py').read_text(encoding='utf-8-sig')
 expected=original.replace('TR15','TR16').replace('tr15','tr16').replace('307037','407152').replace('407037','1007152').replace('100000','600000').replace('from .tr16_selfplay','from .tr15_selfplay')
 assert (R/'ptcg_lab/tr16_train.py').read_text(encoding='utf-8')==expected
 training=read_json(R/'research/autonomy/TR15-training-frozen.json')
 training.update(hypothesis_id='TR16',target_decisions=1007152,decision_milestones=[1007152],
  primary_change='Further600000 effective unique from completeTR15, unchanged latest-frozen-self PPO.',
  success_criteria='One fixed endpoint, no intermediate strength selection; frozen independent BO3 evaluation.')
 atomic_json(R/'research/autonomy/TR16-training-frozen.json',training)
 frozen=copy.deepcopy(read_json(R/'research/autonomy/TR15_EVALUATION_FROZEN.json'))
 old=s['forward_phases']['TR15']['evaluation_runs']
 frozen.update(at=utcnow(),phase='TR16',authority=auth)
 for label,key in [('primary','primary_reference'),('development','development_reference')]:
  frozen[key]={'run_id':old[label],'rows':ref(R/'runs'/old[label]/'series.jsonl'),'config':ref(R/'runs'/old[label]/'config.json')}
 atomic_json(R/'research/autonomy/TR16_EVALUATION_FROZEN.json',frozen)
 protocol=copy.deepcopy(read_json(R/'research/autonomy/TR15_PROTOCOL.json'))
 protocol.update(at=utcnow(),phase='TR16',authority=auth,scientific_parent='TR15 v54',parent_unique=407152,parent_updates=54,
  additional_unique=600000,absolute_target=1007152,training=ref(R/'research/autonomy/TR16-training-frozen.json'),
  evaluation=ref(R/'research/autonomy/TR16_EVALUATION_FROZEN.json'),GPU_hours_max=51,CPU_hours_max=13,combined_hours_max=64,
  raw_limits={'training_run_ids':6,'evaluation_run_ids':3,'engineering_run_ids':3},
  attribution='Further training amount only relative to TR15; unchanged latest frozen self opponent schedule.',
  mandatory_native_GPU_difference_before_science=False,latest_complete_GPU_recovery_required=True,
  local_capacity_hard_warning_GiB=[240,200],server_capacity_hard_warning_GiB=[192,160],
  reuse_basis=s['forward_phases']['TR15']['acceptance_reuse']['reference'])
 for key in ['local_capacity200_160_free20','server_capacity80_64_free20_unchanged','engineering_window_reason']:protocol.pop(key,None)
 protocol['job_limits']['new_full_native_GPU_engineering_seconds']=3600
 atomic_json(R/'research/autonomy/TR16_PROTOCOL.json',protocol)
 atomic_json(R/'research/autonomy/TR16-approved-configurations.json',{'authority':auth,'configs':{}})
 atomic_json(D/'PREPARED_BINDINGS.json',{'at':utcnow(),'authority':auth,'protocol':ref(R/'research/autonomy/TR16_PROTOCOL.json'),
  'translated_modules':translated,'no_PPO_algorithm_change':True,'live_policy_state_not_activated':True})
 print(json.dumps({'prepared':True,'authority':auth,'translated_modules':len(translated)}))

if __name__=='__main__':main()
