"""Direct-user endpoint registration and CPU-only frozen evaluation admission."""
from pathlib import Path
import copy,gzip,hashlib,io,json,shutil,sys,time
import psutil,torch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
BASE=ROOT/'research/autonomy/activations/TR16-volume-600000-20261102'
DEST=BASE/'v107-endpoint-evaluation-20261104'
DEST.mkdir(exist_ok=True)
assert not (DEST/'ADMISSION_AND_MODEL_ACCEPTED.json').exists()
if not (DEST/'PREPARATION_STARTED.json').exists():
 atomic_json(DEST/'PREPARATION_STARTED.json',{'at':utcnow(),'monotonic':time.monotonic(),'pid':__import__('os').getpid()})
s=read_json(ROOT/'research/autonomy/state.json');p=s['forward_phases']['TR16'];policy=read_json(ROOT/'research/autonomy/policy.json')
validate_no_unreconciled_remote(ROOT,s)
assert s['status']=='stopped_by_user' and not s.get('active_job') and not s.get('active_run_id')
assert not (BASE/'executor.lock').exists() and p['actual_unique']==839120 and len(p['training_run_ids'])==8
assert not p['evaluation_run_ids'] and p['raw_limits']['evaluation_run_ids']==3
audit_path=ROOT/p['latest_full_state_audit']['path'];assert sha256(audit_path)==p['latest_full_state_audit']['sha256'];proof=read_json(audit_path)
assert proof['complete'] and proof['actual_unique']==839120 and proof['new_unique']==431968 and proof['new_PPO_updates']==53
assert proof['latest_point']['cursor']['version']==107 and proof['two_recovery_points_retained']
frozen_path=ROOT/p['evaluation_protocol']['path'];assert sha256(frozen_path)==p['evaluation_protocol']['sha256'];frozen=read_json(frozen_path)
assert frozen['new_endpoint_BO3_total']==2450 and frozen['bootstrap_samples']==20000
for name in ('primary_reference','development_reference'):
 for name2 in ('rows','config'):
  ref=frozen[name][name2];assert sha256(ROOT/ref['path'])==ref['sha256']
for name in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json',
 'research/autonomy/CURRENT_VOLUME.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md',
 'research/autonomy/activations/TR16-volume-600000-20261102/executor-progress.json']:
 src=ROOT/name;dst=DEST/'before-evaluation'/name;dst.parent.mkdir(parents=True,exist_ok=True)
 if not dst.exists():shutil.copyfile(src,dst)
 assert sha256(src)==sha256(dst)
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
catalog=read_json(ROOT/p['latest_archive_catalog']['path'])
assert sha256(ROOT/p['latest_archive_catalog']['path'])==p['latest_archive_catalog']['sha256']
assert catalog['all_full_raw_and_encoded_SHA256_verified']
model_ref=proof['latest_point']['model']['object']
model_row=next(x for x in catalog['objects'] if x['sha256']==model_ref['sha256'])
def original(row):
 ack=row['ack'];path=ROOT/row['archive_root']/ack['archive_relative'];assert path.resolve().is_relative_to(ROOT)
 assert sha256(path)==ack['storage']['sha256'] and path.stat().st_size==ack['storage']['bytes']
 raw=gzip.decompress(path.read_bytes());assert len(raw)==ack['bytes'] and hashlib.sha256(raw).hexdigest()==ack['sha256']
 return raw
tail_row=next(x for x in catalog['objects'] if x['sha256']==proof['latest_point']['tail']['sha256'])
tail=torch.load(io.BytesIO(original(tail_row)),map_location='cpu',weights_only=False)
snapshot=tail['league']['snapshots'][-1];assert snapshot['version']==107 and snapshot['path']=='league/learner-0107.pt'
actor_row=next(x for x in catalog['objects'] if x['sha256']==snapshot['sha256'])
assert actor_row['sha256'] in {x['sha256'] for x in proof['latest_point']['references']}
actor_bytes=original(actor_row);actor=torch.load(io.BytesIO(actor_bytes),map_location='cpu',weights_only=True)
model=torch.load(io.BytesIO(original(model_row)),map_location='cpu',weights_only=False)
assert semantic_digest(actor)==semantic_digest(model['model'])
assert not torch.cuda.is_initialized()
source=ROOT/'agents/learned/tr15-volume-100000-endpoint';target=ROOT/'agents/learned/tr16-v107-839120-endpoint';assert not target.exists()
shutil.copytree(source,target,ignore=shutil.ignore_patterns('model.pt','spec.json','__pycache__','*.pyc'))
(target/'model.pt').write_bytes(actor_bytes);assert sha256(target/'model.pt')==actor_row['sha256']
spec=read_json(source/'spec.json');spec.update(id='tr16-v107-839120-endpoint',path=target.relative_to(ROOT).as_posix(),
 model_sha256=actor_row['sha256'],training_run_id=p['latest_full_state_source'],
 training_config_sha256=sha256(ROOT/'research/autonomy/TR16-training-frozen.json'),
 checkpoint_version=107,lineage_effective_unique=839120,stage_effective_unique=431968)
atomic_json(target/'spec.json',spec)
authority_path=ROOT/'research/autonomy/authorizations/TR16-v107-endpoint-evaluation-20261104.json';assert not authority_path.exists()
atomic_json(authority_path,{'at':utcnow(),'source':'Direct primary-chat user instruction',
 'user_instruction':'以当前状态作为TR16的终点，终点登记为：TR16 v107，累计 839,120、本阶段新增 431,968，进行终点评测',
 'supersedes':'Only previous cancellation of endpoint evaluation; scientific training remains stopped',
 'final_version':107,'actual_unique':839120,'additional_unique':431968,'parent_state':p['latest_full_state_audit'],
 'endpoint_model_sha256':actor_row['sha256'],'evaluation_protocol_unchanged':p['evaluation_protocol'],
 'new_BO3':2450,'reused_parent_BO3':2400,'maximum_evaluation_raw':3,'attempts_per_raw':1,
 'maximum_net_seconds_per_evaluation_raw':21600,'no_training_no_sample_extension_no_checkpoint_selection':True,
 'all_compute_budgets_raw_caps_final_reserves_and_capacity_limits_unchanged':True,
 'no_new_Goal_chat_agent_heartbeat':True})
authority=ref(authority_path)
cpu_stage=p['CPU_hours_max']-(s['budget_used']['cpu_job_wall_hours']-p['baseline_budget_used']['cpu_job_wall_hours'])
cpu_project=policy['budget']['cpu_job_wall_hours_max']-policy['budget']['cpu_job_wall_hours_reserved_final']-s['budget_used']['cpu_job_wall_hours']
ordinary_raw=policy['budget']['executed_research_experiments_max']-6-s['budget_used']['executed_research_experiments']
assert min(cpu_stage,cpu_project)>2 and ordinary_raw>=3
workers=5;assert psutil.virtual_memory().available>=workers*2*2**30 and shutil.disk_usage(ROOT).free>=22*2**30
forecast=(2308.110+1014.594)*1.5+180+600
assert forecast/3600<min(cpu_stage,cpu_project)
admission={'at':utcnow(),'complete':True,'CPU_only':True,'workers':workers,'new_GPU_jobs':0,
 'remaining_stage_CPU_hours':cpu_stage,'remaining_project_ordinary_CPU_hours':cpu_project,
 'ordinary_research_raw_remaining':ordinary_raw,'evaluation_raw_needed':3,
 'parent_observed_primary_seconds':2308.110,'parent_observed_development_seconds':1014.594,
 'conservative_total_CPU_seconds_forecast':forecast,'first_reliability_run_then_same_frozen_inputs':True,
 'model_bytes_full_hash':actor_row['sha256'],'exact_actor_semantic_equality_to_accepted_v107_model':True,
 'complete_original_recovery_and_unchanged_environment_evidence_reused':True,
 'frozen_protocol_unchanged':p['evaluation_protocol'],'model_object':model_ref,'authority':authority}
atomic_json(DEST/'ADMISSION_AND_MODEL_ACCEPTED.json',admission)
atomic_json(DEST/'ENDPOINT_SPEC.json',spec)
endpoint={'version':107,'source_run_id':p['latest_full_state_source'],'actual_unique':839120,'new_unique':431968,
 'new_PPO_updates':53,'pending_unoptimized':4174,'next_series_id':4898,'model_spec':ref(target/'spec.json'),
 'model_sha256':actor_row['sha256'],'authority':authority,'acceptance':p['latest_full_state_audit']}
atomic_json(DEST/'REGISTERED_ENDPOINT.json',endpoint)
p.update(status='active',user_stop=False,no_further_training=True,training_stopped_by_user=True,
 no_further_experiments=False,endpoint_evaluation_only=True,endpoint_evaluation_cancelled_by_user=False,
 endpoint_evaluation_authority=authority,endpoint_evaluation_admission=ref(DEST/'ADMISSION_AND_MODEL_ACCEPTED.json'),
 registered_final_endpoint=ref(DEST/'REGISTERED_ENDPOINT.json'),
 no_additional_training_or_engineering_authorized=True,closure_complete=False,
 allowed_remaining_work='Only frozen v107 endpoint evaluation and analysis; training stays stopped',
 training_target_reached=839120,actual_target_overshoot=0,original_training_target_complete=False,
 next_segment_admission='training_cancelled_evaluation_only')
s.update(status='ready',current_phase='TR16_V107_FROZEN_ENDPOINT_EVALUATION',updated_at=utcnow(),
 next_action='CPU-only frozen2450BO3 evaluation of user-registered v107/839120/+431968, reuse2400 parent BO3, then analysis and stop. No training or engineering experiment.')
atomic_json(ROOT/'research/autonomy/state.json',s)
policy.setdefault('forward_authorizations',{})['TR16_v107_endpoint_evaluation']=authority
policy['policy_version']='2026-11-04-TR16-v107-endpoint-evaluation-only';atomic_json(ROOT/'research/autonomy/policy.json',policy)
cpath=ROOT/'research/autonomy/latest-continuation.json';c=read_json(cpath)
c.update(at=utcnow(),current_phase=s['current_phase'],TR16=p,TR16_registered_endpoint=ref(DEST/'REGISTERED_ENDPOINT.json'),
 next_action=s['next_action'],observed_active_stage='endpoint_evaluation_ready',active_run_id=None)
atomic_json(cpath,c)
volume_path=ROOT/'research/autonomy/CURRENT_VOLUME.json';v=read_json(volume_path)
v['TR16_user_final_endpoint'].update(endpoint_evaluation_authorized=authority,no_further_training_or_evaluation=False,
 no_further_training=True,endpoint_evaluation_status='authorized_frozen_protocol')
atomic_json(volume_path,v)
for path,content in [(ROOT/'research/autonomy/CURRENT_GOAL.md',
 '\n\n## 26. 2026-11-04 Direct TR16 v107 endpoint evaluation\n\nUser registers TR16 v107, lineage839120, stage+431968 as the final endpoint and explicitly requests endpoint evaluation. This supersedes section25 evaluation cancellation only. Training stays stopped;4174 pending remain unoptimized, old+600000 target historically incomplete. Run only original frozen2450BO3 endpoint evaluation (reliability50/primary1600/development800) versus reused2400 TR15 parent BO3, original seeds/opponents/seats/weights/20000-bootstrap/+0.05 and CI-lower>0 gates unchanged. CPU-only,3evalraw maximum,1attempt each,6h net each, original stage/project budgets and final reserves unchanged. Reuse full recovery/native/environment hashes; export only exact accepted v107 actor. No engineering raw, new Goal/chat/agent/heartbeat, training, final pool, promotion, submission or full-data upload. Authority: authorizations/TR16-v107-endpoint-evaluation-20261104.json. Registered endpoint and admission: activations/TR16-volume-600000-20261102/v107-endpoint-evaluation-20261104/.\n'),
 (ROOT/'AGENTS.md','\n2026-11-04 latest direct instruction: CURRENT_GOAL section26 authorizes only frozen CPU endpoint evaluation of TR16 v107/839120/+431968. Training remains stopped. Original2450BO3/3evalraw/oneattempt/budgets/reserves apply; reuse full prior evidence, no new engineering or controller chats.\n')]:
 with path.open('a',encoding='utf-8') as f:f.write(content)
print(json.dumps({'endpoint_registered':endpoint,'admission':ref(DEST/'ADMISSION_AND_MODEL_ACCEPTED.json'),
 'new_evaluation_BO3':2450,'training_stays_stopped':True},ensure_ascii=False))
