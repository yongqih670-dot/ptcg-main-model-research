"""Build the requested through-TR15 public update in an isolated checkout."""
from pathlib import Path
from collections import Counter
import ast
import hashlib
import json
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPO = HERE / 'repository'
RUN = '20261102T040541Z_tr15-selfplay-segment-002_a76406'
SNAP = ROOT / 'runs' / RUN / 'source'
PREFIX = 'research/training_snapshots/TR15'
EXPECTED = '7bddfb2a3313cbdc4bce2334549de00cd12e769b'
source_rows = {}
changed = set()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return digest(Path(path).read_bytes())


def git(*args):
    return subprocess.check_output(['git', '-c', 'safe.directory=' + REPO.as_posix(), '-C', str(REPO), *args], text=True, encoding='utf-8').strip()


def redact(text):
    # Endpoint/account substitutions only; algorithms and numeric settings stay.
    for before, after in [
        ('192.0.2.1', 'SERVER_HOST'), ('project_user', 'PROJECT_USER'),
        ('project_user', 'PROJECT_OWNER'), ('project_host', 'PROJECT_MACHINE'),
        ('D:/project', '/path/to/ptcg'), ('D:/project', '/path/to/ptcg'),
        ('D:/project', '/path/to/ptcg'),
    ]:
        text = text.replace(before, after)
    return text


def put(path, data):
    if isinstance(data, str):
        data = data.encode('utf-8')
    dest = REPO / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists() or dest.read_bytes() != data:
        dest.write_bytes(data)
        changed.add(path)


def jput(path, value):
    put(path, json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def record(src, dest, data):
    original = src.read_bytes()
    source_rows[src.relative_to(ROOT).as_posix()] = {
        'source_sha256': digest(original), 'source_bytes': len(original),
        'public_path': dest, 'public_sha256': digest(data), 'public_bytes': len(data),
        'transformation': 'byte-identical' if data == original else 'public projection; endpoint/account placeholders or compact fields',
    }


def source_copy(src, dest):
    original = src.read_bytes()
    text = original.decode('utf-8-sig')
    clean = redact(text)
    data = original if clean == text else clean.encode('utf-8')
    put(dest, data)
    record(src, dest, data)


def projection(value):
    if isinstance(value, dict):
        # Preserve provenance without pretending that private blobs are public.
        if 'path' in value and 'sha256' in value and isinstance(value['path'], str):
            relative = value['path'].replace('\\', '/')
            if (REPO / relative).is_file() and not relative.startswith('runs/'):
                return {'path': relative, 'sha256': sha(REPO / relative), 'original_source_sha256': value['sha256']}
            return {'source_path': redact(relative), 'original_source_sha256': value['sha256'], 'payload_published': False}
        return {k: projection(v) for k, v in value.items()}
    if isinstance(value, list):
        return [projection(x) for x in value]
    if isinstance(value, str):
        return redact(value)
    return value


def source_projection(src, dest):
    value = projection(read(src))
    data = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    put(dest, data)
    record(src, dest, data)
    return value


def outcomes(src, dest, expected):
    rows = [json.loads(line) for line in src.read_text(encoding='utf-8').splitlines() if line.strip()]
    assert len(rows) == expected and len({x['series_id'] for x in rows}) == expected
    fields = ['series_id', 'cell_id', 'candidate_seat', 'result', 'statuses', 'policy_invalid_count', 'internal_random_fallback_count']
    assert all(x['statuses'] == ['DONE', 'DONE'] and not x.get('error') and x['policy_invalid_count'] == 0 and x['internal_random_fallback_count'] == 0 for x in rows)
    data = ''.join(json.dumps({k: x[k] for k in fields}, separators=(',', ':')) + '\n' for x in rows).encode()
    put(dest, data)
    record(src, dest, data)
    return rows


def phase(phase_name, parent_name):
    result_src = ROOT / f'research/autonomy/{phase_name}-result.json'
    result = read(result_src)
    assert result['complete'] and result['classification'] == 'inconclusive'
    source_copy(result_src, f'research/autonomy/{phase_name}-result.json')
    # Make referenced public projections first, then bind their public hashes.
    source_projection(ROOT / f'research/autonomy/{phase_name}-training-frozen.json', f'research/autonomy/{phase_name}-training-frozen.json')
    frozen = read(ROOT / f'research/autonomy/{phase_name}_EVALUATION_FROZEN.json')
    for role, count in [('reliability', 50), ('primary', 1600), ('development', 800)]:
        rid = result['evaluation_runs'][role]
        outcomes(ROOT / 'runs' / rid / 'series.jsonl', f'evidence/{phase_name}/{role}-outcomes.jsonl', count)
        metrics_src = ROOT / 'runs' / rid / 'metrics.json'
        metrics = read(metrics_src)
        assert metrics['complete'] and metrics['series_count'] == count
        assert all(metrics[k] == 0 for k in ('errors', 'timeouts', 'invalid_actions', 'internal_random_fallbacks'))
        source_copy(metrics_src, f'evidence/{phase_name}/{role}-metrics.json')
        config_src = ROOT / 'runs' / rid / 'config.json'
        cfg = read(config_src)
        config = {'reference_only': True, 'execution_authorized': False,
                  'source_config_sha256': sha(config_src), 'series_count': count,
                  'policy_seed': cfg['policy_seed'], 'bootstrap_samples': 20000, 'bootstrap_seed': 2026103001,
                  'cells': [{'cell_id': c['cell_id'], 'series_count': c['series_count'],
                             'reference_id': c['reference']['id'], 'candidate_model_sha256': c['candidate']['model_sha256']} for c in cfg['matchups']]}
        path = f'configs/{phase_name}/{role}.json'
        jput(path, config)
        record(config_src, path, (REPO / path).read_bytes())
    # Parent observations/actions are never read; only existing compact outcomes
    # are reused from the previously published endpoint.
    for role, n in [('primary', 1600), ('development', 800)]:
        ref = frozen[role + '_reference']['rows']
        assert sha(ROOT / ref['path']) == ref['sha256']
        original = [json.loads(line) for line in (ROOT / ref['path']).read_text(encoding='utf-8').splitlines() if line.strip()]
        public = [json.loads(line) for line in (REPO / f'evidence/{parent_name}/{role}-outcomes.jsonl').read_text().splitlines() if line.strip()]
        fields = ['series_id', 'cell_id', 'candidate_seat', 'result', 'statuses', 'policy_invalid_count', 'internal_random_fallback_count']
        assert len(public) == n and [{k: x[k] for k in fields} for x in original] == public
    jput(f'configs/{phase_name}/statistics.json', {
        'bootstrap_seed': frozen['bootstrap_seed'], 'bootstrap_samples': frozen['bootstrap_samples'],
        'primary_samples_per_strategy': 1600, 'development_samples_per_cell': 100,
        'opponent_cells': [c['cell_id'] for c in frozen['endpoint_development_cells']],
        'parent_outcomes_phase': parent_name, 'method': 'independent unpaired complete BO3; development stratified by opponent, equal 1/8 weights',
        'execution_authorized': False,
    })
    source_projection(ROOT / f'research/autonomy/{phase_name}_EVALUATION_FROZEN.json', f'research/autonomy/{phase_name}_EVALUATION_FROZEN.json')
    source_projection(ROOT / f'research/autonomy/{phase_name}_PROTOCOL.json', f'research/autonomy/{phase_name}_PROTOCOL.json')
    source_copy(ROOT / f'research/autonomy/{phase_name}_ANALYSIS.md', f'research/autonomy/{phase_name}_ANALYSIS.md')
    return result


def final_report(name, result):
    parent = 'TR13 v28' if name == 'TR14' else 'TR14 v41'
    endpoint = 'v41' if name == 'TR14' else 'v54'
    p = result['primary']
    d = result['development']
    training = '沿用固定合法 PPO 对手，仅增加训练量。' if name == 'TR14' else '改为最新冻结自身策略作为对手，完整 PPO 提交后刷新，整场 BO3 内固定；对手采用既有 greedy 模式，学习者仍随机采样。训练量和对手分布同时变化，缺少等预算固定对手训练对照，不能分离二者贡献。'
    report = f'''# {name} 最终训练与评测报告

结果封存于 {result['at']}（UTC）。结论：**inconclusive，证据不足，未晋级**。

从 {parent} 完整状态接续至 {endpoint}，新增 **{result['actual_additional_unique_decisions']:,}** 个有效唯一决策，主模型累计 **{result['actual_lineage_unique_decisions']:,}**；新增 {result['new_PPO_updates']} 次完整 PPO 更新，完整更新边界超出预定目标 {result['target_overshoot']} 条。有效量只计唯一且实际参与成功首 epoch 优化覆盖的决策，继承历史、重复 epoch、未优化尾部和工程恢复不重复计入。

{training}

| 评测 | 父版 | 终点 | 增益（百分点） | 增益95% CI（百分点） |
|---|---:|---:|---:|---:|
| 固定 PPO，各1600 BO3，席位800/800 | {p['parent_score']*100:.4f}% | {p['endpoint_score']*100:.4f}% | {p['gain']*100:+.4f} | [{p['ci95'][0]*100:+.4f}, {p['ci95'][1]*100:+.4f}] |
| 八对手面板，各800 BO3，每对手100 | {d['parent_score']*100:.4f}% | {d['endpoint_score']*100:.4f}% | {d['gain']*100:+.4f} | [{d['ci95'][0]*100:+.4f}, {d['ci95'][1]*100:+.4f}] |

主门槛为点估计至少 +5 个百分点且95% CI下界大于0，本阶段未通过。20,000次独立、非配对完整BO3 bootstrap，固定种子2026103001；开发面板按对手分层、等权汇总。原生引擎未暴露可靠seed，不宣称逐局配对复现。

| 对手 | 父版 | 终点 |
|---|---:|---:|
'''
    for cell in d['weights']:
        label = cell.replace('endpoint-vs-', '')
        report += f"| {label} | {d['cell_scores']['parent|'+cell]*100:.0f}% | {d['cell_scores']['endpoint|'+cell]*100:.0f}% |\n"
    report += f'''
每格100个BO3，席位50/50；这些单元比较是未经多重比较校正的描述性结果。全部50个可靠性、1600个主评测和800个开发面板，共 **2450个终点评测BO3** 正常结束，无非法动作、超时或内部随机回退。复用父版2400个既有BO3，不追加样本，不选择中间checkpoint，不窥视最终池。

固定主对手与当前或继承训练历史重叠，开发面板也不是独立最终池；这些结果不能直接转换为Kaggle天梯胜率或整体强度达标。TR13、TR14、TR15属于同一连续模型谱系，不是三个独立训练种子。champion未更新，本阶段未提交Kaggle。

本阶段已结束，两个可靠恢复点及完整哈希归档经核验。完整训练轨迹、原始回放、模型、optimizer/RNG和恢复载荷继续保留本地与服务器，未随公开仓库发布。后续另行登记的TR16不属于本次结果截止范围。

[机器可读结果](../research/autonomy/{name}-result.json) · [原分析记录](../research/autonomy/{name}_ANALYSIS.md) · [冻结协议](../research/autonomy/{name}_PROTOCOL.json) · [统计配置](../configs/{name}/statistics.json) · [精简BO3结局](../evidence/{name}/)

运行 `python -B tools/verify_tr14_tr15_results.py` 可离线重算主比较、全部面板单元与置信区间，只需NumPy；不加载模型、不启动对战或训练。[TR15冻结实现与复现边界](../research/training_snapshots/TR15/README.md)。
'''
    put(f'docs/{name}_FINAL_REPORT.md', report)


def main():
    assert git('rev-parse', 'HEAD') == EXPECTED
    if (HERE / 'PREPARED.json').exists():
        raise RuntimeError('Preparation already exists; inspect before overwriting')
    tool_paths = {'tools/verify_tr14_tr15_results.py', 'tools/verify_tr15_snapshot.py'}
    assert not git('diff', '--name-only')
    assert set(git('ls-files', '--others', '--exclude-standard').splitlines()) == tool_paths
    changed.update(tool_paths)
    baseline = {name: {'sha256': sha(REPO / name), 'bytes': (REPO / name).stat().st_size}
                for name in git('ls-files').splitlines()}
    (HERE / 'baseline-files.json').write_text(json.dumps(baseline, indent=2), encoding='utf-8')
    results = {n: phase(n, parent) for n, parent in [('TR14', 'TR13'), ('TR15', 'TR14')]}
    for name, result in results.items():
        final_report(name, result)
    scripts = ['run_experiment.py', 'analyze_panel.py', 'validate_ppo_resume.py', 'summarize_ppo_training.py',
               'execute_TR13.py', 'execute_TR14.py', 'execute_TR15.py', 'freeze_TR13_evaluation.py',
               'TR15_detached_executor.py', 'TR15_launch_entry.py']
    chosen = [p for folder in ['ptcg_lab', 'tests'] for p in (SNAP / folder).rglob('*.py')]
    chosen += [SNAP / 'scripts' / name for name in scripts]
    # Official wrapper code may only be duplicated if already public unchanged.
    chosen += [p for p in (SNAP / 'ptcg_lab/public_cg').glob('*.json')]
    for src in sorted(chosen):
        relative = src.relative_to(SNAP).as_posix()
        if relative.startswith('ptcg_lab/public_cg/'):
            assert (REPO / relative).read_text(encoding='utf-8-sig') == src.read_text(encoding='utf-8-sig'), 'Do not add unpublished official wrapper code'
        source_copy(src, PREFIX + '/' + relative)
    for family in ['tr14-volume-100000-endpoint', 'tr15-volume-100000-endpoint']:
        for name in ['deck.csv', 'LICENSE', 'main.py', 'spec.json', 'README.md', 'provenance.json', 'ppo-provenance.json']:
            src = ROOT / 'agents/learned' / family / name
            if src.exists():
                if src.suffix == '.json':
                    source_projection(src, f'agents/learned/{family}/{name}')
                else:
                    source_copy(src, f'agents/learned/{family}/{name}')
    state = read(ROOT / 'research/autonomy/state.json')
    for name in ['TR14', 'TR15']:
        ref = state['forward_phases'][name]['latest_full_state_audit']
        src = ROOT / ref['path']
        assert sha(src) == ref['sha256']
        value = read(src)
        keys = ['at', 'complete', 'actual_unique', 'new_unique', 'new_PPO_updates', 'latest_pending_decisions',
                'local_and_server_full_recovery_verified', 'local_full_state_recovery_verified', 'two_recovery_points_retained',
                'all_full_original_hashes_verified', 'maximum_reliable_commit_gap_seconds', 'within_800_seconds']
        projected = {k: value[k] for k in keys if k in value}
        projected.update(source_audit_sha256=ref['sha256'], full_recovery_payload_published=False)
        dest = f'evidence/{name}/recovery-acceptance-summary.json'
        jput(dest, projected)
        record(src, dest, (REPO / dest).read_bytes())
    native_src = ROOT / 'runs/20261102T024850Z_tr15-native-v41-selfplay-difference-repair-003_a674de/remote-results/TR15-native-selfplay-acceptance.json'
    native = read(native_src)
    native_public = {k: v for k, v in native.items() if isinstance(v, (str, int, float, bool)) and k not in ('host', 'user', 'root', 'project_root')}
    native_public = projection(native_public)
    jput('evidence/TR15/native-acceptance-summary.json', native_public)
    record(native_src, 'evidence/TR15/native-acceptance-summary.json', (REPO / 'evidence/TR15/native-acceptance-summary.json').read_bytes())
    reuse = ROOT / 'research/autonomy/activations/TR15-selfplay-100000-20261101/ACCEPTANCE_REUSE.json'
    cert = read(reuse)
    jput('evidence/TR15/accepted-source-hashes.json', {k: cert[k] for k in ['at', 'complete', 'recovery_index_schema', 'latest_only', 'two_recovery_points_retained', 'scientific_sources', 'phase_runtime_sources'] if k in cert})
    record(reuse, 'evidence/TR15/accepted-source-hashes.json', (REPO / 'evidence/TR15/accepted-source-hashes.json').read_bytes())
    current = read(ROOT / 'research/autonomy/CURRENT_VOLUME.json')
    old = current['pre_TR16_ledger_preserved']
    assert sha(ROOT / old['path']) == old['sha256']
    ledger = source_projection(ROOT / old['path'], 'research/autonomy/CURRENT_VOLUME.json')
    assert ledger['actual_unique_training_decisions'] == 1045844 and ledger['total_committed_PPO_updates'] == 134
    put(PREFIX + '/README.md', '''# TR15 冻结实现与复现边界

本目录来自2026-11-02成功TR15科学训练作业的不可变源码快照：完整 `ptcg_lab` 模块、对应测试以及10个通用/连续训练执行入口。包含TR13–TR15新增的继承、PPO事务、冻结自博弈、框架v2/v3、共享计时和完整状态归档实现；未复制一次性授权/激活脚本、任何原生引擎二进制或数据载荷。

目录保持原包结构，避免用旧仓库根代码冒充TR15实际执行代码。仓库根 `ptcg_lab/` 仍是历史基础快照，既有框架工程候选也保留其原版本。本目录中的服务器地址、账户和个人路径已替换成占位符；原始SHA与公开字节SHA均见根目录 `manifests/tr14-tr15-publication.json`，有替换的文件不宣称逐字节等同原运行代码。

## 科学设置

TR14沿用固定合法PPO对手；TR15使用最新冻结自身策略，每次完整PPO提交后刷新、整场BO3固定，既有FrozenOpponent采用greedy动作模式。PPO、牌组和精度保持，未启用AMP。配置见根目录 `research/autonomy/TR14-training-frozen.json` 和 `TR15-training-frozen.json`。原生环境seed未暴露，不能复现相同逐局抽牌流。

## 检查与使用

从仓库根执行 `python -B tools/verify_tr15_snapshot.py` 检查精选源码哈希与Python语法，执行 `python -B tools/verify_tr14_tr15_results.py` 重算公开统计。统计工具只依赖NumPy，不调用本目录的训练入口。

若研究训练实现，需要将本目录作为独立项目根，按自身资源与路径建立新policy/state/授权，合法取得官方CABT环境、公开上游材料和对应模型输入，再核验实际环境。原始模型、optimizer、全部RNG、league/cursor/pending和训练轨迹不公开；因此此目录不支持凭公开子集恢复原训练或精确重放。历史authority哈希和资源票据不授予运行权限。

`tests/` 含原始测试源码，一部分依赖未公开模型、原run、服务器或Windows环境，不能把输入缺失时的跳过视为通过。此次发布验证范围为文件完整性、语法和公开结局统计，不声称重跑了完整科学训练或私有恢复验收。
''')
    framework_doc = '''# TR15 框架与实际恢复验收

2026-11-01公开的v3工程候选，最初只完成本地CPU同输入固定回放验收，中位端到端耗时减少29.09%。该数值继续只代表该固定CPU工程比较，不代表GPU训练提速或棋力增益。

TR15随后在实际服务器完成native、自博弈快照刷新、精确CUDA/optimizer/全部RNG与中断恢复差异验收后才进入科学训练。使用已冻结v3开关；`capacity_transaction=False`，未启用AMP。对应实现已补入[TR15冻结源码](../research/training_snapshots/TR15/README.md)，公开的[原始工程候选](../research/framework_optimization/v3_tr13/README.md)保持独立历史版本。

精选证据：[native验收摘要](../evidence/TR15/native-acceptance-summary.json)、[已验收源码哈希](../evidence/TR15/accepted-source-hashes.json)、[终点完整恢复摘要](../evidence/TR15/recovery-acceptance-summary.json)。TR15科学终点为v54、407152有效唯一决策、pending0，13次新增完整更新；最长可靠完成提交间隔约781.16秒，满足该阶段800秒上限。完整恢复图、文件ACK与载荷继续保留本地/服务器，公开摘要不能代替这些输入。

工程启动曾出现计时记录重复初始化、存储预留接口与容量预测不匹配等失败，修复后复用未变验收，仅补必要差异。原失败及成本保留。科学终点评测仍为证据不足，不将工程通过等同模型晋级。后续TR16的计时、连接与依赖修订不在本次TR15冻结实现内。
'''
    put('docs/TR15_FRAMEWORK_ACCEPTANCE.md', framework_doc)
    readme = '''# PTCG 精选研究材料

公开仓库保留精选源码、冻结配置、实验结果、来源许可和离线统计复现材料。**本次科学结果截止TR15完整终点（2026-11-02），于2026-11-04补齐上次GitHub同步后缺失的TR14、TR15材料。** TR16属于另行授权且仍在进行的阶段，本次不发布其未完成实验结论。

**TR14、TR15均为证据不足（inconclusive），没有更新champion。** TR13此前通过学习信号门槛；独立最终池与其他晋级条件仍未完成，champion保持H002。

| 阶段 | 新增有效唯一决策 | 主模型累计 | 固定对手终点得分 | 相对父版增益（百分点）及95% CI | 八对手面板终点得分 |
|---|---:|---:|---:|---|---:|
| TR13 | 100,022 | 206,957 | 60.500% | +5.8125 [ +2.3750, +9.3125 ] | 72.250% |
| TR14 | 100,080 | 307,037 | 60.000% | −0.5000 [ −3.9375, +2.8750 ] | 72.125% |
| TR15 | 100,115 | 407,152 | 60.625% | +0.6250 [ −2.7500, +4.0000 ] | 68.875% |

主比较每策略1600完整BO3、席位800/800；八对手面板每策略800BO3、每对手100、席位50/50。预注册主门槛为增益至少5个百分点且95% CI下界大于0，20,000次完整BO3非配对bootstrap。TR14和TR15各新增2450个终点评测BO3，均正常结束；父版2400个既有BO3复用。固定主对手与当前或继承训练历史重叠，开发面板不是独立最终池，不直接代表Kaggle天梯胜率或泛化达标。

TR15改为最新冻结自身策略作对手，完整PPO更新后刷新；新增训练量和对手分布同时变化，不能分离其因果贡献。TR13–TR15是同一连续谱系，不是三个独立训练种子。全项目不同分支历史合计1,045,844个实际唯一优化决策/134次更新，当前TR15主线为407,152/54，不能把分支总量当作主模型训练量。

## 报告与下载

- **[TR15最终报告](docs/TR15_FINAL_REPORT.md)** · [机器可读结果](research/autonomy/TR15-result.json) · [冻结自博弈配置](research/autonomy/TR15-training-frozen.json) · [精简结局](evidence/TR15/)。
- **[TR14最终报告](docs/TR14_FINAL_REPORT.md)** · [机器可读结果](research/autonomy/TR14-result.json) · [固定对手配置](research/autonomy/TR14-training-frozen.json) · [精简结局](evidence/TR14/)。
- [TR13最终报告](docs/TR13_FINAL_REPORT.md) · [TR13已完成的平台试提交记录](docs/TR13_KAGGLE_TRIAL.md) · [TR12历史最终报告](docs/TR12_FINAL_REPORT.md)。
- [TR15实际冻结源码、测试与执行入口](research/training_snapshots/TR15/README.md) · [TR15实际框架与恢复验收](docs/TR15_FRAMEWORK_ACCEPTANCE.md)。
- [v3原始工程候选及本地CPU验收](research/framework_optimization/v3_tr13/README.md) · [原工程报告](research/framework_optimization/v3_tr13/REPORT.md)。原29.09%耗时改善仅对应该CPU固定回放。
- [实验结论](docs/RESULTS.md) · [复现说明](docs/REPRODUCE.md) · [公开范围](docs/DATA.md) · [来源与许可](docs/THIRD_PARTY.md)。
- [下载当前精选源码与报告ZIP](https://github.com/yongqih670-dot/ptcg-main-model-research/archive/refs/heads/main.zip)，或 `git clone https://github.com/yongqih670-dot/ptcg-main-model-research.git`。
- [文件SHA-256清单](manifests/curated-files.json) · [本次来源清单](manifests/tr14-tr15-publication.json) · [发布范围](manifests/publication-scope.json)。

```powershell
python -B tools/verify_curated.py
python -B tools/verify_tr14_tr15_results.py
python -B tools/verify_tr15_snapshot.py
```

统计工具只需NumPy，仅重算公开结局，不下载数据、不加载模型、不启动对战或训练。根目录生产代码保留历史基础快照；TR15实际实现位于独立冻结目录，二者的版本边界见复现说明。

**完整训练数据、原始回放、权重、checkpoint、optimizer/RNG和恢复归档不上传GitHub。** 原件继续保留本地和服务器；旧数据Release及附件已撤回，完整数据上传和自动重试继续禁用。历史实现、配置、验收及预算记录不构成启动训练的授权。
'''
    put('README.md', readme)
    summary = '''\n\n## 2026-11-04 补齐至TR15完整终点\n\n| 阶段 | 新增有效决策 | 主比较增益（百分点） | 八对手面板增益（百分点） | 结论 |\n|---|---:|---:|---:|---|\n| TR13 | 100022 | +5.8125 | +5.125 | 学习信号通过，未完成独立晋级 |\n| TR14 | 100080 | −0.5000 | −0.125 | inconclusive |\n| TR15 | 100115 | +0.6250 | −3.250 | inconclusive |\n\n[TR14完整报告](TR14_FINAL_REPORT.md)和[TR15完整报告](TR15_FINAL_REPORT.md)包含全部单元、置信区间和限制。TR15主线累计407152/54更新，历史全分支合计1045844/134更新；二者口径不同。TR15由固定对手改为最新冻结自身对手，缺少等预算固定对手训练对照，不能归因于自博弈或训练量单独效果。\n\n本次结果截止TR15；后续TR16另行进行中，没有在本仓库冒充已完成结论。TR15已在真实服务器通过必要native/GPU恢复差异后使用冻结v3配置，见[框架验收说明](TR15_FRAMEWORK_ACCEPTANCE.md)。此前“未部署”描述保留为旧TR12/2026-11-01工程快照的历史边界。\n'''
    put('docs/RESULTS.md', (REPO / 'docs/RESULTS.md').read_text(encoding='utf-8') + summary)
    put('docs/DATA.md', (REPO / 'docs/DATA.md').read_text(encoding='utf-8') + '\n\n2026-11-04补齐TR14、TR15：共4900个新增终点评测BO3的精简结局、冻结协议/PPO配置、报告、部署入口文本与TR15不可变源码/测试快照。父版结局复用TR13/TR14已公开终点，不另复制训练数据。完整模型和恢复载荷均未上传；服务器地址、账户和个人路径使用占位符。\n')
    put('docs/REPRODUCE.md', (REPO / 'docs/REPRODUCE.md').read_text(encoding='utf-8') + '''\n\n## TR14、TR15统计与冻结源码\n\n执行 `python -B tools/verify_tr14_tr15_results.py` 可重算两阶段全部主比较和开发面板的20,000次bootstrap，以及席位/错误/样本量检查。TR14父版复用 `evidence/TR13/`，TR15父版复用 `evidence/TR14/`；各自新增终点2450 BO3。\n\nTR15实际执行源码位于 `research/training_snapshots/TR15/`；运行 `python -B tools/verify_tr15_snapshot.py` 检查其文件哈希和语法。根目录基础生产快照与独立v3工程候选保持历史版本，不能与该冻结实现混作一个运行版本。服务器/账户/个人路径的替换已在来源清单明确记录，未替换的源码保持原字节。\n\n模型输入、optimizer、RNG、完整归档、官方原生环境和第三方模型需由有权访问者自行取得并另做环境/资源验收。公开部署入口没有对应权重，不是可直接运行的参赛模型包；统计复算与完整训练复现是不同验证范围。\n''')
    scope = read(REPO / 'manifests/publication-scope.json')
    scope.update(updated_at='2026-11-04', science_snapshot_cutoff_utc=results['TR15']['at'],
                 latest_result_report='docs/TR15_FINAL_REPORT.md', statistics_verifier='tools/verify_tr14_tr15_results.py',
                 TR14_final_evaluation_published=True, TR15_final_evaluation_published=True,
                 TR14_new_endpoint_BO3=2450, TR15_new_endpoint_BO3=2450,
                 source_code_snapshot_updated=True, latest_source_snapshot=PREFIX,
                 TR15_real_server_native_GPU_acceptance_published=True,
                 framework_v3_server_or_science_activation='historical local-only v3 candidate remains frozen; accepted TR15 deployment documented separately',
                 TR16_science_results_published=False, no_active_training_configuration_or_state_published=True)
    jput('manifests/publication-scope.json', scope)
    # The offline verifier scripts are installed next; finalization regenerates
    # the self-excluding curated hash manifest after all checks are ready.
    jput('manifests/tr14-tr15-publication.json', {
        'schema': 1, 'publication_date': '2026-11-04', 'previous_commit': EXPECTED,
        'scientific_cutoff_utc': results['TR15']['at'], 'TR14_result': 'research/autonomy/TR14-result.json',
        'TR15_result': 'research/autonomy/TR15-result.json', 'frozen_source_run_id': RUN,
        'public_snapshot': PREFIX, 'source_files': source_rows,
        'new_endpoint_outcome_rows': 4900, 'parent_outcomes_reused_without_duplication': True,
        'account_endpoint_and_personal_path_substitutions_recorded_per_file': True,
        'raw_training_replay_model_optimizer_RNG_and_recovery_payloads_uploaded': False,
        'protected_final_pool_accessed': False, 'active_training_state_or_code_modified': False,
        'TR16_result_or_code_included': False,
    })
    for p in REPO.rglob('*.py'):
        if '.git' not in p.relative_to(REPO).parts:
            ast.parse(p.read_bytes(), filename=str(p))
    (HERE / 'PREPARED.json').write_text(json.dumps({'base_commit': EXPECTED,
        'source_files': len(source_rows), 'selected_snapshot_files': len(chosen),
        'changed_paths': sorted(changed), 'TR14_and_TR15_endpoint_BO3': 4900,
        'live_training_files_modified': False}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'source_files': len(source_rows), 'selected_snapshot_files': len(chosen),
                      'changed_files': len(changed), 'new_endpoint_BO3': 4900}, ensure_ascii=False))


if __name__ == '__main__':
    main()
