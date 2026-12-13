"""Morning delivery from actual complete BO3s and committed local states."""
from pathlib import Path
import datetime,gzip,json,sys,time,collections
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,sha,atomic,logical_bytes
from analyze import analyze


def main():
    state=read(ROOT/'state.json')
    if state.get('active_job'):raise RuntimeError('Finalize only after own terminal identity')
    results=analyze();workflow=read(ROOT/'reports/workflow-result.json') if (ROOT/'reports/workflow-result.json').exists() else {}
    protocol=read(ROOT/'PROTOCOL.json');usage=read(ROOT/'reports/resource_usage.json')
    launcher_wall={'gpu':0.,'cpu':0.}
    for terminal in usage['runs']:
        run=ROOT/'runs'/terminal['run_id'];elapsed=max(terminal['job_seconds'],(run/'terminal.json').stat().st_mtime-(run/'ticket.json').stat().st_mtime)
        kind='gpu' if terminal['gpu_job_seconds'] else 'cpu';launcher_wall[kind]+=elapsed
    usage['original_reported_gpu_job_seconds']=usage['gpu_job_seconds'];usage['original_reported_cpu_job_seconds']=usage['cpu_job_seconds']
    usage['gpu_job_seconds']=launcher_wall['gpu'];usage['cpu_job_seconds']=launcher_wall['cpu']
    usage['accounting_note']='Includes measured ticket-to-terminal launcher/preflight wall when greater than supervisor elapsed; raw terminal values retained. Development CPU time remains unknown.'
    atomic(ROOT/'reports/resource_usage.json',usage)
    training={}
    for row in results['training']:
        m=row['metrics'] or {};key=f"r{row['config']['replicate']}/{row['config']['arm']}"
        if key not in training or m.get('new_unique',0)>training[key].get('new_unique',0):
            training[key]={'run':row['run'],'new_unique':m.get('new_unique',0),'complete':m.get('complete',False),
                           'new_updates':m.get('new_updates'),'checkpoint':m.get('latest_checkpoint')}
    endpoint_proofs={}
    import torch
    torch.set_num_threads(2)
    from ptcg_lab.ppo_accounting import update_decisions
    for path in (ROOT/'control').glob('*-endpoint.json'):
        ref=read(path);file=ROOT/ref['path']
        if sha(file)!=ref['sha256']:raise ValueError('Endpoint hash changed')
        payload=torch.load(file,map_location='cpu',weights_only=False)
        counted=sum(update_decisions(row) for row in payload['updates'])
        if counted!=payload['new_unique']:raise ValueError('Unique optimized volume differs')
        endpoint_proofs[path.stem]={'checkpoint':ref,'new_unique':counted,'new_updates':len(payload['updates']),
            'inherited_unique_excluded':49173,'old_optimizer_plus_head_states':len(payload['optimizer']['state']),
            'head_parameter_l2':{n:float(v.double().square().sum().sqrt()) for n,v in payload['model'].items() if n.startswith('residual.')},
            'pending_decisions':len(payload['pending']),'excluded_unfinished_BO3':payload['excluded']}
        del payload
    # Reconstruct a compact attachment timeline for each candidate's first10
    # complete failed BO3s, using only each original visible decision state.
    from ptcg_lab.bc_features import load_encoder
    load_encoder(ROOT/'source/agents/frozen/ppo-zero-anchor')
    from cg.api import all_card_data,all_attack
    from lm.features import Consequences
    extras=Consequences({c.cardId:c for c in all_card_data()},{a.attackId:a for a in all_attack()})
    failure_lines=['# 候选失败 BO3 公开时序审阅\n'];reviewed={}
    for arm in ('M1','M2'):
        cases=[]
        for key,value in results['evaluation'].items():
            if key.split('/')[-1]!=arm:continue
            cases.extend(row for row in value['outcomes'] if row['score']==0)
        cases=cases[:10];reviewed[arm]=len(cases);failure_lines.append(f'## {arm}：审阅 {len(cases)} 个失败 BO3\n')
        for row in cases:
            failure_lines.append(f"### {row['assignment']['opponent']} / seat{row['learner_seat']} / series{row['series_id']}\n")
            path=ROOT/row['public_trace_path']
            if sha(path)!=row['public_trace_sha256']:raise ValueError('Public failure trace changed')
            with gzip.open(path,'rt',encoding='utf-8') as stream:trace=json.load(stream)
            attach=[];unknown=collections.Counter();public_attachments=[]
            for entry in trace:
                observation=entry['observation']
                for target in entry['action']:
                    option=observation['select']['option'][target]
                    if option.get('type')!=8:continue
                    current=observation['current'];me=current['players'][current['yourIndex']]
                    try:
                        target_pk=me['active' if option['inPlayArea']==4 else 'bench'][option['inPlayIndex']]
                        public_attachments.append({'turn':current['turn'],'pokemon_id':target_pk['id'],
                            'active_target':option['inPlayArea']==4,'target_index':option['inPlayIndex'],
                            'public_effective_energy_units_before':list(target_pk['energies']),
                            'legal_manual_target_count':len({(o.get('inPlayArea'),o.get('inPlayIndex')) for o in observation['select']['option'] if o.get('type')==8})})
                    except (KeyError,IndexError,TypeError):pass
                    v,k,reason=extras.one(observation,option,[])
                    if reason!='supported':unknown[reason]+=1;continue
                    attach.append({'turn':observation['current']['turn'],'target_area':option['inPlayArea'],'target_index':option['inPlayIndex'],
                        'first_printed_attack_gap_before':float(v[2]*8) if k[2] else None,
                        'first_printed_attack_gap_after':float(v[3]*8) if k[3] else None,
                        'another_target_best_gap_improvement':float(v[25]*8) if k[25] else None})
            failure_lines.append(f"- 官方完整 BO3 scores={row.get('scores')}，公开 learner 决策 {len(trace)}，贴能 {len(attach)+sum(unknown.values())} 次；支持/未知原因 {dict(unknown)}。\n")
            for action in attach[:4]:failure_lines.append(f"- 公开贴能时序：{action}。\n")
            if not attach:
                for action in public_attachments[:4]:failure_lines.append(f"- 屏蔽状态下的真实公开贴能选择：{action}；未生成未经验证的后果值。\n")
            if trace:
                current=trace[-1]['observation']['current'];me=current['players'][current['yourIndex']]
                failure_lines.append(f"- 最后一个可用公开观察：turn={current['turn']}，自己的主动宝可梦={[(p['id'],p['hp'],p['maxHp']) for p in me['active'] if p]}，剩余奖赏数量={len(me['prize'])}。这并非完整引擎终局状态。\n")
            failure_lines.append('- 该时序描述名义费用与已知机会成本；不能仅凭最终失败认定当时选择错误，不能推断未知手牌或奖赏。\n')
            failure_lines.append(f"- 原始公开时序：{row['public_trace_path']}（SHA256 {row['public_trace_sha256']}）。\n")
        if not cases:failure_lines.append('没有可审阅的科学评测失败 BO3，不补造案例。\n')
    (ROOT/'reports/failure_cases.md').write_text('\n'.join(failure_lines),encoding='utf-8')
    errors=[]
    for run in (ROOT/'runs').iterdir():
        if not (run/'config.json').exists() or not (run/'terminal.json').exists():continue
        c=read(run/'config.json');t=read(run/'terminal.json')
        if c['mode'] in ('train','evaluate') and not c.get('engineering_only') and (t['reason']!='complete' or t['returncode']!=0):errors.append({'run':run.name,'terminal':t})
    storage_receipt=read(ROOT/'reports/STORAGE_FIX_01.json') if (ROOT/'reports/STORAGE_FIX_01.json').exists() else None
    monitor_receipt=read(ROOT/'reports/MONITOR_FIX_02.json') if (ROOT/'reports/MONITOR_FIX_02.json').exists() else None
    recovered_storage=[];recovered_monitor=[];unrecovered_errors=[]
    for error in errors:
        if (storage_receipt and error['run']==storage_receipt['failure_run']
                and not storage_receipt['CUDA_difference_acceptance_pending']
                and storage_receipt['CUDA_difference_acceptance']['metrics']['passed']):recovered_storage.append(error)
        elif (monitor_receipt and error['run']==monitor_receipt['failure_run'] and monitor_receipt['worker_exit_code']==0
              and monitor_receipt['completed_trace_hashes_verified']):recovered_monitor.append(error)
        else:unrecovered_errors.append(error)
    opponent_fallbacks=sum(d.get('random_fallback_calls',0) for value in results['evaluation'].values() for row in value['outcomes'] for d in row.get('opponent_diagnostics',[]))
    supported=bool(workflow.get('replicated_signal')) and not unrecovered_errors and not opponent_fallbacks
    if supported:status='replicated_signal'
    elif workflow.get('complete'):status='screened_inconclusive'
    else:status='blocked_or_incomplete'
    results.update(status=status,replicated_signal=supported,independent_seed_completed=bool(workflow.get('replicated')),scientific_job_errors=errors,
                   recovered_storage_failures=recovered_storage,unrecovered_scientific_errors=unrecovered_errors,
                   recovered_normal_exit_monitor_races=recovered_monitor,opponent_random_fallback_calls=opponent_fallbacks,verified_endpoints=endpoint_proofs,failure_cases_reviewed=reviewed)
    doses={}
    for key,row in training.items():doses.setdefault(key.split('/')[0],[]).append(row['new_unique'])
    results['dose_spread_fraction']={seed:(max(values)-min(values))/min(values) if min(values)>0 else None for seed,values in doses.items()}
    atomic(ROOT/'reports/results.json',results)
    originals=read(ROOT/'reports/READ_ONLY_INPUTS.json');diff=[]
    for name,digest in originals.items():
        current=sha(PROJECT/name)
        if current!=digest:diff.append({'path':name,'initial_sha256':digest,'current_sha256':current,'causation':'Mainline may update independently; this branch did not target this path.'})
    imports=[]
    for file in (ROOT/'runs').glob('*/import-origin.json'):imports.append({'run':file.parent.name,**read(file)})
    noninterference={'scope':str(ROOT),'all_explicit_write_targets_within_scope':True,'TR12_policy_state_or_budget_written':False,
        'TR12_model_inputs_read':False,'parent':'closed_TR11_only','remote_jobs_started':0,'Goal_agents_chats_automations_created':0,
        'readonly_input_changes':diff,'import_origins':imports,'source_protocol_hash':sha(ROOT/'PROTOCOL.json'),
        'private_environment':str(ROOT/'.venv'),'shared_cuda_runtime_read_only':True,'new_user_stop_respected':True,
        'limits':'Runtime source hashes and scoped writers support this audit; no OS-wide filesystem audit driver was installed.'}
    atomic(ROOT/'reports/TR12_NONINTERFERENCE.json',noninterference)
    coverage={key:dict(sum((collections.Counter(row.get('feature_coverage',{})) for row in value['outcomes']),collections.Counter())) for key,value in results['evaluation'].items()}
    atomic(ROOT/'reports/feature_coverage.json',coverage)
    support_rates={key:row.get('supported',0)/max(1,sum(v for k,v in row.items() if k!='not_manual_attach')) for key,row in coverage.items()}
    results['development_manual_attach_feature_support_fraction']=support_rates
    results['applicability_insufficient']=any(support_rates.get('1/'+arm,0)<.8 for arm in ('M1','M2'))
    results['independent_seed_not_run_reason']='Neither candidate had a positive first-round point estimate under the frozen selection rule.' if not workflow.get('replicated') else None
    atomic(ROOT/'reports/results.json',results)
    lines=['# LM01 本地建模晨间报告\n',f"实际状态：**{status}**。生成于 {datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat()}。\n",
        ('达到预登记的一次独立种子初步信号门槛；仍仅供本地后续研究。\n' if supported else '目前不推荐据此替换主线模型；结果为证据不足或未达到预登记复验门槛。\n'),
        f"**主要适用范围问题：**开发面板的手动贴能候选支持率为 M1 {support_rates.get('1/M1',0)*100:.4f}%、M2 {support_rates.get('1/M2',0)*100:.4f}%。保守的整场面白名单使新后果特征几乎全部被屏蔽，本轮不能充分判断这些特征在实际启用时是否有益。\n",
        ('两个候选都没有正向点估计，依预注册规则未启动第二轮独立种子，也未扩大样本或另换候选。这不证明模型等价或建模思路无效。\n' if not workflow.get('replicated') else ''),
        f"固定协议：各臂目标新增 {protocol['N']} 次真实唯一优化决策；第一轮每对手每臂 {protocol['S']} BO3，第二轮为其2倍。开发面板为 lucario/alakazam/archaludon，按对手与席位分层、完整 BO3 bootstrap 20000 次。\n",
        '## 真实训练量\n','| 种子/臂 | 已验证新增唯一决策 | 新更新 | 终点完整 |\n|---|---:|---:|---|']
    for key,row in training.items():lines.append(f"| {key} | {row['new_unique']} | {row['new_updates']} | {row['complete']} |")
    lines.extend(['\n## 固定评测\n','| 种子/臂 | 完整 BO3 | 均匀面板得分 |\n|---|---:|---:|'])
    for key,row in results['evaluation'].items():lines.append(f"| {key} | {row['BO3']} | {row['score']:.4f} |")
    for key,row in results['contrasts'].items():lines.append(f"\n- {key} 减 B0：增益 {row.get('gain')}，95% CI {row.get('ci95')}。第一轮区间为探索性，包含选择效应。")
    lines.extend(['\n## 正确性、恢复与资源\n',
        '- 继承关闭 TR11 的127个权重张量和97个旧optimizer状态；新残差末层零初始化。完整 CUDA 独立进程恢复已通过，含更新后的新头状态、全部 RNG 和1643个 pending 决策。完整 BO3 日志尾部重放、未完成ID排除和重复重放测试通过。',
        '- Windows Job Object 的2CPU亲和/8GiB内存/kill-on-close已实测；硬时限测试的子与孙进程均终止。CPU温度传感器不可读，未宣称CPU温度验收。温度与RSS为10秒采样，RSS峰值是观测下界。',
        f"- 已记录本地 GPU 作业 {usage['gpu_job_seconds']/3600:.4f} 小时，CPU 作业 {usage['cpu_job_seconds']/3600:.4f} 小时；观测 GPU最高温度 {usage['peak_GPU_temperature_C']}°C，进程树观测RSS最高 {usage['peak_RSS_bytes']/2**30:.3f}GiB。本支线累计预算不设上限，原 TR12 账本未扣款。",
        '- 授权读取、方案实现和轻量准备的独占CPU执行时间未单独仪表化，记为未知；与GPU任务重叠的开发墙钟不冒充额外CPU作业小时。终态日志保留每个失败/保护测试。',
        '\n## 主要限制与失败\n',
        '- 新特征只对已验证的父牌组公共场面/基础能量修正给出确定值；开发对手引入陌生修正时标未知。攻击/撤退的完整合法性始终未知。各评测条件的支持率见 feature_coverage.json。',
        '- 本轮支持的是合法手动基础能量贴附（OT_ATTACH）；能力贴能、特殊能量和未验证费用修正没有被算作已支持的能量后果。冻结协议的逐文件源码哈希及科学源码v1/v2归档保留；旧逐run manifest的原JSON序列化字节未单独保存，不冒充字节一致备份。',
        '- B0 的残差贡献关闭，因此不能完全排除额外可训练容量作用。原生引擎没有seed接口；所有比较按独立完整BO3处理，不宣称配对牌序。',
        '- 校准及验收期间修复了私有环境缺psutil、验收fixture复用文件名和无贴能样本的梯度误判。最初M1缓存fixture被覆盖，该旧收据标为已被后续独立run的验收替代；M2/B0旧fixture按内容哈希保留，见fixture-preservation.json。科学运行前已修复，失败收据保留。',
        '- M1首次科学作业在更新后完整checkpoint已提交时遇到清理器list/dict类型错误。修复仅涉及存储，差异测试及独立CUDA全状态恢复通过后，从2137个已提交新增决策的完整状态续训，未回父状态；原错误、费用和协议原文保留，见STORAGE_FIX_01.json。',
        '- 首轮B0最后一个8BO3区块正常完成并以0退出，监控器恰在进程消失时采内存而误报NoSuchProcess。原完整样本/时序哈希核验后保留；监控竞态修复只跳过已消失进程，无法读取的存活进程仍拒绝，见MONITOR_FIX_02.json。没有重跑已完成BO3。',
        f"- 候选失败公开时序已审阅：{reviewed}；运行中已修复工程问题 {len(recovered_storage)+len(recovered_monitor)} 项，未恢复的科学作业错误 {len(unrecovered_errors)} 项，参考策略随机fallback {opponent_fallbacks} 次。完整记录见 failure_cases.md、results.json 与各run日志。",
        '\n## 交付与恢复\n',
        '- 冻结协议：PROTOCOL.json；授权/激活：authorization.json、activation.json；完整端点与SHA：results.json/verified_endpoints。每个作业保留两个可靠恢复点，引用中的输入和完整轨迹原件保留。',
        '- 恢复同一分支须将最新完整checkpoint写入原训练配置的resume_checkpoint，再经run_local.py受控入口启动。禁止从原父状态重开正更新分支。08:00安全窗结束后该入口拒绝新作业，未来继续需新的交付窗口授权。',
        '- CPU只读加载审计入口：load_candidate.py --checkpoint <端点完整路径>。本支线没有晋级champion、最终池访问或Kaggle提交。'])
    lines.extend(['\n## 下一步建议\n',
        '- 先把费用依赖拆分为可独立证明的字段：公开有效能量对应的当前名义缺口、确定的基础能量增量、无法证明的费用/可用性修正分别给known mask，避免陌生对方宝可梦把整行特征清零。',
        '- 在看到新一轮胜负前，用训练和开发面板的公开观察分别冻结覆盖门槛，完成字段级引擎后果验收。然后另行预注册同量基线和独立种子，不沿用本轮样本刷显著性。',
        '- 当前B0得分已为92.71%，且每臂仅96BO3、区间较宽；不能据此排除小幅正效应，也不能将M2的负点估计称为已证实退步。'])
    (ROOT/'reports/MORNING_REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    state=read(ROOT/'state.json');state['status']=status;state['scientific_decisions']=sum(x['new_unique'] for x in training.values());state['active_job']=None
    state['supervisor_reported_usage']={'gpu_job_seconds':usage['original_reported_gpu_job_seconds'],'cpu_job_seconds':usage['original_reported_cpu_job_seconds']}
    state['usage']={'gpu_job_seconds':usage['gpu_job_seconds'],'cpu_job_seconds':usage['cpu_job_seconds'],'basis':'maximum of raw supervisor wall and measured ticket-to-terminal launcher wall; no TR12 charges'}
    atomic(ROOT/'state.json',state)
    manifest={p.relative_to(ROOT).as_posix():{'sha256':sha(p),'bytes':p.stat().st_size} for p in ROOT.rglob('*') if p.is_file() and '.venv' not in p.parts and p.name!='DELIVERY_MANIFEST.json'}
    atomic(ROOT/'reports/DELIVERY_MANIFEST.json',{'status':status,'files':manifest,'workspace_bytes':logical_bytes(ROOT)})
    print(json.dumps({'status':status,'training':training,'contrasts':results['contrasts'],'report':str(ROOT/'reports/MORNING_REPORT.md')},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
