import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
REV = Path(__file__).resolve().parent
before = json.loads((REV / 'before.json').read_text(encoding='utf-8'))

def write(rel, text):
    (ROOT / rel).write_text(text, encoding='utf-8', newline='\n')

autonomy = 'research/AUTONOMOUS_RESEARCH.md'
old = (ROOT / autonomy).read_text(encoding='utf-8-sig')
body = old[old.index('## 1. 总体结构'):]
write(autonomy, '''# PTCG 自主研究执行入口

当前完整目标唯一正文为 [CURRENT_GOAL.md](autonomy/CURRENT_GOAL.md)。它已替换旧目标中的路径、容量、混合分工、资源、计量与执行边界表述；当前数值依有效 policy 和原作业冻结契约，进度依 state、continuation 和实际证据。沿用同一聊天和 Goal，不创建并行控制器，不因读取本文启动新作业。

每次恢复先核对在途作业、身份、停止锁和剩余预算。迁移已经验收，不再执行旧准备阶段；当前只允许 HDD2 专属项目根写入，旧 HDD1 保全只读。旧的费用、run、attempt、停止决定及最终预留不变。目标更新和历史版本索引见 [修订收据](autonomy/current-goal-revision.json)。

## 原执行设计参考（历史正文）

以下保留技术设计供追溯，不是第二份现行目标。原文中的状态、主机分工、worker 数和待办均属于原设计时间点；不覆盖完整目标、有效 policy、原实验登记或实际验收。替换前完整原文见 [归档](autonomy/goal-revisions/unified-current-20261027T060744Z/2-AUTONOMOUS_RESEARCH.md)。

''' + body)

plan = 'research/proposals/transformer_rl_v3/PLAN.md'
old = (ROOT / plan).read_text(encoding='utf-8-sig')
body = old[old.index('## 1. 从真实现状开始'):]
write(plan, '''# PTCG Transformer 自主强化学习 v3：目标入口与原设计

当前唯一完整目标为 [CURRENT_GOAL.md](../../autonomy/CURRENT_GOAL.md)，执行依据为最新用户授权、有效 policy、原作业冻结契约和实际状态。服务器自博弈/PPO，本地研究控制、独立评测、归档、部署与提交；HDD2 迁移已验收，目标与规则边界统一见完整目标，不在此复制可冲突的当前条款。

原第8节的有界阶段和第11节的激活要求已经执行并留档；本次目标整合不再激活一次、不重置账本、不发放新 attempt。正在运行或已关闭的实验继续服从其原登记。恢复先读完整目标、policy、state、continuation 和当前作业证据。

## 原科学与工程设计（历史参考）

下文保留原编号以便核对历史授权、实现依据和收据。所有“当前”“尚未”“下一步”、资源和预算草案均指原设计时点，不是新的执行指令。旧启动、迁移与阶段额度不能重放。替换前完整原文见 [历史快照](../../autonomy/goal-revisions/unified-current-20261027T060744Z/3-PLAN.md)。

''' + body)

write('research/proposals/transformer_rl_v3/START.md', '''# Transformer PPO v3：恢复入口

沿用当前聊天已有 Goal。当前完整目标唯一正文为 [CURRENT_GOAL.md](../../autonomy/CURRENT_GOAL.md)；不复制另一份启动提示，不重新申请或激活已授权阶段，不建立第二控制器。

1. 读取完整目标、有效 policy、state、latest-continuation 及当前作业的真实证据；查询同一平台 Goal 的状态。
2. 有在途任务时，先核验身份并跟踪同一任务。不得重放旧启动提示或依据过时“尚未启动”字样再启动。
3. 当前任务结束后，核对归档、完整模型/优化器/RNG、费用、attempt 与剩余预算，按原验收标准进行独立评测或如实结案。
4. 后续实验必须预登记并通过受控 runner；研究停滞、最终预留、旧停止决定与所有科学门槛继续有效。

HDD2 迁移已经验收。新运行路径或回传策略的实际验收按完整目标分阶段执行，不能把已实现选项认作训练路由已通过。

平台正文接口不支持原位编辑时，只更新项目目标与版本收据；不通过标记成功和新建 Goal 实现替换。仅修改方案时不启动新训练或提交。

首次启动与旧准备阶段提示的完整原文见 [历史快照](../../autonomy/goal-revisions/unified-current-20261027T060744Z/4-START.md)，仅供追溯，不能重放取得新额度。
''')

p = ROOT / 'AGENTS.md'
s = p.read_text(encoding='utf-8-sig')
s = s.replace('先读该文件、有效', '最新目标版本与校验和见 `research/autonomy/current-goal-revision.json`；运行中 state 的旧目标哈希保留为原版本引用，原作业结束后再由正常交接同步，不并发改写账本。\n先读该文件、有效', 1)
s = s.replace('完整当前目标唯一正文为 `research/autonomy/CURRENT_GOAL.md`，已整篇替换旧目标。', '完整当前目标唯一正文为 `research/autonomy/CURRENT_GOAL.md`，已整篇替换旧目标。平台附件仍是原版本；当前接口不支持编辑已有 Goal 正文，不宣称其已同步。本次最新用户授权和项目目标中明确的新旧生效边界适用于后续执行。', 1)
write('AGENTS.md', s)

hashfile = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
protected = next(x for x in before['files'] if x['path'] == 'research/autonomy/policy.json')
assert hashfile(ROOT / protected['path']) == protected['sha256'], 'Effective policy unexpectedly changed'
for row in before['files']:
    assert hashfile(ROOT / row['snapshot']) == row['sha256'], 'Historical snapshot changed'
goal = ROOT / 'research/autonomy/CURRENT_GOAL.md'
text = goal.read_text(encoding='utf-8')
assert '仅剩原第二次未启动' not in text
assert '原第二次尚未启动 |' not in text
assert text.count('## ') == 10
for required in ['10,000,000', '50 GiB', '60 GPU', '最终预留', '不再有未启动的原 attempt', '接口不支持原位修改已有 Goal 正文']:
    assert required in text, required
changed = {row['path']: hashfile(ROOT / row['path']) for row in before['files'] if not row.get('read_only_observation')}
record = {
    'at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'revision': 'unified-current-20261027T060744Z',
    'current_goal': {'path': goal.relative_to(ROOT).as_posix(), 'sha256': hashfile(goal)},
    'receipt': (REV / 'receipt.json').relative_to(ROOT).as_posix(),
    'goal_id': '00000000-0000-0000-0000-4000ec5b6d9f',
    'observed_platform_status': 'active',
    'platform_body_edit_supported': False,
    'platform_body_updated': False,
    'platform_status_mutated': False,
    'new_goal_or_controller_created': False,
    'effective_scope': 'Replace current goal wording and entrypoints; historical contracts and all limits unchanged',
    'before': (REV / 'before.json').relative_to(ROOT).as_posix(),
    'after_sha256': changed,
    'policy_unchanged_sha256': protected['sha256'],
    'state_and_continuation_written': False,
    'live_run_not_restarted_or_reconfigured': '20261027T043431Z_tr09-hdd2-original-second_dd63bc',
    'state_goal_hash_sync': 'Deferred until existing runner terminal and normal sole-controller handoff; old SHA refers to archived revision',
    'validation': ['all prior bytes preserved and hashes verified', 'ten complete goal sections retained', 'policy unchanged', 'obsolete unstarted-TR09 instruction removed', 'entrypoints resolve to single complete goal'],
}
(REV / 'receipt.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
write('research/autonomy/current-goal-revision.json', json.dumps(record, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'revision': record['revision'], 'goal_sha256': record['current_goal']['sha256'], 'validation': record['validation']}, ensure_ascii=False))
