"""Build an offline, sanitized publication; never import candidate execution code."""
from pathlib import Path
import ast
import hashlib
import json
import re
import collections

ROOT = Path(__file__).resolve().parents[2]
EXPORT = Path(__file__).resolve().parent
OUT = EXPORT / 'repository'
BASE = EXPORT / 'base'
ORIGIN = ROOT / 'research/framework_optimization/tr17_candidate_20261106'
PREFIX = 'research/framework_optimization/tr17_candidate_20261106'
REVISION = 'v24_20261109_final_bounded_CPU_delivery'
PUBLIC_REVISION = f'{PREFIX}/revisions/{REVISION}'
REVISIONS = ORIGIN / 'revisions'
records = []

def sha(data):
    return hashlib.sha256(data).hexdigest()

def dump(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + '\n').encode('utf-8')

def read_json(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def sanitize(text):
    # Only exported copies change. The retained originals and their hashes stay intact.
    for escaped in [True, False]:
        sep = '\\\\' if escaped else '\\'
        replacements = [
            (f'C:{sep}Users{sep}project_user{sep}.ssh{sep}project_key', '<PRIVATE_SSH_KEY>'),
            (f'D:{sep}Pokemon PTCG{sep}', ''),
            (f'D:{sep}Pokemon PTCG', '<PRIVATE_WORKSPACE>'),
            (f'C:{sep}Users{sep}project_user', '<PRIVATE_HOME>'),
        ]
        for old, new in replacements:
            text = text.replace(old, new)
    for old, new in [
        ('D:/project/', ''), ('D:/project', '<PRIVATE_WORKSPACE>'),
        ('C:/Users/project_user/.ssh/project_key', '<PRIVATE_SSH_KEY>'),
        ('C:/Users/project_user', '<PRIVATE_HOME>'),
        ('/srv/storage2/project_user/ptcg-hybrid-v3', '/srv/ptcg-project'),
        ('/srv/storage1/project_user/ptcg-hybrid-v3', '/srv/ptcg-retained'),
        ('192.0.2.1', '<PTCG_SERVER_HOST>'),
        ('project_user', 'project_user'), ('project_user', 'project_user'),
    ]:
        text = text.replace(old, new)
    text = re.sub(r'/mnt/HDD[12]_[A-Za-z0-9]+/project_user', '/srv/ptcg-private', text)
    text = re.sub(r'GPU-[0-9a-fA-F-]{30,}', '<PRIVATE_GPU_UUID>', text)
    text = re.sub(r'(?i)DESKTOP-[A-Z0-9]+', '<PRIVATE_MACHINE>', text)
    text = re.sub(r'\b01a[0-9a-f]{5}-[0-9a-f-]{27,}\b', '<PRIVATE_CHAT_ID>', text)
    # Public endpoint placeholders are not production connection configuration.
    text = text.replace("'22022'", "'22'").replace('"22022"', '"22"')
    text = re.sub(r'(?i)(port\s*[=:]\s*)22022\b', r'\g<1>22', text)
    return text

def write(rel, data, source=None, kind='generated_documentation'):
    if isinstance(data, str):
        data = data.encode('utf-8')
    target = OUT / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    rec = {'path': rel, 'bytes': len(data), 'sha256': sha(data), 'kind': kind}
    if source is not None:
        raw = source.read_bytes()
        rec.update(original_path=source.relative_to(ROOT).as_posix(),
                   original_bytes=len(raw), original_sha256=sha(raw),
                   transformed=raw != data)
    records.append(rec)

latest = read_json(REVISIONS / REVISION / 'RESULT.json')
assert latest['formal_enablement'] is False
assert latest['B4_15pct_gate'] == 'UNMEASURED'
assert latest['formal_outcome'] == 'FAIL_NO_SECOND_ATTEMPT'
assert not (REVISIONS / REVISION / 'SOURCE_FREEZE.json').exists()

source_files = sorted(p for p in (REVISIONS / REVISION).rglob('*.py')
                      if 'reports' not in p.relative_to(REVISIONS / REVISION).parts
                      and '__pycache__' not in p.parts)
for source in source_files:
    public = sanitize(source.read_text(encoding='utf-8-sig'))
    ast.parse(public, filename=str(source))
    rel = f'{PUBLIC_REVISION}/{source.relative_to(REVISIONS / REVISION).as_posix()}'
    write(rel, public, source, 'sanitized_source_snapshot')

# Compact original receipts, not checkpoint bytes, full archive catalogs or authority files.
selected = {
 'v13_20261108_full_B_lifecycle': ['FINAL_ACCEPTANCE.json', 'reports/FINAL_COST_LEDGER.json', 'reports/FINAL_REVIEW.json'],
 'v15_20261108_remaining_cpu_archive': ['FINAL_ACCEPTANCE.json', 'reports/FINAL_COST_LEDGER.json', 'reports/MINIMUM_B4_CPU_REVISION_PROPOSAL.json'],
 'v18_20261109_log_archive_acceptance': ['FINAL_ACCEPTANCE.json', 'reports/FINAL_COST_LEDGER.json', 'reports/CONTROL_CHAIN_CONCLUSION.json'],
 'v20_20261109_serial_authenticated_archive': ['FINAL_ACCEPTANCE.json', 'reports/FINAL_COST_LEDGER.json', 'reports/V18_COMPLETION_SUPPLEMENT.json', 'reports/AUTHENTICATED_SESSION_PASS.json'],
 'v22_20261109_authorized_B4': ['FINAL_ACCEPTANCE.json', 'reports/FINAL_COST_LEDGER.json', 'reports/CONCENTRATED_POSTMORTEM.json'],
 'v23_20261109_local_repair_continuation': ['FINAL_ACCEPTANCE.json', 'reports/FINAL_COST_LEDGER.json', 'reports/CONCENTRATED_POSTMORTEM.json'],
 REVISION: ['RESULT.json', 'SOURCE_AND_ENTRY_PROOF.json', 'COST_AND_TERMINAL.json', 'reports/FINAL_COST_LEDGER.json', 'reports/development-2/SUITE_RESULT.json', 'reports/development-2/normal/RESULT.json', 'reports/development-2/normal/MANDATORY_ARCHIVE_COMPLETE.json', 'reports/development-2/normal/CPU_REQUIRED_COMPLETE.json', 'reports/development-2/primary_and_cleanup/RESULT.json', 'reports/formal/SUITE_RESULT.json', 'reports/FORMAL_START.json'],
}
for rev, names in selected.items():
    for name in names:
        source = REVISIONS / rev / name
        assert source.is_file(), source
        assert source.stat().st_size < 150000, source
        # Parse and reserialize before redaction to guarantee valid public JSON.
        public = sanitize(dump(read_json(source)).decode('utf-8'))
        json.loads(public)
        write(f'{PREFIX}/revisions/{rev}/{name}', public, source, 'sanitized_historical_receipt')

source = ORIGIN / 'LATEST_FRAMEWORK_CONTINUATION.json'
write(f'{PREFIX}/LATEST_FRAMEWORK_CONTINUATION.json', sanitize(dump(read_json(source)).decode('utf-8')), source, 'sanitized_status_receipt')

source_records = [r for r in records if r['kind'] == 'sanitized_source_snapshot']
write(f'{PREFIX}/SOURCE_MANIFEST.json', dump({
    'status': latest['status'], 'formal_enablement': False,
    'public_source_is_sanitized': True,
    'original_source_receipts_are_historical_not_public_source_pins': True,
    'source_files': source_records,
}))
old = REVISIONS / REVISION / 'baseline'
new = REVISIONS / REVISION / 'candidate'
amap = {p.relative_to(old).as_posix(): p for p in old.rglob('*.py')}
bmap = {p.relative_to(new).as_posix(): p for p in new.rglob('*.py')}
delta = [n for n in sorted(amap.keys() | bmap.keys())
         if n not in amap or n not in bmap or amap[n].read_bytes() != bmap[n].read_bytes()]
write(f'{PREFIX}/SOURCE_DELTA.json', dump({
    'basis': 'original latest v24 baseline versus candidate Python bytes',
    'changed_or_added_paths': delta,
    'public_paths': {name: {side: f'{PUBLIC_REVISION}/{side}/{name}'
                          for side in ['baseline', 'candidate'] if (REVISIONS / REVISION / side / name).exists()}
                     for name in delta},
    'performance_claim': 'UNMEASURED', 'formal_enablement': False,
}))

ledger = read_json(REVISIONS / REVISION / 'reports/FINAL_COST_LEDGER.json')
write(f'{PREFIX}/COST_SUMMARY.json', dump({
    'unit': 'charged job seconds; no monetary price inferred',
    'accounting_scope': 'framework receipts cumulative_pending_hours through v24, not the entire scientific project',
    'latest_revision': REVISION,
    'latest_revision_seconds': ledger['this_revision_seconds'],
    'cumulative_pending_hours': ledger['cumulative_pending_hours'],
    'same_approved_9480_CPU_seconds_consumed': ledger['same_approved9480_CPU_consumed_seconds'],
    'same_approved_9480_CPU_seconds_remaining': ledger['same_approved9480_CPU_remaining_seconds'],
    'old_results_attempts_failures_and_costs_not_reset': True,
    'publication_does_not_authorize_using_remaining_budget': True,
    'v22_seconds': read_json(REVISIONS / 'v22_20261109_authorized_B4/reports/FINAL_COST_LEDGER.json')['this_revision_seconds'],
    'v23_seconds': read_json(REVISIONS / 'v23_20261109_local_repair_continuation/reports/FINAL_COST_LEDGER.json')['this_revision_seconds'],
    'v24_seconds': ledger['this_revision_seconds'],
    'selected_history_is_not_an_exhaustive_additive_ledger': True,
}))

report = '''# 新框架优化候选：尚未正式启用

更新：2026-11-09。最新交付为 **v24 / `NOT_READY_FINAL_BOUNDED_DELIVERY`**。当前框架不具备正式启用条件；**B 四案 15% 端到端性能门槛仍为 `UNMEASURED`**。本目录只发布源码及工程结果，不变更生产训练入口，不授权启动任何验收、训练或追加轮次。

## 已交付的优化

最新隔离源码同时保留 baseline、candidate 和控制链。候选开关默认关闭，涵盖动作映射与回放布局缓存、序列索引、outbox 索引、checkpoint 引用计划、参考核心参数传输、恢复事务、不可变 staging 和归档 delta 传输。完整差异索引见 [SOURCE_DELTA.json](SOURCE_DELTA.json)，逐文件原始/公开副本哈希见 [SOURCE_MANIFEST.json](SOURCE_MANIFEST.json)。这些实现的存在不等于端到端提速已达标。

日志与归档链采用有界诊断输出、压缩落盘和容量预测；连接链采用复用已认证连接、串行业务请求、有限次数的认证前间隔重试。V20 实测使用 1 个已认证连接、5 个串行请求、0 次重试，完成 V18 原件及独立回放核验。V23 失败后的原件封存使用 1 个已认证连接、28 个串行请求；封存补完不能把失败案例改为有效对照。

V24 源码补入正式入口的项目依赖 bootstrap、显式 CPU-only 范围、共用原件校验/计时/清理组件，以及按 PID 和出生身份核对的子进程树回收。开发检查覆盖真实已留存 manifest/ACK/原件的完整 SHA 验证、真实子进程读写及退出、缺文件/错 SHA/错 ACK/缺终态/主错误伴随清理错误五类合成负例、拒绝 GPU 能力和受影响的 Session 回归。合成负例不是 GPU、PPO 或冷恢复通过证据。

## 验收结论与失败保留

| 阶段 | 实际结果 | 适用范围与限制 |
|---|---|---|
| V13 完整 B/candidate 生命周期 | PASS | 8,335 决策、54 次优化步骤、两次独立冷恢复、完整快照/归档及正常退出；零科学增量。仅为资格验收，不能用于宣称 B 四案提速。 |
| V15 CPU 分片归档 | PASS | 基线/候选原件全 SHA 与初末目录核验；先前失败及费用保留。 |
| V18 真实 GPU 日志与监测 | 整案失败 | 原始 GPU 运行与正常退出证据保留；归档失败。 |
| V20 单连接串行归档补充 | PASS | 原件 62 文件、20,658,023 字节；独立复核 898 次原始 GPU 查询、覆盖率 100%，最大间隔约 1.025 秒。未重复 GPU，也不改写 V18 失败。 |
| V22 整合检查 | FAIL | 38 项中 36 项完成、2 项 harness 错误；SSH/GPU 前停止。 |
| V23 唯一 B 四案 | FAIL / 已止损封存 | 39 项 CPU 检查通过后，真实生产脚本暴露依赖路径缺口。首个 baseline 被受控停止；有效 B 案为 0，其余 3 案未启动。 |
| V24 有时限 CPU 交付 | **NOT_READY** | 第二批开发检查通过；唯一正式验收因缺少冻结元数据失败，无第二次尝试。 |

V23 共保留 1,405 文件、2,591,230,952 字节的失败案例原件；两端完整 SHA、实际字节及初末目录均已核对。旧 A 四例继续保留，但不能替代缺失的 B 四案或跨时段/GPU 混合制造 15% 结果。

V24 的冻结元数据生成命令在执行前发生语法错误，编排仍消耗了唯一正式 attempt。正式 CPU 入口拒绝缺失的 `SOURCE_FREEZE.json`。没有补造冻结文件，没有正式复验，也没有把开发检查标为正式通过。尚需修复的缺口是：编排必须在准入并消耗正式 attempt 前验证冻结元数据已成功生成；随后才能取得有效的正式 CPU 全流程验收。此说明不是执行这些后续工作的授权。

历史 v3 报告中的 29.09% 是旧 CPU 固定回放结果，旧 A 四例也是其各自冻结条件下的历史证据，均不代表本候选已达到 B 四案的 15% 门槛。

## 时间费用与止损

| 阶段 | 本阶段计费 CPU 秒 | 本阶段计费 GPU 秒 |
|---|---:|---:|
| V22 | 198.750 | 0 |
| V23 | 2,024.029 | 2,753.375 |
| V24 | 192.375 | 0 |

同一 9,480 秒 CPU 范围累计消耗 **2,415.154 秒**，未清零。V24 结束时工程收据的 `cumulative_pending_hours` 为 CPU **24.282083749990097 小时**、GPU **17.912424719475116 小时**；这是该组工程累计待汇总口径，不是全项目总费用。全部旧失败、attempt、结果与费用继续保留。费用以作业时间计，本次未推算货币金额；选录的历史账本不能相加冒充完整总账。

V24 新增 GPU、SSH、科学更新和 B 案均为 0；实际交付窗口约 27 分 29 秒。终态记录无活动自有作业。失败后停止，不自动补案、追加验收或重开完整轮次。

## 公开材料与复核

- [最新机器可读结论](revisions/v24_20261109_final_bounded_CPU_delivery/RESULT.json)、[入口与源码证据](revisions/v24_20261109_final_bounded_CPU_delivery/SOURCE_AND_ENTRY_PROOF.json)、[时间与终态](revisions/v24_20261109_final_bounded_CPU_delivery/COST_AND_TERMINAL.json)。
- [费用摘要](COST_SUMMARY.json)；各历史目录保留已选录的 `FINAL_COST_LEDGER.json`、通过/失败结论及复盘。
- [公开范围及变换清单](../../../manifests/framework-candidate-20261109-publication.json)。

源码是最新 v24 的公开脱敏副本：服务器地址、账户、SSH 路径、私有绝对路径和设备身份已替换。历史收据中的原始 SHA 指向保留原件，不是脱敏副本的可执行 pin；两组哈希在发布清单中分别记录。没有改写本地原件，也没有伪造正式 source freeze。源码快照保留控制链供审阅，不能直接用这些副本恢复或启动生产。

完整训练数据、权重、optimizer/RNG、checkpoint、真实输入材料、原始日志和归档对象不上传 GitHub，仍保留本地与服务器。本目录没有有效运行授权、活动 policy/state、凭证或自动启动入口。仅凭公开子集不能精确重放完整硬件验收。

在仓库根目录运行以下命令，只校验公开文件哈希、Python 语法、状态和费用算术，不联网、不导入候选控制器、不启动实验：

```bash
python -B tools/verify_framework_candidate_20261109.py
```
'''
write(f'{PREFIX}/README.md', report)

notice = '''> **2026-11-09 新框架状态：尚未正式启用。** 最新隔离候选 v24 为 `NOT_READY`：开发检查已有通过项，唯一正式 CPU 验收失败；B 四案的 **15% 性能门槛尚未测得**。源码、通过/失败范围及时间费用见 [新框架优化结果](research/framework_optimization/tr17_candidate_20261106/README.md)。历史 v3 的 29.09% 不代表本候选已达标。

'''
root_readme = (BASE / 'README.md').read_text(encoding='utf-8').replace(
    '最新科学结果为TR16', '最新已公开科学结果为TR16').replace(
    '训练已停止，不再续训。', 'TR16 训练已停止，不再续训。')
first, rest = root_readme.split('\n', 1)
write('README.md', first + '\n\n' + notice + rest.lstrip('\n'))
framework_readme = (BASE / 'research/framework_optimization/README.md').read_text(encoding='utf-8')
write('research/framework_optimization/README.md', notice.replace('research/framework_optimization/tr17_candidate_20261106/README.md', 'tr17_candidate_20261106/README.md') + framework_readme)

scope = read_json(BASE / 'manifests/publication-scope.json')
scope.update(updated_at='2026-11-09', latest_framework_report=f'{PREFIX}/README.md',
             latest_framework_source=f'{PUBLIC_REVISION}',
             framework_candidate_status=latest['status'], framework_candidate_formally_enabled=False,
             framework_candidate_B4_15pct_gate='UNMEASURED',
             framework_candidate_publication_manifest='manifests/framework-candidate-20261109-publication.json',
             framework_candidate_publication_is_execution_authorization=False)
write('manifests/publication-scope.json', dump(scope))

verifier = '''"""Offline verification of the public framework candidate, without imports/experiments."""
from pathlib import Path
import ast, hashlib, json

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'manifests/framework-candidate-20261109-publication.json'

def main():
    m = json.loads(MANIFEST.read_text(encoding='utf-8'))
    assert m['formal_enablement'] is False
    assert m['B4_15pct_gate'] == 'UNMEASURED'
    prefix = ROOT / m['candidate_root']
    latest = prefix / 'revisions/v24_20261109_final_bounded_CPU_delivery'
    result = json.loads((latest / 'RESULT.json').read_text(encoding='utf-8'))
    assert result['status'] == 'NOT_READY_FINAL_BOUNDED_DELIVERY'
    assert result['formal_outcome'] == 'FAIL_NO_SECOND_ATTEMPT'
    assert result['formal_enablement'] is False
    assert not (latest / 'SOURCE_FREEZE.json').exists()
    count = 0
    for row in m['files']:
        path = (ROOT / row['path']).resolve()
        assert path.is_relative_to(ROOT.resolve())
        data = path.read_bytes()
        assert len(data) == row['bytes'], row['path']
        assert hashlib.sha256(data).hexdigest() == row['sha256'], row['path']
        if path.suffix == '.py':
            ast.parse(data.decode('utf-8-sig'), filename=row['path'])
        count += 1
    cost = json.loads((prefix / 'COST_SUMMARY.json').read_text(encoding='utf-8'))
    consumed = sum(cost[k]['CPU'] for k in ['v22_seconds', 'v23_seconds', 'v24_seconds'])
    assert abs(consumed - cost['same_approved_9480_CPU_seconds_consumed']) < 1e-6
    assert abs(consumed + cost['same_approved_9480_CPU_seconds_remaining'] - 9480) < 1e-6
    assert cost['v24_seconds']['GPU'] == 0
    print(f'PASS: {count} public file hashes, Python syntax, NOT_READY and cost arithmetic; no experiments run.')

if __name__ == '__main__':
    main()
'''
write('tools/verify_framework_candidate_20261109.py', verifier)

publication = {
 'schema': 1, 'publication_date': '2026-11-09', 'candidate_root': PREFIX,
 'latest_revision': REVISION, 'status': latest['status'],
 'formal_enablement': False, 'B4_15pct_gate': 'UNMEASURED',
 'publication_is_execution_authorization': False,
 'source_python_files': len(source_files),
 'original_hashes_refer_to_private_retained_bytes': True,
 'public_hashes_refer_to_sanitized_bytes': True,
 'original_local_and_server_bytes_unchanged': True,
 'transformations': ['Private endpoint/account/SSH/home/project_user paths and device/chat identifiers redacted',
                     'Selected JSON receipts parsed and serialized without changing conclusions or numeric accounting',
                     'No frozen-source acceptance metadata created or backfilled'],
 'excluded': ['weights, optimizer/RNG and checkpoints', 'original training/replay/input/archive/log payloads',
              'full raw archive catalogs', 'credentials and private endpoints',
              'active policy/state, executable authority or new run registration',
              'unrelated newer scientific controller artifacts'],
 'files': list(records),
}
write('manifests/framework-candidate-20261109-publication.json', dump(publication))

curated = {r['path']: r for r in read_json(BASE / 'manifests/curated-files.json')}
for r in records:
    curated[r['path']] = {k: r[k] for k in ['path', 'bytes', 'sha256']}
assert 'manifests/curated-files.json' not in curated
write('manifests/curated-files.json', dump([curated[k] for k in sorted(curated)]))

# Verify all staged files, all original hashes, and public sanitization before any upload.
for row in records:
    data = (OUT / row['path']).read_bytes()
    assert sha(data) == row['sha256']
    if 'original_path' in row:
        assert sha((ROOT / row['original_path']).read_bytes()) == row['original_sha256']
    if row['path'].endswith('.py'):
        ast.parse(data.decode('utf-8-sig'), filename=row['path'])
    text = data.decode('utf-8')
    for forbidden in ['192.0.2.1', 'project_user', 'project_user', 'D:/project', '/srv/storage2/']:
        assert forbidden not in text, (row['path'], 'private location not redacted')
    for secret in [r'-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----', r'\bgh[pousr]_[A-Za-z0-9]{30,}',
                   r'\bgithub_pat_[A-Za-z0-9_]{30,}', r'\bAKIA[A-Z0-9]{16}\b', r'\bsk-[A-Za-z0-9]{30,}']:
        assert not re.search(secret, text), (row['path'], 'credential pattern detected')

plan = []
for row in records:
    data = (OUT / row['path']).read_bytes()
    git_sha = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
    plan.append({'path': row['path'], 'mode': '100644', 'type': 'blob', 'sha': git_sha,
                 'bytes': len(data)})
(EXPORT / 'UPLOAD_PLAN.json').write_bytes(dump(plan))
(EXPORT / 'STAGING_CHECKS.json').write_bytes(dump({
    'status': 'PASS', 'files': len(records), 'python_source_files': len(source_files),
    'bytes': sum(r['bytes'] for r in records), 'unique_blobs': len({r['sha'] for r in plan}),
    'original_hashes_rechecked': sum('original_path' in r for r in records),
    'source_delta_paths': delta, 'no_experiments_run': True,
    'no_SOURCE_FREEZE_created': True, 'formal_enablement': False,
}))
print(json.dumps(read_json(EXPORT / 'STAGING_CHECKS.json'), ensure_ascii=False))
