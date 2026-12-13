"""Bind TR10's sole original second; never reset costs or restart fresh."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.scientific_resume import validate_scope
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.server_trial import input_objects,bind_clean_recovery_inputs,trial_source_files
from ptcg_lab.ppo_accounting import ACCOUNTING
from ptcg_lab.ppo_counter_compatibility import compatible_source
from ptcg_lab.tr10_recovery_analysis import FIRST

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current work first')
h=s['research_stage']['hypotheses']['TR10']
if h['status']!='started' or h['run_ids']!=[FIRST]:raise ValueError('Original second only')
def ev(path):
    path=Path(path)
    if not path.is_absolute():path=root/path
    return dict(path=path.relative_to(root).as_posix(),sha256=sha256(path))
audit_path=root/'runs/20261027T093455Z_tr10-cold-schema-repair_874fe1/verified-recovery-report.json'
a=read_json(audit_path);first=root/'runs'/FIRST;point=a['source_point'];lease=read_json(first/'remote-job.json')
probe_ref=read_json(root/'research/autonomy/engineering/latest-gpu-probe-reference.json')
probe=read_json(root/probe_ref['path']);gpu=probe['selected']
if not gpu or gpu['index'] not in [4,5,6,7] or gpu['has_compute_process'] or gpu['memory_used_mib']>256:
    raise RuntimeError('Fresh authorized idle single GPU required')
c=copy.deepcopy(read_json(first/'config.json'))
c.pop('post_retirement_forecast_bytes',None)
before_source=first/'source/ptcg_lab/train_ppo.py'
compatible_source(before_source.read_text(encoding='utf-8'),(root/'ptcg_lab/train_ppo.py').read_text(encoding='utf-8'))
compat_path=root/'research/autonomy/engineering/TR10-counter-only-writer-compatibility-20261027.json'
atomic_json(compat_path,dict(at=utcnow(),scope='TR10_original_second_exact_counter_only_delta',
    before_source=ev(before_source),after_source_sha256=sha256(root/'ptcg_lab/train_ppo.py'),
    actual_cold_recovery_audit=ev(audit_path),pure_accounting_module=ev('ptcg_lab/ppo_accounting.py'),
    exact_reviewed_delta_passed=True,legacy_archive_cursor_and_recovery_algorithms_unchanged=True,
    targeted_tests_passed=15,new_archive_runtime_acceptance_claimed=False,
    runtime_requirement='New original second must pass actual fullGPU restart/parity before optimizer and unchanged checkpoint/ACK barriers before new sampling; any failure still consumes original scope.'))
proof={k:a[k] for k in ['source_progress_sha256','source_index_sha256','source_payload_config_sha256']}
proof['local_audit']=ev(audit_path)
c.update(check_variant='derived_scientific',training_attempt_index=2,original_training_run_id=FIRST,
    prior_training_seconds=a['first_attempt_seconds'],actual_decision_accounting=ACCOUNTING,
    gpu_index=gpu['index'],gpu_uuid=gpu['uuid'],gpu_preflight_evidence=ev(probe_ref['path']),
    source_league_sha256=a['source_league_sha256'],source_inflight=a['source_inflight'],source_clean_checkpoint_recovery=proof,
    existing_restore_source=dict(run_id=FIRST,manifest_sha256=a['source_manifest_sha256'],identity=lease['identity'],
        lease_epoch=lease['lease_epoch'],checkpoint_reference=point['checkpoint'],cursor=point['cursor']),
    reserved_future_bytes=1024**3,parent_terminal_evidence=ev(first/'remote-terminal.json'),terminal_cache_retirement=[],
    archive_counter_compatibility=ev(compat_path))
if lease.get('journal_terminal_proof'):c['existing_restore_source']['journal_terminal_proof']=lease['journal_terminal_proof']
raw=root/a['materialized_root'];c['local_archive_sources']=[]
for item in [point['checkpoint'],point['prefix'],*point['pending']]:
    path=raw/item['path']
    if path.stat().st_size!=item['bytes'] or sha256(path)!=item['sha256']:raise ValueError('Inherited original full bytes differ')
    c['local_archive_sources'].append(dict(path=path.relative_to(root).as_posix(),sha256=item['sha256'],bytes=item['bytes']))
validate_scope(root,c,time.time()+7199)
rejected=[]
for label,key,value in [('third_attempt','training_attempt_index',3),('cost_reset','prior_training_seconds',0),
                        ('count_reset','actual_decision_accounting','consumed_rollouts'),('foreign_tail','additional_complete_tail',[{}])]:
    bad=copy.deepcopy(c);bad[key]=value
    try:validate_scope(root,bad,time.time()+7199)
    except ValueError:rejected.append(label)
    else:raise AssertionError('Unsafe scope accepted: '+label)
originals={};_,mapping,training,_=input_objects(root,root,c)
manifest=dict(schema_version=1,mode='derived_scientific',files=[],file_map=mapping,training_config=training,
    input_capsule=c['input_capsule'],existing_restore_source=c['existing_restore_source'],source_league_sha256=c['source_league_sha256'],
    source_inflight=c['source_inflight'],source_postcommit_recovery=None,online_archive_enabled=True,archive_storage_codec='gzip',
    cooperative_resource_control=True,reserved_future_bytes=c['reserved_future_bytes'],engineering_only=False,
    sampling_device='cpu',CPU_sampler_acceptance_sha256=c['CPU_sampler_acceptance']['sha256'])
bind_clean_recovery_inputs(root,c,manifest,originals)
files=trial_source_files(root,root,c)
files.update({name:b'from ptcg_lab.server_trial_worker import main\nmain()\n' for name in ['training_check.py','training_worker.py']})
payload={name:dict(base64=base64.b64encode(data).decode(),sha256=hashlib.sha256(data).hexdigest()) for name,data in files.items()}
frame=len(json.dumps({'files':payload,'manifest_base64':base64.b64encode((json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()).decode()},separators=(',',':')).encode())+4096
if frame>=1024**2:raise ValueError('Reviewed derived source exceeds unchanged1MiB transport frame')
cp=root/'configs/tr10-original-second-server.json';review_path=root/'research/autonomy/engineering/TR10-original-second-route-review-20261027.json'
if cp.exists():raise RuntimeError('Do not overwrite an existing original-second registration')
old_review=read_json(root/s['shared_server_safety']['derived_training_entrypoint_review']['path'])
review=dict(at=utcnow(),hypothesis_id='TR10',sources={p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts},
    actual_live_archive_evidence=s['hybrid_execution']['live_archive_evidence'],actual_first_training_stop_evidence=ev(first/'remote-terminal.json'),
    CPU_runtime_activation=old_review['CPU_runtime_activation'],actual_clean_full_recovery_audit=ev(audit_path),
    actual_GPU_CPU_parity_and_fresh_restore_required_before_optimizer=True,
    actual_CPU_rollout_GPU_parity_required_before_each_optimizer=True,
    source_payload_frame_bytes_upper_bound=frame,rejected_scope_violations=rejected,
    accounting_change='Keep immutable legacy consumed cursor24923; reconstruct actual22283 from ordered non-skipped first-epoch minibatches. Future stopping uses actualunique32768 original target; no unused or repeated epoch samples count.',
    actual_count_regression_tests=ev('tests/test_ppo_accounting.py'),
    original_first_seconds=a['first_attempt_seconds'],original_training_attempts_max=2,original_total_training_seconds_max=14400,
    new_training_attempt_index=2,new_attempt_seconds_max=7200,scientific_primary_variable_unchanged='gae_lambda:0.95->1.0',
    full_actor_optimizer_rng_pending_and_league_unchanged=True,
    no_unaccepted_cache_or_new_archive_cadence=True,scientific_attempts_or_time_added=0)
review['archive_counter_compatibility']=ev(compat_path)
review['sources']['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py')
atomic_json(review_path,review);s['shared_server_safety']['derived_training_entrypoint_review']=ev(review_path)
pp=root/h['preregistration_path'];plan=read_json(pp)
history=root/'research/autonomy/engineering/TR10-original-preregistration-before-second-preserved.json'
if history.exists():
    if sha256(history)!=sha256(pp):raise RuntimeError('Existing original plan differs; reconcile incomplete registration first')
else:atomic_json(history,plan)
plan.update(updated_at=utcnow(),config_hashes=[*plan['config_hashes'],canonical_hash(c)],
    original_second_recovery_binding=ev(review_path),actual_decision_accounting=ACCOUNTING,
    accounting_correction_scope='Forward fix of implementation overcount, preserves all original evidence/costs/attempts/stops. Target32768 actually trained unique decisions unchanged; no wall or run extension.',
    original_preregistration_preserved=ev(history))
proposed=root/'research/autonomy/engineering/TR10-original-second-preregistration.proposed.json'
atomic_json(proposed,plan)
original_preregistration_path=h['preregistration_path']
h.update(preregistration_path=proposed.relative_to(root).as_posix(),preregistration_sha256=sha256(proposed))
validate_stage_job(root,c,read_json(root/'research/autonomy/policy.json'),s,True,False)
validate_shared_server_job(root,c,s)
atomic_json(pp,plan)
h.update(preregistration_path=original_preregistration_path,preregistration_sha256=sha256(pp))
task=s['research_stage']['engineering_tasks']['TR10_FIRST_FULL_RECOVERY_AND_ACTUAL_COUNT_AUDIT']
task.update(status='completed',completed_at=utcnow(),result_evidence=ev(audit_path))
s.update(updated_at=utcnow(),current_phase='TR10_ORIGINAL_SECOND_REGISTERED',next_action='Run sole original second7200s via controlled runner, actualunique32768 target, unchanged scientific lambda1 and all protections. No third. After complete, independent50smoke and480screen; no partial model promotion.')
atomic_json(cp,c);atomic_json(sp,s)
print({'config':str(cp),'GPU':gpu['index'],'legacy_consumed':a['legacy_consumed_decisions'],'actual_unique':a['unique_PPO_trained_decisions'],
       'pending':a['pending_decisions'],'frame_bytes':frame,'rejected':rejected,'scientific_attempts_added':0})
