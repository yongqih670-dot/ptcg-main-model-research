"""Preregister a genuinely distinct value-gradient experiment from full H002."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job,validate_activation
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.server_trial import fresh_manifest

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp);policy=read_json(root/'research/autonomy/policy.json')
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state);validate_activation(root,policy,state)
if 'TR05' in state['research_stage']['hypotheses']:raise RuntimeError('TR05 already registered; resume authoritative state')
if state['research_stage']['hypotheses']['TR04']['status']!='invalid':raise RuntimeError('TR04 must remain invalid and exhausted')
proposal_path=root/'research/proposals/transformer_rl_v3/TR05_VALUE_GRADIENT.proposed.json';proposal=read_json(proposal_path)
reference_path=root/proposal['matched_parameter_reference']['path'];reference=read_json(reference_path);training=proposal['training_template']
if sha256(reference_path)!=proposal['matched_parameter_reference']['sha256']:raise ValueError('Original matched TR02 configuration changed')
comparable=copy.deepcopy(training);original=copy.deepcopy(reference);flag=comparable['ppo'].pop('critic_updates_shared_trunk',None)
for value in [comparable,original]:
    for key in ['hypothesis_id','primary_change','success_criteria']:value.pop(key,None)
if comparable!=original or flag is not False:raise ValueError('Only the single preregistered training variable may change')
if state['budget_used']['new_workspace_artifacts_gib']+3.5>60:raise RuntimeError('Planned1.5GiB regular growth plus2GiB final storage margin unavailable')
probe_ref=read_json(root/'research/autonomy/engineering/latest-gpu-probe-reference.json');probe=read_json(root/probe_ref['path']);selected=probe.get('selected')
if not selected:raise RuntimeError('No authorized idle card at preflight; no new research reservation made')
base=read_json(root/'configs/tr04-cuda-existing-restore.json')
config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file']}
plans=[]
for source_id,archive_id in [
    ('20261025T153713Z_tr04-server-continuation_e45e90','20261025T162703Z_tr04-failure-archive_c35193'),
    ('20261025T115020Z_server-gpu-short_932332','20261025T123822Z_server-archive-lossless_4a08f6')]:
    source=root/'runs'/source_id;archive=root/'runs'/archive_id;metrics=read_json(archive/'metrics.json')
    if not metrics.get('complete') or metrics['source_run_id']!=source_id or not metrics.get('all_files_hash_verified_and_fsynced_locally'):raise ValueError('Complete local cache archive missing')
    lease=read_json(source/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})
    rows=[]
    for row in read_json(archive/'file-receipts.json'):
        relative=row['path']
        if not (relative=='checkpoint.pt' or relative.startswith(('rollouts/','league/','checkpoint-commits/objects/')) and relative.endswith('.pt')):continue
        path=archive/'archive'/relative
        if path.stat().st_size!=row['bytes'] or sha256(path)!=row['sha256']:raise ValueError('Durable original cache archive changed')
        rows.append({k:row[k] for k in ['path','bytes','sha256','file_identity']})
    plans.append({'source':{'run_id':source_id,'manifest_sha256':sha256(source/'remote-training-manifest.json'),
        'identity':lease['identity'],'lease_epoch':lease['lease_epoch']},'objects':rows,
        'durable_local_archive':{'run_id':archive_id,'receipts_sha256':sha256(archive/'file-receipts.json'),'metrics_sha256':sha256(archive/'metrics.json')}})
capsule=read_json(root/'runs/20261025T130741Z_tr04-restore-capsule_601229/restore-capsule.json')
component=next(r for r in capsule['components'] if r['path']=='checkpoint.pt');packed=next(r for r in capsule['files'] if r['sha256']==component['packed_sha256'])
if sha256(root/packed['local_path'])!=packed['sha256']:raise ValueError('Exact local original checkpoint transport differs')
plans.append({'source':base['existing_restore_source'],'objects':[{'path':'stage/'+packed['sha256']+'.blob',
    'bytes':packed['bytes'],'sha256':packed['sha256']}],'durable_local_archive':{'path':packed['local_path'],'sha256':packed['sha256']},
    'scientific_published_checkpoints_and31_history_weights_remain':True})
training_path=root/'configs/training/tr05_ppo.json';atomic_json(training_path,training)
config.update(job_kind='remote_train_ppo',check_variant='fresh_scientific',hypothesis_id='TR05',workers=1,
    maximum_attempts=1,training_attempt_index=1,hypothesis_max_training_attempts=2,training_wall_seconds=7200,
    engineering_only=False,model_selection_forbidden=False,training_config_template=training_path.relative_to(root).as_posix(),
    training_config_template_sha256=sha256(training_path),matched_reference_path=reference_path.relative_to(root).as_posix(),
    matched_reference_sha256=sha256(reference_path),
    audit_config_template='runs/20261023T140527Z_tr00-official-ipc-audit_72edcf/config.json',
    protected_actor_source_manifest_path='runs/20261023T144339Z_tr02-ppo-lr1e5_9a0e14/source-manifest.json',
    protected_actor_source_manifest_sha256=sha256(root/'runs/20261023T144339Z_tr02-ppo-lr1e5_9a0e14/source-manifest.json'),
    input_capsule={'manifest_sha256':'9f2fbadfd2e098043bbdb0368b6ad4bee325e144761433726a858f6a5a9443ee'},
    gpu_index=selected['index'],gpu_uuid=selected['uuid'],authorized_gpu_indices=[4,5,6,7],
    gpu_selection_at_start='one_idle_authorized_card_priority_6_7_4_5_then_fixed_for_attempt',
    terminal_cache_retirement=plans,post_retirement_forecast_bytes=896*2**20,
    primary_change=training['primary_change'],success_criteria=training['success_criteria'],
    gpu_preflight_evidence={'path':probe_ref['path'],'sha256':sha256(root/probe_ref['path'])})
actual_base=read_json(root/'configs/tr04-server-compact-restore-connect-repair.json')
config['input_capsule']['run_id']=actual_base['input_capsule_run_id']
config['audit_config_template_sha256']=sha256(root/config['audit_config_template'])
manifest=fresh_manifest(root,root,config)
files={p.relative_to(root).as_posix():p.read_bytes() for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
files.update({name:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for name in ['training_check.py','training_worker.py']})
payload={name:{'base64':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest()} for name,data in files.items()}
raw=(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
frame_bytes=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode(raw).decode()},separators=(',',':')).encode())+2048
if frame_bytes>=1024**2:raise RuntimeError('Reviewed SSH frame too large before any research run is reserved')
template_plan=read_json(root/state['research_stage']['hypotheses']['TR02']['preregistration_path'])
template=read_json(root/template_plan['evaluation_template_path'])
if sha256(root/template_plan['evaluation_template_path'])!=template_plan['evaluation_template_sha256']:raise ValueError('Frozen development template changed')
template.update(hypothesis_id='TR05',policy_seed=230503,primary_change=training['primary_change'],success_criteria=training['success_criteria'])
template_path=root/'research/autonomy/preregistrations/TR05-screen-template.json';atomic_json(template_path,template)
def evidence(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
sources={p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
sources['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py');sources['ptcg_lab/public_cg/metadata.json']=sha256(root/'ptcg_lab/public_cg/metadata.json')
review={'at':utcnow(),'sources':sources,'actual_live_archive_evidence':state['hybrid_execution']['live_archive_evidence'],
    'actual_gradient_diagnostic_evidence':evidence(root/'research/autonomy/engineering/post-tr04-gradient-result-20261026.json'),
    'local_targeted_tests_passed':97,'local_test_log':evidence(root/'research/autonomy/engineering/TR05-route-tests-20261026.log'),
    'role':'TR05_original_fullH002_fresh_single_variable_PPO',
    'GPU_pool_authorized_at_start_then_fixed':True,'source_payload_frame_bytes_upper_bound':frame_bytes,
    'resource_profile':'CPU2/RAM4GiB/swap0/ownIO4MiB/s/singleauthorizedidleGPU/project10GiB/free20GiB',
    'early_runtime_pause_and_fresh_GPU_restart_required_before_optimizer_steps':True,
    'terminal_replica_bytes_to_retire':sum(r['bytes'] for plan in plans for r in plan['objects'])}
rp=root/'research/autonomy/engineering/TR05-fresh-training-route-20261026.json';atomic_json(rp,review)
state['shared_server_safety']['fresh_training_entrypoint_review']=evidence(rp)
cp=root/'configs/tr05-fresh-server.json';atomic_json(cp,config)
plan={'at':utcnow(),'hypothesis_id':'TR05','research':True,'final':False,'diagnostic':False,'max_raw_runs':5,
    'allowed_job_kinds':['remote_train_ppo','evaluation'],'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
    'hypothesis':proposal['hypothesis'],'single_primary_change':proposal['single_primary_variable'],
    'parent_run':state['release_anchor_run_id'],'parent_model_sha256':training['parent_model_sha256'],
    'target_decisions':32768,'training_attempts_max':2,'training_wall_seconds_max':14400,'training_attempt_seconds_max':7200,
    'hypothesis_compute_hours_max':8,'first_raw_training_run_attempts_max':1,
    'continuation_rule':'At most one separately bound derived continuation if first attempt is incomplete; preserve full state and subtract all previous time/attempts. Never repeat fresh initializer or restart TR04.',
    'evaluation_template_path':template_path.relative_to(root).as_posix(),'evaluation_template_sha256':sha256(template_path),
    'config_binding_amendments':'After complete training bind only frozen artifact paths/hashes; conditional independent800BO3 confirmation only when predeclared240BO3 screen CI lower>0. No posthoc extension.',
    'planned_jobs':['one7200s first serverPPO attempt; optional original2ndwithinremaining14400s','50BO3 reliability engineering smoke','240BO3 fixed independent screen','conditional800BO3 independent confirmation'],
    'promotion':'Only unchanged independent confirmation and all existing final gates; training and diagnostic gradients cannot promote',
    'local_storage_plan_gib':{'current':state['budget_used']['new_workspace_artifacts_gib'],'regular_growth_forecast':1.5,'soft_final_margin':2.0,'hard_max':60},
    'motivation':evidence(root/'research/autonomy/engineering/post-tr04-gradient-result-20261026.json'),
    'proposal':evidence(proposal_path),'shared_pause_and_exact_fresh_bootstrap_before_first_optimizer_step':True,
    'TR04_remains_invalid_with_zero_attempts':True,'release_anchor_and_final_pool_unchanged':True,
    'causal_limits':'Two diagnostic BO3 do not prove interference or strength. Compare fresh candidate against frozen anchor on independent completeBO3; WindowsTR02 versus LinuxTR05 system differences are recorded, not claimed paired causal equivalence.'}
pr=root/'research/autonomy/preregistrations/TR05.json';atomic_json(pr,plan)
state['research_stage']['hypotheses']['TR05']={'status':'registered','run_ids':[],'diagnostic':False,
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,policy,state,True,False);validate_shared_server_job(root,config,state)
state.update(updated_at=utcnow(),current_phase='TR05_FRESH_SERVER_REGISTERED',
    next_action='Run registered TR05 first7200s scientific job: retire only verified terminal replicas, early real cooperative pause, fresh fullH002 GPU process restart/RNG equality, then32768decisions with value-head-only critic gradient and unchanged matchedTR02 settings. Collect full gzip archive and independently evaluate; no TR04 restart.')
atomic_json(sp,state)
c=read_json(root/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=state['current_phase'],
    TR05_registered=True,TR05_config=cp.relative_to(root).as_posix(),next_action=state['next_action'],
    budget_used_snapshot=state['budget_used'],active_run_id=None,active_exec_session_id=None,
    future_gpu_selection='Within allowed4-7 only, select idle at actual start then hold sameUUID through both fresh processes; no in-attempt card switch.',
    old_TR04_attempts_exhausted=True,cooperative_pause_runtime_verified=False)
atomic_json(root/'research/autonomy/latest-continuation.json',c)
note='> 2026-10-26：TR04 已因未完成采样目标且两次 attempt 耗尽记为 invalid，保留全部费用与证据，不得重启。TR05 是从原完整 H002 开始的独立单变量32768决策实验，状态见 state；不是TR04续跑。新作业采用协作式暂停，禁止用整组cgroup冻结代替；原科学源两份断点与完整历史对手保留。\n\n'
ap=root/'AGENTS.md';ap.write_text(note+ap.read_text(encoding='utf-8'),encoding='utf-8')
print({'config':str(cp),'wall_seconds_max':7200,'hypothesis':'TR05','target_decisions':32768,
    'cached_replicas_bytes':review['terminal_replica_bytes_to_retire'],'SSH_frame_upper_bound':frame_bytes,
    'GPU_selection':'one idle authorized4-7,thenfixed','TR04_restarted':False})
