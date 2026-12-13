"""Archive the readable mechanism list and a hash-bound negative stage receipt."""
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_loss_control import LOSS
from scripts.hs4_loss_pair_control import load,publish
from scripts.hs4_register import ref,verify
from scripts.hs4_value_control import LOCK


NAMES={'energy_before_finish':'攻击或结束前先贴能','damage_target':'优先选剩余血量不超过 30 的伤害目标',
       'attack_damage':'改用牌面伤害达到对方当前血量的攻击','bench_before_finish':'攻击或结束前先下基础宝可梦',
       'draw_before_finish':'低手牌时攻击或结束前先使用抽牌'}


def signed(value):
    return '—' if value is None else f'{100*value:+.2f}'.replace('-','−')


def interval(values):
    return '—' if values is None else f'{signed(values[0])} 至 {signed(values[1])}'


def comparison(value,key='CI95'):
    if value is None:
        return '—'
    mean=value.get('mean',value.get('mean_score_difference'))
    return f'{signed(mean)}（{interval(value.get(key))}）'


def summary(screen,pair,inventory,usage):
    matched=screen['metrics']; tested=pair['mechanisms']; selected=pair['one_mechanism_selected']
    inv=inventory['totals']; total=inv['BO3']; fp=inv['known_canonical_slots']
    win,loss,draw=(sum(v.get(key,0) for v in inv['cohort_outcomes'].values()) for key in ('win','loss','draw'))
    opponents=inventory['opponents']; same_deck=sum(r['same_deck_in_training_panel'] for r in opponents.values())
    used_in_training=sum(r['same_opponent_id_in_last_ppo_ledger'] for r in opponents.values())
    lines=['# 冻结 A 的共性败因审计','',
        f'共盘点 {total:,} 场冻结 A 的完整 BO3，包含 {loss:,} 场失利、{win:,} 场获胜和 {draw:,} 场平局。覆盖 {len(opponents)} 个对手，两席各 {total//2:,} 场。回放压缩内容无重复。{fp:,} 场已有标准化轨迹指纹，未发现重复，其余 {total-fp:,} 场只有压缩内容的全量查重证据。开发样本来自两个赛程，固定 {screen["development_BO3"]} 场，均通过标准化轨迹查重，且没有进入先前 HS4 组件拟合。',
        '',
        f'{len(opponents)} 个评测对手中，{same_deck} 个的牌组出现在 A 训练对手配置中，{used_in_training} 个对手身份出现在 A 末段 PPO 的实际日志中。完整档案有 {inv["prior_HS4_component_training_sources"]} 场曾被其他 HS4 组件拟合使用。','',
        '| 合法替代动作 | 每百场触发（开发来源数） | 每百场败／胜 BO3 触发 | 可比单局的败局触发超额（95% 区间，百分点） | 配对模拟终局收益（同时区间，百分点） |',
        '| --- | ---: | ---: | ---: | ---: |']
    order=sorted(matched,key=lambda m:matched[m]['risk_BO3_rate']['mean'],reverse=True)
    for name in order:
        m=matched[name]; adjusted=comparison(m['adjusted_excess_risk_on_game_losses'])
        if name in tested:
            q=tested[name]; simulated=comparison(q['evaluators']['combined'],'CI_familywise_95')
        else:
            simulated=f"未入选（{m['risk_BO3']} 场，最低 35）" if m['risk_BO3']<35 else '未进入配对面板'
        rates=(100*m[k]['mean'] for k in ('risk_BO3_rate','risk_in_BO3_losses','risk_in_BO3_wins')); main,loss,win=rates
        lines.append(f"| {NAMES[name]} | {main:.2f}（{m['risk_BO3']}） | {loss:.2f}／{win:.2f} | {adjusted} | {simulated} |")
    lines+=['','胜负比较按对手、席位、回合和动作前奖赏及资源分层。表中的调整值是匹配局势下的触发差；较高触发频率也可能来自场面和回合选择。原始 BO3 触发率与匹配的单局差值使用不同分母。']
    if tested:
        lines+=['','在每个抽中的来源 BO3 中，每类机制只改一个合法动作。两条路径共享对手手牌公开抽样、未来随机流和后续策略。冻结 A 续走我方当前回合，随后按固定模拟策略推进。旧对手回应和规则回应分配相同数量的评分世界，主结果使用两臂均到终局的配对。区间按完整源 BO3 聚类并调整三项预留比较。对手、席位、事实赛果分层保存在配对结果中。','',
            '| 替代动作 | BO3／对手数 | 原生支持／终局成对覆盖 | 两席收益（百分点） | 旧回应／规则回应收益（百分点） | 全样本截断上下界（百分点） |',
            '| --- | ---: | ---: | ---: | ---: | ---: |']
        for name,q in tested.items():
            main=q['evaluators']['combined']; old,rules=(q['evaluators'][n] for n in ('old_responder','rule_responder'))
            seats='／'.join(signed(q['strata']['candidate_seat'].get(str(s),{}).get('mean_score_difference')) for s in (0,1))
            lines.append(f"| {NAMES[name]} | {main['BO3']}／{len(q['successful_opponents'])} | {100*q['native_coverage']:.2f}%／{100*main['terminal_coverage']:.2f}% | {seats} | "
                         f"{signed(old['mean_score_difference'])}／{signed(rules['mean_score_difference'])} | {interval(main['paired_terminal_worst_best_bounds'])} |")
        lines+=['','抽样时没有使用事后赛果。下表给出事实失利子组的样本量，并列出双方都到达终局的模拟配对中平均多拿的奖赏张数。','',
            '| 替代动作 | 事实败／胜 BO3 | 己方当回合 | 对手下一回合 | 己方随后回合 |',
            '| --- | ---: | ---: | ---: | ---: |']
        for name,q in tested.items():
            outcome=q['strata']['result']; deltas=q['evaluators']['combined']['terminal_paired_tactical_deltas']
            counts='／'.join(str(outcome.get(k,{}).get('BO3',0)) for k in ('loss','win'))
            prizes=[deltas[k] for k in ('turn_0_own_net_prizes','turn_1_opp_net_prizes','turn_2_own_net_prizes')]
            cells=' | '.join('—' if value is None else f'{value:+.3f}'.replace('-','−') for value in prizes)
            lines.append(f'| {NAMES[name]} | {counts} | {cells} |')
    lines+=['']
    if selected:
        lines.append(f'{NAMES[selected]}通过开发门槛，进入单一修复的独立验证。正式 BO3 胜率要等正式赛程确认。')
    else:
        lines.append('当前没有通过预注册门槛的单步修复。主门槛要求模拟终局点估计至少 +2.5 个百分点、同时区间下界大于零、充分覆盖，且两个固定对手续走策略下均为正。未开始修复训练、独立留出和正式 BO3。')
    if usage:
        lines+=['',f"本轮计入 {usage['CPU_seconds']/60:.1f} 分钟 CPU，GPU 为零。正式 BO3 为零。"]
    return '\n'.join(lines)+'\n'


def archive():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='no_component_admitted':
            raise ValueError('Negative closure requires the sealed admission result')
        verified={k:read_json(verify(phase[k])) for k in ('inventory','screen','pair_results','protocol')}
        pair=verified['pair_results']
        if pair['one_mechanism_selected'] or pair['fresh_holdout_opened'] or pair['formal_BO3']:
            raise ValueError('A mechanism has qualified for later stages')
        used=state['budget_used']; baseline=phase['baseline_budget_used']
        usage={'CPU_seconds':(used['cpu_job_wall_hours']-baseline['cpu_job_wall_hours'])*3600,
            'GPU_job_wall_hours':used['gpu_job_wall_hours']-baseline['gpu_job_wall_hours'],
            'raws':used['executed_research_experiments']-baseline['executed_research_experiments']}
        out=LOSS/'LOSS_MECHANISMS.md'
        with out.open('x',encoding='utf-8',newline='\n') as stream:
            stream.write(summary(verified['screen'],pair,verified['inventory'],usage))
        target=LOSS/'LOSS_CLOSURE.json'
        inputs=('original_screen_protocol','protocol','inventory','development_sources','screen','paired_sources',
            'fixture','development_metrics','development_attempt','pair_results','budget_amendment')
        atomic_json(target,{'at':utcnow(),'classification':'no_reproducible_single_action_admitted','loss_list':ref(out),
            'evidence':{k:phase[k] for k in inputs if k in phase},'usage':usage,'optimizer_steps':0,
            'fresh_holdout_BO3':0,'formal_BO3':0,'champion_changed':False,'new_science_active':False})
        phase.update(status='closed_no_component_admitted',loss_list=ref(out),closure=ref(target))
        publish(state,'CLOSED','Frozen A loss hypotheses archived; no repair passed the development gate',began,[out,target])
        print(json.dumps(read_json(target)),flush=True)


if __name__=='__main__':
    archive()
