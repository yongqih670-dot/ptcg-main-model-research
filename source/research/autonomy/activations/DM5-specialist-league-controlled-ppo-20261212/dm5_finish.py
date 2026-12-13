"""Render DM5 exclusively from verified receipts. No jobs or external access."""
from dm5_base import *
import math
from decimal import Decimal,ROUND_HALF_UP
def num(x,n=2):
    val=Decimal(str(round(float(x),10))).quantize(Decimal('1').scaleb(-n),rounding=ROUND_HALF_UP)
    return f'{val:.{n}f}'
def percent(x,n=2):return num(100*x,n)+'%'
def bound(xs,factor=100):return '['+', '.join(num(x*factor) for x in xs)+']'
def score(row,k='score'):return percent(row[k])+' '+bound(row[k+'_CI'])
def delta(row):return ('+' if row['pp']>1e-9 else '')+num(row['pp'])+' '+bound(row['CI95_pp'],1)
def record(x):return f"{x['wins']}–{x['losses']}–{x['draws']}"
def end():
    s=idle();h=phase(s);validate_no_unreconciled_remote(ROOT,s)
    check(h['status']=='reporting' and not s['active_run_id'] and not s['active_job'] and not (A/'job.lock').exists(),'not idle')
    def readkey(k):return load(verify(h[k]))
    z=readkey('stats');bc=readkey('BC_report');g=readkey('admission');q=readkey('selection');t=readkey('budget_report')
    val=readkey('release');par=load(verify(val['exact_parity']));sv=readkey('server_idle');loc=readkey('local_idle')
    audit=readkey('audit');prot=readkey('protocol');eng=readkey('engineering_acceptance');pr=readkey('parent')
    match=readkey('diagnosis')['matchups'];ppo=load(verify(h['charts']['summary']))
    C=readkey('frozen_C');panels={k:load(M/f'PANEL_{k}.json') for k in 'ABCDE'}
    results={k:load(verify(audit['PPO'][k]['PPO'])) for k in 'AB'}
    check(all(obj==load(M/('PPO_RESULT_'+k+'.json')) for k,obj in results.items()),'result drift')
    check(all(verify(z['panels'][k])==M/f'PANEL_{k}.json' for k in panels),'panel sources')
    check([v['BO3'] for v in panels.values()]==[2400,1800,3600,2000,1000] and all(v['zero_protocol_failures'] and v['zero_replacements'] and not any(v[k] for k in ['illegal','crash','timeout','random_fallback']) for v in panels.values()),'formal')
    check(all(g[k]['admit'] and g[k]['zero_illegal_crash_timeout_random_fallback'] and g[k]['BO3']==200 and bc[k]['selected_pass']==2 and bc[k]['model_sha256']==g[k]['model'] for k in GROUPS),'BC')
    check(eng['passed'] and eng['cold']['passed'] and eng['bindings']['scientific_credit']==0 and len(eng['bindings']['fixed_loaded'])==16,'engineering')
    check(z['overlap']['B_no_own_BC_or_PPO_deck'] and z['overlap']['C_independent_of_current_policy_identities'] and not C['replacements'] and not C['protected_test_pool_access'],'panels')
    check(h['uploads']==0 and not h['upload_allowed'] and q['chosen']==ARMS[2]==val['selected'] and q['tiebreak'] and q['status']==val['status']=='NOT_PROMOTED' and not any(v['passed'] for v in q['gates'].values()),'selection')
    check(readkey('promotion')['Kaggle_uploads']==val['Kaggle_uploads']==0 and val['passed'] and val['model_sha256']==ppo['B']['endpoint']['sha256'] and val['exact_deck_sha256']==D1 and par['exact'] and par['unique_complete_replays']==30 and val['complete_official_BO3']==10,'release')
    check(verify(val['archive']).stat().st_size==val['bytes'] and val['MiB']<197.7 and val['maximum_package_CPU_seconds_per_round']<300,'deployment')
    check(not sv['active_project_processes'] and not sv['own_running_services'] and sv['all_cgroups_empty'] and sv['all_project_locks_released'] and loc['job_lock_absent'] and not loc['workers'],'stop')
    check(min(t['local_free_bytes'],t['server_free_bytes'],shutil.disk_usage(ROOT).free)>20*GIB and t['totals']==s['budget_used'],'budget')
    check(s['goal_status']=='paused' and load(LP)['NT1_still_paused'] and load(LP)['PB2_D_TIGHT_KO_FORMAL']['stop_archive_status']=='sealed','frozen')
    for link in [h['activation'],h['authority'],h['cohort'],h['schedule'],h['compiled_receipt'],h['baseline_parity'],h['original_AB'],*h['exports'].values(),*h['leagues'].values(),*h['charts'].values(),*h['indices'].values(),val['package_code'],val['manifest'],prot['binding_text']]:verify(link)
    report=[]
    def line(text):report.append(text.strip()+'\n')
    def table(head,rows):
        data=[head,['---']*len(head),*rows]
        check(all(len(u)==len(head) for u in data),'columns')
        line('\n'.join('| '+' | '.join(map(str,u))+' |' for u in data))
    line("""# DM5 专精联盟对照实验报告

**结论为 NOT_PROMOTED，保留 DM4_D1 和 DM3_D1。** 预注册主比较中，专精联盟 B 相比原联盟 A 在独立策略面板 C 低 1.33 pp，95% CI 为 [−4.83, +2.17] pp。直接内战 B 得分 50.8%，区间包含 50%。本次观察不足以支持 B 整体更强，也不能据此断言专精陪练无效。

A 和 B 对 DM4 的直接胜率分别为 51.2% 和 49.0%，都未达到晋级要求。两者综合得分的绝对差只有 0.0542 pp，按冻结规则以面板 E 决胜，选 B v200 做本地封存和部署验收。未更新 champion，上传 0 次，未更换任何线上席位。DM4 提交 59733136、DM3 提交 59696926 的身份沿用原正式回执，DM2 已退出。本阶段未刷新天梯。

## 一、设计和证据边界

本次仅比较联盟整体配置。A 续用 DM4 联盟，B 同时改变对手权重、强历史模型和三套 BC 陪练。无法将差值单独归因于某一位陪练。两分支采用相同终止条件、同一份起点和同一份驱动程序，按 A 封存后再 B 的顺序单卡运行。各有一条训练轨迹。正式终点固定，未用评测挑选中间模型。

[直接指令](DIRECT_USER_INSTRUCTION.txt) · [启动回执](ACTIVATION.json) · [冻结协议](FROZEN_PROTOCOL.json) · [冻结赛程](FROZEN_EVALUATION_SCHEDULE.json) · [独立面板](FROZEN_INDEPENDENT_POLICY_PANEL_C.json) · [父本](PARENT_FULL_STATE_BINDING.json) · [工程验收](DM5_ENGINEERING_ACCEPTANCE.json)

复核 DM4 两段共 443 个保留对象。采用 v110、generation 20、cursor 3670、待优化对象为空的完整终点。既有 3,003 BO3 和 766,713 个有效决策只进入谱系。DM4 旧 spec 的 v20 字段未用于恢复，原件保留。两个分支各自从新增计数 0 开始，完整继承 actor、盲 critic、Adam 及动量、Python / NumPy / Torch CPU 与 CUDA 随机状态、并行采样器和 91 个 v20 至 v110 的历史快照。按分支隔离对象、日志和新增历史，固定 DM4 与动态自身快照分开绑定。""")
    table(['身份','绑定值'],[['父 run',RUN],['模型 SHA256',MODEL],['恢复点','dm4-objects/checkpoint-00020.pt'],['恢复点 SHA256',CHECK],['精确 D1 SHA256',D1],['陪练共享起点 SHA256',SHARED]])
    line("""官方原生引擎在 CPU 并行采样，GPU 上以 CUDA FP32 优化。AMP 和 TF32 均关闭。全程使用 D1、纯模型贪心评测，不加入补能规则、搜索或奖励塑形。学习率分别为 1e−5 和 1e−4，γ 和 GAE λ 均为 1，clip 0.2，2 epoch，熵系数 0.01，价值系数和梯度范数上限均 0.5，目标 KL 0.02，rollout 至少 8,192 个完整决策，minibatch 256，终局胜平负奖励为 +1、0、−1。

差异验收加载 16 个不同固定对手绑定，检查快照和分片版本、跨段计数、行为概率重算及同输入冷恢复。900 秒窗口完成 110 BO3，折合 440 场/小时。含收尾共 111 场，完成 3 次隔离更新。重复完整更新的模型、Adam 和随机状态最大差异为 0，容差 5e−6。工程样本和权重均未计入科学训练。

## 二、三套专精陪练

复用 DM3 原冻结 8,075 / 1,009 / 1,009 场训练、验证、未开测试划分。校验来源 ZIP、回放哈希、完整 BO3 胜方席位及动作合法性，只使用部署可见信息。未打开测试回放或项目最终池。三套数据量与预期一致。独立复制共享 actor，分别新建 Adam，以 3e−5 学习率、梯度范数上限 0.5、完整小局教师强制训练全部 actor 参数。独立 value head 不更新。按验证 NLL 在第二遍不高于第一遍时选第二遍，三套均选第二遍。""")
    names=['S1 火焰鸡多龙','S2 长耳兔雪妖女','S3 皮皮 TeraBox']
    table(['陪练','精确牌表','训练 / 验证 BO3','训练 / 验证小局','验证 NLL 起点 → 1 → 2','GPU 秒'],[
        [label,k,' / '.join(str(bc[k]['train_validation_BO3'][p]) for p in ('train','validation')),' / '.join(str(bc[k]['corpus'][p]['actor_games']) for p in ('train','validation')),' → '.join(num(x,6) for x in bc[k]['NLL']),num(bc[k]['GPU_seconds'],3)] for k,label in zip(GROUPS,names)])
    table(['陪练','非强制曝光每遍 / 两遍','优化步','梯度范数均值 / 峰值','曝光/秒','显存峰值 GiB','模型 SHA256'],[
        [label,f"{v['corpus']['train']['nonforced']} / {sum(x['nonforced_exposures'] for x in v['passes'])}",v['steps'],f"{v['gradient_mean']:.3f} / {v['gradient_max']:.3f}",num(v['whole_job_nonforced_train_exposures_s']),num(v['GPU_peak_bytes']/GIB),v['model_sha256']] for label,v in zip(names,[bc[k] for k in GROUPS])])
    table(['陪练','席 0 胜负平','席 1 胜负平','严格胜率及 95% CI','达到 50% / 55%','准入及 B 权重'],[
        [label,*[record(u) for u in g[k]['by_seat']],score(g[k],'strict'),'是 / 是' if g[k]['at_least_55'] else '否 / 否','通过，'+str(prot['weights_pct']['B'][GROUPS[k]])+'%'] for k,label in zip(GROUPS,names)])
    def transition(k,f):
        x=g[k]['averages_per_game']
        return ' → '.join((percent if f=='developed' else num)(x[w][f]) for w in ['shared','specialist'])
    table(['共享 → 专精','小局数','前三己方回合主要攻击手在场率','攻击/局','主攻手攻击/局','取得奖赏/局'],[[label,g[k]['averages_per_game']['shared']['games'],*[transition(k,f) for f in ('developed','attacks','main_attacks','prizes')]] for k,label in zip(GROUPS,names)])
    line("""每套对同牌表共享模型打 200 场，含初始场面与提前结束小局。三套无非法、崩溃、随机回退或超时，均满足验证 NLL 改善和得分率至少 45% 的运行门槛，B 未触发回退。S1、S2 区间下界超过 50%。S3 虽然多攻击，主攻次数和拿奖反而减少，尚无增强证据。S2 的两席分别 69% 和 65%，优先推荐作为后续第二主力的研究候选。其同牌表优势尚不能外推为跨环境优势。

[队列](FROZEN_SPECIALIST_BC_COHORT.json) · [训练](SPECIALIST_BC_REPORT.json) · [准入](SPECIALIST_ADMISSION.json)

## 三、联盟与 PPO 终点

[联盟 A](TRAIN_LEAGUE_A.json) 和 [联盟 B](TRAIN_LEAGUE_B.json) 的每一槽按实际模型和牌表双重绑定。下表列权重百分数，历史快照在各自分支内均匀抽样。""")
    weights={k:{**v,'latest_self':15,'history_self':10} for k,v in prot['weights_pct'].items()}
    check(all(sum(x.values())==100 for x in weights.values()),'weights')
    table(['对手','A %','B %'],[[j,weights['A'].get(j,0),weights['B'].get(j,0)] for j in sorted(set().union(*weights.values()))])
    for k in 'AB':
        v=ppo[k];o=v['overall'];u=results[k];prev=u['model_health'][-2]
        check(prev['total_DM5_BO3']<3000 and o['overall']['n']>=3000 and o['unique']>=700000 and not u['pending_objects'] and not v['reductions'] and o['max_ratio_diff']<=1e-6 and v['max_gap']<=800 and load(verify(v['cold']))['passed'],'PPO')
        check(v['endpoint']==u['endpoint'] and len(u['model_health'])==v['updates'] and len(u['history_models'])==91+v['updates'],'run count')
    def metric(label,fn):return [label,*[fn(v,v['overall'],results[k]) for k,v in ppo.items() if k in 'AB']]
    check(list(ppo)==['A','B'],'summary order')
    table(['指标','A 原联盟','B 专精联盟'],[metric(*x) for x in [
        ('终点版本',lambda v,o,u:'v'+str(v['version'])),('前一边界 BO3 / 决策',lambda v,o,u:' / '.join(str(u['model_health'][-2][f]) for f in ('total_DM5_BO3','total_DM5_unique'))),
        ('新增完整 BO3',lambda v,o,u:o['overall']['n']),('新增有效唯一决策',lambda v,o,u:o['unique']),('完整更新 / 优化步',lambda v,o,u:f"{v['updates']} / {o['steps']}"),
        ('GPU 作业小时',lambda v,o,u:num(v['GPU_seconds']/3600,5)),('场/小时',lambda v,o,u:num(v['BO3_hour'])),('决策/小时',lambda v,o,u:num(v['unique_hour'])),
        ('平均 KL',lambda v,o,u:num(o['means']['approx_kl'],7)),('最终熵',lambda v,o,u:num(v['last_entropy'],6)),('KL 早停次数',lambda v,o,u:o['kl_stops']),
        ('首 epoch / 全更新覆盖',lambda v,o,u:' / '.join(percent(o['means'][key]) for key in ('successful_first_epoch_fraction','successful_full_update_fraction'))),
        ('首批比率最大偏差',lambda v,o,u:o['max_ratio_diff']),('CPU/GPU logp 绝对差最大值',lambda v,o,u:f"{o['logp_max']:.8g}"),
        ('各轮 P99 的最大值',lambda v,o,u:f"{max(r['sampler_learner']['p99_abs'] for r in u['model_health']):.8g}"),
        ('逐决策加权平均绝对差',lambda v,o,u:f"{sum(r['sampler_learner']['mean_abs']*r['sampler_learner']['decisions'] for r in u['model_health'])/o['unique']:.8g}"),
        ('显存峰值 GiB',lambda v,o,u:num(u['GPU_peak_bytes']/GIB)),('采样 / 重算 / 前反传秒',lambda v,o,u:' / '.join(num(u['timing'][j],1) for j in ('parallel_native_collection','GPU_behavior_recompute','GPU_PPO_forward_backward'))),
        ('持久化秒',lambda v,o,u:num(u['durable_seconds'])),('最大可靠提交间隔秒',lambda v,o,u:num(v['max_gap'],3)),
        ('恢复点代次 / 游标',lambda v,o,u:' / '.join(str(u['latest_recovery_point'][j]) for j in ('generation','cursor'))),
        ('历史模型数',lambda v,o,u:len(u['history_models'])),('冷恢复',lambda v,o,u:'双点通过，状态完全一致'),('终点 SHA256',lambda v,o,u:v['endpoint']['sha256']),
        ('最终恢复点 SHA256',lambda v,o,u:u['latest_recovery_point']['sha256'])]])
    line("""两支都在首个同时跨过 3,000 BO3 和 700,000 个有效决策的完整更新停止。只计算首 epoch 实际优化覆盖的唯一决策。采样侧与学习侧的 logp 差值沿用 DM4 诊断口径，最大值均略超过 1e−4。实际数值门禁用 GPU 重算旧行为 logp 后的首批比率偏差，上限 1e−6，两支均为 0。无降档、重复更新或 KL 早停。每支一张净执行未超过 28,800 秒的科学票据。各阶段耗时取自内部计时，不相加代替实际作业墙钟。

### 训练过程

每段按完整更新分割，均值按更新等权。各段的胜率描述实际采样分布，包含随机采样动作，不能用来代替相同对手下的正式贪心评测。""")
    table(['分支与更新','BO3','有效决策','严格胜率','均 KL','均熵','策略损失','价值损失','梯度范数'],[
        [f"{k} {w['updates'][0]}–{w['updates'][1]}",w['overall']['n'],w['unique'],percent(w['overall']['strict']),*[num(w['means'][key],6) for key in ('approx_kl','entropy','policy_loss','value_loss','grad_norm')]] for k,v in ppo.items() for w in v['sections']])
    for k,v in ppo.items():
        line('#### '+k+' 分支训练胜率，括号内为 BO3 数')
        table(['槽位','前段','中段','后段','全段席 0','全段席 1'],[
             [op,*[percent(x['strict'],1)+' ('+str(x['n'])+')' for x in [*[a['opponents'][op]['both'] for a in v['sections']],y['0'],y['1']]]] for op,y in v['overall']['opponents'].items()])
    line("""两组总胜率均先小幅回落再恢复，未观察到持续爬升。A 对共享纯多龙上升，但对长耳兔从 65.6% 降至 55.8%。B 对最新快照从 35.2% 升至 44.6%，对 S2 则从 46.6% 降至 37.1%。B 后段平均 KL 略升但没有触发优化中止。两组对训练墙牌的胜率都很低。对手分布和硬件共享条件不同，不能将吞吐差距归因于联盟强弱。

逐更记录和分席位数据见 [A 原始结果](PPO_RESULT_A.json)、[B 原始结果](PPO_RESULT_B.json) 和 [训练汇总](PPO_TRAINING_SUMMARY.json)。

![两分支训练对照](PPO_TRAINING_COMPARISON.png)

![A 训练健康](PPO_HEALTH_A.png)

![A 分对手训练胜率](PPO_TRAIN_OPPONENT_WIN_RATES_A.png)

![B 训练健康](PPO_HEALTH_B.png)

![B 分对手训练胜率](PPO_TRAIN_OPPONENT_WIN_RATES_B.png)

## 四、三臂五面板评测

DM4_D1 评测臂在原上传包相同 30 场完整回放上的 7,455 个决策与历史包全部一致。两支封存后本机正式执行 2,400 + 1,800 + 3,600 + 2,000 + 1,000 = 10,800 场。另有准入 600 场与部署 10 场，均未混入正式分数。全程未出现非法、崩溃、随机回退、超时或样本替换。

每个对手与物理席位内独立重抽整场 BO3，共 20,000 次。严格胜率为胜场除以总场数，得分率给平局半分。除注明外表格列得分率，括号内为 95% CI，差值以百分点 pp 表示。原生引擎未提供严格配对种子，策略种子不能确保双方遇到相同随机世界。区间只针对本次固定终点评测样本，未估计不同训练随机种子的变异。唯一主要比较为 C 上 B 减 A，其他结果均属次要或探索性。对 C 三组差值作 Bonferroni 敏感性分析后，B 减 A 的区间为 [−5.67, +2.92] pp。

[统计总表](STATISTICAL_COMPARISON.json) · [A](PANEL_A.json) · [B](PANEL_B.json) · [C](PANEL_C.json) · [D](PANEL_D.json) · [E](PANEL_E.json)""")
    def effects(mapping,labels):
        rows=[]
        for k,label in labels:
            v=mapping[k];n=v['unweighted_counts'][ARMS[0]]['BO3'] if 'unweighted_counts' in v and ARMS[0] in v['unweighted_counts'] else '加权'
            if k in ('Top-10','Top-30'):n=800
            if k=='composite':n=2600
            rows.append([label,n,*[score(v['arms'][arm]) for arm in ARMS],*[delta(v['differences'][key]) for key in ('A-DM4','B-DM4','B-A')]])
        table(['比较','各臂场次','DM4 %','A %','B %','A−DM4 pp','B−DM4 pp','B−A pp'],rows)
    effects(z['comparisons'],[('A','A 主流'),('Top-30','A Top-30'),('Top-10','A Top-10 探索'),('B','B 留出牌表'),('C','C 独立策略'),('composite','综合')])
    line("""综合得分按 A、B、C 分别加权 30%、20%、50%。两种环境权重只复用面板 A 的对局。沿用 2026-11-16 冻结快照，按被覆盖槽位归一化，不能代表当前天梯。Top-30 覆盖 17,065 / 17,335，地鼠权重为 7,132 / 17,065。Top-10 覆盖 7,218 / 7,218，地鼠权重为 635 / 7,218。Top-30 加权点估计上升与非地鼠整体下降可以同时成立。""")
    table(['对手牌表前缀','Top-30 计数','探索 Top-10 计数'],[[k,*[z['weights'][f]['counts'][k] for f in ('Top-30','Top-10')]] for k in z['weights']['Top-30']['counts']])
    line('### 重叠检查')
    table(['训练分支','评测面板','同牌表数','同模型数','同策略槽位数'],[[b,j,sum(x['same_PPO_deck'] for x in rows.values()),sum(x['same_PPO_model'] for x in rows.values()),sum(bool(x['exact_policy_slots']) for x in rows.values())] for b,item in z['overlap']['arms'].items() for j,rows in item.items()])
    line("""B 面板六套精确牌表与本次 PPO 训练对手及 BC 己方教师均零重叠，但各有五个对手复用训练模型权重，且面板此前已用于 DM3、DM4。C 严格排除本次对手的实际策略身份，四个神经网络核对文件和 tensor 语义哈希，两个规则对手核对代码及依赖，未启用候补。其中三套牌表与本次训练重叠。PB2-C、PB1 等存在历史共用祖先、架构或开发使用，不能宣称历史数据全部独立。""")
    table(['C 对手','类型','原型','牌表前缀','模型或主代码 SHA256'],[[x['id'],x['kind'],x['archetype'],x['exact_deck_sha256'][:12],x['model_sha256'] or x['main_sha256']] for x in C['opponents']])
    oppnames=dict(zip('27d93fec501f 43e36f74babd 5f11d3b72fed 6237e143a5c3 6d5d118c8d17 888f4a92d894 cabd798b2c01 deffb774eab7 3a66bfdc8a48 9fc23c2b3b1b aa954ea019ea b450c2ddc428 ddb0c0c25290 f7a11c26ea3e'.split(),'皮皮 纯多龙 地鼠 火焰鸡多龙 呆呆王 DM2镜像 胡地 长耳兔 纯草 火焰鸡多龙 呆呆王 地鼠 纯多龙 岩殿居蟹'.split()))
    for k in 'ABC':
        line('### 面板 '+k+' 逐席位胜–负–平与严格胜率')
        arms=panels[k]['by_arm']
        table(['对手','物理席位','DM4','A','B'],[[(oppnames.get(opp,'')+' '+opp).strip(),seat,*[record(x)+' '+percent(x['strict'],1) for x in (arms[w][opp][seat] for w in ARMS)]] for opp in arms[ARMS[0]] for seat in ['0','1']])
    line('正式样本只有一场平局，来自 DM4 对面板 B 呆呆王的席 0。DM4 在该面板严格胜率为 68.50%，得分率为 68.58%。物理席位不等同于实际先后手。')
    line('### 面板 D 和 E 直接对战')
    table(['对战','席位','胜–负–平','严格胜率及 CI','得分率及 CI'],[[label,seat,record(row),score(row,'strict'),score(row)] for k,arm,label in [('D',ARMS[1],'A 对 DM4'),('D',ARMS[2],'B 对 DM4'),('E',ARMS[2],'B 对 A')] for seat in ('0','1','both') for row in [z[k][arm][seat]]])
    line('### 关键分组')
    effects(z['groups'],[('moles','两套地鼠'),('excluding_moles','其余十二套'),('pure_dragapult','三套纯多龙'),('blaziken','两套火焰鸡多龙'),('lopunny','长耳兔'),('clefairy','皮皮'),('grass_seat_0','纯草席 0'),('grass_seat_1','纯草席 1'),('wall','岩殿居蟹'),('C_neural','C 神经网络'),('C_rule','C 规则')])
    line('### 公开败局诊断')
    sampled=sum(len(a['full_loss_sample']) for x in match.values() for a in x.values())
    line(f"""[完整诊断与回放路径](MATCHUP_DIAGNOSTICS.json) 记录 {len(match)} 个对阵的 {sampled} 场失利 BO3。低胜率或明显分化的对阵按 ID 取前 12 场失利，尽量每席六场，不足时按实计。下表只统计抽中系列里的失利小局。早期展开、首次攻击、进化、能量、支援者、伤害指示物和奖赏交换均只使用公开动作与场面。首次潜袭回合只在实际用过该招的失利小局内取平均。后期辅助 ex 在场不表示该步新拍下，也不证明因此失利。""")
    def lossrow(panel,arm,a):
        x=a['losses'];f=x['first_phantom_dive_own_turn_given_attack']
        return [panel,('DM4','A','B')[ARMS.index(arm)],x['lost_games'],*[percent(x[xk],1) for xk in ['early_drakloak','dragapult_reached','at_least_two_energy_cards_on_dragon','no_supporter_in_first_3','any_phantom_dive']],num(f) if f is not None else '—',num(x['mean_prizes_taken'])+' / '+num(x['mean_prizes_conceded']),percent(x['late_bench_1071_or_140'],1)]
    table(['面板及对手','臂','失利小局','早期多龙奇','完成多龙','龙上至少两能量卡','前三回合无支援','用过潜袭','首次潜袭回合','取奖 / 失奖','后期辅助在场'],[lossrow(k,w,a) for k,x in match.items() for w,a in x.items()])
    line("""- **岩殿居蟹墙**。B 样本 24 个失利小局都见过 345 在前排，23 局打出多龙主攻，平均首次在己方第 6.09 回合。A 为 6.26，DM4 为 4.82。B 记录了 375 次 121 对 345 前排的攻击声明，不等于造成了正面伤害，平均只取 2.54 奖。50203305 第 1 局，B 第 6 回合进化，第 7 回合把六个指示物分给后排 345，长局双方各剩五奖仍失利。能进化和反复出招未必解决免疫墙或取得有效奖赏交换。
- **纯草席 1**。B 比 DM4 低 18 pp，区间 [−38, +2]。跨两席抽到的 B 失利小局中，21/24 打出多龙主攻，平均只取 2.08 奖，17/24 后期出现辅助目标。50200305 第 1 局，前期含羞苞拖延，第二回合两只 119 进化到 120。第四回合用赤松并将六个指示物给 93，第五回合使用老大的指令并按 2 和 4 分给 93 与 96。后期 1071、140 均在备战区，最终剩余奖赏 3 比 0。需要区分成功展开和实际取奖效率。
- **多龙镜像**。对 DM2 D1，A 在抽取的 24 个失利小局中仅 14 局用出多龙主攻，DM4 和 B 分别 19 和 20 局。50103315 第 1 局 A 第二回合赤松给 120 配能后未进化到 121，以剩余奖赏 6 比 0 告负。A 的纯多龙分组低于保护线，B 相比 A 回升但没有稳定超过 DM4。
- **独立策略**。B 对 TR17-A 的失利小局中，23/24 后期有脆弱辅助目标。50304211 第 1 局，第三、第六回合分别向 140、1071 分配六个指示物，最终剩余奖赏 4 比 0。以上案例仅供解释分差，未进行反事实干预，也未据此修改策略或追加评测。

## 五、晋级判断与交付

[冻结规则判定](CANDIDATE_SELECTION.json) 的综合得分依次为 DM4 69.9458%、A 69.6750%、B 69.6208%。A 数值略高于 B，分差小于 0.3 pp，依约以面板 E 的直接交手决胜。B 得分 50.8%，按规则入选封存。这一决胜规则不提供统计显著性。

- 原联盟增量训练的 C 点估计为 +1.17 pp，直接对 DM4 得分 51.2%，证据不足。A 的 D 得分不足 55% 且区间下界没有超过 50%，三套纯多龙合并下降 6 pp，超过 5 pp 容许降幅。
- B 的 C 相比 DM4 下降 0.17 pp，未满足严格为正，D 得分和区间下界也未过线。A、B 的主流及留出面板降幅均在 3 pp 以内，地鼠均未退步。两臂均没有 C 下界大于零的更强泛化证据。
- 排除地鼠后两组整体分数均低于 DM4。火焰鸡多龙和长耳兔等部分对阵上升，整体未见广泛改进。未见精确牌表和独立策略均不能认定获得提升。保持 DM4 现役及 DM3 另一席，不建议上传或替换。最终独立验证规定仍有效，未启动下一阶段。""")
    line(f"""### 仅本地封存

目录为 `{NEW.relative_to(ROOT).as_posix()}/`。保留 DM4 已验收的入口、依赖和精确 D1，替换终点模型及身份和谱系信息。顶层 main.py 与 deck.csv 和原包逐字节相同。隔离解包，入口禁用联网、外部资产读取与子进程。逐文件清单见 package-manifest.json，判定见 PROMOTION_STATUS.json，逐帧和对战收据分别为 PACKAGE_PARITY.json 与 RELEASE_VALIDATION.json。

- 文件 `{val['archive']['path']}`，{val['bytes']:,} 字节，{val['MiB']:.6f} MiB，低于 197.7 MiB。
- 包 SHA256 为 `{val['archive']['sha256']}`。
- 模型 SHA256 为 `{val['model_sha256']}`。
- 牌表 SHA256 为 `{val['exact_deck_sha256']}`。
- 30 份正式回放的 {par['actions_checked']:,} 个决策完全相同。10 场正式入口原生 BO3 对 DM4，每席 5 场，均完整结束。非法、崩溃、超时、随机回退均为零。单小局包方累计 CPU 最大 {val['maximum_package_CPU_seconds_per_round']:.6f} 秒，占 600 秒的 {val['maximum_package_CPU_seconds_per_round']/6:.3f}%。框架观测最大 {val['maximum_framework_seconds_per_round']:.6f} 秒。

## 六、预算、异常与停机

按作业净墙钟计费，CPU 小时没有乘以核数。[初始调整](BUDGET_INITIAL.json) 和 [前向修订](BUDGET_AMENDMENT_01.json) 保留原值、依据和授权。完整费用见 [逐票据账本](BUDGET_ACCOUNTING.json)。""")
    table(['资源','本阶段实耗','阶段上限','阶段剩余','累计实耗','项目上限','可用余额，已扣预留','受保护'],[
        [label,*[(str(d[j]) if j=='executed_research_experiments' else num(d[j],5)) for d in (t['stage_cost'],t['stage_limits'],t['stage_left'],t['totals'],t['project_limits'],t['project_ordinary_left'],t['protected_reserves'])]] for label,j in [('GPUh','gpu_job_wall_hours'),('CPUh','cpu_job_wall_hours'),('raw','executed_research_experiments')]])
    line(f"""- 参照两次 DM4 等量训练、专精 BC、工程和评测体量，项目 GPU 325 → 356 小时，本机逻辑产物 375 → 384 GiB。本阶段新增 {t['stage_cost']['new_workspace_artifacts_gib']:.3f} GiB，累计账面 {t['totals']['new_workspace_artifacts_gib']:.3f} GiB。
- 对照 DM4 两段实测归档、历史快照和 HDD4 已有 534.588 GiB 工作集，将旧策略字段 304 GiB、原单票据 546.496 GiB 的服务器逻辑上限统一前向增至 618 GiB，终检实际 {t['server_logical_bytes']/GIB:.3f} GiB。未删除既有数据。
- 工程原定 8 张，按实际验收、部署和收尾需求加余量增至 12 张，阶段总额 38 → 42。工程实用 11/12、训练 6/14、评测 6/16。项目 CPU 440.65 小时和 raw 682 未变，阶段 GPU 32、CPU 24 小时未调高。剩余空间和时间不构成下一阶段启动授权。
- 启动前绑定身份的共享等待 {t['pre_start_capacity_wait_s']:.3f} 秒，其中 B 等待 23,130.369 秒。服务内豁免 {t['service_observed_wait_s']:.3f} 秒。实际探测时间计入 CPU，终态归档支持 {t['terminal_archive_support_CPU_seconds']:.3f} 秒已含于 CPU 总数。仅扣实测阻塞睡眠，未将共享期间实际运行时间当作等待。
- 首次 CPU 父本核验缺少已完成扫描增长核算选项，保留原失败费用并按原 DM4 口径修复。S1 初次启动时空闲条件发生变化，服务未启动，保留该票据及 CPU 开销，GPU 用量为零。首轮隔离工程的计时布尔变量与绑定观测变量重名，保留约 59.08 GPU 秒，修复两处变量引用后重新通过验收，未计入科学更新。见 [工程修复](ENGINEERING_RECOVERY_01.json)。
- A 期暂停期间本地监控断开，核验原租约 198、服务身份、日志和可靠点后重接同一作业，未从父本重复训练。见 [重接收据](CONTROLLER_REATTACH_198.json)。B 独立从原 DM4 状态启动。

### 最终状态

唯一控制器为 `{OWNER}`。采用单重任务、单张授权 GPU 4–7、4 CPU 和 48 GiB 上限。可靠写入最迟 740 秒触发，完成间隔上限 800 秒。全量训练对象按原 DM4 保留策略留在 `{REMOTE}/jobs/` 各运行目录。本地保存对象索引、哈希、完整 ACK、两份恢复点引用、正式端点、评测轨迹和收据。下表列出需在服务器上解析的真实 run ID。""")
    table(['服务器运行号','复验对象','逻辑 GiB','可靠点代次'],[[n,o.get('entries',0),num(o.get('logical_bytes',0)/GIB,3),' / '.join(str(y.get('generation',y.get('path','—'))) for y in o.get('recovery_points',[])) or '未启动'] for n,o in sv['rechecked'].items()])
    line(f"""[审计](SCIENTIFIC_ARCHIVE_AUDIT.json) 复验 {audit['original_files_verified']} 份受保护文件、{sv['archive_objects']:,} 个 DM5 归档对象和 {sum(v['files'] for v in sv['staged_datasets'].values()):,} 份监督文件。七个已启动作业的 cgroup 均为空，一次零启动未创建服务。服务器没有活动项目服务、训练 worker、模型服务或占用的作业锁。本地核对 {loc['distinct_series_worker_pids_checked']} 个不同对战 worker PID，无残留子进程，job.lock 不存在，控制器排他锁已通过获取检查并在管理命令结束时释放。物理空闲为本机 {loc['local_free_bytes']/GIB:.3f} GiB、服务器 {sv['owned_free_bytes']/GIB:.3f} GiB，均超过 20 GiB。

[服务器终态](SERVER_FINAL_IDLE.json) · [本机终态](LOCAL_FINAL_IDLE.json) · [阶段封存](STAGE_CLOSURE.json)

原暂停 Goal、NT1、PB2_D_TIGHT_KO_FORMAL 保持封存。DM5 工作结束，等待后续明确指令。""")
    content='\n'.join(report)
    check('None' not in content and len(content)>12000 and sampled==553,'report consistency')
    print('report',len(content),'characters',len(report),'sections')
    if sys.argv[1:] == ['check']:return
    check(sys.argv[1:]==['close'],'check / close')
    files={f.name:ref(f) for f in M.iterdir() if f.is_file() and f.suffix.lower() in ('.py','.json','.txt','.png') and f.name!='STAGE_CLOSURE.json'}
    path=M/'STAGE_REPORT.md'
    if not path.exists():
        with path.open('x',encoding='utf8',newline='\n') as stream:
            stream.write(content);stream.flush();os.fsync(stream.fileno())
    check(path.read_text('utf8')==content,'report changed')
    stage=put(M/'STAGE_CLOSURE.json',dict(at=utcnow(),complete=True,status='complete',stage=M.name,controller=OWNER,report=ref(path),manifest=files,
        protocol=h['protocol'],schedule=h['schedule'],parent=h['parent'],BC=h['BC_report'],admission=h['admission'],engineering=h['engineering_acceptance'],leagues=h['leagues'],
        PPO={k:ref(M/f'PPO_RESULT_{k}.json') for k in 'AB'},exports=h['exports'],training_charts=h['charts'],full_archive_evidence=h['audit'],retained_originals=True,protected_original_refs_verified=audit['original_files_verified'],
        maximum_reliable_checkpoint_gap_seconds=max(x.get('max_gap',0) or 0 for x in t['entries'].values()),panels=z['panels'],indices=h['indices'],formal_BO3=10800,admission_BO3=600,entry_BO3=10,
        statistics=h['stats'],diagnostics=h['diagnosis'],selection=h['selection'],candidate=q['chosen'],promotion_status=q['status'],promotion=h['promotion'],release=h['release'],archive=val['archive'],Kaggle_uploads=0,champion_changed=False,
        active_submissions_per_record=h['online_baseline'],test_pool_opened=False,old_tasks_sealed=True,budget=h['budget_report'],GPU_hours=t['stage_cost']['gpu_job_wall_hours'],
        CPU_hours=t['stage_cost']['cpu_job_wall_hours'],raw=t['stage_cost']['executed_research_experiments'],remaining=t['project_ordinary_left'],reserves=t['protected_reserves'],
        owned_server_idle=h['server_idle'],local_idle_evidence=h['local_idle'],local_job_lock_absent=True,all_training_and_evaluation_stopped=True,no_further_execution=True))
    h.update(status='archived',scientific_training_admitted=False,closure=stage,report=ref(path),promotion_status=q['status'],champion_changed=False,execution_closed=True)
    s['last_completed_action']='DM5 closed. Both branches tested. B v200 package verified locally, NOT_PROMOTED. No Kaggle uploads.'
    publish(s,'DM5 archived. Keep DM4 59733136 and DM3 59696926. No jobs authorized. Await new instructions.')
    print(stage,h['report'])
if __name__=='__main__':
    with exclusive(LOCK):end()
