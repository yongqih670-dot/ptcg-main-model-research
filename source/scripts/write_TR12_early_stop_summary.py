"""Readable final review and cost receipts; preserves the immutable statistics."""
import json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,atomic_json,sha256,utcnow

def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
def main():
    start=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
    phase=s['forward_phases']['TR12'];assert phase['status']=='complete' and phase['no_further_training']
    result=ROOT/'research/autonomy/TR12-result.json';assert ref(result)==s['TR12_result'];r=read_json(result)
    pipeline=read_json(ROOT/'research/autonomy/engineering/TR12-early-stop-evaluation-pipeline.json');assert pipeline['status']=='complete'
    outer=[]
    for step in pipeline['steps']:
        if step.get('exit_code')!=0 or step['role'] not in pipeline['runs']:continue
        run=ROOT/'runs'/pipeline['runs'][step['role']]
        charged=sum(a.get('counted_execution_seconds',a['seconds']) for a in read_json(run/'attempts.json'))
        extra=max(0,step['wall_seconds']-charged)
        outer.append({'role':step['role'],'controller_measured_role_wall_seconds':step['wall_seconds'],
            'canonical_attempt_seconds_already_charged':charged,'additional_CPU_preparation_and_control_seconds':extra})
    additional=sum(x['additional_CPU_preparation_and_control_seconds'] for x in outer)
    s['budget_used']['cpu_job_wall_hours']+=additional/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_EVAL_OUTER_PREPARATION_AND_CONTROL_ACCOUNTING',
        'budget_hypothesis_id':'TR12','CPU_seconds':additional,'measured_nonoverlapping_role_remainders':outer,
        'failed_preinitialization_permission_probe_already_charged_separately':True})
    budget=s['budget_used'];base=phase['baseline_budget_used'];attempts=[]
    for kind in ['training_run_ids','engineering_run_ids','evaluation_run_ids']:
        for rid in phase[kind]:
            path=ROOT/'runs'/rid/'attempts.json'
            if path.exists():attempts.append({'role':kind,'run_id':rid,'attempt_receipt':ref(path),'attempts':read_json(path)})
    cost={'at':utcnow(),'project_budget_snapshot':budget,
        'TR12_phase_GPU_hours':budget['gpu_job_wall_hours']-base['gpu_job_wall_hours'],
        'TR12_phase_CPU_hours':budget['cpu_job_wall_hours']-base['cpu_job_wall_hours'],
        'all_original_attempts_failed_runs_and_fees_preserved':True,'all_phase_attempt_receipts':attempts,
        'evaluation_outer_preparation_and_control_seconds':outer,
        'shared_wait_exclusion':'Only identity-bound verified shared-resource idle is excluded; preparation, archive I/O, recovery and unverified durations count.',
        'first_segment_conservative_full8h_charge_retained':True,
        'light_unmeasured_control_helpers_conservatively_charged60_seconds_not_exact_phase_measurement':True}
    cost_path=ROOT/'research/autonomy/TR12-final-cost-reconciliation.json';assert not cost_path.exists();atomic_json(cost_path,cost)
    primary=ROOT/'runs'/pipeline['runs']['primary'];rows=read_series(primary/'series.jsonl');counts={}
    for cell in ['TR11-vs-ppo','endpoint-vs-ppo']:
        group=[x for x in rows if x['cell_id']==cell]
        counts[cell]={outcome:sum(x['result']==outcome for x in group) for outcome in ['win','draw','loss']}
    process=read_json(ROOT/'research/autonomy/TR12-process-analysis.json');cadence=read_json(ROOT/'research/autonomy/TR12-checkpoint-cadence-audit.json')
    m=r['primary'];dev=r['secondary']['panels'];phases=process['training_process_exclusive_phases'];gain=100*m['gain'];lo,hi=[100*x for x in m['ci95']]
    primary_class={'improved':'固定对手主门槛通过','regressed':'固定对手主比较显示退步','inconclusive':'固定对手主门槛未通过，证据不足'}[r['primary_learning_classification']]
    lines=[f'TR12 提前停止后的恢复验收与实验评论（{utcnow()}）','',
        '用户已主动结束训练；没有续训、扩样、换模型或新科学假设。终点是最后提交的version15，选取时尚未独立评测。',
        '完整当前状态恢复通过：源generation19/20均可CPU冷恢复；GPU新进程模型、优化器、全部RNG和输出一致；新增采样/优化均为0。',
        '本地和服务器恢复数据保留；完整训练数据GitHub上传继续取消。','',
        f'实际TR12新增57,762条唯一首epoch成功优化决策，原计划320,768条，完成18.01%，缺263,006条。原训练量目标未完成。',
        '继承父模型后累计106,935条、15更新，其中TR12新增7更新。项目去重总量745,627条、95更新。',
        'TR12新采样64,622条，来自366个完整BO3/944局；其中57,762条获有效覆盖、53条在KL早停后未获覆盖，6,807条为保留的未优化尾部。未完成BO3编号472未计入。','',
        '独立评测：50BO3可靠性检查通过，错误/非法动作/超时/内部随机回退均为0；主比较3,200BO3、开发面板2,400BO3均完成。',
        f'TR11父版：{100*m["scores"]["TR11-vs-ppo"]:.3f}% BO3得分，W/D/L={counts["TR11-vs-ppo"]["win"]}/{counts["TR11-vs-ppo"]["draw"]}/{counts["TR11-vs-ppo"]["loss"]}，n=1600。',
        f'提前停止终点：{100*m["scores"]["endpoint-vs-ppo"]:.3f}% BO3得分，W/D/L={counts["endpoint-vs-ppo"]["win"]}/{counts["endpoint-vs-ppo"]["draw"]}/{counts["endpoint-vs-ppo"]["loss"]}，n=1600。',
        f'增益{gain:+.3f}个百分点，95%CI [{lo:+.3f}, {hi:+.3f}]个百分点；{primary_class}。',
        '主门槛保持增益至少5个百分点且95%CI下界>0。每臂800/800席位，按完整BO3独立bootstrap20,000次；没有扩样刷显著性。','',
        '开发面板（固定8对手；每对手每策略100BO3，50/50席位；等权）：']
    for panel in ['full_eight','original_four']:
        x=dev[panel];lines.append(f'{panel}: 终点{100*x["scores"]["endpoint"]:.2f}%，TR11 {100*x["scores"]["TR11"]:.2f}%，release_anchor {100*x["scores"]["anchor"]:.2f}%。')
        for name,c in x['contrasts'].items():lines.append(f'  {name}: {100*c["gain"]:+.2f}pp，95%CI [{100*c["ci95"][0]:+.2f}, {100*c["ci95"][1]:+.2f}]pp（描述性、多重比较未校正）。')
    lines+=['','逐对手BO3得分：']
    for opponent in dev['full_eight']['weights']:
        c=r['secondary']['cells'];lines.append(f'{opponent}: 终点{100*c[f"endpoint-vs-{opponent}"]:.1f}%，TR11 {100*c[f"TR11-vs-{opponent}"]:.1f}%，anchor {100*c[f"anchor-vs-{opponent}"]:.1f}%。')
    lines+=['','训练过程评论：',
        '新增7次更新的模型、优化器和梯度均为有限值，策略梯度非零；这证明优化实际发生，不证明棋力提高。',
        '更新间平均entropy约0.37–0.39，loss/value loss随新批次波动，未见可用于宣称单调学习的损失趋势。',
        'version11在第二epoch触发KL早停，首epoch已完整覆盖；version15首epoch最后53条在KL约0.03214处停止，因此只计8,192/8,245条。',
        '训练对固定对手的小批次BO3得分约35%–60%，样本小且用于训练反馈，只能描述，不能据此选checkpoint或宣称泛化。',
        f'本段独占计时：完整哈希{phases["checkpoint_full_hash"]["seconds"]:.1f}秒（{phases["checkpoint_full_hash"]["percent_of_instrumented_training_process"]:.2f}%），归档ACK等待{phases["archive_ACK_wait"]["seconds"]:.1f}秒（{phases["archive_ACK_wait"]["percent_of_instrumented_training_process"]:.2f}%），PPO前反向主机耗时{phases["PPO_forward_backward_step_host_elapsed"]["seconds"]:.1f}秒（{phases["PPO_forward_backward_step_host_elapsed"]["percent_of_instrumented_training_process"]:.2f}%）。',
        '这些数据说明归档、哈希和存储开销很重；控制器与训练进程计时重叠，不可相加，主机PPO耗时不是CUDA内核利用率。',
        '已证实服务器因归档背压保存退出；本地终态判定未接受该状态而报错。未证明网络或同期GitHub上传造成了积压。',
        f'600秒历史保护存在工程偏差：断点文件mtime代理有{cadence["file_mtime_gaps_over600"]}个间隔超过600秒，最大{cadence["maximum_file_mtime_gap_seconds"]:.1f}秒。文件时间不是精确单调提交时刻，不能认证严格600秒持久化间隔；完整当前字节恢复通过不代表长期无人值守链路已验收。','',
        f'费用：本阶段累计GPU作业{cost["TR12_phase_GPU_hours"]:.4f}小时、CPU作业{cost["TR12_phase_CPU_hours"]:.4f}小时；项目累计GPU {budget["gpu_job_wall_hours"]:.4f}小时、CPU {budget["cpu_job_wall_hours"]:.4f}小时。此快照尚未计入本文件生成的微量CPU时间，最终state为准。',
        '旧失败、原8小时保守计费、所有attempt和原截止保留。只有已核实共享资源等待扣除；准备、恢复、归档、评测和未知时间入账。','',
        '结论边界：固定主对手与训练对手重叠；开发池也不是未触碰最终池。native未暴露seed，不宣称逐局配对复现。',
        '本次评测只评论该提前停止终点，不回答原320,768新增决策终点的效果；没有独立第二seed/最终池/部署与比赛验收，不自动晋级或提交。',
        f'统计原报告：{result}',f'完整恢复收据：{ROOT/phase["full_early_stop_recovery_acceptance"]["path"]}',f'费用及attempt索引：{cost_path}']
    text_path=ROOT/'research/autonomy/TR12-final-summary.txt';assert not text_path.exists();text_path.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    summary=ROOT/'research/autonomy/TR12-final-summary.json';atomic_json(summary,{'at':utcnow(),'statistical_result':ref(result),
        'readable_report':ref(text_path),'costs':ref(cost_path),'recovery':phase['full_early_stop_recovery_acceptance'],
        'scientific_training_stopped':True,'original_training_target_complete':False,'promotion_eligible':False})
    elapsed=time.monotonic()-start;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_FINAL_READABLE_REPORT_AND_COST_INDEX','budget_hypothesis_id':'TR12','CPU_seconds':elapsed})
    s['TR12_final_summary']=ref(summary);s['updated_at']=utcnow();atomic_json(sp,s)
    latest=read_json(ROOT/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),TR12_final_summary=ref(summary),budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
    print({'report':str(text_path),'summary':ref(summary),'CPU_seconds':elapsed})
if __name__=='__main__':main()
