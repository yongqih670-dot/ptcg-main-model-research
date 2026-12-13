"""Activate the user's clarified wait accounting after actual kernel acceptance."""
import ast,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.active_clock import AUTH,SPEC
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
start=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s)
rid='20261028T115249Z_tr12-active-clock-CPU-acceptance_18dbb6';run=ROOT/'runs'/rid
m=read_json(run/'metrics.json');a=read_json(run/'attempts.json')
assert len(a)==1 and a[0]['status']=='completed' and a[0]['seconds']<=1800
assert m['complete'] and m['actual_notify_extension_and_expiry_passed'] and m['no_GPU_or_model_execution']
assert m['optimizer_steps_executed']==m['new_scientific_samples']==0
tested=read_json(ROOT/m['sources']['path'])
for name in ('active_clock','training_control','systemd_job','resource_journal','server_trial_worker','server_trial_agent'):
    path=f'ptcg_lab/{name}.py';assert sha256(ROOT/path)==tested[path]
gpu=ROOT/'runs/20261028T110225Z_tr12-full-tail-GPU-acceptance_f85b47'
gpu_sources=read_json(gpu/'source-manifest.json')
unchanged=['train_ppo','rl_core','rl_sampling','rl_collector','rl_resume','rl_league','scientific_resume',
    'training_checkpoint','checkpoint_refs','tensor_io','volume_tail']
for name in unchanged:
    path=f'ptcg_lab/{name}.py';assert sha256(ROOT/path)==gpu_sources.get(path,gpu_sources.get(path.replace('/','\\'))),path
def prepare_ast(path):
    tree=ast.parse(path.read_text(encoding='utf-8'))
    return ast.dump(next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='prepare'),include_attributes=False)
assert prepare_ast(ROOT/'ptcg_lab/volume_extension.py')==prepare_ast(gpu/'source/ptcg_lab/volume_extension.py')
assert sha256(ROOT/AUTH['path'])==AUTH['sha256']
ref=lambda p:{'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
folder=ROOT/'research/autonomy/activations/TR12-wait-exemption-20261028';folder.mkdir()
backups={}
for relative in ('AGENTS.md','research/autonomy/CURRENT_GOAL.md','research/autonomy/policy.json',
                 'research/autonomy/state.json','research/autonomy/latest-continuation.json'):
    path=ROOT/relative;backup=folder/(relative.replace('/','__')+'.original')
    backup.write_bytes(path.read_bytes());backups[relative]=ref(backup)
section='''\n\n## 12. 2026-10-28 共享资源等待豁免（用户明确确认）\n\n用户明确要求“等待时间不用计入时间上限”，并确认“单作业时限和累计 GPU/CPU 预算都不计入等待”。本条覆盖第11节对应的计时口径；授权原文见 `research/autonomy/authorizations/TR12-shared-wait-exemption-20261028.json`。只扣除身份绑定且实测的共享资源阻塞等待。准备、恢复、采样、优化、归档、评测、工程测试和无法核实的时间仍计入额度。原始墙钟耗时、等待证据、净执行耗时同时保留。原已关闭raw、票据、attempt和费用不回写；当前零更新验收的150.307972秒等待通过单列收据扣除，原attempt原样保留。\n\n新TR12训练raw仍最多8小时净执行、评测6小时、工程验收1800秒；累计84GPU/12CPU/96小时及项目/最终保护预算数值不变。共享等待不消耗上述额度。新票据另设固定24小时安全窗口以约束失控或断联；这不是额外执行预算，窗口内只有已核实等待能够补时。窗口到期须核验终态和完整恢复状态，不能据此扩充raw、attempt或重置净执行计数。既有已签绝对deadline不改。\n\n等待补时通过本项目自有服务的有限通知和身份绑定等待计数执行，禁止冻结进程时钟、影响其他用户或关闭硬保护。计时证据失效即停止扩展并保守计费。CPU采样等实际工作不因同卡有其他进程而豁免。GPU4–7继续共享保护，无独占预留。已通过独立CPU短作业验证补时与最终硬终止；当前模型完整GPU恢复证据复用，模型/优化器/训练设置不变。下一段带低开销阶段计时，段末先核验终态、完整ACK、两恢复点和真实耗时，再决定一个有证据支持的工程优化。唯一控制器和不新建Goal/聊天/子代理/heartbeat的边界保持。\n'''
for relative in ('AGENTS.md','research/autonomy/CURRENT_GOAL.md'):
    path=ROOT/relative;text=path.read_text(encoding='utf-8')
    assert '## 12. 2026-10-28 共享资源等待豁免' not in text
    path.write_text(text.replace('最新边界为第11节','最新边界为第12节')+section,encoding='utf-8')
policy=read_json(ROOT/'research/autonomy/policy.json')
policy['policy_version']='2026-10-28-v4-TR12-shared-wait-exempt'
policy['forward_authorizations']['TR12_shared_wait']=AUTH
policy['shared_resource_wait_exemption']={'authority':AUTH,'spec':SPEC,
    'legacy_budget_field_names_retained':True,'basis':'gross original wall evidence minus separately verified shared wait',
    'no_retroactive_change_to_closed_previous_raws':True,'all_numeric_execution_budgets_unchanged':True}
atomic_json(ROOT/'research/autonomy/policy.json',policy)
s['forward_phases']['TR12']['active_clock_authorization']=AUTH
s['forward_phases']['TR12'].pop('pending_wait_clock_authorization',None)
s['shared_server_safety']['TR12_active_clock_actual_acceptance']=ref(run/'metrics.json')
s['research_stage']['engineering_tasks']['TR12_ACTIVE_CLOCK_ACCEPTANCE_001'].update(
    status='completed',completed_at=utcnow(),result_evidence=ref(run/'metrics.json'))
s['current_goal_document']=ref(ROOT/'research/autonomy/CURRENT_GOAL.md')
receipt={'at':utcnow(),'authority':AUTH,'backups':backups,'actual_CPU_runtime_acceptance':ref(run/'metrics.json'),
    'actual_GPU_full_state_acceptance':ref(gpu/'metrics.json'),'GPU_model_numeric_source_files_unchanged':unchanged,
    'full_state_prepare_function_AST_unchanged':True,'new_policy':ref(ROOT/'research/autonomy/policy.json'),
    'current_goal':ref(ROOT/'research/autonomy/CURRENT_GOAL.md'),'route_review_and_exact_frame_still_required':True}
atomic_json(folder/'receipt.json',receipt)
s.update(updated_at=utcnow(),current_phase='TR12_WAIT_CLOCK_ACCEPTED_ROUTE_REVIEW_PENDING',
    next_action='Prepare timed segment002, repeat bounded route checks and exact frame admission, then start under the activated wait-exempt clock.')
s['current_goal_revision_receipt']=ref(folder/'receipt.json')
elapsed=time.monotonic()-start;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_WAIT_EXEMPTION_ACTIVATION',
    'budget_hypothesis_id':'TR12','CPU_seconds':elapsed,'evidence':ref(folder/'receipt.json')})
atomic_json(sp,s)
cp=ROOT/'research/autonomy/latest-continuation.json';c=read_json(cp)
c.update(at=utcnow(),current_phase=s['current_phase'],budget_snapshot=s['budget_used'],next_action=s['next_action'],
    TR12_wait_clock_runtime_activation_pending=False,TR12_wait_clock_activation=ref(folder/'receipt.json'),
    TR12_next_segment_route_review_pending=True)
atomic_json(cp,c)
print({'activated':True,'receipt':ref(folder/'receipt.json'),'numeric_GPU_proof_reused':True})
