"""Recorded hybrid activation after actual environment, restore and archive proofs."""
import argparse
import copy
from pathlib import Path
import shutil
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.stage_control import validate_activation,activation_protected_hashes

parser=argparse.ArgumentParser();parser.add_argument('--archive-run',required=True);args=parser.parse_args()
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';pp=root/'research/autonomy/policy.json'
state=read_json(sp);policy=read_json(pp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state);validate_activation(root,policy,state)
if state.get('hybrid_execution',{}).get('full_hybrid_route_activated'):raise RuntimeError('Full route already activated; resume it')
run=root/'runs'/args.archive_run
if run.parent!=root/'runs':raise ValueError('Archive run escaped')
metrics=read_json(run/'metrics.json');controller=read_json(run/'archive-controller-audit.json');server=read_json(run/'remote-results/archive-live-audit.json')
validate_no_unreconciled_remote(root,{'remote_job':read_json(run/'remote-job.json')})
if not metrics.get('complete') or not metrics.get('actual_live_archive_passed') or metrics['archive_live_audit']!=server:
    raise RuntimeError('Actual completed live archive evidence missing')
if not controller.get('passed') or not server.get('passed') or server['wait_seconds']<15 or server['backpressure_samples']<1:
    raise RuntimeError('Actual clock-based backpressure and fault acceptance missing')
if not server['server_quota_admission_refused'] or not server['source_files_untouched']:raise RuntimeError('Capacity/source protection failed')
for key in ['latest_point_protected','previous_point_protected']:
    if any(row['evicted'] for row in server[key]):raise RuntimeError('Referenced object evicted')
acks=sorted((run/'online-archive'/run.name/'acks').glob('*.json'))
if len(acks)!=4:raise RuntimeError('Expected real trajectory,summary,full checkpoint,prefix receipts')
for path in acks:verify_archive(run/'online-archive',read_json(path))
hybrid=state['hybrid_execution']
if not hybrid.get('compact_restore_verified_on_linux') or not hybrid.get('original_TR04_CUDA_rng_application_verified'):
    raise RuntimeError('Original CPU/CUDA restore proof missing')
for spec in [hybrid['remote_environment_evidence'],hybrid['compact_linux_restore_evidence'],hybrid['original_TR04_CUDA_restore_evidence']]:
    if sha256(root/spec['path'])!=spec['sha256']:raise RuntimeError('Accepted prerequisite evidence changed')
protected=activation_protected_hashes(root,state['research_stage']['activation_receipt'])
for relative in ['research/opponents/release_anchor.json','research/opponents/final_holdout_v2.json','research/autonomy/CYCLE_REPORT_2026-10-23.md']:
    if sha256(root/relative)!=protected[relative]:raise RuntimeError('Protected historical/final asset changed')
folder=root/'research/autonomy/activations/full-hybrid-20261025';folder.mkdir(exist_ok=False)
shutil.copy2(sp,folder/'state.before.json');shutil.copy2(pp,folder/'policy.before.json')
tests=['tests.test_hybrid_continue','tests.test_archive_live_check','tests.test_archive_compressed','tests.test_archive_outbox','tests.test_archive_state','tests.test_archive_protocol','tests.test_checkpoint_refs','tests.test_training_checkpoint','tests.test_server_trial','tests.test_shared_server_safety','tests.test_systemd_job','tests.test_restore_capsule','tests.test_stage_control','tests.test_supervisor']
result=subprocess.run([sys.executable,'-B','-m','unittest',*tests,'-q'],cwd=root,capture_output=True,text=True)
(folder/'boundary-tests.log').write_text(result.stdout+result.stderr,encoding='utf-8')
if result.returncode:raise RuntimeError('Hybrid boundary regression failed; no route activation')
def evidence(path):
    path=Path(path);return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
archive={'at':utcnow(),'classification':'actual_live_archive_faults_and_two_point_retention_passed',
    'run_id':run.name,'metrics':evidence(run/'metrics.json'),'controller':controller,'server':server,
    'all_four_local_gzip_receipts_reconstructed_to_exact_raw_bytes':True,
    'prior_failed_archive_scopes_and_costs_preserved':True,
    'physical_disconnect_evidence_reused':'Earlier actual SSH observation losses, hard service timeout/identity stop proof, and fresh-process original full checkpoint recovery. New fault injection is explicitly ACK withholding/loss, not a claimed physical disconnect.',
    'scientific_strength_or_promotion_evidence':False}
ap=root/'research/autonomy/engineering/live-archive-acceptance-20261025.json';atomic_json(ap,archive)
parent=state['research_stage']['activation_receipt'];old_policy_sha=sha256(pp)
receipt={'status':'preparing','at':utcnow(),'cycle_id':state['research_stage']['cycle_id'],
    'parent_activation_receipt':parent,'parent_activation_receipt_sha256':sha256(root/parent),
    'previous_policy_sha256':old_policy_sha,'before_state_sha256':sha256(sp),
    'archive_acceptance':evidence(ap),'boundary_tests':evidence(folder/'boundary-tests.log'),
    'scope':'Existing user-authorized server PPO/local independent evaluation+archive+deployment+submission routing. Original TR04 remaining second attempt<=3600s; all numerical/scientific/final gates and old stops preserved.',
    'no_new_goal_heartbeat_controller_chat_or_subagent':True}
atomic_json(folder/'receipt.json',receipt)
before=copy.deepcopy(state)
policy['policy_version']='2026-10-25-v3-hybrid-active';policy['execution']['hybrid']['status']='active'
state['execution_target']['status']='active'
hybrid.update(full_hybrid_route_activated=True,actual_live_archive_acceptance=True,
    live_archive_evidence=evidence(ap),full_activation_receipt=(folder/'receipt.json').relative_to(root).as_posix())
state['research_stage']['activation_receipt']=(folder/'receipt.json').relative_to(root).as_posix()
state['research_stage']['events'].append({'at':utcnow(),'event':'actual_hybrid_route_activated','archive_run_id':run.name,
    'old_budget_run_attempt_stop_counters_preserved':True})
state.update(updated_at=utcnow(),current_phase='HYBRID_ACTIVE_TR04_CONTINUATION_PENDING',
    next_action='Read-only recheck authorized GPU and capacity; preregister original TR04 derived second scientific attempt<=3600s, retaining original full checkpoint,5430tail and31history; local independent evaluation after complete archive.')
for key in ['budget_used','consecutive_valid_runs_without_promotion','champion_run_id','release_anchor_run_id','blocker']:
    if state[key]!=before[key]:raise RuntimeError('Activation changed protected ledger field '+key)
atomic_json(pp,policy);atomic_json(sp,state)
receipt.update(status='complete',completed_at=utcnow(),policy_sha256=sha256(pp),activated_state_sha256=sha256(sp),
    numeric_budgets_scientific_gates_original_attempt_and_old_counters_preserved=True)
atomic_json(folder/'receipt.json',receipt)
validate_activation(root,policy,state)
print({'hybrid_route':'active','archive_run':run.name,'receipt':str(folder/'receipt.json'),'TR04_remaining_second_attempt_seconds_max':3600,'champion_unchanged':True})
