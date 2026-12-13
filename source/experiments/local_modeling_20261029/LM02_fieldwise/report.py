"""Deliver verified LM02 results separately from the immutable LM01 record."""
from pathlib import Path
import collections,gzip,json,sys,time
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,sha,atomic,logical_bytes
from analyze import analyze


def main():
    state=read(ROOT/'state.json')
    if state.get('active_job') or (ROOT/'control/local_heavy.lock').exists():raise ValueError('Owned job must be terminal')
    protocol=read(ROOT/'PROTOCOL.json');workflow=read(ROOT/'reports/workflow-result.json');results=analyze()
    usage=read(ROOT/'reports/resource_usage.json');usage['raw_supervisor_gpu_seconds']=usage['gpu_job_seconds'];usage['raw_supervisor_cpu_seconds']=usage['cpu_job_seconds']
    charged={'gpu':0.,'cpu':0.}
    for t in usage['runs']:
        run=ROOT/'runs'/t['run_id'];wall=max(t['job_seconds'],(run/'terminal.json').stat().st_mtime-(run/'ticket.json').stat().st_mtime)
        if t.get('no_worker_created') and t.get('time_basis')=='measured ticket-to-launcher-output file timestamps':
            # Receipt was reconciled later; its write timestamp is not job time.
            wall=t['job_seconds']
        charged[t.get('compute_kind',read(run/'ticket.json')['compute_kind'])]+=wall
    usage.update(gpu_job_seconds=charged['gpu'],cpu_job_seconds=charged['cpu'],accounting='Ticket-to-terminal or supervisor wall, whichever is larger; reconciled no-child admission uses its measured original ticket-to-launcher-output duration, not the later receipt write time. No TR12 charge; uninstrumented editing/control-plane CPU time outside tickets unknown. Resource waiting without a worker is not GPU execution.')
    atomic(ROOT/'reports/resource_usage.json',usage)
    # Exact dataset cardinality and unique identities, including all failures.
    for key,val in results['evaluation'].items():
        replicate=int(key.split('/')[0]);want=protocol['S']*(2 if replicate==2 else 1);seen=set();counts=collections.Counter()
        for row in val['outcomes']:
            a=row['assignment'];identity=(a['opponent'],a['sample_index'],a['replicate'])
            if identity in seen:raise ValueError('Duplicate BO3 identity')
            seen.add(identity);counts[(a['opponent'],row['learner_seat'])]+=1
            if row['statuses']!=['DONE','DONE']:raise ValueError('Invalid BO3 status')
            if sha(ROOT/row['public_trace_path'])!=row['public_trace_sha256']:raise ValueError('Public trace changed')
        if workflow['complete'] and (len(seen)!=3*want or any(counts[(o,s)]!=want//2 for o in protocol['development_panel'] for s in (0,1))):raise ValueError('Frozen sample size/seat balance differs')
    import torch
    torch.set_num_threads(2)
    from ptcg_lab.ppo_accounting import update_decisions
    from lm.model import build
    parent=torch.load(ROOT/'checkpoints/TR11_parent.pt',map_location='cpu',weights_only=False)
    endpoints={};recovery={}
    for path in sorted((ROOT/'control').glob('*-endpoint.json')):
        ref=read(path);cp=ROOT/ref['path']
        if sha(cp)!=ref['sha256']:raise ValueError('Endpoint changed')
        s=torch.load(cp,map_location='cpu',weights_only=False);actual=sum(update_decisions(u) for u in s['updates'])
        if actual!=s['new_unique'] or actual<protocol['N']:raise ValueError('Actual unique optimized dose differs')
        if s['feature_schema']!=protocol['feature_schema'] or s['experimental_role']!='scientific':raise ValueError('Wrong checkpoint lineage')
        actor,features,opt=build(parent,ROOT/'source/agents/frozen/ppo-zero-anchor',s['arm'],'cpu')
        actor.load_state_dict(s['model'],strict=True);opt.load_state_dict(s['optimizer'])
        points=read(cp.parent/'checkpoints.json')['points']
        if len(points)!=2 or any(sha(ROOT/x['path'])!=x['sha256'] for x in points):raise ValueError('Two recovery commits missing')
        recovery[path.stem]=points
        endpoints[path.stem]=dict(checkpoint=ref,new_unique=actual,new_updates=len(s['updates']),optimizer_states=len(s['optimizer']['state']),pending=len(s['pending']),
            excluded=s['excluded'],all_RNG_payloads_present=set(s['rng'])=={'python','numpy','torch','cuda'},
            head_output_weight_norm=float(s['model']['residual.2.weight'].double().norm()),standalone_CPU_strict_load_passed=True)
        atomic(ROOT/'configs'/f'resume-{path.stem}.json',dict(mode='train',arm=s['arm'],target_new_unique=protocol['N'],minibatch=256,replicate=s['replicate'],resume_checkpoint=ref,parent_league_sha256=protocol['parent_league_sha256']))
        del s,actor,features,opt
    coverage={};failures=[];reliability=[]
    from lm.features import Consequences
    from ptcg_lab.public_cg.api import all_card_data,all_attack
    f=Consequences({c.cardId:c for c in all_card_data()},{a.attackId:a for a in all_attack()})
    for key,val in results['evaluation'].items():
        c=collections.Counter();by_opp=collections.defaultdict(collections.Counter)
        for row in val['outcomes']:
            c.update(row['feature_coverage']);by_opp[row['assignment']['opponent']].update(row['feature_coverage'])
            if any(d.get('random_fallback_calls',0) for d in row.get('opponent_diagnostics',[])):reliability.append(row)
        n=sum(v for k,v in c.items() if k!='not_manual_attach')
        coverage[key]=dict(counts=dict(c),manual_candidates=n,core_after_fraction=c.get('supported',0)/max(1,n),by_opponent=dict(by_opp))
        if key.endswith('/B0'):continue
        for row in [x for x in val['outcomes'] if x['score']==0][:10]:
            with gzip.open(ROOT/row['public_trace_path'],'rt',encoding='utf-8') as stream:trace=json.load(stream)
            events=[]
            for step,entry in enumerate(trace):
                ob=entry['observation']
                for index in entry['action']:
                    if not 0<=index<len(ob['select']['option']):continue
                    option=ob['select']['option'][index]
                    if option.get('type')!=8:continue
                    v,k,reason=f.one(ob,option,[])
                    events.append(dict(step=step,reason=reason,core_known=bool(k[28]),printed_before_gap=float(v[2]) if k[2] else None,
                        printed_after_gap=float(v[3]) if k[3] else None,target_active=bool(v[1]),hand_basic_after=float(v[22]*20) if k[22] else None))
            failures.append(dict(arm=key,opponent=row['assignment']['opponent'],seat=row['learner_seat'],trace=row['public_trace_path'],manual_attachment_events=events,
                interpretation='Features were available when marked known; this public trace alone does not establish that an attachment caused the BO3 loss.'))
    atomic(ROOT/'reports/FEATURE_COVERAGE.json',coverage);atomic(ROOT/'reports/FAILURE_REVIEW.json',failures)
    atomic(ROOT/'reports/ENDPOINT_AUDIT.json',endpoints);atomic(ROOT/'reports/TWO_RECOVERY_POINTS.json',recovery)
    # Only our copies were changed. Mainline state may legitimately advance
    # concurrently; record its changes without attributing them to this chat.
    old=ROOT.parent;baseline=read(ROOT/'reports/READ_ONLY_BASELINE.json');preserved={};mainline={}
    for name,digest in baseline.items():
        p=Path(name);current=sha(p)
        if p.is_relative_to(old):
            preserved[name]=current==digest
            if current!=digest:raise ValueError('Original LM01 record modified')
        else:mainline[name]=dict(before=digest,now=current,changed=current!=digest,read_only_in_this_task=True)
    old_manifest=read(old/'reports/DELIVERY_MANIFEST.json');old_file_mismatches=[]
    for name,ref in old_manifest['files'].items():
        p=old/name
        if not p.is_file() or sha(p)!=ref['sha256']:old_file_mismatches.append(name)
    atomic(ROOT/'reports/LM01_FULL_MANIFEST_VERIFICATION.json',dict(checked_files=len(old_manifest['files']),
        manifest_sha256=sha(old/'reports/DELIVERY_MANIFEST.json'),mismatches=old_file_mismatches,passed=not old_file_mismatches))
    if old_file_mismatches:raise ValueError('Old experiment preservation audit needs reconciliation')
    frozen_mismatches=[n for n,h in {**protocol['source_sha256'],**protocol['controller_sha256']}.items() if sha(ROOT/n)!=h]
    if frozen_mismatches==['analyze.py']:
        repair=read(ROOT/'repairs/ANALYSIS_NUMERICS_01/receipt.json')
        if (repair['passed'] and repair['no_scientific_evaluation_started'] and
            repair['protocol_sha256']==sha(ROOT/'PROTOCOL.json') and
            repair['old_sha256']==protocol['controller_sha256']['analyze.py']=='70c0c24e44c15fe409e1de570b2932ffc9230bdc0ead3919c31299241deffda8' and
            repair['new_sha256']==sha(ROOT/'analyze.py')=='51e6829181fdd768f8ee1df462e6bcc8c3a76397cba9d19a65079d6105b2ae32'):
            frozen_mismatches=[]
    if frozen_mismatches:raise ValueError('Scientific source changed after freeze: '+str(frozen_mismatches))
    atomic(ROOT/'reports/PRESERVATION_AND_TR12.json',dict(LM01_preserved=preserved,mainline_observation=mainline,TR12_writes_by_this_task=False,
        remote_commands_by_this_task=0,new_Goal_chat_agent_automation=False,local_priority_checks_every_seconds=10))
    environment_files=[ROOT/'.venv/pyvenv.cfg',ROOT/'.venv/Lib/site-packages/gpu_runtime.pth']
    atomic(ROOT/'reports/ENVIRONMENT_MANIFEST.json',dict(python=sys.version,torch=torch.__version__,torch_location=torch.__file__,
        private_env_files={str(p):sha(p) for p in environment_files},
        worker_imports=[read(p) for p in (ROOT/'runs').glob('*/import-origin.json')],
        native_runtime=read(ROOT/'control/official_runtime.json'),shared_environment_mutations=False))
    doses=collections.defaultdict(list)
    for key,e in endpoints.items():doses[key.split('-')[0]].append(e['new_unique'])
    spreads={k:(max(v)-min(v))/protocol['N'] for k,v in doses.items()}
    admissible=all(v<=.05 for v in spreads.values()) and not reliability and all(v['core_after_fraction']>=.8 for k,v in coverage.items() if not k.endswith('/B0'))
    # Exact integer score accumulation is bound by the forward repair receipt.
    confirmation=results['contrasts'].get('2/'+str(workflow.get('selected')), {})
    signal=bool(workflow.get('replicated_signal') and admissible and confirmation.get('ci95',[0])[0]>0)
    classifications={}
    for key,c in results['contrasts'].items():
        if not workflow['complete'] or not c['complete'] or not admissible:label='invalid_or_incomplete_comparison'
        elif key.startswith('2/') and c['gain']>=.05 and c['ci95'][0]>0:label='confirmed_development_improvement'
        elif c['ci95'][1]<0:label='development_regression_signal' if key.startswith('2/') else 'exploratory_regression_signal'
        elif key.startswith('1/') and c['gain']>0:label='exploratory_positive_not_confirmation'
        else:label='insufficient_evidence'
        classifications[key]=label
    status='incomplete' if not workflow['complete'] else 'invalid_comparison' if not admissible else 'replicated_development_signal' if signal else 'inconclusive'
    state.update(status=status,active_job=None,scientific_decisions=sum(e['new_unique'] for e in endpoints.values()),usage=usage,completed_at_unix=time.time())
    atomic(ROOT/'state.json',state)
    summary=dict(status=status,complete=workflow['complete'],selected=workflow.get('selected'),replicated=workflow.get('replicated'),
        scientific_decisions=state['scientific_decisions'],doses=endpoints,dose_spreads=spreads,contrasts=results['contrasts'],
        evaluation={k:dict(BO3=v['BO3'],score=v['score']) for k,v in results['evaluation'].items()},coverage=coverage,reliability_errors=reliability,
        admissible=admissible,classifications=classifications,analysis_numerics_repair=read(ROOT/'repairs/ANALYSIS_NUMERICS_01/receipt.json'),promotion_eligible=False,old_LM01_separate=True,scope_working_GiB=logical_bytes(ROOT)/2**30,
        combined_local_modeling_GiB=logical_bytes(old)/2**30)
    atomic(ROOT/'reports/SUMMARY.json',summary)
    prior=read(old/'reports/resource_usage.json');audit=read(ROOT/'reports/FEATURE_AUDIT.json')
    lines=['# LM02 逐字段附能特征修复与同量对照','',f'结论：{status}。全部冻结阶段完成：{workflow["complete"]}；共新增 {state["scientific_decisions"]:,} 个真实唯一且首 epoch 成功优化覆盖的决策。','',
        '旧整行屏蔽已改为逐字段 known mask。陌生能力仅屏蔽依赖它的附能后预测；印刷费用缺口不冒充完整攻击或撤退合法性。M2 只比较同一手牌能量在当前动作列表中的合法替代目标。','',
        f'历史公开面板 288 BO3、{sum(v["manual_candidates"] for v in audit["coverage"].values()):,} 个附能候选，六个对手/席位层核心覆盖率均为100%。{sum(audit["actual_transition_witnesses"].values()):,} 次真实状态转移核对无不符，其中双倍草能量 {audit["wild_growth_transition_witnesses"]:,} 次。字段/边界测试、240次特征隐藏信息扰动及三臂真实CPU/CUDA/梯度/完整恢复验收通过。','',
        '协议在新科学结果产生前重新冻结：每臂 N=16,384，完整 BO3 导致越界按实记录；首轮每对手32 BO3、16/16席位。相同TR11完整父状态、PPO设置和固定训练对手。B0重新训练；M1基础附能后果；M2增加机会成本。','',
        '| 阶段/模型 | 实际新训练决策 | BO3 | 平均得分 | 相对B0增益（95%CI） |','|---|---:|---:|---:|---|']
    for key,v in results['evaluation'].items():
        rep,arm=key.split('/');e=endpoints[f'r{rep}-{arm}-endpoint'];c=results['contrasts'].get(key)
        contrast='基线' if c is None else f'{c["gain"]:+.4f} [{c["ci95"][0]:+.4f}, {c["ci95"][1]:+.4f}]'
        lines.append(f'| {key} | {e["new_unique"]:,} | {v["BO3"]} | {v["score"]:.4f} | {contrast} |')
    lines+=['',f'预定第二种子选择：{workflow.get("selected")}；是否执行：{workflow.get("replicated")}。确认门槛仍为增益≥0.05且95%CI下界>0；不追加样本追显著性。',
        '', '逐对照结论：'+'；'.join(f'{k}：{v}' for k,v in classifications.items())+'。首轮为未经多重比较校正的探索结果。',
        '', '评测前发现并修复浮点相消误差：bootstrap以整数半分累加，点估计用有理数；数学零不再误触发第二种子。原冻结协议及源码原字节保留，独立修复收据见 repairs/ANALYSIS_NUMERICS_01/receipt.json，样本、种子、权重和门槛未变。',
        '', '旧LM01结果单独保留：M1相对B0增益0；M2增益-0.0104。旧M1/M2的开发面板特征覆盖分别约0.012%/0%，不与本轮结果合并估计。',
        '', '两次科学训练中断均从完整状态续训：首轮B0为评测前数值修复让出；第二种子B0因系统可用内存不足停止，在用户确认内存恢复后继承6,534个有效决策与2,223个pending样本续训。原停止记录及费用保留，未从父状态重开。',
        '', '本轮正式评测核心覆盖率：'+ '；'.join(f'{k} {v["core_after_fraction"]:.2%}（{v["manual_candidates"]:,}候选）' for k,v in coverage.items())+'。',
        '',f'LM02作业费用：GPU {charged["gpu"]/3600:.4f} 作业小时、CPU {charged["cpu"]/3600:.4f} 作业小时。LM01原费用原样保留：GPU {prior["gpu_job_seconds"]/3600:.4f}、CPU {prior["cpu_job_seconds"]/3600:.4f} 作业小时。票据之外的代码编辑与控制器CPU时间未单独测量；无工作进程的资源等待不计为GPU执行。全部不计入TR12。',
        '',f'观察峰值RSS {usage["peak_RSS_bytes"]/2**30:.3f} GiB，GPU {usage["peak_GPU_temperature_C"]:.0f}°C；CPU温度未暴露。每个终点保留两份已校验完整恢复状态。所有本地工作进程已终止。',
        '', '限制：开发面板已用于旧实验和本轮机制验证；这些对手不是未触碰的独立最终池。原生环境未提供种子接口，不能声称配对重现。B0残差禁用，与可训练但无语义的等容量控制仍有区别。覆盖率改善本身不是强度提升。',
        '', '旧协议、结果、失败、费用与检查点保留在上层LM01目录；本轮证据位于本目录。TR12控制、服务器和提交流程未由本任务改动。']
    (ROOT/'reports/REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    atomic(ROOT/'reports/CONTINUATION.json',dict(status=status,complete=workflow['complete'],active_job=None,next_action='Review complete fixed results; no additional samples or new hypothesis started.',TR12_control_transferred=False))
    partial=ROOT/'reports/PARTIAL_STATUS.json'
    if partial.exists() and not (ROOT/'reports/PARTIAL_STATUS_prior_snapshot.json').exists():
        (ROOT/'reports/PARTIAL_STATUS_prior_snapshot.json').write_bytes(partial.read_bytes())
    atomic(partial,dict(superseded=True,status=status,complete=workflow['complete'],authoritative_report='reports/SUMMARY.json',active_job=None))
    manifest={p.relative_to(ROOT).as_posix():dict(sha256=sha(p),bytes=p.stat().st_size) for p in ROOT.rglob('*') if p.is_file() and p.name!='DELIVERY_MANIFEST.json' and '.venv' not in p.parts and 'cache' not in p.parts}
    atomic(ROOT/'reports/DELIVERY_MANIFEST.json',dict(status=status,files=manifest))
    print(json.dumps({k:summary[k] for k in ('status','complete','scientific_decisions','contrasts','evaluation','admissible')},indent=2))

if __name__=='__main__':main()
