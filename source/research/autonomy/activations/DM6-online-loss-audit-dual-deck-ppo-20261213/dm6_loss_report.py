from dm6_base import *
from collections import Counter
def pc(x):return f'{100*x:.1f}%' if x is not None else '—'
def wld(x):return f"{x['w']}–{x['l']}–{x['d']} {pc(x['strict'])}"
def rfmt(x):return f"{x['events']}/{x['observed']} {pc(x['mean'])}"
def vfmt(x):return '—' if x['mean'] is None else f"{x['mean']:.2f}（{x['observed']}）"
def render():
    with exclusive(LOCK):
        s=idle();h=phase(s);validate_no_unreconciled_remote(ROOT,s);check(h['status']=='online_statistics','not computed')
        z=load(verify(h['loss_analysis']));n=z['counts'];snap=load(verify(h['snapshot']));m=load(verify(h['manifest']));meta=m['eligible']
        p=z['periods'];allr=p['all'];y=z['by_game'];mg=z['matched'];b=snap['board'];q=snap['queries']
        lines=[]
        def line(txt):lines.append(txt.strip()+'\n')
        def table(head,rows):
            line('\n'.join('| '+' | '.join(map(str,u))+' |' for u in [head,['---']*len(head),*rows]))
        line(f"""# DM4_D1 线上实战审计

**最近 50 场胜率为 40.0%，此前 132 场为 55.3%。** 两个物理席位均回落。现有分层不支持将下滑完全解释为近期对手整体变强。公开接口没有给出每场匹配时的分数，无法精确还原每一步掉分，不能从赢输直接反推评分公式。

[官方赛场](https://www.kaggle.com/competitions/{q['slug']}/leaderboard) · [冻结快照](ONLINE_SNAPSHOT.json) · [逐场清单](DM4_EPISODE_MANIFEST.json) · [逐帧审计](DM4_REPLAY_FACTS.json) · [完整统计](DM4_LOSS_AUDIT.json)

本次官方只读查询从 {q['start']['UTC']} 到 {q['end']['UTC']}，北京时间截止 {q['end']['Beijing']}。榜单和两个提交列表在各自请求时刻独立观测。队伍 {b['our']['score']} 分，第 {b['our']['rank']} / {b['teams']}。Top 100 线为 {b['rank100']}，差 {b['rank100']-b['our']['score']:.1f} 分。至少 1100 分的队伍有 {b['at_least_1100']} 个，按更高分人数加一计算，1100 分对应第 {b['rank_if_1100']} 位。""")
        table(['提交','得分','完整公开 BO3','验证等排除','全量胜负平及胜率','最近 20','最近 50'],[[sid,t['slot']['publicScore'],t['all']['BO3'],sum(t['excluded'].values()),wld(t['all']),wld(t['last20']),wld(t['last50'])] for sid,t in snap['slots'].items()])
        line(f"""DM4 提交 59733136 核对原回执、标记、字节数及包 SHA256 为 {ANCHOR}。官方 list_submission_episodes 仅接受一个提交 ID，没有可用的分页参数。可见的 {len(meta)+len(m['excluded'])} 条中排除 1 场验证，自战、重复、未完赛、歧义记录各 0 场。只对本次可见范围负责，首场开始于 {meta[0]['createTime']}，最后一场结束于 {meta[-1]['endTime']}。按结束时间和 episode ID 排序，最早 175 场 89 胜 86 负，随后 7 场 4 胜 3 负，与先前线索一致。

元数据 {n['metadata']} 场，回放 {n['readable']} 场。失利 {n['loss_read']}/{n['loss_metadata']}，胜利 {n['win_read']}/{n['win_metadata']}。每份原始文件哈希与压缩副本可追溯。实际首步双方提交精确 60 张牌的动作验证对手牌表 {n['exact_decks']} 场，分型沿用 DM1 规则并补充其他主攻者，混轴仅代表归类。对方牌表只参与赛后分组，不向选招、战术证明或训练提供。未读取隐藏手牌、奖赏身份或未来牌序进行决策分析。

DM4 正式包在隔离目录核对 {n['official_calls']:,} 次调用，{n['exact_BO3']} 场精确匹配，动作差异 {n['actual_mismatches']} 次。双方动作不合法 {n['invalid']} 次，双 DONE 以外 {n['not_both_DONE']} 场。小局结果取自公开终局事件，先后手由每局 firstPlayer 与 TurnStart 核对，物理席位按提交 ID 和 index 映射。正式完成状态未见超时或崩溃，平台未提供独立的内部回退计数。

## 时间、席位与先后手

各格为胜–负–平和严格胜率。最近 20 场包含于最近 50 场。此前 132 场、中间 30 场、末 20 场互不重叠。""")
        table(['范围','BO3','席 0','席 1','小局','先手小局','后手小局','对手队伍均分'],[
            [label,wld(v['bo3']),*[wld(u) for u in v['bo3']['seats']],wld(v['games']),wld(v['by_first']['first']),wld(v['by_first']['second']),vfmt(v['score_proxy'])]
            for key,label in [('all','全量'),('before50','此前 132'),('older30','第 133–162'),('latest20','末 20'),('latest50','末 50'),('before20','前 162')] for v in [p[key]]])
        line('## 对手分层')
        def shows(rows):return [[label,t['BO3'],wld(t),*[wld(k) for k in t['seats']]] for label,t in rows.items()]
        table(['当前队伍分代理','全量场次','全量胜负平','席 0','席 1','前 132 场','末 50 场'],[r+[wld(p['before50']['strength'][r[0]]),wld(p['latest50']['strength'][r[0]])] for r in shows(allr['strength'])])
        line(f"独立对手提交 {z['distinct_opponents']} 个。重复交手按精确提交 ID 计算，队伍不同版本分开。对手分层采用当前队伍在快照中的最高公开分，不代表交战时分数或该提交单独的分数。")
        table(['同一提交出现次数','BO3','合计','席 0','席 1'],shows(z['repeat_groups']))
        table(['原型','场数','合计','席 0','席 1','最近 50 场'],[r+[wld(p['latest50']['archetype'][r[0]]) if r[0] in p['latest50']['archetype'] else '—'] for r in shows(allr['archetype'])])
        line('### 重复交手明细')
        table(['对手提交 ID','场数','合计','席 0','席 1'],[r for r in shows(allr['opponent']) if r[1]>1])
        line('全部对手 ID、精确牌表、分时段小局与物理席位交叉表见统计原件。')
        line('## 公开事实与动作差异')
        line(f"全量小局按自身胜败拆分，胜 {y['win']['games']} 局，败 {y['loss']['games']} 局。另按整场 BO3 结局拆分所含全部小局，包括失利系列中赢下的小局和胜利系列中输掉的小局。表中未达到观察条件的分母单列，缺失数为对应列总小局数减去实际分母。前三回合含提前结束小局，未能完成进化可能来自游戏提前结束。")
        cols=[y['win'],y['loss'],z['by_BO3']['1'],z['by_BO3']['-1']]
        head=['指标','胜小局','负小局','胜 BO3 所含小局','负 BO3 所含小局']
        facts={'dreepy3':'前三回合多龙梅西亚在场','drakloak3':'前三回合多龙奇','dragapult3':'前三回合多龙巴鲁托','not_final_by3':'前三回合有多龙奇无最终进化','evolved_any':'曾到最终进化','dive_by3':'前三回合主攻','dive_ever':'有主攻','prize_by3':'前三回合取奖','early_manual_energy':'前三回合手贴','energy2':'龙系场上至少两能量卡','early_retreat':'前三回合主动撤退','attached_first':'首个同回合贴撤时先贴','no_support3':'前三回合未用支援者','split_dive':'可见指示物中曾分投','wall':'遇到 345 前排','attack_into_wall':'向 345 前排宣告攻击','late_ex_given_eligible':'对方余 1–2 奖时备战暴露','late_play_given_menu':'对方余 1–2 奖有主菜单时主动拍辅助','no_attack':'全局未攻击'}
        table(head,[['总局数',*[a['games'] for a in cols]]]+[[label,*[rfmt(a['facts'][k]) for a in cols]] for k,label in facts.items()])
        vals={'turns':'己方回合数','first_dive':'首次 Phantom Dive 己方回合','first_prize':'首次取奖时己方累计回合','prizes_taken':'取奖','prizes_lost':'失奖','manual_attachment':'手贴','retreat':'主动撤退','attacks':'攻击声明'}
        table(['均值（实际可观察局数）',*head[1:]],[[label,*[vfmt(a['values'][k]) for a in cols]] for k,label in vals.items()])
        table(['前三回合用过支援者的局数',*head[1:]],[[label,*[a['support_games'][str(k)] for a in cols]] for k,label in [(1198,'赤松'),(1182,'老大的指令'),(1227,'莉莉艾'),(1213,'裁判'),(1231,'曙光')]])
        line('首次攻击与取奖时间只在出现该事件的小局计算。贴能和撤退按真实主菜单类型 8、12 计算，技能附能与强制换位另存。敌方剩 1–2 奖时，1071 或 140 已在备战区与主动拍下分开记录。攻击声明不保证造成有效伤害。')
        line('### 同层比较')
        line(f"按对手原型、物理席位、先后手、第几个己方回合（7 及以后合并）、回合开始时对方剩奖减己方剩奖精确分层。共 {mg['total']} 回合，{mg['candidate_cells']} 个层中 {mg['matched_cells']} 层同时有胜局和败局，按每层较少的一侧数量加权，总权重 {mg['weight']}。匹配后胜负两侧分别覆盖 {mg['matched']['win']['observations']} 与 {mg['matched']['loss']['observations']} 个回合。它们会来自相同的 BO3，且当前奖赏差已受早先决策影响，不能解释为干预效应。")
        table(['按共同层标准化','胜小局回合','负小局回合'],[[label,*[pc(mg['matched'][y0][key]) if key!='gain' else f"{mg['matched'][y0][key]:.3f}" for y0 in ('win','loss')]] for key,label in [('attack','攻击'),('dive','Phantom Dive'),('manual','手贴'),('retreat','撤退'),('support','支援者'),('boss','老大的指令'),('crispin','赤松'),('prize','有取奖'),('gain','平均取奖')]])
        line('## 公开回放案例')
        line('按类别固定取符合条件的较近案例并去重。步骤为输入帧下标，实际动作位于下一帧。可观察动作、当时奖赏、随后结果为 A 级事实。战术解释仅是线索。')
        for ex in z['examples']:
            t=ex['action'];l=ex['episode'];label=ex['label'];main='，'.join(str(k['card'] or ('攻击'+str(k['attack']) if k['attack'] else '操作'+str(k['kind']))) for k in ex['turn_actions'])
            line(f"**{label}**　[{l}](online/facts/{l}.json) 第 {ex['game']} 局，席 {ex['seat']}，第 {t['turn']} 回合（己方第 {t['own']} 回合），步骤 {ex['step']}。对阵 {ex['archetype']}，决策前己方和对手余奖 {t['prizes']}。当回合主菜单按序为 {main}。附能 {ex['attachments']}，进化 {ex['evolution']}，潜袭分配 {ex['dive']}。至下次己方回合前或终局自身净取 {ex['own_prize_change']} 奖，终局余奖 {ex['remaining']}，小局与 BO3 均{'胜' if ex['BO3_reward']==1 else '负'}。")
        line('## 结论边界')
        line('确证数据包括胜败、席位、经验证的牌表和可见动作。胜负之间的展开和拿奖差异是复盘线索，不能证明单个行动导致整场失利。交战时真实对手评分、具体评分算法的逐局增减、改招后的 BO3 结果均未知。未使用任何线上数据训练、调参、构造陪练或选择模型。')
        report=M/'DM4_LOSS_AUDIT.md'
        with report.open('x',encoding='utf8') as file:file.write('\n'.join(lines)+'\n')
        h['loss_report']=ref(report);h['status']='online_sealed'
        publish(s,'DM4 public loss audit sealed. Deterministic same-turn audit only before registration.')
        print(h['loss_report'])
if __name__=='__main__':render()
