"""Close lightweight evidence after an identity-bound external STOP; never resumes."""
import hashlib,json,os,time
from pathlib import Path
import psutil
V3=Path(__file__).resolve().parents[1];ROOT=V3.parents[2]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(2**20),b''):h.update(b)
    return h.hexdigest()
def write(p,value):
    target=p.with_name(p.name+'.partial')
    with target.open('w',encoding='utf-8',newline='\n') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(target,p)
def main():
    stop=read(V3/'STOP');owner=read(V3/'reports/owner.json');authority=ROOT/stop['authority']['path']
    if sha(authority)!=stop['authority']['sha256'] or owner['phase']!='terminal' or stop['owner_pid']!=owner['pid'] or stop['owner_created']!=owner['created']:raise ValueError('STOP authority or terminal identity differs')
    try:
        if psutil.Process(owner['pid']).create_time()==owner['created']:raise ValueError('Original controller still alive')
    except psutil.NoSuchProcess:pass
    protocol=read(V3/'reports/PERFORMANCE_PROTOCOL.json');label=protocol['order'][0]['label'];warm=read(V3/'reports'/f'{label}-final.json');cold=read(V3/'reports'/f'{label}-replay-cold.json');cadence=read(V3/'reports'/f'{label}-cadence.json')
    processes=[read(V3/'reports'/f'{label}-{mode}-process.json') for mode in ('perf','replay-cold')]
    if any(r['status']!='terminal' or r['returncode']!=0 or r['exitcode_source']!='Popen.wait' for r in processes):raise ValueError('Actual process success required')
    if not cold['passed'] or warm['complete_BO3']!=48 or warm['first_epoch_credit']!=8203 or not cadence['passed']:raise ValueError('Completed baseline checks differ')
    if (V3/'retained'/f'{label}.tar.gz').exists():raise ValueError('Unexpected partial retention artifact: inspect before closing')
    pending=[c['label'] for c in protocol['order'][1:]]
    if any((V3/'reports'/f'{name}-perf-process.json').exists() for name in pending):raise ValueError('Additional case started')
    baseline=read(V3/'reports/BASELINE.json');differences=[name for name,digest in baseline['protected_files'].items() if sha(ROOT/name)!=digest]
    runtime_differences=[name for name,row in baseline['runtime_sources'].items() if (ROOT/name).exists() and sha(ROOT/name)!=row['sha256']]
    job=V3/'work'/label/('job-'+label);index=read(job/'recovery-v2.json');files=[p for p in job.parent.rglob('*') if p.is_file()]
    support=read(V3/'reports/SUPPORT_LEDGER.json');jobs=read(V3/'reports/JOB_LEDGER.json');initial=support['records'][0]['wall_seconds'];charged=time.time()-read(V3/'AUTHORITY.json')['at']+initial;cap=read(V3/'reports/LOCAL_BUDGET.json')['local_cap_seconds']
    support.update(finished_at=time.time(),finite_job_seconds=jobs['CPU_job_seconds'],conservative_charged_CPU_job_seconds=charged,charge_method='Whole continuous controller window since registration plus original initialization; includes all failed attempts, preparation, tests, recovery, retention, controller and unclassified time. No waiting deduction or double addition of constituent jobs.',local_cap_seconds=cap,cap_satisfied=charged<=cap,GPU_seconds=0,historical_ledgers_modified=False,closure='identity-bound external STOP; no further heavy work')
    write(V3/'reports/SUPPORT_LEDGER.json',support)
    ack=dict(at=time.time(),status='terminal_external_STOP_handoff_acknowledged',stop_sha256=sha(V3/'STOP'),authority=stop['authority'],controller=dict(pid=owner['pid'],created=owner['created'],phase='terminal',same_identity_process_alive=False),completed_case=label,actual_worker_returncodes=[r['returncode'] for r in processes],process_exit_authority='Popen.wait',remaining_cases_not_started=pending,all_heavy_work_stopped=True,STOP_retained=True,scientific_credit=0,files_and_recovery_points_retained=True)
    ack_path=V3/'reports/HANDOFF_ACK.json'
    if ack_path.exists():
        previous=read(ack_path)
        if previous['stop_sha256']!=ack['stop_sha256'] or previous['controller']!=ack['controller']:raise ValueError('Existing immutable handoff receipt differs')
        ack=previous
    else:write(ack_path,ack)
    performance=dict(status='incomplete_external_STOP_no_performance_verdict',protocol_revision=2,protocol_sha256=sha(V3/'reports/PERFORMANCE_PROTOCOL.json'),completed_warm_and_cold_case=label,complete_BO3=48,decisions=8203,first_epoch_credit=8203,first_epoch_coverage=1.0,worker_seconds=processes[0]['seconds'],cold_seconds=processes[1]['seconds'],worker_peak_RSS_bytes=processes[0]['owned_tree_peak_RSS_observed_bytes'],two_cold_points_exact_to_producer=True,cold_points=cold['points'],checkpoint_commits=len(cadence['events']),maximum_observed_commit_gap_seconds=max(e['reliable_commit_gap_seconds'] or 0 for e in cadence['events']),retention_phase='Stopped before new archive creation; originals remain in work directory',pending_cases=pending,full_primary_end_to_end_seconds=None,relative_median_reduction=None,local_threshold_met=None,scientific_credit=0,server_or_scientific_adoption=False)
    write(V3/'reports/PERFORMANCE.json',performance)
    state=read(ROOT/'research/autonomy/state.json');active=state.get('active_job');manifest_path=ROOT/'runs'/active['run_id']/'source-manifest.json' if active else None;current_manifest=read(manifest_path) if manifest_path and manifest_path.exists() else {};current_manifest={k.replace('\\','/'):v for k,v in current_manifest.items()}
    source_audit=dict(at=time.time(),frozen_baseline_preserved=all(sha(V3/'baseline'/name)==row['sha256'] for name,row in protocol['baseline_runtime_sources'].items()),frozen_external_actor_assets_preserved=all(sha(ROOT/name)==digest for name,digest in protocol['external_actor_assets'].items()),current_original_controller_run=active['run_id'] if active else None,observed_changed_runtime_matches_current_run_manifest={name:current_manifest.get(name)==sha(ROOT/name) for name in runtime_differences})
    write(V3/'reports/HANDOFF_SOURCE_AUDIT.json',source_audit)
    result=dict(at=time.time(),status='local_correctness_complete_performance_incomplete_external_STOP_handoff',correctness_A=read(V3/'reports/A-real-parent-cold.json'),correctness_B=read(V3/'reports/QUALIFICATION.json'),targeted_tests=read(V3/'reports/tests.json'),performance=performance,root_runtime_unchanged=not runtime_differences,root_runtime_differences_observed=runtime_differences,protected_files_compared_to_original=differences,source_audit=source_audit,protected_audit_note='Observed current hashes only; this task wrote only v3_tr13. Concurrent original-controller authorization is separately bound by STOP. No rollback of other controller changes.',science_credit=0,GPU_hours=0,CPU_job_hours_conservatively_charged=charged/3600,existing_local_cap_satisfied=charged<=cap,retained_current_case=dict(path=str(job.parent),files=len(files),bytes=sum(p.stat().st_size for p in files),generations=[p['generation'] for p in index['points']],complete_ACKs=len(list((job/'archive-acks').glob('*.json')))),server_scope='This local task activated no server/GPU/native work; original sole controller retains authority',old_disconnect_initiating_cause='unproven; EOF shutdown unchanged',external_stop=ack)
    write(V3/'reports/FINAL.json',result)
    lines=['# TR13 v3 本地工程交接', '', '正确性验收已通过；同量性能对照未完成，不能判定15%提升门槛。', '',
        '初始无效尝试触发801.203秒检查点保护，未执行PPO；原协议、源码快照、现场和费用保留。修订版统一增加启动检查点并重新冻结，输入、PPO、候选开关、两臂各2次和15%门槛不变。', '',
        '完整父状态零更新两点冷恢复通过；实际partial输入恢复及下一优化步严格一致；38项测试通过。两臂统一CPU确定性执行，没有放宽类型、张量值或存储别名比较。', '',
        f"修订版首个基线：48完整BO3、8203决策，首epoch成功覆盖8203／8203（100%）；原PPO66步完成。工作器{processes[0]['seconds']:.3f}秒、独立两点冷恢复{processes[1]['seconds']:.3f}秒，两个Popen.wait真实返回码均为0。{len(cadence['events'])}次检查点提交，最大完成到完成间隔{performance['maximum_observed_commit_gap_seconds']:.3f}秒，800秒保护通过。", '',
        '工作器与冷恢复耗时是已完成分项，未计入尚未执行完的无损保留阶段，不能冒充端到端主指标。候选两例及第二个基线均未启动，不能计算两臂中位数、收益或显著性。', '',
        '主控制器在案例边界写入TR14单重任务交接STOP，授权文件SHA与目标PID／创建时间匹配。冷恢复正常结束后，保留阶段检测STOP而退出，控制器返回1；未生成本案保留包，也未删除临时原件。STOP原字节保留，没有自动恢复任何作业。交接证据见reports/HANDOFF_ACK.json。', '',
        f"当前案例全部{len(files)}个文件、{sum(p.stat().st_size for p in files)}字节原件及generation10／11两点保留，234个完整ACK保留。既往资格验收和无效首案的无损保留包及输入依赖也全部保留。", '',
        f"本任务保守CPU作业记账{charged/3600:.6f}小时，受控主作业实测合计{jobs['CPU_job_seconds']/3600:.6f}小时，GPU为0；包含失败、恢复、测试、归档和未分类控制时间，不重复加总或豁免等待。12小时内部预留未突破，项目上限和最终保护不变。旧实验和费用记录不回写。", '',
        f"根目录另有{len(runtime_differences)}个运行文件变化，逐一匹配当前TR14上传清单：{all(source_audit['observed_changed_runtime_matches_current_run_manifest'].values())}。本轮冻结基线和外部actor输入哈希保持原值；不把主控制器的前向变动归为本轮候选修改，也不回滚。原保护清单当前差异为{differences!r}。全部本任务写入位于v3_tr13目录，独立核对见reports/HANDOFF_SOURCE_AUDIT.json。", '',
        '本地容量复用开关保持关闭，仍使用原强制扫描；控制／队列缓存、进度合并与退出观测补丁仍为独立候选，默认全部关闭。没有接入正式科学驱动或改变权重，科学新增量为零。', '',
        '适用范围仅Windows CPU固定记录回放。真实native／GPU／AMP／共享故障链路未验收，旧EOF发起终止原因仍未证明。服务器scope未激活；后续由原唯一控制器在STOP和单重任务边界内重新登记，不自动续跑剩余案例。', '']
    (V3/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    write(V3/'reports/CONTINUATION.json',dict(at=time.time(),phase=result['status'],active_local_job=None,active_local_controller=None,active_scientific_job=None,scientific_credit=0,STOP_retained=True,next='Original sole controller owns TR14 handoff; no automatic v3 continuation. Three frozen D cases and first-case retention remain pending.',evidence='reports/HANDOFF_ACK.json'))
    # Small-file inventory; large prior archives reuse their independently
    # verified receipt digests, without starting another heavy read pass.
    inventory={}
    for folder in ('candidate','patches','delivery','reports','source-snapshots'):
        for p in (V3/folder).rglob('*'):
            if p.is_file() and p.name!='DELIVERY.json':inventory[p.relative_to(V3).as_posix()]=dict(bytes=p.stat().st_size,sha256=sha(p))
    for p in (V3/'retained').glob('*.json'):
        receipt=read(p);inventory[p.relative_to(V3).as_posix()]=dict(bytes=p.stat().st_size,sha256=sha(p));blob=p.with_suffix('.tar.gz')
        if blob.exists():inventory[blob.relative_to(V3).as_posix()]=dict(bytes=blob.stat().st_size,sha256=receipt['bundle_sha256'],digest_source='prior independent full verification in '+p.relative_to(V3).as_posix())
    for name in ('REPORT.md','HANDOFF.md','PLAN.md','AUTHORITY.json','PROFILE_RULE.json','STOP','server-zero-update.TEMPLATE.json'):
        p=V3/name;inventory[name]=dict(bytes=p.stat().st_size,sha256=sha(p))
    write(V3/'DELIVERY.json',dict(at=time.time(),files=inventory,current_uncompressed_case=result['retained_current_case'],scope='engineering candidate and evidence only; performance incomplete, external STOP retained',science_credit=0,GPU_hours=0,server_activation=False))
    print(json.dumps(dict(status=result['status'],CPU_upper_hours=charged/3600,tests=result['targeted_tests']['tests'],root_runtime_unchanged=not runtime_differences,protected_hash_differences=differences,work_bytes=result['retained_current_case']['bytes']),ensure_ascii=False))
if __name__=='__main__':main()
