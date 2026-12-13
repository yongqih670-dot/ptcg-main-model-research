"""Reuse immutable evidence; publish a separate forward 800-second assessment."""
from pathlib import Path
import copy,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.framework_v2_checkpoint_cadence import validate_runtime_config,assess_runtime_gap
OUT=ROOT/'research/autonomy/engineering/framework-v2-checkpoint-800-20261030'
OLD=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
def ref(p):return dict(path=p.relative_to(ROOT).as_posix(),sha256=sha256(p))
assert not (OUT/'revision-receipt.json').exists()
before=read_json(OUT/'before-manifest.json')
for name,digest in before['protected_unchanged'].items():assert sha256(ROOT/name)==digest,name
tests=read_json(OUT/'targeted-tests.json');assert tests['passed'] and tests['tests_run']==12
assert tests['runtime_source_sha256']==sha256(ROOT/'ptcg_lab/framework_v2_checkpoint_cadence.py')
s=read_json(ROOT/'research/autonomy/state.json');old_state=read_json(OUT/'before/research/autonomy/state.json')
assert s['active_job'] is None and s['active_run_id'] is None and s['status']=='stopped_by_user'
assert s['forward_phases']['TR12']['no_further_training'] and not s['engineering_scopes']['framework_efficiency_v2']['active']
for key in ('budget_used','actual_project_unique_PPO_trained_decisions','actual_project_PPO_updates'):
    assert s[key]==old_state[key],key
config=read_json(OUT/'prospective-runtime.config.json');profile=validate_runtime_config(ROOT,config)
original=read_json(OLD/'FINAL_ENGINEERING_REPORT.json');rows=[]
for case in original['cases']:
    entry=case['record'];assert sha256(ROOT/entry['path'])==entry['sha256']
    r=read_json(ROOT/entry['path'])
    assert r['full_state_exact_restore'] and r['two_cold_points_exact'] and r['all_archive_original_raw_SHA256_verified_by_receiver']
    rows.append(dict(case=r['case'],evidence=entry,maximum_observed_completed_commit_gap_seconds=r['maximum_reliable_commit_gap_seconds'],
        assessment=assess_runtime_gap(config,r['maximum_reliable_commit_gap_seconds']),
        frozen_600_result=r['measured_gap_at_most600']))
candidate=[r for r in rows if r['case'].startswith('candidate')];baseline=[r for r in rows if r['case'].startswith('baseline')]
assert len(candidate)==len(baseline)==2
assert all(r['assessment']['within_maximum_gap'] for r in candidate)
assert not any(r['assessment']['within_maximum_gap'] for r in baseline)
assessment=dict(at=utcnow(),status='supplemental_CPU_fixed_replay_acceptance_under_forward_800_seconds',
    authority=ref(OUT/'authorization.json'),original_frozen_600_report=ref(OLD/'FINAL_ENGINEERING_REPORT.json'),
    original_report_and_source_snapshots_or_failures_rewritten=False,
    effective_profile=profile,effective_policy=ref(ROOT/'research/autonomy/policy.json'),runtime_config=ref(OUT/'prospective-runtime.config.json'),
    candidate_manifest=ref(OUT/'CANDIDATE_MANIFEST.json'),runtime_component=ref(ROOT/'ptcg_lab/framework_v2_checkpoint_cadence.py'),
    packet_builder=ref(ROOT/'ptcg_lab/server_trial.py'),collector=ref(ROOT/'scripts/collect_framework_v2_performance.py'),
    targeted_tests=ref(OUT/'targeted-tests.json'),cases=rows,
    CPU_fixed_replay_restoration_and_performance_verified=True,candidate_two_observed_gaps_pass_800=True,
    baseline_two_observed_gaps_pass_800=False,original_frozen_600_assessment_retained=True,
    speed_ratio_unchanged=original['speed_ratio'],model_optimizer_and_RNG_parity_evidence_reused=True,
    actual_enabled_scope=['effective forward policy and configuration','candidate cadence scheduler primitive and exact packet override',
        'prospective runtime configuration validation','new collector assessment for explicitly bound profiles','this evidence-only supplemental assessment'],
    scheduling_integration_not_claimed=['frozen replay retains fixed BO3/checkpoint boundaries','formal training driver is not integrated'],
    formal_training_driver_integrated=False,GPU_AMP_native_stepping_accepted=False,
    future_workload_max_gap_guaranteed=False,active_jobs=0,new_jobs=0,model_checks_repeated=0,archives_refilled=0,
    TR12_resume=False,LM02_resume=False,scientific_thresholds_changed=False,
    other_timeout_transfer_no_progress_and_ticket_semantics_changed=False)
path=OUT/'SUPPLEMENTAL_ACCEPTANCE_800.json';atomic_json(path,assessment)
goal=ROOT/'research/autonomy/CURRENT_GOAL.md'
note='''\n\n## 15. 2026-10-30 新框架可靠提交间隔前向修订\n\n用户在侧对话明确指示“那就设置保存间隔为800秒就行了”，交接与原字节备份见 `engineering/framework-v2-checkpoint-800-20261030/authorization.json` 和 `before-manifest.json`。仅对今后新框架候选的最长可靠checkpoint提交间隔改为 **800秒（两次可靠提交完成之间）**。默认保留至少60秒写入/提交余量，空闲经过740秒即应触发；开始已知耗时操作前也预留其耗时与提交余量，观察到更慢提交时增加余量。不得等到800秒才开始保存，不保证未知、不可中断工作能满足期限。\n\n有效配置为 `framework-v2-checkpoint-cadence.json`，policy通过哈希引用；候选打包覆盖、运行时组件/配置校验和新评判路径已读取该配置。原v2交付、历史配置、运行票据及600秒报告均冻结保留；旧字段within_600_seconds仍按600秒真实计算。遗留非新框架驱动的600秒设置不静默变更。归档排空、批量回传、无进度诊断和票据硬时限等其他600/4800秒含义不变。\n\n补充判定见 `engineering/framework-v2-checkpoint-800-20261030/SUPPLEMENTAL_ACCEPTANCE_800.json`：复用四组完整证据，候选517.141/738.361秒均满足800秒；旧框架1567.740/1560.900秒仍不满足。CPU固定回放的恢复/性能及这两组间隔在新标准下通过，仅是既有负载的观测判定。固定回放仍按冻结BO3边界保存，正式训练驱动尚未接入此调度；GPU/AMP/native stepping未验收。当前无作业，TR12与LM02不续训，不自动启动GPU验收，不扩大科学门槛或资源/费用权限。\n'''
goal.write_bytes(goal.read_bytes()+note.encode('utf-8'))
agents=ROOT/'AGENTS.md';text=agents.read_text(encoding='utf-8')
text=text.replace('# 当前执行入口（2026-10-30 Framework v2 CPU 工程测量结束）','# 当前执行入口（2026-10-30 新框架 checkpoint 800秒前向修订）',1)
text=text.replace('最新工程边界为第14节','最新工程边界为第15节',1)
text+='\n\n当前800秒修订仅对新框架前向配置/候选cadence组件和补充判定生效，可靠完成到完成上限800秒，默认至少60秒提交余量、740秒触发。历史600秒事实不回写，其他超时/回传语义不变。当前无活动作业，正式训练驱动仍未接入，GPU/AMP/native未验收；TR12/LM02不续训，不自动启动任何验收。补充结果见 `research/autonomy/engineering/framework-v2-checkpoint-800-20261030/SUPPLEMENTAL_ACCEPTANCE_800.json`。\n'
agents.write_bytes(text.encode('utf-8'))
receipt=dict(at=utcnow(),status='forward_checkpoint_800_configuration_and_supplemental_acceptance_complete',
    authority=ref(OUT/'authorization.json'),before=ref(OUT/'before-manifest.json'),assessment=ref(path),tests=ref(OUT/'targeted-tests.json'),
    policy=ref(ROOT/'research/autonomy/policy.json'),profile=ref(ROOT/'research/autonomy/framework-v2-checkpoint-cadence.json'),
    current_goal=ref(goal),AGENTS=ref(agents),runtime_config=ref(OUT/'prospective-runtime.config.json'),candidate_manifest=ref(OUT/'CANDIDATE_MANIFEST.json'),
    active_jobs=0,new_scientific_training=False,formal_training_route_enabled=False,budget_or_attempt_counts_reset=False)
atomic_json(OUT/'revision-receipt.json',receipt)
scope=s['engineering_scopes']['framework_efficiency_v2'];scope.update(current_checkpoint_cadence=ref(ROOT/'research/autonomy/framework-v2-checkpoint-cadence.json'),
    current_interval_assessment=ref(path),current_cadence_revision=ref(OUT/'revision-receipt.json'),candidate_observed_interval_800_passed=True,
    formal_training_driver_integrated=False,formal_training_route_enabled=False)
s.update(updated_at=utcnow(),current_goal_document=ref(goal),current_goal_revision_receipt=ref(OUT/'revision-receipt.json'),
    next_action='No active job. New framework cadence maximum800/reserve60/trigger740 and supplemental CPU assessment are current; formal training/GPU/AMP/native remain unaccepted. TR12/LM02 stay stopped.')
atomic_json(ROOT/'research/autonomy/state.json',s)
l=read_json(ROOT/'research/autonomy/latest-continuation.json');l.update(at=utcnow(),next_action=s['next_action'])
l['independent_framework_v2_engineering'].update(current_interval_assessment=ref(path),current_cadence_revision=ref(OUT/'revision-receipt.json'),
    maximum_reliable_commit_gap_seconds=800,checkpoint_trigger_after_seconds=740,commit_reserve_seconds=60,
    candidate_observed_interval_800_passed=True,formal_training_driver_integrated=False,formal_training_route_enabled=False)
atomic_json(ROOT/'research/autonomy/latest-continuation.json',l)
atomic_json(ROOT/'research/autonomy/current-goal-revision.json',dict(at=utcnow(),revision='framework-v2-checkpoint-800-20261030',
    current_goal=ref(goal),receipt=ref(OUT/'revision-receipt.json'),previous_revision=ref(OUT/'before/research/autonomy/current-goal-revision.json'),
    goal_id=s['goal_id'],observed_platform_status='paused',platform_status_mutated=False,new_goal_or_controller_created=False,
    to_thread_id=s['controller_thread_id'],policy_current_sha256=sha256(ROOT/'research/autonomy/policy.json')))
print(dict(maximum_seconds=800,trigger_seconds=740,reserve_seconds=60,candidate_observed_gaps_pass=True,baseline_observed_gaps_pass=False,
    frozen_evidence_unchanged=True,tests_passed=12,new_jobs=0,formal_training_driver_integrated=False,assessment=path.relative_to(ROOT).as_posix()))
