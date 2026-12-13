"""Archive a measured stop for the prospective public KO-target study."""
from pathlib import Path
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import ref, verify
from scripts.ko_guard_control import STAGE, publish
from scripts.ko_guard_fixture import STUDY
from scripts.looking_prior_control import GIB, LOCK, state_for_study


def interval(result):
    if result is None or result['point'] is None:
        return '无可估配对'
    lo, hi = (100 * x for x in result['censoring_inclusive_95'])
    return f"{100 * result['point']:+.2f} [{lo:+.2f}, {hi:+.2f}]"


def archive():
    state = state_for_study()
    phase = state['forward_phases'][STAGE]
    if phase['status'] != 'development_not_admitted':
        raise ValueError('Closing on failed development gates requires completed terminal results')
    census = read_json(verify(phase['visible_census']))
    result = read_json(verify(phase['development_result']))
    if result['admitted_to_conditional_hand_confirmation']:
        raise ValueError('Passing development requires further work')
    study_sources = census['complete_source_BO3']
    tables = {'guard_vs_base_changed': '公开条件实际改招，相对 DH1-off',
              'guard_vs_base_all': '全部可选局面，相对 DH1-off',
              'prize_vs_base_changed': '只按即时奖赏选招，相对 DH1-off',
              'guard_vs_prize_disagreement': '两种选招分歧，公开条件相对只看奖赏',
              'pivot_exposed': '只看奖赏会留下原招击倒的进化支点',
              'charged_front_exposed': '保留带足能量的反击前排且有可被抓的后排',
              'same_prize_single_target_swap': '奖赏相同且只对换一个击倒目标'}
    table = ['| 对比 | 新来源中的可用局面 | 配对终局差和 95% 区间，百分点 |', '|---|---:|---:|']
    for key, label in tables.items():
        endpoint = result['endpoints'][key]
        table.append(f"| {label} | {endpoint['all_counted_roots'] if endpoint else 0} | {interval(endpoint)} |")
    report = STUDY / 'ANALYSIS.md'
    decision_path = STUDY / 'STAGE_DECISION.json'
    if report.exists() or decision_path.exists():
        raise FileExistsError('Preserve the original closure')
    fee = state['budget_used']['cpu_job_wall_hours'] - phase['initial_budget']['cpu_job_wall_hours']
    known = census['root_status'].get('covered', 0)
    candidates = sum(census['root_status'].values())
    world_stats = result['world_accounting']
    guarded = [row for row in result['case_details'] if 'guard_vs_base_changed' in row['membership']]
    points = [(row['score_weight'], row['comparison']['guard_vs_base']) for row in guarded]
    signs = Counter('positive' if group['paired_point'][0] > 0 else 'negative' if group['paired_point'][0] < 0
                    else 'tie' for _, group in points)
    remainder = [(weight, group['paired_point'][0]) for weight, group in points if group['conservative_95'][0] <= 0]
    other_point = sum(weight * value for weight, value in remainder) / sum(weight for weight, _ in remainder) if remainder else None
    sensitivity = (f'事后敏感性检查去掉两个单源保守下界为正的来源，余下 {len(remainder)} 个来源的加权点估计为 {100 * other_point:+.2f} 个百分点。'
                   if other_point is not None else '')
    report.write_text('\n'.join([
        '# 公开信息能否识别必须保留的击倒目标', '',
        f'完成 {study_sources} 场独立原生完整 BO3，八个对手和两个物理席位等额。共有 {candidates} 个可以比较击倒集合的根，{known} 个通过短程核验。'
        f'按公开判据改招的来源为 {census["guard_changed_sources"]}/{study_sources}，与只看奖赏方案分歧的来源为 {census["guard_disagreement_sources"]}/{study_sources}。 '
        '[可见输入核验](VISIBLE_CANDIDATE_CENSUS.json)', '',
        f'用冻结原生面板和真实合法动作续打。{result["sampled_effects"]} 个计分根来自 {result["source_count_with_scores"]} 场独立新来源，使用两批独立抽样，'
        f'{world_stats.get("complete",0)}/{world_stats.get("worlds",0)} 对得到双方终局。差值为模拟单局终局分数，按完整源 BO3 在对手与席位内重抽，保留截断上下界。'
        '表中局面数来自完整新来源普查，计分抽样按入样概率加权。 [终局结果](TERMINAL_DEVELOPMENT_RESULT.json)', '',
        *table, '',
        f'两批均正且保守区间和收益线也通过的公开改招来源有 {result["both_public_banks_robust_positive"]} 个。'
        f'33 个实际改招来源的点估计为 {signs["positive"]} 正、{signs["negative"]} 负、{signs["tie"]} 平。'
        f'{sensitivity}'
        '既有准入要求至少 12 个、覆盖至少 4 个对手和两席各至少 4 个。实际改招和全部可选局面的实用收益线分别为 +2.5 和 +0.25 个百分点，保守区间下界须为正。'
        '公开判据未通过完整开发准入。原生核验中，基线与只看奖赏的击倒、奖赏和立即终局均复现 2,080/2,080，公开改招的相同校验复现 1,056/1,056。'
        '机制子组的效果来自完整分配差异，适用范围是冻结面板和所评分的公开信号。 [门槛和分组](PREREGISTRATION.json) [终局明细](TERMINAL_DEVELOPMENT_RESULT.json)', '',
        f'原有策略端点保持封存。训练更新、候选独立留出和正式赛均为零。已登记的 CPU 作业墙时合计 {fee:.2f} 小时。 [阶段归档](STAGE_DECISION.json)', '',
    ]), encoding='utf-8')
    atomic_json(decision_path, {'at': utcnow(), 'classification': 'fresh_native_terminal_evidence_insufficient_for_admission',
        'achieved_strength_target': False, 'protocol': phase['protocol'], 'visible_census': phase['visible_census'],
        'terminal': phase['development_result'], 'report': ref(report), 'actual_new_full_source_BO3': study_sources,
        'candidate_action_holdout_BO3': 0, 'formal_BO3': 0, 'training_updates': 0,
        'stopping_evidence': result['decision'], 'run_receipts': phase['runs'],
        'descriptive_sensitivity': {'guard_change_root_signs': signs, 'point_after_removing_individually_positive_bounds': other_point,
                                    'remaining_scored_sources': len(remainder), 'used_for_admission': False},
        'budget_charged_before_sealing': {key: state['budget_used'][key] - val for key, val in phase['initial_budget'].items()
                                         if isinstance(val, (int, float))}})
    state['budget_used']['new_workspace_artifacts_gib'] += (decision_path.stat().st_size + report.stat().st_size) / GIB
    phase['decision_receipt'] = ref(decision_path)
    publish(state, phase, 'terminal_evidence_archived_no_admission', 'Preserve fresh paired outcomes and the unchanged DH1-off checkpoint')
    print(phase['decision_receipt'], flush=True)


if __name__ == '__main__':
    with exclusive(LOCK):
        archive()
