"""Apply direct user cancellation; preserve original runs, data and budgets."""
from pathlib import Path
import copy,json,shutil,sys
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
BASE=ROOT/'research/autonomy/activations/TR16-volume-600000-20261102'
DEST=BASE/'cadence-recovery-20261104'
state_path=ROOT/'research/autonomy/state.json';s=read_json(state_path);p=s['forward_phases']['TR16']
assert s.get('active_job') is None and s.get('active_run_id') is None
assert not (ROOT/'research/autonomy/job.lock').exists() and not (BASE/'executor.lock').exists()
launch=read_json(BASE/'confirmed-revision-20261103/dependency-repair/FINITE_EXECUTOR_LAUNCHED.json')
try:
 proc=psutil.Process(launch['process']['pid'])
 assert abs(proc.create_time()-launch['process']['created'])>1 or not proc.is_running()
except psutil.NoSuchProcess:pass
assert p['actual_unique']==839120 and len(p['training_run_ids'])==8
audit_path=ROOT/p['latest_full_state_audit']['path'];assert sha256(audit_path)==p['latest_full_state_audit']['sha256']
audit=read_json(audit_path)
assert audit['complete'] and audit['all_full_original_hashes_verified'] and audit['two_recovery_points_retained']
assert audit['actual_unique']==839120 and audit['latest_point']['cursor']['version']==107
assert audit['latest_pending_decisions']==4174 and audit['within_800_seconds']
source='20261103T214510Z_tr16-s007_11b9d8';failed='20261104T053354Z_tr16-s008_3c5203'
assert p['latest_full_state_source']==source
attempt=read_json(ROOT/'runs'/failed/'attempts.json');assert len(attempt)==1 and attempt[0]['status']=='failed'
terminal=read_json(ROOT/'runs'/failed/'remote-terminal.json')
assert terminal['service_properties']['ActiveState']=='failed' and not terminal['service_properties']['ControlGroup']
assert terminal['service_properties']['InvocationID']==terminal['identity']['invocation_id']
authority_path=ROOT/'research/autonomy/authorizations/TR16-stop-current-endpoint-20261104.json'
assert not authority_path.exists()
backup=DEST/'before-user-stop';backup.mkdir()
names=['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json',
 'research/autonomy/CURRENT_GOAL.md','AGENTS.md',
 'research/autonomy/activations/TR16-volume-600000-20261102/executor-progress.json']
originals=[]
for name in names:
 src=ROOT/name;dst=backup/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
 assert sha256(src)==sha256(dst)
 originals.append({'source':name,'backup':dst.relative_to(ROOT).as_posix(),'sha256':sha256(dst)})
authority={'at':utcnow(),'source':'Direct primary-chat user instruction',
 'user_instruction':'查清失败原因后，第八段实验还未开始的话就在目前进度停止，无需进行后续实验，以当前状态作为终点。',
 'condition_met':'raw008 restored v107 but failed before new BO3 sampling and before any PPO update',
 'scientific_training_stopped':True,'further_training_and_endpoint_evaluation_cancelled':True,
 'allowed_remaining_work':'Read-only failure diagnosis, accounting and evidence sealing only',
 'final_source_run_id':source,'version':107,'actual_unique':839120,'additional_TR16_unique':431968,
 'original_authorized_endpoint':1007152,'original_target_not_reached':True,
 'pending4174_retained_unoptimized':True,'no_model_strength_claim_without_new_evaluation':True,
 'all_original_runs_attempts_raw_counts_and_costs_preserved':True,
 'all_local_server_data_and_two_recovery_points_retained':True,
 'original_Goal_stays_paused':True,'no_new_Goal_chat_agent_heartbeat':True}
atomic_json(authority_path,authority)
ref={'path':authority_path.relative_to(ROOT).as_posix(),'sha256':sha256(authority_path)}
p.update(status='stopped_by_user',user_stop=ref,no_further_training=True,no_further_experiments=True,
 training_stopped_by_user=True,training_stop_authority=ref,original_training_target_complete=False,
 user_final_endpoint={'source_run_id':source,'version':107,'actual_unique':839120,'new_unique':431968,
  'pending_unoptimized':4174,'next_series_id':4898,'acceptance':p['latest_full_state_audit']},
 endpoint_evaluation_cancelled_by_user=True,automatic_training_retry_forbidden=True,
 next_segment_admission='cancelled_by_direct_user_stop')
s.update(status='stopped_by_user',current_phase='TR16_USER_FINAL_ENDPOINT_V107',updated_at=utcnow(),
 active_run_id=None,active_job=None,
 next_action='Seal raw008 failure cause and final v107/839120 evidence. No further training, engineering experiment or endpoint evaluation; retain local/server recovery data.')
atomic_json(state_path,s)
policy_path=ROOT/'research/autonomy/policy.json';policy=read_json(policy_path)
policy.setdefault('forward_authorizations',{})['TR16_user_final_endpoint_stop']=ref
policy['policy_version']='2026-11-04-TR16-user-final-endpoint-stop';atomic_json(policy_path,policy)
cpath=ROOT/'research/autonomy/latest-continuation.json';c=read_json(cpath)
c.update(at=utcnow(),current_phase=s['current_phase'],active_run_id=None,active_job_identity=None,
 active_exec_session_id=None,active_cost_not_finalized=False,TR16=p,budget_snapshot=s['budget_used'],
 observed_active_stage='stopped_by_user',TR16_training_stopped_by_user=True,TR16_stop_authority=ref,
 next_action=s['next_action'])
c['remote_job']=terminal;c['latest_live_training_progress']={'status':'historical_only_not_live','active_run_id':None,
 'final_source_run_id':source,'version':107,'unique_PPO_trained_decisions':839120,'pending_decisions':4174,'next_series_id':4898}
atomic_json(cpath,c)
atomic_json(BASE/'executor-progress.json',{'at':utcnow(),'stage':'stopped_by_user','active_run_id':None,
 'controller_running':False,'stop_authority':ref,'final_source_run_id':source,'actual_unique':839120,
 'next_segment_cancelled':True,'endpoint_evaluation_cancelled':True})
for path,text in [(ROOT/'research/autonomy/CURRENT_GOAL.md',
 '\n\n## 25. 2026-11-04 Direct user final endpoint stop\n\nDirect primary-chat instruction: 查清失败原因后，第八段实验还未开始的话就在目前进度停止，无需进行后续实验，以当前状态作为终点。 Raw008 failed during restored-parent startup, zero new BO3/zero PPO updates; condition met. Stop TR16 at the fully accepted raw007 v107/839120 (+431968, 53 full PPO updates), pending4174 retained unoptimized, cursor4898. Original target1007152 remains historically incomplete. No raw009..011, retry, new engineering experiment or fixed endpoint evaluation. Only read-only failure diagnosis/accounting/evidence sealing remains. Preserve every failure, fee, attempt, raw count, full local/server data and two recovery points; no publication, promotion or submission. Original Goal remains paused. Authority: authorizations/TR16-stop-current-endpoint-20261104.json. This supersedes all previous TR16 continuation instructions.\n'),
 (ROOT/'AGENTS.md','\n2026-11-04 latest direct user stop: CURRENT_GOAL section25 closes TR16 at accepted raw007 v107/839120. Raw008 startup failed before new science. No further training/engineering/evaluation; only read-only failure diagnosis and evidence/accounting sealing. Preserve local/server full data, original fees and paused Goal. Authority: research/autonomy/authorizations/TR16-stop-current-endpoint-20261104.json.\n')]:
 with path.open('a',encoding='utf-8') as f:f.write(text)
receipt=DEST/'USER_STOP_ACTIVATED.json';atomic_json(receipt,{'at':utcnow(),'complete':True,'authority':ref,
 'originals':originals,'final_acceptance':p['latest_full_state_audit'],'budgets_and_counts_preserved':s['budget_used'],
 'no_active_job_or_controller':True,'production_sources_unchanged':True})
print(json.dumps({'stopped':True,'final_unique':839120,'version':107,'no_further_experiments':True,
 'authority':ref,'receipt_sha256':sha256(receipt)},ensure_ascii=False))
