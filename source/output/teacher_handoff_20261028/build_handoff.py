from pathlib import Path
import ast
import hashlib
import html
import json
import shutil
import zipfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
PACK = OUT / 'PTCG_teacher_handoff_20261028'
PDFDIR = ROOT / 'output' / 'pdf'
RUN = '20261027T160313Z_tr11-authorized-second-posix-fixed_1eae55'
SNAP = ROOT / 'runs' / RUN / 'source'
PACK.mkdir(exist_ok=True)
PDFDIR.mkdir(exist_ok=True)

def read(rel):
    return json.loads((ROOT / rel).read_text(encoding='utf-8-sig'))

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def write(rel, value):
    p = PACK / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

metrics = read(f'runs/{RUN}/metrics.json')
cfg = metrics['actual_config']
protocol = read('research/autonomy/activations/TR12-volume-320768-20261028/TR12_PROTOCOL.json')
result = read('research/autonomy/TR11-result.json')
continuation = read('research/autonomy/latest-continuation.json')
state = read('research/autonomy/state.json')
now = datetime.now(timezone.utc).isoformat()
evidence_paths = [
    f'runs/{RUN}/metrics.json', 'research/autonomy/TR11-result.json',
    'research/autonomy/activations/TR12-volume-320768-20261028/TR12_PROTOCOL.json',
    'configs/training/tr12_volume_320768.json',
    'configs/evaluation/tr12_primary_template.json',
    'configs/evaluation/tr12_development_template.json',
    'research/environment/manifest.json',
    'research/autonomy/engineering/TR12-archive-full-state-completion-20261028.json',
]
write('references/evidence_index.json', {
    'created_at_utc': now, 'scope': 'Read-only handoff; evidence remains in existing project',
    'files': [{'path': p, 'sha256': sha(ROOT / p)} for p in evidence_paths]
})
write('references/baseline_parameters.json', {
    'reference_only_not_a_runner_config': True, 'source_run_id': RUN,
    'description': 'Completed TR11 actual settings; TR12 inherits scientific settings and full state.',
    'architecture': metrics['inheritance']['architecture'],
    'critic': 'blind', 'precision': 'FP32 model; conditional categorical probabilities use FP64',
    'seed': cfg['seed'], 'workers': cfg['workers'], 'sampling_device': cfg['sampling_device'],
    'ppo': cfg['ppo'], 'league': cfg['league'],
    'original_bundle_sha256_not_the_continuation_checkpoint': cfg['parent_model_sha256'],
    'TR11_endpoint_model_sha256': result['model_sha256'],
    'TR12_parent_full_state': protocol['parent_full_state'],
    'TR12_absolute_unique_endpoint': protocol['absolute_unique_endpoint'],
    'TR12_additional_actual_unique_decisions': protocol['additional_actual_unique_decisions']
})
write('references/verified_results.json', {
    'source_run_id': RUN, 'TR11_classification': result['classification'],
    'TR11_counts': result['counts'], 'TR11_parent_score': result['parent_score'],
    'TR11_endpoint_score': result['endpoint_score'], 'TR11_contrast': result['contrast'],
    'TR11_diagnostic_reliability': result['diagnostic_reliability'],
    'TR12_status_snapshot_at': continuation['at'],
    'TR12_verified_new_actual_unique_decisions': continuation['TR12_verified_new_actual_unique_decisions'],
    'TR12_verified_lineage_actual_unique_decisions': continuation['TR12_verified_lineage_actual_unique_decisions'],
    'TR12_archive_and_recovery_snapshot': continuation['TR12_archive_and_recovery'],
    'snapshot_not_live_process_status': True, 'package_created_at_utc': now,
    'live_status_authority': 'research/autonomy/state.json plus terminal/process identity evidence'
})
write('templates/experiment_request.json', {
    'schema': 'teacher_experiment_request_v1', 'is_template': True,
    'executable': False, 'status': 'DRAFT_NOT_REGISTERED',
    'experiment_title': None, 'research_question': None, 'parent_run_id': None,
    'parent_full_checkpoint_sha256': None, 'single_primary_variable': None,
    'controlled_factors': ['opponents/decks', 'engine', 'model architecture', 'PPO settings unless primary variable'],
    'training_budget': {'actual_unique_decisions': None, 'gpu_job_hours_cap': None, 'raw_runs_cap': None},
    'evaluation_plan': {'complete_BO3_per_arm': None, 'balanced_seats': True, 'opponents': [],
                        'policy_seed': None, 'native_seed_control_verified': False,
                        'bootstrap_samples': 20000, 'success_gate': None},
    'requested_timing': ['wall', 'restore', 'collect', 'update', 'checkpoint', 'archive', 'shared_resource_wait'],
    'notes': 'Fill and hand to the existing controller. A separate hypothesis needs its own scope/budget; current TR12 allowance is not reusable authorization.',
    'controller_fills_before_launch': ['registered_id', 'full input hashes', 'current admission', 'absolute deadline', 'verified prior terminal identity']
})
write('templates/result_record.json', {
    'is_template': True, 'run_id': None, 'parent_checkpoint_sha256': None,
    'code_sha256': None, 'config_sha256': None, 'engine_manifest_sha256': None,
    'actual_unique_new_decisions': None, 'sampled_decisions': None, 'new_PPO_updates': None,
    'completed_BO3': None, 'incomplete_BO3_excluded': None,
    'timing_seconds': {'job_wall_all_attempts': None, 'restore': None, 'collect': None, 'update': None,
                       'checkpoint': None, 'archive': None, 'shared_resource_wait': None,
                       'unattributed_or_overlapping': None},
    'training_decisions_per_job_wall_second': None,
    'evaluation': {'score': None, 'parent_score': None, 'gain': None, 'gain_ci95': None,
                   'invalid_actions': None, 'timeouts': None, 'errors': None, 'fallbacks': None},
    'classification': None, 'limitations': [], 'checkpoint_archive_verified': None,
    'note': 'null means not measured. Preserve failures, all attempts and actual whole-BO3/minibatch overshoot.'
})
source_names = ['rl_core.py', 'rl_collector.py', 'rl_engine_worker.py', 'rl_sampling.py',
                'rl_league.py', 'token_features.py', 'train_ppo.py', 'evaluate.py',
                'training_checkpoint.py', 'checkpoint_refs.py', 'archive_barrier.py', 'ppo_accounting.py']
source_manifest = []
for name in source_names:
    p = SNAP / 'ptcg_lab' / name
    target = PACK / 'source_reference' / 'ptcg_lab' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    content = p.read_bytes()
    ast.parse(content)
    target.write_bytes(content)
    source_manifest.append({'source': str(p.relative_to(ROOT)).replace('\\', '/'),
                            'copy': str(target.relative_to(PACK)).replace('\\', '/'),
                            'sha256': sha(target)})
write('references/source_manifest.json', {'baseline_run': RUN, 'purpose': 'Source reading excerpts; not a complete importable runtime', 'files': source_manifest})
env = read('research/environment/manifest.json')
write('references/environment_reference.json', {
    'purpose': 'Reference only. Reuse the accepted shared-server runtime; do not install this Windows CPU lock over it.',
    'local_controller_python_version': env.get('python_version'),
    'local_controller_packages': env['packages'],
    'TR11_verified_linux_engine': {k: {'sha256': v['sha256']} for k,v in metrics['engine']['files'].items()},
    'server_runtime_location': 'Existing owned HDD2 project .venv; controller resolves the actual per-run interpreter and manifest',
    'package_version_alone_is_not_an_engine_identity': True
})
shutil.copyfile(ROOT / 'research/environment/requirements-cabt.lock', PACK / 'references/requirements-local-CPU-reference.lock')

helper = '''"""Read-only handoff checks. Python standard library only; no training or network."""
import argparse
import hashlib
import json
from pathlib import Path

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("verify", help="Verify only files included in this handoff")
    status = sub.add_parser("status", help="Read local controller metadata; does not prove process liveness")
    status.add_argument("--project-root", type=Path, required=True)
    run = sub.add_parser("run", help="Print whitelisted fields from an existing run")
    run.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "verify":
        root = Path(__file__).resolve().parents[1]
        records = read(root / "MANIFEST.json")["files"]
        failures = []
        for item in records:
            p = (root / item["path"]).resolve()
            if not p.is_relative_to(root.resolve()) or not p.is_file():
                failures.append(item["path"])
                continue
            if hashlib.sha256(p.read_bytes()).hexdigest() != item["sha256"]:
                failures.append(item["path"])
        print(json.dumps({"checked": len(records), "failures": failures, "scope": "package integrity only"}, ensure_ascii=False, indent=2))
        return 1 if failures else 0
    if args.command == "status":
        base = args.project_root / "research" / "autonomy"
        s = read(base / "state.json")
        c = read(base / "latest-continuation.json")
        active = s.get("active_job") or {}
        value = {"current_phase": s.get("current_phase"), "last_run_id": s.get("last_run_id"),
                 "recorded_active_run_id": active.get("run_id"), "continuation_snapshot_at": c.get("at"),
                 "continuation_phase": c.get("current_phase"),
                 "TR12_verified_lineage_decisions_snapshot": c.get("TR12_verified_lineage_actual_unique_decisions"),
                 "note": "Metadata only. Main controller must verify current process/service identity before starting or stopping."}
    else:
        m = read(args.run_dir / "metrics.json")
        keys = ["complete", "training_only", "scientific_training", "model_sha256", "unique_PPO_trained_decisions",
                "new_actual_unique_PPO_decisions", "new_PPO_updates", "new_complete_BO3", "new_sampled_decisions",
                "collect_seconds_this_attempt", "update_seconds_this_attempt", "series_count", "wins", "draws", "losses",
                "score_with_errors_counted_as_losses", "errors", "invalid_actions", "timeouts"]
        value = {"run_id": args.run_dir.name, "metrics": {k: m[k] for k in keys if k in m},
                 "note": "Missing fields mean not reported in this file; metrics.complete alone is not a terminal identity proof."}
    print(json.dumps(value, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
'''
(PACK / 'tools').mkdir(exist_ok=True)
(PACK / 'tools/handoff_readonly.py').write_text(helper, encoding='utf-8')

# A single structured document drives both the PDF and the editable HTML.
pages = []
def page(title, subtitle, blocks):
    pages.append((title, subtitle, blocks))
def p(t): return ('p', t)
def h(t): return ('h', t)
def code(t): return ('code', t)
def table(rows, widths=None): return ('table', rows, widths)

page('PTCG 基础框架实验交接', '共享服务器版 · 2026-10-28 · 配套资料包 v1', [
    p('交接结论：基础训练、完整 BO3 评测与状态归档已经实际跑通，可以作为老师参与实验的基础。当前 TR12 仍在继续完善恢复与运行流程；已有结果尚未证明训练后的模型显著变强。'),
    h('这份资料怎样使用'),
    p('先看第 2-3 页了解模型与固定参数，再按第 4 页进入现有项目。老师提出实验问题、检查结果，由现有主训练对话统一登记和排期。共享服务器仍保持一个控制器、一个重计算任务。'),
    table([['内容', '已核实情况'],
           ['训练流程', '官方引擎生成完整 BO3；CPU 采样，GPU 做 PPO 更新。'],
           ['已完成基线', 'TR11 新增 16,391 个实际唯一训练决策；血缘累计 49,173，累计 8 次 PPO 更新。'],
           ['TR11 效果', '父版得分 53.5%，终点 55.75%；增益 2.25 个百分点，95% CI 为 -4.75 至 9.25 个百分点，结论为证据不足。'],
           ['TR12 快照', '10 月 28 日 17:41（北京时间）归档记录：血缘累计 73,900；完整 CPU 恢复通过；当时 GPU 差异验收仍待完成。此处不代表实时运行状态。'],
           ['优化分支', '已有本地验证材料；各项是否上线以当前主控制器的验收记录为准。']], [95, 395]),
    h('资料包的范围'),
    p('附阅读版 PDF/HTML、12 个训练框架源码节选、固定参数与环境参考、实验登记/结果模板、只读结果查询工具、SHA256 清单。运行继续复用现有项目的完整代码、环境、权重和归档；本包不是独立部署镜像。'),
    p('可对老师这样说明：“老师，基础训练和评测流程已经跑通了，我整理了固定配置、代码入口和实验交接说明。您可以先看基线并提出实验配置，咱们在现有共享服务器上统一排期跑，结果按完整 BO3 统计。当前模型效果还在验证。”'),
])
page('基础框架如何工作', '模型、数据流与代码阅读顺序', [
    p('官方 CABT 引擎 → 当前玩家可见 observation → 特征编码与合法动作选择 → 完整 BO3 轨迹 → PPO 更新 → 完整状态 checkpoint → 本地归档确认 → 独立评测。'),
    p('本机负责实验登记、独立评测、结果分析和归档；共享服务器负责对局采样和 PPO。当前诊断只对一个冻结的合法 PPO 对手训练，不能把它描述为已经接入多对手并行自博弈。'),
    table([['模块（相对项目根目录）', '用途'],
           ['ptcg_lab/rl_engine_worker.py', '隔离运行官方引擎，通过进程通信收发状态与动作。'],
           ['ptcg_lab/token_features.py', '把可见 observation 编码为模型输入。'],
           ['ptcg_lab/rl_core.py', '模型继承、条件动作概率、GAE、PPO 损失与优化器。'],
           ['ptcg_lab/rl_collector.py', '采样完整 BO3，整理学习者决策与奖励。'],
           ['ptcg_lab/rl_league.py', '冻结对手、牌组和历史策略管理。'],
           ['ptcg_lab/train_ppo.py', '采样与更新主循环；受控 runner 的内部执行模块。'],
           ['ptcg_lab/training_checkpoint.py', '保存与恢复完整训练状态。'],
           ['ptcg_lab/ppo_accounting.py', '实际唯一训练决策计数，避免重复计算 epoch。'],
           ['ptcg_lab/evaluate.py', '完整 BO3 评测与可靠性指标。'],
           ['scripts/run_experiment.py', '正式统一入口：登记、快照、时限、预算和作业生命周期。']], [224, 266]),
    h('模型与信息边界'),
    p('继承的 Transformer：宽度 256、4 层、8 个注意力头、FFN 512；使用 blind critic。动作按合法选择逐步生成，多选动作需要累计条件概率。actor 与当前 critic 只使用玩家可见信息；回放中的隐藏牌不可作为训练特征。'),
    p('source_reference 中的源码来自已完成 TR11 的不可变快照，仅用于阅读对照。它没有打包全部导入依赖，不应复制覆盖正在运行的主线。模型本体位于现有项目 agents/frozen/ppo-zero-anchor/ptcg/rl/model.py；公开 PPO 血缘及署名保留在原包 LICENSE / provenance.json。'),
])
page('固定基线与训练量口径', '参数来自 TR11 实际运行配置；TR12 继承科学设置', [
    table([['项目', '固定值'],
           ['采样 / 精度 / 种子', '单环境；CPU 采样，GPU 更新；FP32 模型；policy seed 230101。'],
           ['学习率', 'actor 1e-5；value head 1e-4；共享主干不重复加入优化器。'],
           ['回报 / GAE', '胜 +1、负 -1、平 0；gamma = 1.0，lambda = 1.0。'],
           ['PPO', 'clip 0.2；epochs 2；entropy 0.01；value loss 0.5。'],
           ['梯度 / KL', 'max grad norm 0.5；target KL 0.02。'],
           ['采样批次 / minibatch', '目标 8192 个完整轨迹学习者决策；minibatch 256，原有内存回退 128/64。'],
           ['训练对手', '固定合法 PPO 对手；其他历史/最新学习者分支权重为 0。'],
           ['续训状态', 'actor、critic、optimizer、全部 RNG、league、cursor、pending 一起继承。']], [132, 358]),
    h('TR12 只改变进一步训练量'),
    p('TR11 完整终点为 49,173 个实际唯一决策、8 次更新。TR12 新增目标 320,768，固定绝对终点 369,941。完整 BO3 / minibatch 跨过目标时记录实际值；中间 checkpoint 用于健康检查和恢复，不据其中间成绩选择模型。'),
    h('三个数字不要混淆'),
    p('采样决策：环境收集到的决策。实际唯一训练决策：首个 epoch 中被成功优化覆盖的唯一决策。PPO 更新：训练循环完成的一批更新，不等于一次 minibatch 优化步骤，也不等于训练决策数。'),
    p('以 TR11 为例：新增采样 19,492 个决策，其中实际唯一训练 16,391 个；新增 3 次 PPO 更新。不能把两个 epoch 相加当成双倍训练量，也不能在每段续训重复累计父版的 32,782 个决策。'),
    p('baseline_parameters.json 保存完整 PPO/对手参数与哈希。里面的原始 bundle 哈希仅标识初始公开模型；TR12 的恢复父状态是 TR11 完整 checkpoint，不能只拿原始 model.pt 当续训起点。'),
])
page('老师如何使用现有共享服务器', '复用已验收环境；启动仍从本地控制端发起', [
    table([['位置', '用途'],
           ['本地 D:/project', '控制器、有效 policy/state、完整归档、结果读取及独立评测。'],
           ['服务器 HDD2 专属项目目录', '现有已验收 Python/CABT/CUDA 环境与受控训练作业。准确路径由现有控制端配置读取。'],
           ['research/autonomy/state.json', '当前阶段与作业记录；是否仍在运行还须核验进程/服务身份。'],
           ['research/autonomy/latest-continuation.json', '最近交接快照；其中时间决定信息的新旧。'],
           ['runs/<run_id>/', 'config、source、metrics、日志、终态证据和归档索引。']], [213, 277]),
    h('可直接运行的只读命令'),
    p('以下命令在资料包解压目录运行。Python 3.9+ 即可，工具仅使用标准库，不连接服务器、不加载权重、不占用 GPU。'),
    code('python -B tools/handoff_readonly.py verify\npython -B tools/handoff_readonly.py status --project-root "D:/project"\npython -B tools/handoff_readonly.py run --run-dir "D:/project/runs/<已有run_id>"'),
    p('verify 检查资料包完整性；status 要在可访问本地控制工作区的位置运行；run 将占位符替换为已完成实验目录。若老师只收到压缩包，可先看 references/verified_results.json。'),
    h('正式启动流程'),
    p('老师填写 experiment_request.json → 交给现有主训练对话 → 控制器检查上一任务终态、剩余预算与空闲 GPU → 生成并绑定正式配置/票据 → 启动 → 归档与评测。当前 TR12 只授权训练量诊断；其他变量实验须另行明确范围与预算。'),
    p('下面是控制端入口的命令形状，供核对流程，不是当前可直接启动的配置。配置路径、时限和登记信息由控制器确定；不要直接调用 train_ppo 内部模块。'),
    code('.venv/Scripts/python.exe -B scripts/run_experiment.py --config <已登记远端配置.json> --label <实验名> --hypothesis <假设说明> --wall-seconds <有效票据秒数> --research'),
    p('现有范围：一个重任务，启动时空闲的 GPU 4-7 单卡，优先 6/7；当前 TR12 初始 3 CPU / 32 GiB。服务器项目含旧只读副本总量上限 80 GiB，64 GiB 预警，物理空闲至少 20 GiB。登录使用已有授权账户；本资料不包含凭证，也不变更目录权限。'),
])
page('实验怎么设计、怎么判断结果', '先冻结问题与样本数，再训练和评测', [
    h('老师需要确认的五项'),
    p('①想检验的问题与唯一主要变量；②父 checkpoint 与代码版本；③固定对手、牌组、训练量和总耗时上限；④独立评测样本数、席位分配与成功门槛；⑤结果如何分类和归档。对应 templates/experiment_request.json。'),
    h('当前 TR12 已冻结的评测'),
    table([['评测部分', '安排与用途'],
           ['可靠性初检', '终点策略 50 个完整 BO3，25/25 席位；检查错误、非法动作、超时、内部随机回退。'],
           ['主要对照', 'TR11 父版与 TR12 终点各 1600 BO3，各 800/800 席位；对同一固定训练对手，共 3200 BO3。'],
           ['开发面板', '8 对手 × 3 策略（终点/TR11/release anchor）× 100 BO3，每格 50/50 席位，共 2400 BO3。'],
           ['合计', '5650 完整 BO3。终点权重在训练完成后绑定；不靠追加样本追求显著。'],
           ['主要门槛', '得分增益至少 0.05，且 95% CI 下界大于 0；20000 次完整 BO3 bootstrap。']], [110, 380]),
    p('BO3 指一个完整三局两胜系列，可能在两局结束。得分通常按胜=1、平=0.5、负=0计算；保留错误并按既定口径处理。上述 53.5% / 55.75% 是评测得分率，不能在未核对平局数时简单叫作纯胜率。'),
    h('结论分四类'),
    p('改进：通过预先规定的统计与可靠性门槛。退步：有足够证据支持下降。证据不足：区间仍跨越零或未达到目标幅度。无效实验：运行、数据或协议问题使结果不可解释。框架能运行和模型已变强是两个不同结论。'),
    p('原生引擎未暴露可控 seed，设置 policy seed 不等于所有对局都可逐步配对复现。训练对手上的提高也不等于泛化变强；应完整报告训练对手重叠限制。开发面板不替代最终独立晋级要求，最终保留池不用于这次开发诊断。'),
    p('复现首先锁定代码、环境、模型、对手、牌组与输入哈希，并保存整场 BO3 结果。不要只比较一条 loss 曲线或挑选表现最好的中间 checkpoint。'),
])
page('结果读取、耗时记录与交接清单', '每次运行形成可审查的证据', [
    table([['文件或记录', '阅读重点'],
           ['config.json / source / environment.json', '本次实际输入、不可变代码和环境身份。'],
           ['metrics.json / progress.json', '实际训练量、更新次数、阶段耗时、完成状态；缺字段不代表值为 0。'],
           ['remote-terminal.json / attempts.json', '服务终态身份、失败/重试历史和累计费用。'],
           ['online-archive / 恢复报告', '哈希、完整归档 ACK、两个可靠恢复点。'],
           ['评测分析与完整对局记录', '父版/终点评分、增益区间、错误、失败对局和局限。']], [215, 275]),
    h('记录训练耗时'),
    p('总耗时包括准备、恢复、采样、更新、checkpoint、传输归档、共享资源等待、失败与重试。主指标为“新增实际唯一训练决策 / 全部相关作业墙钟秒数”。GPU 更新耗时很短，不代表全流程很快。'),
    p('分段计时要说明是否重叠：异步归档可能与其他阶段并行，不能把各项直接相加。尚未测量的时间填 null；无法归因的差额保留为未归因，不能全部解释成磁盘瓶颈。结果模板已预留这些字段。'),
    h('在段间优化'),
    p('先让当前段按冻结设置结束，核验终态并归档，再根据实测瓶颈选择优化。涉及数值、采样顺序、精度或对手分布的变化需要相应验证；TR12 中保持原科学设置。600 秒最长 checkpoint 间隔、两个可靠恢复点与完整 ACK 约束继续执行。'),
    h('交接时确认'),
    p('老师已收到资料包；能读取需要的结果目录；确认唯一控制器和排期；实验表已填写；父 checkpoint 和环境身份明确；先使用已有结果核对读取流程。若需新增零更新健康检查，由控制器判断是否必要并登记，避免重复做已通过的同输入验收。'),
    h('附件与来源'),
    p('references/evidence_index.json：原始证据路径与 SHA256。references/baseline_parameters.json：固定参数。references/verified_results.json：已核实结果快照。templates/：可填写表单。source_reference/：TR11 源码导读。tools/handoff_readonly.py：只读工具。MANIFEST.json：本资料包清单。'),
    p('环境参考中的 lock 是本地 Windows CPU 环境，不是共享服务器 CUDA 安装命令。继续使用已验收服务器环境，以实际引擎文件哈希核对版本。关于后续训练是否已启动、计时功能是否已接入，应查询最新主控制器记录；本资料不代替实时状态。'),
])

css = '''body{font:16px/1.7 "Microsoft YaHei",sans-serif;color:#1b2a3b;max-width:1000px;margin:45px auto;padding:0 28px}h1{color:#143755;font-size:30px}h2{color:#176879;font-size:20px}section{border-top:3px solid #176879;margin-top:48px;padding-top:20px}small{color:#526577}table{border-collapse:collapse;width:100%;font-size:14px}td,th{border:1px solid #d7e1e7;padding:10px;text-align:left}th{background:#eaf2f6}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf2f5;padding:14px;font-size:13px}p{margin:12px 0}@media print{section{break-before:page}section:first-child{break-before:auto}}'''
parts = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>PTCG 基础框架实验交接</title><style>'+css+'</style><body>']
for title, subtitle, blocks in pages:
    parts.append('<section><h1>'+html.escape(title)+'</h1><small>'+html.escape(subtitle)+'</small>')
    for block in blocks:
        typ = block[0]
        if typ == 'table':
            parts.append('<table>')
            for idx,row in enumerate(block[1]):
                tag='th' if idx==0 else 'td'
                parts.append('<tr>'+''.join(f'<{tag}>{html.escape(v)}</{tag}>' for v in row)+'</tr>')
            parts.append('</table>')
        else:
            tag={'p':'p','h':'h2','code':'pre'}[typ]
            parts.append(f'<{tag}>{html.escape(block[1])}</{tag}>')
    parts.append('</section>')
parts.append('</body></html>')
(PACK / 'PTCG_基础框架实验交接.html').write_text(''.join(parts), encoding='utf-8')
(PACK / 'README_先读我.txt').write_text('''PTCG 基础框架实验交接（现有共享服务器）

1. 先读 PTCG_基础框架实验交接.pdf 或 HTML。
2. 在解压目录运行：python -B tools/handoff_readonly.py verify
3. 使用 references/verified_results.json 查看已有结果；在原控制端可用 status / run 子命令读取最新文件。
4. 老师填写 templates/experiment_request.json，由现有主训练对话核对范围并统一排期。

这是交接资料包，复用现有完整项目。source_reference 为已完成 TR11 的 12 个源码节选，不是可独立导入运行的完整代码库。本包没有环境镜像、模型权重、服务器凭证或最终保留评测池。
本包不会启动或修改训练。正式训练与评测使用现有受控 runner；新的实验变量不自动获得 TR12 的预算授权。
环境 lock 仅供核对本地 CPU 环境，不能覆盖共享服务器 CUDA 环境。
数值快照日期见对应 JSON；实时状态必须读取本地控制端记录并核验服务身份。
''', encoding='utf-8')

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
pdfmetrics.registerFont(TTFont('CN', 'C:/Windows/Fonts/msyh.ttc', subfontIndex=0))
pdfmetrics.registerFont(TTFont('CNB', 'C:/Windows/Fonts/msyhbd.ttc', subfontIndex=0))
styles={
    'title': ParagraphStyle('title',fontName='CNB',fontSize=22,leading=31,textColor=colors.HexColor('#143755'),spaceAfter=7),
    'sub': ParagraphStyle('sub',fontName='CN',fontSize=9,leading=14,textColor=colors.HexColor('#526577'),spaceAfter=16),
    'p': ParagraphStyle('p',fontName='CN',fontSize=10,leading=16,spaceAfter=9,wordWrap='CJK'),
    'h': ParagraphStyle('h',fontName='CNB',fontSize=12,leading=18,spaceBefore=5,spaceAfter=5,textColor=colors.HexColor('#176879')),
    'cell': ParagraphStyle('cell',fontName='CN',fontSize=9,leading=14,wordWrap='CJK'),
    'head': ParagraphStyle('head',fontName='CNB',fontSize=9,leading=14,wordWrap='CJK'),
    'code': ParagraphStyle('code',fontName='CN',fontSize=8,leading=12,wordWrap='CJK',backColor=colors.HexColor('#edf2f5'),borderPadding=7,spaceBefore=4,spaceAfter=12),
}
pdfpath=PDFDIR / 'PTCG_基础框架实验交接_20261028.pdf'
story=[]
for index,(title,subtitle,blocks) in enumerate(pages):
    if index:story.append(PageBreak())
    story.extend([Paragraph(html.escape(title),styles['title']),Paragraph(html.escape(subtitle),styles['sub'])])
    for block in blocks:
        typ=block[0]
        if typ=='table':
            rows=[[Paragraph(html.escape(v),styles['head' if i==0 else 'cell']) for v in row] for i,row in enumerate(block[1])]
            tbl=Table(rows,colWidths=block[2] or [150,340],hAlign='LEFT')
            tbl.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eaf2f6')),
                ('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),0.4,colors.HexColor('#d7e1e7')),
                ('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),
                ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
            story.extend([tbl,Spacer(1,10)])
        else:story.append(Paragraph(html.escape(block[1]).replace('\n','<br/>'),styles[typ]))
def footer(canvas,doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor('#cbd7df'))
    canvas.line(48,40,A4[0]-48,40)
    canvas.setFont('CN',8)
    canvas.setFillColor(colors.HexColor('#526577'))
    canvas.drawString(48,26,'PTCG 研究框架 | 共享服务器交接 | 2026-10-28')
    canvas.drawRightString(A4[0]-48,26,str(doc.page))
    canvas.restoreState()
SimpleDocTemplate(str(pdfpath),pagesize=A4,rightMargin=50,leftMargin=50,topMargin=42,bottomMargin=53,
                  title='PTCG 基础框架实验交接',author='PTCG 项目').build(story,onFirstPage=footer,onLaterPages=footer)
shutil.copyfile(pdfpath,PACK/'PTCG_基础框架实验交接.pdf')
write('MANIFEST.json', {'created_at_utc':now,'files':[
    {'path':str(p.relative_to(PACK)).replace('\\','/'),'bytes':p.stat().st_size,'sha256':sha(p)}
    for p in sorted(PACK.rglob('*')) if p.is_file() and p.name!='MANIFEST.json']})
zip_path=OUT / 'PTCG_基础框架资料包_20261028.zip'
with zipfile.ZipFile(zip_path,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for f in sorted(PACK.rglob('*')):
        if f.is_file():z.write(f,str(f.relative_to(OUT)))
print(json.dumps({'pdf':str(pdfpath),'zip':str(zip_path),'source_files':len(source_manifest),'zip_bytes':zip_path.stat().st_size},ensure_ascii=False))
