"""Create an isolated source repository; never change live controller or jobs."""
import ast
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPO = HERE / 'code'
TR16 = '20261103T214510Z_tr16-s007_11b9d8'
TR17 = '20261104T152137Z_tr17-a-science-001_22916d'
ACT = 'research/autonomy/activations/TR17-full-scheme-AB-20261104'
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat()


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(rel, data):
    path = REPO / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes): path.write_bytes(data)
    else: path.write_text(data, encoding='utf-8', newline='\n')


def js(rel, value):
    save(rel, json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def git(*args):
    out = subprocess.run(['git', '-C', str(REPO), *args], check=True, capture_output=True, text=True)
    return out.stdout.strip()


def dependency_closure(base, seeds):
    found, queue, edges = {}, list(seeds), {}
    while queue:
        rel = queue.pop().replace('\\', '/')
        if rel in found or not (base / rel).is_file(): continue
        data = (base / rel).read_bytes()
        found[rel] = data
        if not rel.endswith('.py'): continue
        tree = ast.parse(data.decode('utf-8-sig'), filename=rel)
        dependencies = set()
        package = rel.split('/')[:-1]

        def add_module(parts):
            if not parts: return
            module = '/'.join(parts)
            for candidate in [module + '.py', module + '/__init__.py']:
                if (base / candidate).is_file(): dependencies.add(candidate)
            for i in range(1, len(parts)):
                init = '/'.join(parts[:i]) + '/__init__.py'
                if (base / init).is_file(): dependencies.add(init)

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names: add_module(alias.name.split('.'))
            elif isinstance(node, ast.ImportFrom):
                prefix = package[:len(package) - node.level + 1] if node.level else []
                parts = prefix + (node.module.split('.') if node.module else [])
                add_module(parts)
                for alias in node.names:
                    if alias.name != '*': add_module(parts + alias.name.split('.'))
                if not node.level and node.module and (base / 'scripts' / (node.module + '.py')).is_file():
                    dependencies.add('scripts/' + node.module + '.py')
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                value = node.value.replace('\\', '/')
                if value.startswith(('ptcg_lab.', 'scripts.', 'tests.')):
                    add_module(value.split('.'))
                elif value.startswith(('ptcg_lab/', 'scripts/', 'tests/')) and value.endswith('.py') and (base / value).is_file():
                    dependencies.add(value)
        edges[rel] = sorted(dependencies)
        queue.extend(dependencies - found.keys())
    return found, edges


def main():
    assert not REPO.exists(), 'Do not overwrite an existing repository'
    REPO.mkdir(parents=True)
    git('init', '--initial-branch=main')
    git('config', 'user.name', 'PTCG Research Archive')
    git('config', 'user.email', 'ptcg-research@localhost')
    git('config', 'core.autocrlf', 'false')
    git('config', 'core.filemode', 'false')
    save('.gitattributes', '* -text\n')
    save('.gitignore', '__pycache__/\n*.pyc\n.venv*/\n/runs/\n/jobs/\n/tmp/\n/output/\n*.pt\n*.bin\n*.blob\n*.npz\n*.onnx\n.env\n*.key\n/research/autonomy/state.json\n/research/autonomy/policy.json\n/research/autonomy/latest-continuation.json\n*.lock\n')
    save('AGENTS.md', '''# Unified source repository boundary

This repository contains source and frozen evidence, not a second research controller.
The existing Windows/main-thread controller remains the sole owner of live policy,
state, budget and job scheduling. Do not launch pipelines from this checkout or
create live policy/state here. Do not edit sibling jobs/, .venv/, control/ or receipts/.
Existing running jobs use their immutable source snapshots and are not switched by
changing this repository. Any future dispatch must bind a reviewed commit and exact
file hashes at a reconciled job boundary through the existing controller.
External weights, input capsules and checkpoints stay in jobs/ and are not Git files.
Preserve all transitive recovery/input references, including failed engineering jobs.
''')

    baseline = ROOT / 'runs' / TR16 / 'source'
    deployed = read(ROOT / 'runs' / TR16 / 'remote-source.json')
    seeds = [p for p in deployed if p.startswith('ptcg_lab/')]
    sources, edges = dependency_closure(baseline, seeds)
    for rel in seeds:
        assert digest(sources[rel]) == deployed[rel], rel
    for rel, data in sources.items(): save(rel, data)
    js('provenance/TR16_SOURCE_BINDINGS.json', {'source_run_id': TR16,
        'scope': 'Curated deployed Python modules and their import dependencies from immutable run source snapshot; not original Git history',
        'deployed_module_sha256': {p: deployed[p] for p in seeds},
        'included_files': {p: digest(b) for p, b in sorted(sources.items())},
        'dependency_edges': edges,
        'generated_remote_wrappers': {p: v for p, v in deployed.items() if not p.startswith('ptcg_lab/')},
        'wrapper_source_location': f'/srv/storage2/project_user/ptcg-hybrid-v3/jobs/{TR16}/control/'})
    for name in ['TR16-training-frozen.json', 'TR16_EVALUATION_FROZEN.json', 'TR16-result.json', 'TR16_ANALYSIS.md']:
        p = ROOT / 'research/autonomy' / name
        save('research/autonomy/' + name, p.read_bytes())
    save('README.md', '# PTCG TR16 v107 baseline\n\nCurated immutable source from run `' + TR16 + '`. Full state and checkpoints remain in the corresponding server `jobs/` directory. This is an archival baseline commit, not a newly qualified training deployment.\n')
    git('add', '.')
    git('commit', '-m', 'Archive TR16 v107 deployed code baseline with original hash bindings')
    baseline_commit = git('rev-parse', 'HEAD')
    git('tag', 'tr16-v107')
    git('branch', 'baseline/tr16-v107')

    state = read(ROOT / 'research/autonomy/state.json')
    phase = state['forward_phases']['TR17']
    runtime_ref = phase['accepted_runtime_manifest']
    runtime_path = ROOT / runtime_ref['path']
    assert digest(runtime_path.read_bytes()) == runtime_ref['sha256']
    runtime = read(runtime_path)
    execution = read(ROOT / ACT / 'FINITE_EXECUTION_SOURCE_MANIFEST.json')
    frozen = ROOT / 'runs' / TR17 / 'source'
    current_remote = read(ROOT / 'runs' / TR17 / 'remote-source.json')
    runtime_seeds = list(runtime['runtime_sources'])
    # Use the run's immutable source for accepted runtime and all existing dependencies.
    accepted, accepted_edges = dependency_closure(frozen, runtime_seeds)
    for rel, expected in runtime['runtime_sources'].items():
        assert digest(accepted[rel]) == expected, rel
    # Local-only controller and tests are added, without replacing frozen runtime bytes.
    local_seeds = list(execution['files'])
    local_seeds += [p.relative_to(ROOT).as_posix() for p in (ROOT / 'tests').glob('test_tr17*.py')]
    extra, extra_edges = dependency_closure(ROOT, local_seeds)
    for rel, expected in execution['files'].items():
        assert digest(extra[rel]) == expected, 'Controller changed since launch: ' + rel
    conflicts = []
    for rel in set(extra) & set(accepted):
        if extra[rel] != accepted[rel]: conflicts.append(rel)
    assert not conflicts, 'Local dependencies diverge from frozen runtime: ' + str(conflicts)
    merged = dict(sources)
    merged.update(extra)
    merged.update(accepted)
    for rel, data in merged.items(): save(rel, data)
    for rel in execution['files']:
        assert digest((REPO / rel).read_bytes()) == execution['files'][rel]
    js('provenance/TR17_SOURCE_BINDINGS.json', {
        'at_utc': NOW, 'scientific_run_id': TR17, 'accepted_manifest': runtime_ref,
        'accepted_runtime_sha256': runtime['runtime_sources'],
        'controller_launch_sha256': execution['files'],
        'source_precedence': 'accepted immutable run sources; hash-matching controller; required imports; TR16 baseline',
        'frozen_dependency_edges': accepted_edges, 'controller_test_dependency_edges': extra_edges,
        'included_source_sha256': {p: digest(b) for p, b in sorted(merged.items())},
        'original_teacher_commit': runtime['teacher_commit'],
        'teacher_integration': 'Already ported and accepted as opt-in TR17 modules; no blind merge of older teacher driver',
        'original_teacher_Git_history_imported': False,
        'server_generated_wrappers': {p: h for p, h in current_remote.items() if not p.startswith('ptcg_lab/')},
    })
    records = [runtime_ref['path'], ACT + '/FINITE_EXECUTION_SOURCE_MANIFEST.json',
        ACT + '/TR17_BOTH_ARM_ACCEPTANCE.json', ACT + '/ACTIVATION_RECEIPT.json',
        ACT + '/ENGINEERING_COST_FORECAST.json', ACT + '/FROZEN_PARITY_GATE_REPAIR.json',
        ACT + '/ENGINE_BINDING_REPAIR_ACCEPTED.json', ACT + '/OPTIMIZER_SNAPSHOT_REPAIR_AND_LATEST_STATE.json',
        ACT + '/RUNTIME_MANIFEST_IMMUTABLE_RECONCILIATION.json',
        'research/autonomy/authorizations/TR17-full-scheme-AB-confirmed-20261104.json',
        'research/autonomy/authorizations/TR13-shared-capacity-continue-20261030.json',
        'research/autonomy/authorizations/TR12-shared-wait-exemption-20261028.json']
    for p in (ROOT / ACT / 'frozen-design').glob('*'):
        if p.is_file(): records.append(p.relative_to(ROOT).as_posix())
    for p in (ROOT / ACT).glob('training-*.json'): records.append(p.relative_to(ROOT).as_posix())
    for p in (ROOT / ACT / 'budget-amendments').glob('*/AMENDMENT.json'): records.append(p.relative_to(ROOT).as_posix())
    for n in range(10, 17):
        for suffix in ['-result.json', '_ANALYSIS.md', '-training-frozen.json', '_EVALUATION_FROZEN.json']:
            p = ROOT / f'research/autonomy/TR{n}{suffix}'
            if p.exists(): records.append(p.relative_to(ROOT).as_posix())
    record_index = []
    for rel in sorted(set(records)):
        data = (ROOT / rel).read_bytes()
        save(rel, data)
        record_index.append({'path': rel, 'sha256': digest(data), 'bytes': len(data)})
    js('provenance/FROZEN_RECORDS.json', {'records': record_index,
        'live_policy_state_locks_intentionally_excluded': True,
        'historical_receipts_are_evidence_not_new_authorization_or_current_status': True})
    # Resources are referenced, never copied into Git or moved on the server.
    acceptance = read(ROOT / ACT / 'TR17_BOTH_ARM_ACCEPTANCE.json')
    queue = [TR16, TR17]
    def collect_runs(value):
        if isinstance(value, dict):
            for k, v in value.items():
                if k in ('run_id', 'source_run_id') and isinstance(v, str) and (ROOT / 'runs' / v).is_dir(): queue.append(v)
                else: collect_runs(v)
        elif isinstance(value, list):
            for v in value: collect_runs(v)
    collect_runs(acceptance.get('frozen_starts', {}))
    resources = {}
    while queue:
        rid = queue.pop()
        if rid in resources: continue
        p = ROOT / 'runs' / rid / 'remote-training-manifest.json'
        resources[rid] = {'server_directory': '/srv/storage2/project_user/ptcg-hybrid-v3/jobs/' + rid,
                          'local_record': p.relative_to(ROOT).as_posix(), 'reason': 'root_checkpoint_or_transitive_input_restore_dependency'}
        if p.exists():
            manifest = read(p)
            for key in ['input_capsule', 'existing_restore_source', 'parent_capsule', 'TR17_frozen_start']:
                if key in manifest:
                    resources[rid][key] = manifest[key]
                    collect_runs(manifest[key])
    js('resources/EXTERNAL_RESOURCES.json', {'server_root': '/srv/storage2/project_user/ptcg-hybrid-v3',
        'TR16_latest_accepted_scientific_parent': TR16, 'TR17_active_run_snapshot': TR17,
        'TR17_frozen_starts': acceptance.get('frozen_starts'), 'required_jobs': resources,
        'checkpoint_layout': ['recovery-v2.json', 'objects/', 'checkpoint-commits/', 'league/', 'stage/', 'training-manifest.raw.json'],
        'warning': 'Not a self-contained recovery export: resolve the full index/manifest/ACK graph before copying or retiring any job.',
        'environment': {'server_python': '/srv/storage2/project_user/ptcg-hybrid-v3/.venv/bin/python',
            'controller': 'existing Windows project; not relocated'},
        'evaluation_opponents': read(ROOT / phase['protocol']['path'])['cells']})
    save('docs/OPERATIONS.md', '''# 操作与边界

此仓库将已在服务器 jobs/ 内的源码快照和本地的主线路控制、评测、测试、冻结协议汇集到 Git。
main 是 TR17 当前已验收的共用运行代码；experiment/tr17-a 和 experiment/tr17-b 初始指向同一提交，
分别使用 activation 下冻结的 training-A / training-B 配置。这不是两次重复训练，也不是声称两份不同源码。
baseline/tr16-v107 和 tag tr16-v107 保存 TR16 基线。老师 94147fb 的功能已经移植到 tr17_* 模块；
未导入原仓库的完整 Git 历史，不伪造 merge ancestry。旧驱动不覆盖现有恢复与事务代码。

保留了一些较早阶段的模块：它们是当前源码静态导入、动态模块字符串或已验收部署清单中的依赖，
不是重新启用旧实验。依赖边在 provenance/ 中可查。无关训练轨迹、环境、二进制模型、失败实验全集不入 Git。
原作者和第三方声明保留在外部 agent 包；源码头部未改。不对聚合代码虚构统一许可证。

禁止从这个新 checkout 启动第二控制器。Windows 主线程的实时 policy/state、费用、锁和调度保持原位置。
仓库中的脚本保留原字节，部分具有 Windows 路径/进程 API；不宣称可以直接在 Linux 启动整套控制器。
冻结文件里的绝对路径、旧 run 引用和哈希是证据，不批量替换字符串。外部大文件按 resources 清单定位。

现有训练不切换源码。未来使用此仓库时，主控制器只在作业安全结束、完整 ACK 和身份核验完成后，
记录 Git commit、逐文件哈希、环境/配置/父恢复点绑定，沿原受控分发链部署；若内容未变复用验收，
有变化则做必要差异验收。修改这个仓库不会自动改变 jobs 中正在运行的副本。

外部依赖索引中即使名字含 native-cut/失败验收也不得随意删除：它可能承载正在使用的输入 capsule 或零更新起点。
完整 checkpoint 必须连同所有被引用对象核验。仅复制 checkpoint.pt 不能代替完整恢复闭包。
''')
    save('README.md', '''# PTCG 主线路统一代码仓库

服务器位置：`/srv/storage2/project_user/ptcg-hybrid-v3/code/`。

本仓库整理 TR16 v107 基线和已验收的 TR17-A/B 共用运行代码。训练产物、恢复对象和环境继续保留在同级 jobs/ 与 .venv/，没有迁移正在运行的作业。

| Git 引用 | 内容 |
|---|---|
| baseline/tr16-v107 / tr16-v107 | TR16 v107 源码基线及原哈希 |
| main / tr17-accepted-runtime | 当前已验收 TR17 共用源码、控制/评测/测试、冻结资料 |
| experiment/tr17-a | 原方案；使用冻结 training-A 配置 |
| experiment/tr17-b | 老师完整方案的已验收移植；使用冻结 training-B 配置 |

A/B 分支初始指向同一提交，因为模型、联赛、PPO 路径由显式配置选择。branch 只用于代码管理，不会启动作业。

- `ptcg_lab/`：已部署训练、恢复和选定评测模块及其依赖。
- `scripts/`：既有主控制器相关入口和依赖；不是新的 Linux 控制器。
- `tests/`：主线路相关回归测试和导入依赖。
- `research/autonomy/`：冻结配置、协议、验收和 TR10–TR16 结果；无实时 state/policy/锁。
- `provenance/`：逐文件哈希、原 run、老师提交及导入依赖链。
- `resources/EXTERNAL_RESOURCES.json`：原地 checkpoint、输入 capsule 和评测对手索引。
- `docs/OPERATIONS.md`：如何在安全作业边界使用此仓库。

此整理不是新的科学验收，不改变已有实验结论。原始 Git 历史不可获得的源码以明确的快照提交导入，未声称保留原作者提交历史。
''')
    # Parse without importing/training or writing bytecode.
    for p in REPO.rglob('*.py'): compile(p.read_bytes(), str(p), 'exec')
    for rel, expected in runtime['runtime_sources'].items(): assert digest((REPO / rel).read_bytes()) == expected
    js('provenance/ASSEMBLY_VALIDATION.json', {'at_utc': NOW, 'accepted_runtime_files_exact': len(runtime_seeds),
        'controller_launch_files_exact': len(execution['files']), 'included_python_sources': len(merged),
        'all_python_files_compile': True, 'no_training_executed': True,
        'original_live_files_modified': False, 'baseline_commit': baseline_commit})
    git('add', '.')
    git('commit', '-m', 'Integrate accepted TR17 runtime, mainline controller, frozen protocols and resource references')
    git('tag', 'tr17-accepted-runtime')
    git('branch', 'experiment/tr17-a')
    git('branch', 'experiment/tr17-b')
    result = {'at_utc': NOW, 'baseline_commit': baseline_commit, 'main_commit': git('rev-parse', 'HEAD'),
        'source_files': len(merged), 'required_external_jobs': len(resources), 'status': git('status', '--porcelain'),
        'root': str(REPO)}
    assert not result['status']
    (HERE / 'BUILD_RESULT.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__': main()
