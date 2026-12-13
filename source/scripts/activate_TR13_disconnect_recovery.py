"""Activate only the diagnosed lifetime/restore guard difference, retaining all limits."""
from pathlib import Path
from datetime import datetime,timezone
import ast
import copy
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr13_acceptance_reuse import scientific_sources,envelope,validate_local
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030';dest=D/'disconnect-recovery'
sp=ROOT/'research/autonomy/state.json';state=read_json(sp);phase=state['forward_phases']['TR13']
assert not state.get('active_job') and not state.get('active_run_id')
assert len(phase['training_run_ids'])==3 and len(phase['engineering_run_ids'])==8
assert phase['raw_limits']=={'training_run_ids':4,'evaluation_run_ids':3,'engineering_run_ids':9}
validate_no_unreconciled_remote(ROOT,state)
assert not (D/'executor.lock').exists()
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
for p in list((ROOT/'ptcg_lab').rglob('*.py'))+[ROOT/'scripts/execute_TR13.py',ROOT/'scripts/TR13_detached_executor.py']:
    ast.parse(p.read_text(encoding='utf-8-sig'))
exec(compile((ROOT/'scripts/test_TR13_cooperative_shutdown.py').read_bytes(),str(ROOT/'scripts/test_TR13_cooperative_shutdown.py'),'exec'),{'__file__':str(ROOT/'scripts/test_TR13_cooperative_shutdown.py'),'__name__':'targeted_test'})
proof=read_json(dest/'FULL_v20_CPU_AND_TAIL_ACCEPTED.json')
assert proof['actual_unique']==148296 and proof['latest_pending_decisions']==4146 and proof['latest_point']['generation']==15
assert read_json(dest/'signal-shutdown-proof.json')['complete']
assert read_json(dest/'detached-probe.json')['complete']
basis=phase['acceptance_reuse'];sources=scientific_sources(ROOT)
changed=sorted(n for n in sources if sources[n]!=basis['document']['scientific_sources'][n])
assert changed==['ptcg_lab/tr13_train.py']
authorization=dest/'DIRECT_RESUME_AUTHORIZATION.json'
assert not authorization.exists()
atomic_json(authorization,{'at':utcnow(),'source':'direct current user message','user_text':'TR13 \u5df2\u4e2d\u65ad\uff0c\u8bf7\u68c0\u67e5\u539f\u56e0\u5e76\u6062\u590d\u8bad\u7ec3',
    'scope':'Resume existing TR13 only from latest complete positive state; no TR12/LM02 restart, new Goal, new scientific hypothesis or expanded numeric budgets.'})
checks=dest/'TARGETED_TESTS_ACCEPTED.json'
atomic_json(checks,{'at':utcnow(),'complete':True,'scientific_core_call_AST_unchanged':True,'Python_syntax_all_project_modules_passed':True,
    'signal_group_proof':ref(dest/'signal-shutdown-proof.json'),'private_environment_finite_detached_probe':ref(dest/'detached-probe.json'),
    'exact_latest_GPU_check_still_mandatory_before_any_collection_or_optimization':True,
    'modified_files':{n:sha256(ROOT/n) for n in ['ptcg_lab/tr13_train.py','ptcg_lab/cooperative_shutdown.py','ptcg_lab/server_trial_worker.py','ptcg_lab/tr13_source.py','ptcg_lab/server_trial.py','ptcg_lab/tr13_scope.py','scripts/execute_TR13.py','scripts/TR13_detached_executor.py']}})
runtime=dict(basis['document'].get('collector_runtime_sources',{}));runtime['ptcg_lab/cooperative_shutdown.py']=sha256(ROOT/'ptcg_lab/cooperative_shutdown.py')
registration=dest/'CONTROLLER_RECOVERY_DIFFERENCE.json'
atomic_json(registration,{'at':utcnow(),'basis_certificate':basis['reference'],'direct_authorization':ref(authorization),
    'allowed_core_changes':changed,'new_scientific_sources':sources,'new_runtime_sources':runtime,
    'CPU_full_latest_and_complete_tail':ref(dest/'FULL_v20_CPU_AND_TAIL_ACCEPTED.json'),'targeted_tests':ref(checks),
    'scientific_PPO_opponents_precision_settings_unchanged':True,'service_stop_limit_seconds_unchanged':45,
    'remaining_inline_check':'Exact version20 model/optimizer/all RNG on CUDA, then exact4146 complete-tail decisions/CPU sampler/league/cursor924 before science.'})
doc=copy.deepcopy(basis['document']);doc.update(at=utcnow(),previous_certificate=basis['reference'],
    targeted_difference=ref(registration),scientific_sources=sources,collector_runtime_sources=runtime)
doc['accepted_evidence'].update(latest_v20_CPU_and_complete_tail=ref(dest/'FULL_v20_CPU_AND_TAIL_ACCEPTED.json'),controller_lifetime_targeted_tests=ref(checks))
cert=dest/'SEGMENT_ACCEPTANCE_REUSE_v3.json';atomic_json(cert,doc);scope=envelope(doc,ref(cert));validate_local(ROOT,scope)
audit_id='20261030T140003Z_tr13-disconnect-latest-archive-recovery_3a1d61';source=proof['source_run_id']
phase.update(acceptance_reuse=scope,latest_full_state_source=source,latest_full_state_audit=ref(dest/'FULL_v20_CPU_AND_TAIL_ACCEPTED.json'),
    latest_archive_catalog=ref(ROOT/'runs'/audit_id/'verified-archive-catalog.json'),actual_unique=148296,actual_additional_unique=41361,
    latest_pending_decisions=4146,continuation_complete_tail=ref(dest/'complete-postcheckpoint-tail.json'),require_exact_restored_GPU_state=True,
    disconnect_recovery=ref(registration),latest_direct_resume=ref(authorization))
phase.setdefault('accepted_sources',[]).append({'run_id':source,'audit_run_id':audit_id,'proof':phase['latest_full_state_audit']})
phase['recovery_required_from_positive_updates'].update(status='verified',CPU_and_tail_proof=phase['latest_full_state_audit'],fresh_GPU_restore_guard_mandatory=True)
state.update(updated_at=utcnow(),status='recovering',current_phase='TR13_latest_v20_resume_prepared')
# Conservatively book actual preparation wall since reconciliation, excluding its already booked controlled CPU work.
start=datetime.fromisoformat(read_json(dest/'reconciliation.json')['at'])
gross=(datetime.now(timezone.utc)-start).total_seconds()
already=sum(x['seconds'] for x in read_json(ROOT/'runs'/audit_id/'attempts.json'))
already+=read_json(dest/'COMPLETE_TAIL_ACCEPTED.json')['actual_postflight_CPU_seconds']+read_json(dest/'signal-shutdown-proof.json')['actual_CPU_postflight_wall_seconds']
overhead=max(0,gross-already)
charge=dest/'PREPARATION_CPU_ACCOUNTING.json';atomic_json(charge,{'at':utcnow(),'actual_reconciliation_to_activation_wall_seconds':gross,
    'already_booked_CPU_seconds_excluded':already,'preparation_CPU_seconds_charged':overhead,
    'historical120second_support_ledger_not_charged_again':True,'method':'conservative controller wall including review/preparation; no shared-wait exemption'})
state['budget_used']['cpu_job_wall_hours']+=overhead/3600;phase['disconnect_preparation_CPU_charge']=ref(charge)
policy_path=ROOT/'research/autonomy/policy.json';policy=read_json(policy_path)
policy.setdefault('forward_authorizations',{})['TR13_explicit_interrupted_resume']=ref(authorization)
atomic_json(policy_path,policy)
goal=ROOT/'research/autonomy/CURRENT_GOAL.md'
with goal.open('a',encoding='utf-8') as f:
    f.write('\n\n## 20. 2026-10-30 TR13 interrupted-controller recovery\n\nLatest direct user instruction explicitly resumes existing TR13. It supersedes stale engineering-only entry snapshots for this TR13 recovery only; TR12 and LM02 remain stopped. Verified latest source is version20/generation15, actual unique148296, stage increment41361. Preserve25 complete postcheckpoint BO3 /4146 unoptimized decisions and interrupted923; next series924. A mandatory inline exact CUDA model/optimizer/all-RNG restore and inherited-tail/cursor check precedes science. Reuse prior format/native/first-CUDA evidence. Only cooperative owned termination and independently launched finite controller change; PPO/opponents/precision/absolute206935 endpoint/2450BO3 protocol remain fixed. Existing45second service stop bound,4 training/3 evaluation/9 engineering raw limits,24GPU/8CPU/32combined hours, project/final reserves and capacity-sharing rules remain. Old failures, charges, source bytes and two recovery points are retained. Receipts: activations/TR13-volume-100000-20261030/disconnect-recovery/. No new Goal, chat, subagent or recurring task.\n')
atomic_json(sp,state)
continuation=read_json(ROOT/'research/autonomy/latest-continuation.json');continuation.update(at=utcnow(),active_run_id=None,
    current_phase=state['current_phase'],budget_snapshot=state['budget_used'],TR13=phase,
    next_action='Launch only remaining TR13 training raw004 from accepted v20/generation15 plus complete4146 tail; inline exact GPU guard before science; stop206935 then frozen2450BO3. No old-parent restart.')
continuation.pop('pending_CPU_support_aggregate',None)
continuation.update(latest_live_training_progress={'version':20,'actual_unique':148296,'stage_additional_unique':41361,'proof':phase['latest_full_state_audit']},
    segment_acceptance_reuse={'status':'accepted_and_active','certificate':scope['reference'],'latest_recovery_only':True,'two_recovery_points_retained':True})
atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
old=D/'executor-source-manifest.json';backup=dest/'executor-source-manifest.before-recovery.json'
assert not backup.exists();backup.write_bytes(old.read_bytes())
files=sorted((ROOT/'ptcg_lab').rglob('*.py'))+[ROOT/'scripts/run_experiment.py',ROOT/'scripts/execute_TR13.py',ROOT/'scripts/TR13_detached_executor.py']
atomic_json(old,{'at':utcnow(),'purpose':'Frozen finite existing TR13 latest-v20 recovery and endpoint evaluation','files':{p.relative_to(ROOT).as_posix():sha256(p) for p in files}})
from scripts.execute_TR13 import make_training,register_config
from ptcg_lab.tr13_scope import validate_shared
config=make_training(4,proof)
# Validate a temporary registration entry, without creating or charging a raw.
import hashlib,json
config.update(project_path=str(ROOT),forward_phase='TR13',TR13_authorization=phase['authority'],workers=1,maximum_attempts=1)
rp=ROOT/'research/autonomy/TR13-approved-configurations.json';registry=read_json(rp)
digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
registry['configs'][digest]={'path':ref(registration)['path'],'role':'research','registered_at':utcnow(),'dry_validation_only':True};atomic_json(rp,registry)
validate_shared(ROOT,config,state)
print({'activated':True,'actual_unique':148296,'pending_preserved':4146,'next_series':924,'remaining_training_raw':1,'preparation_CPU_seconds':overhead})
