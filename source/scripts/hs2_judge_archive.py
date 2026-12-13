"""Seal a human-readable development and independent judge readout."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from scripts.hs2_early_experiment import identifier
from scripts.hs2_judge_control import AUTONOMY, LOCK, STAGE, STUDY, book, load, publish, state_for_study
from scripts.hs2_judge_study import banks_by_root
from scripts.hs4_register import ref, verify


def pp(x):
    return f'{x*100:+.2f}'


def archive():
    with exclusive(LOCK):
        state=state_for_study(); phase=state['forward_phases'][STAGE]
        end=load(phase,'decision'); old=load(phase,'old_banks'); diagnosis=load(phase,'audit_readout')
        plan=load(phase,'fresh'); source=load(phase,'roster'); raw=banks_by_root(phase)
        for r in plan['runtime']:
            verify(r)
        if phase['status']!='archived' or len(raw)!=len(source['cases']):
            raise ValueError('The fresh-source experiment must be sealed with one receipt per selected source')
        for source_id,modes in raw.items():
            seeds=set(); digests=None
            for role in ('base','deep1','deep2','verify'):
                data=modes.get(role)
                if not data or data['status']!='scored':
                    continue
                a,b=[[w['seed'] for w in h] for h in data['banks']]
                if a!=b or len(a)!=len(set(a)) or set(a)&seeds:
                    raise ValueError(f'Seed coupling or independence violation for {source_id} {role}')
                seeds.update(a)
                hand=data['hand_digests']
                if digests and digests!=hand:
                    raise ValueError(f'Current hands changed across banks for {source_id}')
                digests=hand
        result=STUDY/'FINAL_READOUT.md'
        if result.exists():
            raise ValueError('The final report has already been archived')

        totals=end['diagnostic_classification']
        verified=totals.get('confirmed_reversal',0)
        excluded=totals.get('excluded_practical_reversal',0)
        unknown=totals.get('unresolved',0)
        low=sum(bool(r['adjudication'].get('small_interaction')) for r in end['roots'])
        compare=diagnosis['paired_mechanism_comparison']
        draws=compare['draw_order']; policy=compare['continuation']
        prov=end['provisional_reversal_sources']
        fact_prompts=sum(a['factual_audit']['rule_factual_prompt_agreement'].get('prompts',0) for a in diagnosis['per_source'])
        fact_exact=sum(a['factual_audit']['rule_factual_prompt_agreement'].get('exact',0) for a in diagnosis['per_source'])
        terminal_exact=sum(a['factual_audit']['fully_reproduced_terminal'] for a in diagnosis['per_source'])
        old_rows={r['source_id']:r for r in old['rows']}
        sizing={r['source_id']:r['first_grid_n_per_hand_reaching_80pct'] for r in diagnosis['sizing_each_old_source']}
        lines=['# HS2 终局裁判精度复验', '',
            f"旧 12 个局面在每手 72 对的确认批中完成 1,706/1,728 对。配对标准误最大约 8 个百分点，高于 5 个百分点的单手实用判定线。固定手牌、奖赏、原生随机种子，只重排双方未知牌库，{draws['changed_pair_difference']}/{draws['comparable']} 个比较改变了两招的终局得分差。固定同一世界与随机种子，把旧规则后继策略换成全程冻结 A 与原对手，{policy['changed_pair_difference']}/{policy['comparable']} 个比较改变了得分差。两者是各自独立的干预，次数可能重叠。",
            '',f"旧规则在其接管后的事实可见提示上复现 {fact_exact}/{fact_prompts} 个实际动作。给原生引擎提供真实根状态后，{terminal_exact}/12 条完整事实轨迹重放至终局，两次实际出招及更多的精确前缀见逐局回执。历史随机过程未恢复，完整轨迹分歧及政策敏感性不能用于证明真实反事实终局。高速执行器在另一次比较中逐臂复现了 96 个全程冻结配对。",
            '', '用旧波动估计单手世界数。下表是假定的对立效果或两手均无差异时，每手首次达到约 80% 判定概率的测算网格。测算未计截断，空格表示 2,048 对以内未达。旧局面只用于诊断和定预算。', '',
            '| 旧源 | 两手的原确认收益差 | 重排牌库改差 | 换续打政策改差 | ±15 点 | ±10 点 | 两手零差异时排除实用翻转 |',
            '|---|---|---:|---:|---:|---:|---:|']
        for r in sorted(diagnosis['per_source'],key=lambda q:identifier(q['case'])):
            k=identifier(r['case']); p=old_rows[k]; ss=sizing[k]; worlds=[w for h in r['hands'] for w in h]
            def differing(j):
                x=[w['deltas'] for w in worlds if w['deltas'][0] is not None and w['deltas'][j] is not None]
                return f'{sum(v[0]!=v[j] for v in x)}/{len(x)}'
            goals=' | '.join(str(ss[k]) if ss[k] is not None else '—' for k in
                           ('true_opposite_15pp','true_opposite_10pp','true_small_both_zero'))
            lines.append(f"| {k} | {' / '.join(pp(x['point']) for x in p['combined'])} | {differing(1)} | {differing(2)} | {goals} |")
        lines.extend(['',f"新组 {end['fresh_complete_BO3']} 场完整 BO3，先按八对手和两席平衡，再从每格抽取一个早期多龙奇二选一。{end['native_complete_pairs']:,}/{end['native_pairs']:,} 对续打中双方动作均到终局。两手的未知牌库通过共同随机顺序抽样，保持每手合法边际分布，每手内两招共用原生随机种子。处理阶段之间种子完全隔离。",
            '',f"独立确认的实用翻转 {verified} 个，排除实用翻转 {excluded} 个，其中 {low} 个可确认手牌对动作差的影响小于 10 个百分点。{unknown} 个仍未决。第一次达到翻转判据的局面 {prov} 个，只有独立复验也通过才计入确认。",
            '', (f"已开启冻结 HS2，共捕获 {end['HS2_capture_count']} 个、漏掉 {end['HS2_miss_count']} 个确认翻转。" if end['HS2_opened'] else '没有独立确认的翻转。按预注册保持冻结 HS2 的选招结果封闭，无法估计漏判率。'),
            '',f"本轮消耗 {end['actual_cost']['cpu_job_wall_hours']:.2f} CPU 作业墙钟小时。没有新增训练或正式强度赛。结论限定于冻结面板、两个指定动作和相容手牌的续打。",
            '', '[预注册](PREREGISTRATION.json) · [全部原生开发对照](DEVELOPMENT_JUDGE_ATTRIBUTION.json) · [新局逐案及回执](FINAL_RESULT.json) · [冻结 HS2 之前的终局裁判结论](TERMINAL_REFERENCE_BEFORE_HS2.json)', ''])
        result.write_text('\n'.join(lines),encoding='utf-8')
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8') as f:
            path=result.relative_to(AUTONOMY).as_posix()
            f.write(f'\n\n### HS2 终局裁判精度复验\n\n复盘旧 12 个局面后，按全程冻结裁判运行 {end["fresh_complete_BO3"]} 个独立完整 BO3 来源。确认实用翻转 {verified} 个，排除 {excluded} 个，{unknown} 个未决。见[归档]({path})。\n')
        phase['report']=ref(result)
        book(state,result)
        publish(state,phase,'archived','The native judge precision study and evidence report are sealed')
        verify(phase['report']); print(phase['report'],flush=True)


if __name__=='__main__':
    archive()
