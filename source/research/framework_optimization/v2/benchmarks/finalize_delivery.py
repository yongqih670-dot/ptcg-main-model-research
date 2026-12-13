"""Assemble verified local engineering evidence; never activates a server job."""
import difflib,hashlib,json,os,platform,statistics,sys,time,zipfile
from pathlib import Path
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2];sys.path[:0]=[str(ROOT),str(V2/'source')]
from fo_v2.durable import atomic_json,full_hash,read,exclusive

def sha(p):return full_hash(p)[0]
def rel(p):return str(p.relative_to(ROOT)).replace('\\','/')
def main():
    result=read(V2/'reports/PIPELINE_RESULT.json');tests=read(V2/'reports/acceptance-tests.json');pairs=read(V2/'reports/TWO_POINT_COLD_RESULT.json');bridge=read(V2/'reports/FULL_BRIDGE_COLD.json');gradient=read(V2/'reports/real_gradient_parity.json')
    if not result.get('complete') or not result.get('full_state_optimizer_rng_exact_parity') or not tests['passed'] or not pairs['passed'] or pairs['complete_deserialized_points']!=12:raise ValueError('Acceptance incomplete')
    if not bridge['passed'] or not bridge['full_exact_model_optimizer_all_RNG_sampler_cursor_league_tail'] or gradient['gradient_max_error']>2e-6:raise ValueError('Full recovery/gradient evidence incomplete')
    for name in ('pilot-owner.json','pair-owner.json','full-bridge-owner.json'):
        if read(V2/'reports'/name)['phase']!='terminal':raise ValueError('Engineering process is not terminal')
    # Do not silently accept artifacts changed after any prior successful case.
    for p in (V2/'reports/accepted-cases').glob('*.json'):
        for name,digest in read(p)['evidence'].items():
            if sha(V2/name)!=digest:raise ValueError('Sealed acceptance evidence drift: '+name)
    old=read(V2/'baseline/manifest.json');drift=[]
    from acceptance_schedule import verify_dispatch_only_change
    frozen=read(V2/'reports/MEASUREMENT_SOURCE_v3.json')
    full_ast=verify_dispatch_only_change(V2/'repairs/SUPERVISOR_EXIT_RACE_01/benchmarks/pipeline.py',V2/'benchmarks/pipeline.py',frozen['source_sha256']['benchmarks/pipeline.py'])
    atomic_json(V2/'reports/MEASUREMENT_COMPATIBILITY.json',dict(passed=True,entire_AST_except_finite_dispatch_identical=True,main_and_reference_configuration_included=True,workload_AST_sha256=full_ast))
    for group in ('baseline','prior_candidate','protected'):
        for name,v in old[group].items():
            if sha(ROOT/name)!=(v['sha256'] if isinstance(v,dict) else v):drift.append(name)
    prior=V2.parent;original=read(prior/'reports/delivery_manifest.json')
    for row in original['files']:
        if sha(prior/row['path'])!=row['sha256']:drift.append('v1/'+row['path'])
    if drift:raise ValueError('Read-only protected drift: '+repr(drift))
    from build_route import main as route
    route()
    # Prepare forward and reverse diffs without writing production files.
    diff=[]
    for p in sorted((V2/'patches/route').rglob('*.py')):
        name=str(p.relative_to(V2/'patches/route')).replace('\\','/');before=V2/'baseline'/name
        prior_text=before.read_text(encoding='utf-8') if before.exists() else ''
        diff.append(''.join(difflib.unified_diff(p.read_text(encoding='utf-8').splitlines(True),prior_text.splitlines(True),fromfile='a/'+name,tofile='b/'+name if before.exists() else '/dev/null')))
    (V2/'patches/V2-CPU-route.rollback.diff').write_text(''.join(diff),encoding='utf-8')
    repair=V2/'repairs/SUPERVISOR_EXIT_RACE_01';changes=[]
    for name in ('pilot_supervisor.py','pipeline.py'):
        a=repair/'benchmarks'/name;b=V2/'benchmarks'/name
        changes.append(''.join(difflib.unified_diff(a.read_text(encoding='utf-8').splitlines(True),b.read_text(encoding='utf-8').splitlines(True),fromfile='before/'+name,tofile='after/'+name)))
    (repair/'repair.diff').write_text(''.join(changes),encoding='utf-8')
    atomic_json(repair/'after.json',dict(status='resolved',normal_and_nonzero_exit_codes_from='Popen.wait',
        original_candidate16_1_cold_exit='unknown_not_backfilled',replacement='cold-worker-candidate16-1-attempt1.json',
        compute_AST_unchanged=True,monitor_poll_period_seconds=1,performance_window_workload_unchanged=True,
        whole_child_timing_note='Exit-sampling race handling and durable receipts changed only supervision. Original/candidate workload AST and runtime identical; <=1s polling granularity remains. Replaced cold duration is measured anew, original unknown attempt excluded from performance and retained as failure.',
        source_files={rel(V2/'benchmarks'/name):sha(V2/'benchmarks'/name) for name in ('pilot_supervisor.py','pipeline.py','acceptance_schedule.py')}))
    import psutil,torch,numpy
    environment=dict(python=sys.version,executable=sys.executable,base_executable=getattr(sys,'_base_executable',None),platform=platform.platform(),
        logical_cpus=psutil.cpu_count(),RAM_bytes=psutil.virtual_memory().total,torch=torch.__version__,numpy=numpy.__version__,
        torch_config=torch.__config__.show(),cuda_build=torch.version.cuda,
        binary_sha256={str(p):sha(p) for p in {Path(sys.executable),Path(getattr(sys,'_base_executable',sys.executable))} if p.exists()},
        note='Recorded local environment; no server/GPU environment measured in this task')
    atomic_json(V2/'reports/ENVIRONMENT.json',environment)
    sources=[p for folder in ('source','benchmarks','tests') for p in (V2/folder).rglob('*.py')]
    targets={str(p.relative_to(V2/'patches/route')).replace('\\','/'):sha(p) for p in (V2/'patches/route').rglob('*.py')}
    source_files={rel(p):sha(p) for p in sources}
    from review_delivery import package as source_package
    for name,data in source_package(read(V2/'reports/server-job-config.draft.json')).items():
        p=ROOT/name
        if p.is_file() and name not in targets:
            if sha(p)!=hashlib.sha256(data).hexdigest():raise ValueError('Unbound package override: '+name)
            source_files[name]=sha(p)
    for name,ref in old['baseline'].items():
        normalized=name.replace('\\','/')
        if normalized.endswith('.py') and normalized not in targets:source_files[normalized]=ref['sha256'] if isinstance(ref,dict) else ref
    manifest=dict(schema=2,status='local_engineering_accepted_server_unregistered',source_files=source_files,integration_targets=targets,
        input_evidence={rel(V2/'reports'/n):sha(V2/'reports'/n) for n in ('FIXTURE.json','FIXTURE_REFINEMENT.json','PIPELINE_PROTOCOL.json','MEASUREMENT_SOURCE_v3.json','RESUME_IDENTITY.json')},
        acceptance_evidence={rel(V2/'reports'/n):sha(V2/'reports'/n) for n in ('PIPELINE_RESULT.json','TWO_POINT_COLD_RESULT.json','FULL_BRIDGE_COLD.json','FULL_BRIDGE_WARM.json','real_gradient_parity.json','acceptance-tests.json','CPU_REFERENCE_GATE.json','ENVIRONMENT.json')},
        production_applied=False,server_job_started=False,scientific_decision_credit=0)
    atomic_json(V2/'reports/CANDIDATE_MANIFEST.json',manifest)
    from build_server_request import main as request
    request()
    from review_delivery import main as review
    review();package=read(V2/'reports/PACKAGE_REVIEW.json')
    cases=[]
    for r in result['cases']:
        k=r['kind'];i=r['repeat'];seal=read(V2/'reports/accepted-cases'/f'{k}-{i}.json');cold=read(V2/'reports'/f'cold-{k}-{i}.json')
        cases.append(dict(kind=k,repeat=i,decisions=r['successful_first_epoch_decisions'],complete_BO3=r['complete_BO3'],PPO_minibatches=len(r['PPO_steps']),
            pipeline_seconds=r['wall_seconds'],worker_plus_cold_seconds=seal['whole_worker_and_cold_seconds'],
            effective_engineering_decisions_per_second=r['successful_first_epoch_decisions']/seal['whole_worker_and_cold_seconds'],
            maximum_reliable_commit_gap_seconds=r['maximum_reliable_commit_gap_seconds'],controlled_read_bytes=r['controlled_read_bytes'],
            model_optimizer_digest=r['final_model_optimizer_digest'],RNG_digest=r['final_RNG_digest'],cold_logp_error=cold['logp_max_abs'],cold_value_error=cold['value_max_abs'],
            full_restore=True,retained_points_deserialized=2,archive_pending_objects=r['final_pending_archive_objects'],
            objects=r['objects'],transport=r['transport'],capacity_full_scans=r['capacity_full_scans'],phases_seconds=r['phases_seconds'],
            worker_observed_peak_RSS_bytes=read(V2/seal['worker_receipt'])['owned_tree_peak_RSS_observed_bytes']))
    receipts=[]
    for p in (V2/'reports').glob('*worker*.json'):
        v=read(p)
        if 'seconds' in v:receipts.append(dict(path=rel(p),seconds=v['seconds'],returncode=v.get('returncode'),monitor_error=v.get('monitor_error')))
    known_seconds=sum(r['seconds'] for r in receipts)
    old_failed_windows=[]
    for p in (V2/'failed_candidates/fp32_default_reference').glob('pipeline-*.json'):
        v=read(p);old_failed_windows.append(dict(path=rel(p),pipeline_window_seconds=v['wall_seconds'],performance_accepted=False,complete_job_cost_known=False))
    summary=dict(status='local_acceptance_complete_server_not_executed',at=time.time(),variants=result['summary'],cases=cases,tests=tests,
        strict_model_optimizer_RNG_parity=True,two_point_fresh_process_acceptance=pairs,full_original_reference_bridge_acceptance=bridge,full_original_reference_bridge_warm=read(V2/'reports/FULL_BRIDGE_WARM.json'),packed_local_gradient_parity=gradient,source_protection_mismatches=drift,
        supervisor_exit_race_repaired=True,source_packet=package,scientific_decisions=0,GPU_job_seconds=0,TR12_resumed=False,LM02_changed=False,
        performance_scope='Local Windows complete recorded BO3 replay. Primary timing is worker startup/preparation/replay/PPO/checkpoint/archive/retention plus fresh cold child, excluding controller sealing and final supplementary 12-point acceptance. No native stepping or SSH/network.',
        historical_default_reference_speedup_accepted=False,server_end_to_end_speedup=None,server_acceptance='not_registered_not_started',
        unmeasured=['actual server filesystem/network/service/lease route','server16MiB/s','native environment batching','GPU packed/AMP','formal PPO driver integration','continuous archive lag under native production load'],
        feature_status={
            'P0':'Real archived backpressure regression passes generated source patch; typed lifecycle/idempotent accounting API tested, production not applied.',
            'P1':'Immutable per-version model/optimizer plus small full tail and archived descriptors; strict six-case parity and twelve cold point loads passed.',
            'P2':'Buffered transaction writes, fsync, complete reservations, identity-bound hash reuse tested locally; global server ledger payload prepared. Original outer guard retained at first4MiB gate.',
            'P3':'Bounded async outbox/local compressed bundle and complete original ACK validated locally; real remote bundle RPC/native lag integration pending.',
            'P4':'Hash-bound sole-controller CPU engineering scope route prepared; historical policy/tickets unchanged. Broader future training policy is not activated.',
            'P5':'Prior packed FP32 forward/derivative/optimizer boundary tests reused; AMP default off. No full packed replay, native concurrency or GPU acceptance claim.'},
        accounting=dict(scope='isolated v2 engineering, no changes to original ledgers',observed_current_supervisor_seconds=known_seconds,observed_current_supervisor_CPU_job_hours=known_seconds/3600,receipts=receipts,
            older_numerically_failed_pipeline_windows=old_failed_windows,
            excluded_from_this_sum='Original unknown-exit cold attempt, older failed pilots and early preflight/control/editor time; raw originals retained and not asserted zero. This is measured subtotal, not complete task billing.'),
        limitations=['Two repetitions only, not a server throughput confidence interval.','Original and resumed runs were sequential at different wall times; background system load not fully controlled.','Existing CPU numerical reference flags are identical for all variants and are not a production default change.','Baseline uses original production checkpoint/PPO functions under the same local aggregate read envelope as candidates; native pacing semantics are not a measured server baseline.','Archive thread phases overlap wall time and must not be added.','Baseline Objects counters are unused, so zero there does not mean zero baseline writes.','The isolated replay capacity ledger differs from the full-project server ledger; actual working-set metadata scan cost requires host acceptance.','Original unknown-exit cold attempt remains unresolved historically; replacement is a new zero-update verification.'])
    atomic_json(V2/'reports/FINAL_SUMMARY.json',summary)
    lines=['# Framework v2 本地工程验收报告','',
        '本地固定回放验收完成；服务器尚未登记或执行。六组最终模型、优化器、完整 RNG 摘要逐字节一致，六次冷进程数值验证通过；另在六个冷进程中完整反序列化了两个保留点，共十二点。正式训练路由未启用，TR12 与 LM02 保持原终态。','',
        '| 方案 | 重复 | 回放窗口秒 | worker＋冷恢复秒 | 有效工程决策/秒 | 最大可靠提交间隔秒 |','|---|---:|---:|---:|---:|---:|']
    for c in cases:lines.append(f"| {c['kind']} | {c['repeat']} | {c['pipeline_seconds']:.3f} | {c['worker_plus_cold_seconds']:.3f} | {c['effective_engineering_decisions_per_second']:.3f} | {c['maximum_reliable_commit_gap_seconds']:.3f} |")
    lines.extend(['','每组都是冻结的 48 完整 BO3 / 8,203 首 epoch 成功优化覆盖决策。它们是同一批记录的工程重复回放，科学新增训练量为零。计时含 worker 启动、输入准备、PPO、checkpoint、归档、恢复材料保留及独立冷恢复；控制器封存哈希和最后十二点补充验收另列，不混入比较。',''])
    for kind,row in result['summary'].items():lines.append(f"- {kind}：worker＋冷恢复中位数 {row['median_seconds']:.3f} 秒，范围 {row['minimum_seconds']:.3f}–{row['maximum_seconds']:.3f} 秒；相对 baseline4 为 {row['local_replay_speedup_vs_baseline']:.3f} 倍。")
    lines.extend(['','上述速度只适用于本地固定完整回放。基线调用原生产 checkpoint/PPO 函数，三臂共用本地统一读预算封套，并非直接测量原生服务器的节流语义。两个重复不能证明服务器端到端达到两倍；16 MiB/s 尚无服务器 I/O 验收。','',
        'checkpoint 改为每个已提交模型版本仅保存一次 actor/critic/optimizer，频繁保存 RNG/cursor/league/pending 小对象，并归档不可变恢复描述符。完整原始字节 ACK 仍限制删除；两个恢复点和活动引用仍受保护。缓冲写入、身份绑定哈希复用、事务预留及异步归档减少重复工作；未改 PPO、对手、收益或数值门槛。','',
        f"固定回放本身不执行 native 对手恢复。另用已验收的完整尾部父状态做独立 CPU 桥接验收：保留 104 个 pending 决策、{bridge['league_snapshot_count']} 个 league 快照及 {bridge['reference_count']} 个真实原始引用；在独立冷进程从两个点逐字段恢复并核对所有 canonical 文件 SHA。该零更新功能验收另列，不混入提速比较，也不代表服务器 I/O 或 native stepping 已测。",'',
        f"完整原始引用桥接的 warm 验收窗口 {read(V2/'reports/FULL_BRIDGE_WARM.json')['seconds']:.3f} 秒，独立 cold 窗口 {bridge['seconds']:.3f} 秒；cold 实际受控读取 {bridge['read_bytes']/2**30:.3f} GiB。全项目容量初检与周期扫描仍有成本；固定回放的小隔离账本不能替代服务器真实工作集验收。",'',
        f"冻结原前向参考门槛为 logp≤1e-4、value≤2e-4；CPU 参考通过。现有 packed FP32 的局部梯度测试仍使用 2e-6 门槛；本轮完整回放没有切换到 packed 或 AMP。测试共 {tests['tests']} 项通过，包括真实背压终态、非零退出、PID 复用、os._exit 提交前后崩溃、恢复路由、容量和 ACK 失败。",'',
        '失败和修复：默认 CPU 后端先导未通过严格跨进程数值一致性，其 3.53 倍观察废弃但材料保留。之后三臂共同使用确定性 CPU 参考配置，生产默认值不变。本轮第四次冷恢复遇到监控枚举已退出进程的竞争；原退出码未知，日志和源码原件封存。修复后只重做该冷恢复并取得真实退出码零，保留四个已有回放，补齐两个缺失回放。源码 AST 证明计算路径未变；监控仍按一秒采样，主比较另含新测冷恢复时长。','',
        '最后一组基线首次尝试在初始化阶段因系统可用内存低于原 8 GiB 门槛退出，尚无 PPO 更新，真实退出码 1、58.797 秒均保留。独立记录连续 50 秒带启动余量的内存恢复证据后，只重试该缺失工程样本；原运行门槛与计算路径未变。提速中位数基于成功完成固定工作量的样本，不是所有排障/失败成本的摊销速度。','',
        '旧 v1 复用测试曾向旧梯度报告写入完全相同的原字节；已与原交付 SHA 核对一致，并修复测试输出目录，之后输出仅留 v2。旧结果、费用及全部保护文件哈希核验通过。','',
        '异步归档计时与 PPO/checkpoint 重叠，不能相加。机器汇总列出受控读字节、序列化/fsync/验证、容量扫描、压缩包字节和观察峰值 RSS；baseline 的 Objects 零计数是未使用该计数器，不代表无写入。原生持续负载下的备份延迟尚未测量。基线若实际提交间隔超过 600 秒会原样报告；本地候选满足并不能替代原生环境的 600 秒门禁。','',
        f"源码包 initialize 控制帧为 {package['initialize_frame_bytes']:,} 字节，距原 1 MiB 上限余 {package['margin_bytes']:,} 字节；所有打包源码编译通过。打包尺寸检查只模拟本地封装，不代表有效登记、远程导入或硬件验收。",'',
        '服务器交接：见 ../CONTROLLER_HANDOFF.md、SERVER_ADMISSION_REQUEST.json、server-job-config.draft.json。原控制器须先核对实时身份/路径/资源/容量和原始引用，再应用已审阅补丁并登记哈希绑定收据，通过原 runner 启动 CPU 零更新差异验收。候选不能自签、续训 TR12 或自行发起第二控制链。','',
        '交付源码/输入/环境哈希见 CANDIDATE_MANIFEST.json、ENVIRONMENT.json、MEASUREMENT_SOURCE_v3.json 和 RESUME_IDENTITY.json；逐组实数与费用测量子集见 FINAL_SUMMARY.json。旧先导、未知退出和控制器编辑等时间不冒充零费用，原日志保留。旧票据限额、费用、失败和 attempt 不回写；record/alert 前向策略只供未来明确登记的工程任务。'])
    (V2/'reports/REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    include=[p for folder in ('source','benchmarks','tests','patches','baseline') for p in (V2/folder).rglob('*') if p.is_file() and p.suffix in ('.py','.diff','.json')]
    include += [V2/n for n in ('README.md','CONTROLLER_HANDOFF.md','POLICY_DELTA.json','AUTHORITY.json')]
    include += [V2/'reports'/n for n in ('REPORT.md','FINAL_SUMMARY.json','CANDIDATE_MANIFEST.json','SERVER_ADMISSION_REQUEST.json','server-job-config.draft.json','ENVIRONMENT.json','PACKAGE_REVIEW.json','PIPELINE_PROTOCOL.json','CPU_REFERENCE_GATE.json','real_gradient_parity.json','FULL_BRIDGE_COLD.json','FULL_BRIDGE_WARM.json','acceptance-tests.json','TWO_POINT_COLD_RESULT.json')]
    include += [V2/'reports'/n for n in ('PIPELINE_RESULT.json','MEASUREMENT_SOURCE_v3.json','MEASUREMENT_SOURCE_v3.zip','MEASUREMENT_COMPATIBILITY.json','RESUME_IDENTITY.json','acceptance-tests.txt','RAM_READMISSION.json')]
    for pattern in ('pipeline-*.json','cold-*.json','*worker*.json','pair-*.json'):
        include += list((V2/'reports').glob(pattern))
    include += list((V2/'reports/accepted-cases').glob('*.json'))+list((V2/'reports/mitigations').glob('*.json'))
    include += [repair/n for n in ('before.json','after.json','repair.diff','benchmarks/pipeline.py','benchmarks/pilot_supervisor.py','reports/pipeline-deterministic-console.txt')]
    include += list((V2/'failed_candidates/fp32_default_reference').glob('*.json'))
    with zipfile.ZipFile(V2/'framework-v2-handoff.zip','w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(set(include)):z.write(p,str(p.relative_to(V2)).replace('\\','/'))
    inventory={str(p.relative_to(V2)).replace('\\','/'):dict(sha256=sha(p),bytes=p.stat().st_size) for p in include}
    inventory['framework-v2-handoff.zip']=dict(sha256=sha(V2/'framework-v2-handoff.zip'),bytes=(V2/'framework-v2-handoff.zip').stat().st_size)
    atomic_json(V2/'reports/DELIVERY_INVENTORY.json',dict(status='local_complete_hardware_pending',files=inventory,full_replay_dataset_included_in_zip=False))
    atomic_json(V2/'reports/CONTINUATION.json',dict(at=time.time(),status='local_engineering_complete_delivered',active_pid=None,server_status='not_registered_not_started',TR12_resume=False,next='sole original controller reviews and registers CPU difference gate; no autonomous server launch by v2'))
    print(json.dumps(dict(status=summary['status'],tests=tests['tests'],summary=result['summary'],source_frame=package['initialize_frame_bytes'])))
if __name__=='__main__':
    with exclusive(V2/'pilot.lock'):main()
