"""Independently apply the frozen numerical gates; keep pre-resume evidence."""
import hashlib,json,os,statistics,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent;V3=HERE.parents[1];ROOT=V3.parents[2]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(2**20),b''):h.update(b)
    return h.hexdigest()
def write(p,value):
    tmp=p.with_name(p.name+'.partial')
    with tmp.open('w',encoding='utf-8',newline='\n') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(tmp,p)
def main():
    terminal=read(HERE/'TERMINAL.json');activation=read(HERE/'RESUME_ACTIVATION.json')
    if not terminal['completed'] or read(V3/'reports/owner.json')['phase']!='terminal':raise ValueError('All finite tasks must actually complete first')
    protocol=read(V3/'reports/PERFORMANCE_PROTOCOL.json');cases=[];by_generation={};models=[]
    baseline=read(V3/'reports/BASELINE.json');frozen_ok=all(sha(V3/'baseline'/name)==row['sha256'] for name,row in baseline['runtime_sources'].items());original_harness_ok=all(sha(V3/name)==digest for name,digest in protocol['benchmarks'].items());assets_ok=all(sha(ROOT/name)==digest for name,digest in protocol['external_actor_assets'].items())
    candidate_ok=all(sha(V3/'candidate'/name)==digest for name,digest in read(V3/'reports/framework-v3-manifest.json')['runtime_sources'].items())
    inputs_ok=all(sha(V3/'reports'/name)==protocol[key] for name,key in [('INPUTS.json','inputs_sha256'),('framework-v3-manifest.json','candidate_manifest_sha256'),('QUALIFICATION.json','correctness_sha256')]) and sha(V3/'reports/PERFORMANCE_PROTOCOL.json')==activation['frozen_protocol_sha256']
    if not all([frozen_ok,original_harness_ok,assets_ok,candidate_ok,inputs_ok]):raise ValueError('Frozen source or input changed')
    jobs=read(V3/'reports/JOB_LEDGER.json');initial_rows=read(HERE/'before/JOB_LEDGER.json')['rows']
    if jobs['rows'][:len(initial_rows)]!=initial_rows:raise ValueError('Historical fee rows changed')
    for case in protocol['order']:
        label=case['label'];warm=read(V3/'reports'/f'{label}-final.json');cold=read(V3/'reports'/f'{label}-replay-cold.json');retention=read(V3/'retained'/f'{label}.json');cadence=read(V3/'reports'/f'{label}-cadence.json');processes=[read(V3/'reports'/f'{label}-{mode}-process.json') for mode in ('perf','replay-cold')]
        if any(p['returncode']!=0 or p['status']!='terminal' or p['exitcode_source']!='Popen.wait' for p in processes):raise ValueError('Actual process failure cannot be hidden by metrics')
        if not cold['passed'] or warm['complete_BO3']!=48 or warm['decisions']!=8203 or warm['first_epoch_credit']!=8203 or warm['positive_optimizer_steps']!=66 or warm['scientific_credit']!=0:raise ValueError('Full coverage/correctness differs from frozen gate')
        if not retention['full_archive_verified'] or not retention['two_recovery_points_cold_verified'] or not retention['released_new_temporary_bytes']:raise ValueError('Retention incomplete')
        if len(cadence['events'])!=12 or any(e.get('within_maximum_gap') is False or (e.get('reliable_commit_gap_seconds') or 0)>800 for e in cadence['events']):raise ValueError('800s cadence failed')
        for point in cold['points']:
            by_generation.setdefault(str(point['generation']),[]).append(point['semantic_sha256']);models.append(point['model_optimizer_RNG_sha256'])
        cases.append(dict(**case,worker_seconds=processes[0]['seconds'],cold_seconds=processes[1]['seconds'],retention_seconds=retention['seconds'],end_to_end_seconds=sum(p['seconds'] for p in processes)+retention['seconds'],peak_RSS_bytes=max(p['owned_tree_peak_RSS_observed_bytes'] for p in processes),bundle_bytes=retention['bundle_bytes'],maximum_commit_gap_seconds=max(e['reliable_commit_gap_seconds'] or 0 for e in cadence['events']),trace=warm['trace']))
    if any(len(rows)!=4 or len(set(rows))!=1 for rows in by_generation.values()) or len(models)!=8 or len(set(models))!=1:raise ValueError('All four full logical states must equal by generation')
    median=lambda arm,key:statistics.median(c[key] for c in cases if c['variant']==arm)
    medians={arm:median(arm,'end_to_end_seconds') for arm in ['baseline','candidate']};reduction=1-medians['candidate']/medians['baseline'];limits=protocol['acceptance']['resource_limits']
    gates=dict(RSS=median('candidate','peak_RSS_bytes')<=median('baseline','peak_RSS_bytes')*limits['candidate_median_peak_RSS_at_most_baseline_ratio']+limits['RSS_additive_bytes'],cold=median('candidate','cold_seconds')<=median('baseline','cold_seconds')*limits['candidate_median_cold_seconds_at_most_baseline_ratio']+limits['cold_additive_seconds'],bundle=median('candidate','bundle_bytes')<=median('baseline','bundle_bytes')*limits['candidate_median_bundle_bytes_at_most_baseline_ratio']+limits['bundle_additive_bytes'])
    passed=reduction>=protocol['acceptance']['median_reduction_at_least'] and all(gates.values())
    result=dict(at=time.time(),status='complete',cases=cases,median_seconds=medians,relative_median_reduction=reduction,resource_subgates=gates,resource_and_recovery_gate_passed=all(gates.values()),local_threshold_met=passed,per_generation_full_state_hashes={k:v[0] for k,v in by_generation.items()},all_8_cold_points_exact_to_producer=True,all_8_model_optimizer_RNG_equal=True,descriptive_only=True,server_or_scientific_adoption=False,applicability=protocol['applicability'],capacity_exception=read(HERE/'STORAGE_AMENDMENT_APPROVED.json'),cross_period_limitation='First baseline warm/cold preceded TR14; remaining phases followed it and background project data grew. Host shutdown invalidated the first incomplete candidate attempt; it is preserved and charged, and the same frozen case was repeated only after exact zero-update proof. Numerical gates remain unchanged; this is a descriptive local result across periods, not a contemporaneous significance claim.',one_time_resume_integrity_excluded_from_primary_but_fully_charged=True,host_shutdown_closure=read(HERE/'INTERRUPTION_CLOSURE.json'),interrupted_attempt_preserved=read(HERE/'INTERRUPTED_ATTEMPT_PRESERVED.json'))
    write(V3/'reports/PERFORMANCE.json',result)
    # Include a bounded closing envelope for delivery inventory and its check.
    # The post-delivery receipt must show this60s upper bound was sufficient.
    closing_started=time.time();closing_allowance=60
    oldsupport=read(HERE/'before/SUPPORT_LEDGER.json');jobs=read(V3/'reports/JOB_LEDGER.json');charged=activation['previous_closed_CPU_seconds']+activation['preflight_CPU_seconds']+closing_started-activation['active_window_started_at']+closing_allowance
    if charged>43200:raise ValueError('Finalization cannot exceed original cumulative budget')
    write(HERE/'FINALIZATION_ENVELOPE.json',dict(started_at=closing_started,maximum_seconds=closing_allowance,charged_as_conservative_upper_bound=True,includes_delivery_inventory_and_post_check=True,charged_cumulative_CPU_seconds=charged))
    support=dict(oldsupport);support.update(finished_at=time.time(),finite_job_seconds=jobs['CPU_job_seconds'],conservative_charged_CPU_job_seconds=charged,local_cap_seconds=43200,cap_satisfied=charged<=43200,GPU_seconds=0,charge_method='Prior closed upper bound plus conservative preflight and this active resume window through finalization, plus a60s closing upper bound for delivery inventory and post-check. Closed intermission excluded because no job/controller ran. All job/preparation/wait/failed costs retained; constituent jobs not added twice.',post_controller_finalization_allowance_seconds=closing_allowance,resume_evidence=str(HERE.relative_to(V3)),historical_ledgers_modified=False)
    write(V3/'reports/SUPPORT_LEDGER.json',support)
    final=dict(at=time.time(),status='local_engineering_complete_server_gate_pending',performance=result,correctness_A=read(V3/'reports/A-real-parent-cold.json'),correctness_B=read(V3/'reports/QUALIFICATION.json'),targeted_tests=read(V3/'reports/tests.json'),science_credit=0,GPU_hours=0,CPU_job_hours_conservatively_charged=charged/3600,cap_satisfied=charged<=43200,frozen_original_harness_unchanged=original_harness_ok,frozen_runtime_and_assets_unchanged=frozen_ok and assets_ok,old_evidence_preserved_in=str((HERE/'before').relative_to(V3)),root_state_policy_not_written_by_this_continuation=True,native_GPU_gate='Not executed by this continuation; separate original-controller registration required')
    write(V3/'reports/FINAL.json',final)
    lines=['# TR13 v3 本地同量对照完成', '', '按原数值门槛：'+('通过。' if passed else '未通过。'), '',
        f"基线端到端中位{medians['baseline']:.3f}秒；候选{medians['candidate']:.3f}秒；减少{reduction:.2%}。15%门槛及资源／恢复子门槛保持原值，资源子门槛为{gates!r}。", '',
        '| 案例 | 工作器秒 | 冷恢复秒 | 归档保留秒 | 端到端秒 | 峰值RSS GiB |', '|---|---:|---:|---:|---:|---:|']
    for c in cases:lines.append(f"| {c['label']} | {c['worker_seconds']:.3f} | {c['cold_seconds']:.3f} | {c['retention_seconds']:.3f} | {c['end_to_end_seconds']:.3f} | {c['peak_RSS_bytes']/2**30:.3f} |")
    lines+=['', '每案48完整BO3／8203决策，首epoch有效覆盖100%；两臂各2次，基线／候选／候选／基线顺序。8个冷恢复点均精确匹配各自保存前预期，按generation跨四案完整逻辑状态一致，模型／优化器／全部RNG一致；800秒检查点门槛通过。', '',
        '容量例外已由用户单独确认：首案待完成归档及剩余三案使用200GiB本地准入，原首案warm/cold的120GiB证据原样保留；其他输入、PPO、样本数、开关、I/O、CPU、RAM及采用门槛不变。原冻结文件未改动，容量／续跑时钟适配独立存档。', '',
        '首案warm/cold在TR14之前完成，其余步骤在之后执行，背景工作集和系统状态跨期变化。两次重复仅作描述，不声称统计显著或消除跨期影响。一次性中断后完整性复核、准备与无效尝试费用单列并全部入账，不用于放大某一臂主指标。', '',
        '11月1日09:47关机中断首个候选的未完成尝试；系统关机／开机日志、原running收据、完整现场和费用原样保留，没有伪造Popen退出码。第6／7代均独立恢复并严格匹配保存前尾状态及原父模型／优化器，确认PPO零更新后，按相同冻结案例重新测量。未完成尝试排除主指标；不是额外完整样本或结果筛选。旧票据期限不延长，新有限作业使用原累计预算的真实余量。', '',
        f"本任务累计CPU保守记账{charged/3600:.6f}小时（原闭合费用保持原值，新活动窗口续记，含交付清单及核对60秒保守上界）；GPU为0。原12小时内部预留未突破：{charged<=43200}。离线闭合间隔没有运行作业，不算活动窗口，也未用共享等待豁免清零费用。", '',
        '首案与后续案例均完成独立无损保留、完整字节核验、ACK及两个恢复点保留后，才释放本次临时副本；原结果、失败、费用和输入依赖全部保留。TR12、TR13、LM02和TR14科学状态均不由本轮续训或改写。', '',
        '结果仅适用于本机Windows CPU固定记录回放。正式native／GPU／AMP／共享故障链路未由本轮测试，不自动激活服务器候选或更换科学模型。独立证据与续跑控制适配见本次resumptions目录；原STOP和中断前报告原字节见before目录。', '']
    (V3/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    write(V3/'reports/CONTINUATION.json',dict(at=time.time(),phase=final['status'],active_local_controller=None,active_local_job=None,active_scientific_job=None,science_credit=0,next='Local comparison complete; no automatic server/science activation',resumption=str(HERE.relative_to(V3))))
    aggregated=read(ROOT/'research/autonomy/state.json').get('support_cost_aggregations',{}).get('D:/project/research/framework_optimization/v3_tr13',{}).get('CPU_seconds',0)
    write(HERE/'UNAGGREGATED_CPU_DELTA.json',dict(at=time.time(),total_current_task_CPU_seconds=charged,already_project_aggregated_CPU_seconds=aggregated,unaggregated_delta_seconds=max(0,charged-aggregated),project_state_modified=False,historical_fees_not_reset=True))
    print(json.dumps({'threshold_met':passed,'relative_median_reduction':reduction,'CPU_hours':charged/3600,'resource_gates':gates},ensure_ascii=False))
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8');main()
