"""One-time document consolidation. No job, policy or platform Goal mutation."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, sha256, utcnow

REV = Path(__file__).resolve().parent
before = json.loads((REV / 'before.json').read_text(encoding='utf-8'))
if (REV / 'receipt.json').exists():
    raise SystemExit('Already consolidated; do not replay this document transition.')

for row in before['replaced_documents_and_state_snapshots']:
    if row['path'] != 'research/autonomy/CURRENT_GOAL.md':
        assert sha256(ROOT / row['path']) == row['sha256'], row['path']
for name, expected in before['unchanged_files'].items():
    assert sha256(ROOT / name) == expected, name

for name in ['GOAL_HYBRID.md', 'GOAL_SERVER.md']:
    p = ROOT / 'research/proposals/transformer_rl_v3' / name
    dest = REV / ('historical-' + name)
    dest.write_bytes(p.read_bytes())
    before['replaced_documents_and_state_snapshots'].append({
        'path': p.relative_to(ROOT).as_posix(),
        'snapshot': dest.relative_to(ROOT).as_posix(), 'sha256': sha256(dest)})
atomic_json(REV / 'before.json', before)

old_agents = (REV / '0-AGENTS.md').read_text(encoding='utf-8-sig')
base = old_agents[old_agents.index('# PTCG 项目执行约定'):]
prefix = '''# 当前执行入口（2026-10-27 整合版）

完整当前目标唯一正文为 `research/autonomy/CURRENT_GOAL.md`，已整篇替换旧目标。
先读该文件、有效 `research/autonomy/policy.json`、`state.json`、`latest-continuation.json` 及相关真实报告；数值/预算以有效 policy 和原作业冻结契约为准，进度以实际证据及 state 为准。

- 当前分工：服务器高吞吐 Transformer 自博弈与 blind PPO；本地控制、独立评测、完整归档、部署和 Kaggle 提交。规模目标为至少10,000,000个唯一实际PPO训练决策，不能称为千万场对局或用规模替代实力证明。
- HDD2迁移已实际验收并激活。唯一当前可写服务器根 `/srv/storage2/project_user/ptcg-hybrid-v3`；旧HDD1项目副本保全只读。总50GiB含旧副本，40GiB预警，写入盘至少20GiB空闲；本地原60GiB上限不变。
- GPU4–7获准且启动时空闲的一张，优先6/7；按实时每GPU资源份额，当前默认2逻辑CPU/32GiB、上限4逻辑CPU/62GiB。全部采样子进程受同一总配额，禁止影响他人作业。
- 所有服务器写入/安装/缓存/清理须在核验所有权和真实路径的专属目录内。禁止sudo、重启、修改系统或共享/base环境、非本实验文件操作、批量杀进程；停止仅限身份核验通过的本实验作业。
- 原累计40raw/60GPU小时/60CPU小时、最终6raw/8GPU小时/12CPU小时预留、12假设/30新增raw及4有效未晋级后最多2诊断均保留。所有旧费用/失败/attempt/停止决定不重置。
- TR04–TR08已关闭invalid且无剩余attempt；TR09首次已终止，原第二次尚未启动，不能fresh重开或热改原科学契约。每次启动前重新核对state和作业身份，不把本文快照当实时状态。
- 完整恢复和迁移已通过不代表未来批量回传路由已验收；600秒/1GiB回传及8/12GiB待归档阈值仍须对应训练链路实际验收。旧TR09契约不静默放宽。
- 普通修复和已授权参数/下一轮实验无需重复确认；工程有界重试须按完整目标第7节及具体runner路由登记，不追溯恢复旧attempt。完整actor、信息隔离、条件动作、CPU/GPU一致性、独立评测、release_anchor和最终池保护不降低。
- 同一聊天、同一控制器、一个重任务；不开新聊天、子代理、第二Goal或默认heartbeat。平台原Goal仍blocked，当前工具不能编辑正文/恢复active；不得标记未完成Goal成功以另建替代。

新旧边界见完整目标第10节。原AGENTS逐条时间线已原字节保存于 `research/autonomy/goal-revisions/consolidated-20261027/0-AGENTS.md`，不再作为当前执行指令叠加。旧方案、proposed文件、旧结果和按TR编号的早期预算草案供追溯，不覆盖现行目标/授权。迁移收据 `research/autonomy/activations/hdd2-full-migration-20261027/receipt.json` 和历史账本不改写；不要为更新目标重跑历史迁移/报告生成脚本。

'''
(ROOT / 'AGENTS.md').write_text(prefix + base, encoding='utf-8')

plan = '''# HDD2 当前执行索引

2026-10-27：当前完整目标统一维护在 [CURRENT_GOAL.md](../../autonomy/CURRENT_GOAL.md)。本索引不再复制第二份目标正文或叠加旧准备阶段条款。

1. 迁移已验收并激活；依据 [完整迁移收据](../../autonomy/activations/hdd2-full-migration-20261027/receipt.json) 和 [实测报告](../../autonomy/HDD2_MIGRATION_REPORT_2026-10-27.md) 恢复。当前根HDD2，旧HDD1只读；旧模型、原票据和所有账本保留。
2. 后续执行先核对state、停止锁、作业身份和剩余预算。TR09仅剩原第二次未启动，使用完整原状态；TR04–TR08不重开。迁移完成不自动发放新的科学attempt。
3. 资源、50GiB总工作集、完整恢复及原预算按完整目标执行。新回传节奏已具备软件选项，但训练路由的实际验收尚未完成；不能将旧科学契约静默放宽。
4. 完成可评测实验与原独立评测，再测量完整采样/PPO/归档成本，决定预算内下一步和规模里程碑。达到停滞或预算上限则保存最佳及未达标原因；扩额必须有实测依据另行授权。
5. 平台Goal没有原位修改接口，完整项目目标替代旧文档；不创建并行Goal，不将研究标记成功。仅修改目标的本轮不启动训练。

本索引替换前的原文见 [历史快照](../../autonomy/goal-revisions/consolidated-20261027/2-HDD2_THROUGHPUT_PLAN.md)。该快照仅用于追溯，不是当前操作说明。
'''
(ROOT / 'research/proposals/transformer_rl_v3/HDD2_THROUGHPUT_PLAN.md').write_text(plan, encoding='utf-8')
for name in ['GOAL_HYBRID.md', 'GOAL_SERVER.md']:
    (ROOT / 'research/proposals/transformer_rl_v3' / name).write_text(
        '# 已由统一完整目标替换\n\n'
        '当前唯一完整目标见 [CURRENT_GOAL.md](../../autonomy/CURRENT_GOAL.md)，请使用该正文和其中的新旧规则生效边界。'
        '本入口不再提供另一份可复制 Goal，不创建新控制器，不代表平台正文已修改。\n\n'
        f'旧正文原字节保存在 [历史快照](../../autonomy/goal-revisions/consolidated-20261027/historical-{name})，'
        '仅用于追溯，不是当前执行授权。\n', encoding='utf-8')

statepath = ROOT / 'research/autonomy/state.json'
state = json.loads(statepath.read_text(encoding='utf-8'))
old_state = json.loads((REV / '3-state.json').read_text(encoding='utf-8'))
assert state == old_state and state['active_job'] is None
goalref = {'path': 'research/autonomy/CURRENT_GOAL.md', 'sha256': sha256(ROOT / 'research/autonomy/CURRENT_GOAL.md')}
state['current_goal_document'] = goalref
state['updated_at'] = utcnow()
state['current_goal_revision_receipt'] = 'research/autonomy/goal-revisions/consolidated-20261027/receipt.json'
atomic_json(statepath, state)

contpath = ROOT / 'research/autonomy/latest-continuation.json'
cont = json.loads(contpath.read_text(encoding='utf-8'))
old_cont = json.loads((REV / '4-latest-continuation.json').read_text(encoding='utf-8'))
assert cont == old_cont
cont['current_goal_document'] = goalref
cont['current_goal_revision_receipt'] = state['current_goal_revision_receipt']
cont['TR09_recovery_contract_current'] = (
    'Full cold archive and original model/optimizer/RNG/trajectory recovery were actually audited; '
    'see runs/20261026T184809Z_hdd2-verified-recovery-report_5eac7a/metrics.json and '
    'research/autonomy/activations/hdd2-full-migration-20261027/receipt.json. '
    'Original first controller failed/6278.281 seconds remains unchanged. '
    'Original second attempt is unstarted; bind full recovered original state, HDD2 storage profile '
    'and reviewed route while preserving all original deadlines, attempts and scientific gates. '
    'No fresh initializer, closed-hypothesis reopening or silent asynchronous-cadence admission.')
atomic_json(contpath, cont)

changed_state = sorted(k for k in set(state) | set(old_state) if state.get(k) != old_state.get(k))
assert changed_state == ['current_goal_document', 'current_goal_revision_receipt', 'updated_at']
changed_cont = sorted(k for k in set(cont) | set(old_cont) if cont.get(k) != old_cont.get(k))
assert changed_cont == ['TR09_recovery_contract_current', 'current_goal_document', 'current_goal_revision_receipt']
for name, expected in before['unchanged_files'].items():
    assert sha256(ROOT / name) == expected, name
for row in before['replaced_documents_and_state_snapshots']:
    assert sha256(ROOT / row['snapshot']) == row['sha256'], row['snapshot']

policy = json.loads((ROOT / 'research/autonomy/policy.json').read_text(encoding='utf-8'))
assert policy['budget']['executed_research_experiments_max'] == 40
assert policy['execution']['hybrid']['server_workspace_hard_max_gib'] == 50
assert policy['research_objective']['minimum_real_unique_PPO_trained_decisions_target'] == 10000000
assert state['budget_used'] == old_state['budget_used']
assert state['research_stage'] == old_state['research_stage']
assert state['success'] is False
receipt = {
    'at': utcnow(), 'kind': 'document_consolidation_only', 'status': 'complete',
    'research_success': False, 'authority': 'Latest user request: replace outdated goal text with one complete goal; preserve old ledger and no parallel Goal.',
    'current_goal_document': goalref,
    'platform_goal': {'id': state['goal_id'], 'observed_status': 'blocked',
                     'body_modified': False, 'status_modified': False,
                     'limitation': 'Available get_goal/create_goal/update_goal interfaces expose no objective edit or active resume.',
                     'second_goal_created': False},
    'effective_boundary': 'Document consolidation now; operational authorizations and immutable original job contracts retain their own original activation boundaries.',
    'before_manifest': {'path': (REV / 'before.json').relative_to(ROOT).as_posix(), 'sha256': sha256(REV / 'before.json')},
    'documents_after': {r['path']: sha256(ROOT / r['path']) for r in before['replaced_documents_and_state_snapshots']},
    'unchanged_files_verified': before['unchanged_files'],
    'state_changed_keys_only': changed_state, 'continuation_changed_keys_only': changed_cont,
    'entire_research_stage_and_budget_semantically_unchanged': True,
    'new_jobs_or_runs': 0, 'server_operations': 0,
    'scientific_gates_or_policy_changes': False,
    'old_snapshots_full_SHA_verified': True,
}
atomic_json(REV / 'receipt.json', receipt)
print(json.dumps({'status': 'complete', 'goal_sha256': goalref['sha256'],
                  'state_changed_keys_only': changed_state,
                  'policy_budget_research_stage_and_protected_hashes_unchanged': True,
                  'new_jobs': 0}, ensure_ascii=True))
