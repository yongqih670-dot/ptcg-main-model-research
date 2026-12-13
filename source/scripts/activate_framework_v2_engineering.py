"""Activate only the controller's bound CPU engineering scope, preserving TR12."""
from pathlib import Path
import copy,hashlib,importlib.util,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
V2=ROOT/'research/framework_optimization/v2';OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
state=read_json(ROOT/'research/autonomy/state.json');policy=read_json(ROOT/'research/autonomy/policy.json')
assert state['status']=='stopped_by_user' and state['active_job'] is None and state['active_run_id'] is None
assert state['controller_thread_id']=='00000000-0000-0000-0000-eae5e339ca7f'
assert state['forward_phases']['TR12']['no_further_training'] and not state.get('current_user_pause')
assert not (ROOT/'research/autonomy/job.lock').exists() and not (ROOT/'research/autonomy/STOP').exists()
local=read_json(OUT/'local-review.json');probe=read_json(OUT/'server-read-only-probe.json')
tests=read_json(OUT/'derived-route-tests.json');manifest=read_json(OUT/'CANDIDATE_MANIFEST.json')
assert tests['targeted_tests_passed']==8 and tests['exact_packet_import_passed'] and tests['margin_bytes']>0
assert not probe['active_own_services'] and probe['capacity_ok']
assert probe['current_private_CPU_runtime']['visible_GPU_count']==0
for name,expected in local['protected_originals'].items():assert sha256(ROOT/name)==expected,name
original=read_json(V2/'baseline/manifest.json')
for name in manifest['integration_targets']:
    if name in original['baseline']:assert sha256(ROOT/name)==original['baseline'][name]['sha256'],name
    else:assert not (ROOT/name).exists(),name
for name,digest in manifest['source_files'].items():assert sha256(ROOT/name)==digest,name
backup=OUT/'before-activation';backup.mkdir(exist_ok=False)
names=list(local['protected_originals'])+['research/autonomy/current-goal-revision.json']
names+=list(manifest['integration_targets'])
before={}
for name in dict.fromkeys(names):
    p=ROOT/name
    if p.exists():
        dst=backup/name;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(p.read_bytes())
        before[name]={'path':dst.relative_to(ROOT).as_posix(),'sha256':sha256(p),'bytes':p.stat().st_size}
    else:before[name]={'previously_absent':True}
authority={'at':utcnow(),'scope':'framework v2 server CPU engineering acceptance and same-input performance comparison',
    'received_via':'Codex app delegation from 00000000-0000-0000-0000-0e2354c9a868',
    'reported_human_instruction':'请指挥主线程执行',
    'original_side_conversation_human_message_independently_read':False,
    'current_handoff_is_new_and_not_the_withdrawn_prior_assignment':True,
    'administrative_time_and_count_caps_for_this_registered_engineering_scope':'record_and_alert_only',
    'first_measurement_window_seconds':2400,'TR12_resume':False,'LM02_resume':False,
    'new_scientific_training':False,'GPU_AMP_native_parallel_acceptance':False,
    'sole_controller':state['controller_thread_id'],'new_paid_resources':False,
    'other_user_or_shared_environment_changes':False,'new_Goal_chat_agent_or_automation':False}
atomic_json(OUT/'authorization.json',authority)
old_env=read_json(ROOT/state['shared_server_safety']['journal_io_entrypoint_review']['path'])['actual_environment_evidence']
assert sha256(ROOT/old_env['path'])==old_env['sha256']
accepted=read_json(ROOT/old_env['path'])
assert accepted['complete'] and accepted['remote_environment_installed_and_cpu_smoke_verified']
atomic_json(OUT/'current-environment-evidence.json',{'at':utcnow(),'complete':True,
    'remote_environment_installed_and_cpu_smoke_verified':True,'unchanged_environment_acceptance_reused':old_env,
    'current_private_CPU_runtime':probe['current_private_CPU_runtime'],'current_read_only_probe':ref(OUT/'server-read-only-probe.json')})
for name,digest in manifest['integration_targets'].items():
    data=(OUT/'route'/name).read_bytes();assert hashlib.sha256(data).hexdigest()==digest
    target=ROOT/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    assert sha256(target)==digest
section='''\n\n## 14. 2026-10-29 Framework v2 独立 CPU 工程验收\n\n本次新交接仅授权唯一控制器执行 framework v2 的服务器恢复差异验收和通过后的同输入工程性能对照。此前撤回的 LM02 工程协调不是本次授权；TR12 不续训，LM02 保留已结束的独立结果，不启动科学训练、强度评测或提交。\n\n首项为完整 v11 父状态（104 pending、12 league 快照、16 原始引用）的三次零更新提交、两个恢复点及独立 CPU 冷进程逐字段恢复。GPU 隐藏，最多 3 CPU/32 GiB 且服从实时原份额，初始 I/O 4 MiB/s。新票据 2400 秒是本次有限工程载荷的安全窗口，按 warm/cold 本地实测、真实工作集扫描和归档估算，不是旧票据延长。该登记工程范围的历史累计时长/raw/attempt 数值用于统计提醒，不作为行政硬停；所有历史次数、失败和费用原义不变，同故障重试须有诊断与缓解证据。\n\n用户停止、身份/租约未知、完整性、真实容量与共享资源保护继续有效。路径、单卡范围、CPU/内存、付费边界及全部科学门槛不扩大。原始数据、两恢复点和完整 ACK 保留，完整数据 GitHub 上传继续禁止。GPU/AMP/native 并行以及正式训练驱动仍未验收，不能把本地提速写成服务器结果。\n\n实际工程登记与哈希绑定收据见 `engineering/framework-v2-server-20261029/activation-receipt.json`。只有该收据绑定的工程票据可进入新分支；不恢复原 paused Goal，不创建其他聊天、子代理或定时任务。\n'''
goal=ROOT/'research/autonomy/CURRENT_GOAL.md';goal.write_bytes(goal.read_bytes()+section.encode('utf-8'))
agents=ROOT/'AGENTS.md';old=agents.read_text(encoding='utf-8');tail=old[old.index('\n## 11.'):]
agents.write_bytes(('''# 当前执行入口（2026-10-29 Framework v2 独立工程验收）\n\n完整当前目标为 `research/autonomy/CURRENT_GOAL.md`，最新工程边界为第14节。TR12 按第13节继续停止，LM02 保留独立已结束结果。本次只执行已登记 framework v2 CPU 零更新恢复差异验收及通过后的同输入工程对照；不授权科学训练。先读有效 policy/state/latest-continuation、真实工程交付和哈希绑定收据。原字节保存在 `research/autonomy/engineering/framework-v2-server-20261029/before-activation/`。\n'''+tail).encode('utf-8'))
policy['policy_version']='2026-10-29-v5-framework-v2-independent-CPU-engineering'
policy.setdefault('forward_engineering_scopes',{})['framework_efficiency_v2']={
    'receipt_path':(OUT/'activation-receipt.json').relative_to(ROOT).as_posix(),'CPU_only':True,
    'administrative_limits':'record_and_alert_only_with_bound_finite_engineering_workload',
    'TR12_resume':False,'new_scientific_training':False,'science_and_paid_resource_caps_unchanged':True}
atomic_json(ROOT/'research/autonomy/policy.json',policy)
config=read_json(OUT/'checkpoint-config.json');spec=config['framework_v2_acceptance']
receipt={'at':utcnow(),'status':'independent_CPU_engineering_scope_activated_not_hardware_accepted',
    'engineering_only':True,'TR12_resume':False,'LM02_resume':False,'new_scientific_training':False,
    'candidate_manifest_sha256':sha256(OUT/'CANDIDATE_MANIFEST.json'),
    'original_delivery_manifest':ref(V2/'reports/CANDIDATE_MANIFEST.json'),
    'workload_sha256':hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
    'engineering_window_seconds':2400,'actual_environment_evidence':ref(OUT/'current-environment-evidence.json'),
    'authority':ref(OUT/'authorization.json'),'local_review':ref(OUT/'local-review.json'),
    'route_tests':ref(OUT/'derived-route-tests.json'),'before':before,
    'installed_sources':manifest['integration_targets'],'controller_route_diff':ref(OUT/'controller-route.diff'),
    'window_reason':'Local full-reference warm601.672s and cold482.297s are separate;2400s leaves room for actual full-project scans,4MiB pacing,staging and archival. No old deadline changed.',
    'current_policy':ref(ROOT/'research/autonomy/policy.json'),'current_goal':ref(goal),'current_AGENTS':ref(agents),
    'formal_scientific_training_route_v2_enabled':False,'server_acceptance_passed':False}
atomic_json(OUT/'activation-receipt.json',receipt)
previous_revision=before['research/autonomy/current-goal-revision.json']
revision={'at':utcnow(),'revision':'framework-v2-independent-CPU-engineering-20261029',
    'current_goal':ref(goal),'receipt':ref(OUT/'activation-receipt.json'),'previous_revision':previous_revision,
    'goal_id':state['goal_id'],'observed_platform_status':'paused','platform_status_mutated':False,
    'new_goal_or_controller_created':False,'to_thread_id':state['controller_thread_id'],
    'policy_current_sha256':sha256(ROOT/'research/autonomy/policy.json')}
atomic_json(ROOT/'research/autonomy/current-goal-revision.json',revision)
state.setdefault('engineering_scopes',{})['framework_efficiency_v2']={
    'active':True,'user_stop':False,'completed':False,'receipt_path':ref(OUT/'activation-receipt.json')['path'],
    'receipt_sha256':sha256(OUT/'activation-receipt.json'),'run_ids':[],
    'TR12_resume':False,'new_scientific_training':False,'formal_training_route_enabled':False}
state['current_goal_document']=ref(goal);state['current_goal_revision_receipt']=ref(OUT/'activation-receipt.json')
state['updated_at']=utcnow();state['next_action']='Execute only registered framework v2 CPU engineering acceptance; TR12 and LM02 remain ended.'
atomic_json(ROOT/'research/autonomy/state.json',state)
latest=read_json(ROOT/'research/autonomy/latest-continuation.json')
latest.update(at=utcnow(),previous_TR12_next_action=latest['next_action'],next_action=state['next_action'],
    independent_framework_v2_engineering={'status':'registered_not_started','receipt':ref(OUT/'activation-receipt.json'),
        'config':ref(OUT/'checkpoint-config.json'),'TR12_resume':False,'LM02_resume':False})
atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
from ptcg_lab.framework_v2_scope import admit
assert admit(ROOT,config,state)
from ptcg_lab.shared_server_safety import validate_shared_server_job
validate_shared_server_job(ROOT,config,state)
print(json.dumps({'scope_registered':True,'real_admission_passed':True,'six_installed_sources_bound':True,
    'TR12_status':state['status'],'TR12_phase':state['current_phase'],'window_seconds':2400,
    'original_delivery_and_scientific_results_unchanged':True}))
