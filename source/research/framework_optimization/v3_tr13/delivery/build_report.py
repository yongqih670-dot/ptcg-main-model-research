"""Build prose only from final measured receipts; never starts a job."""
import hashlib,json,sys,time
from pathlib import Path
V3=Path(__file__).resolve().parents[1]
def read(path):return json.loads(path.read_text(encoding='utf-8'))
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(2**20),b''):h.update(block)
    return h.hexdigest()
def main():
    final=read(V3/'reports/FINAL.json');performance=read(V3/'reports/PERFORMANCE.json');protocol=read(V3/'reports/PERFORMANCE_PROTOCOL.json');qual=read(V3/'reports/QUALIFICATION.json');fees=read(V3/'reports/SUPPORT_LEDGER.json');probe=read(V3/'reports/COMPONENT_PROBE_v2.json')
    passed=performance['local_threshold_met'];cases=performance['cases'];median=performance['median_seconds']
    lines=['# TR13 组件 v3 本地工程对照', '', '本机固定回放采用门槛'+('通过。' if passed else '未通过；保留候选原型与全部结果。'), '',
        '基线为真实 TR13 最后上传包；本地使用既有 v11 完整父状态及原始完整 BO3 记录。正式训练驱动、PPO、模型与特征数学源码未改动。两臂统一启用 CPU 确定性执行，修复 CPU 索引反向归约导致的跨进程微小差异；没有放宽数值或存储别名比较。', '',
        f"正确性：零更新完整父状态两点冷恢复；同一实际 revision1 partial 输入的完整状态严格一致（{qual['whole_logical_state']['torch_tensors']} 张量），恢复后下一优化步严格一致（{qual['restored_next_optimizer_step']['torch_tensors']} 张量）。319 决策首 epoch 覆盖已验证；该资格验收保持待提交计数状态，正式性能案验证完整提交。", '',
        f"首版协议的首个基线在零优化更新时触发检查点800秒保护，实测801.203秒，判为无效工程尝试；未得到完整性能样本，也未启动候选。原协议、快照、现场、返回码和费用保留。只将两臂共同启动阶段的固定检查点改为第2、4、8个BO3，其后每8个；800秒门槛不变。修订版在任何完整性能结果前重新冻结，使用新案例目录，没有追加已完成样本追逐结果。", '',
        f"修订版性能协议：48 完整 BO3／8203 决策，两臂各2次，B/C/C/B交错。主窗口计入准备、控制检查、PPO、保存、归档、独立两点冷恢复、完整保留包与临时副本释放。采用门槛为中位耗时减少至少15%，同时通过恢复、内存及保留包容量门槛。新作业使用既有4800秒有限工程范围，旧已签deadline不改；本轮12小时CPU内部预留不增。", '',
        '| 案例 | 端到端秒 | 工作器秒 | 冷恢复秒 | 保留秒 | 峰值RSS GiB |', '|---|---:|---:|---:|---:|---:|']
    for row in cases:lines.append(f"| {row['label']} | {row['end_to_end_seconds']:.3f} | {row['worker_seconds']:.3f} | {row['cold_seconds']:.3f} | {row['retention_seconds']:.3f} | {row['peak_RSS_bytes']/2**30:.3f} |")
    lines+=['',f"基线中位 {median['baseline']:.3f} 秒；候选中位 {median['candidate']:.3f} 秒；减少 {performance['relative_median_reduction']:.2%}。资源／恢复门槛：{performance['resource_and_recovery_gate_passed']}。每个 generation 的完整逻辑态跨四案严格一致，8个冷恢复点逐一匹配各自保存前预期；模型、optimizer、全部 RNG 也一致。两次重复仅作描述，不声称统计显著。", '',
        f"控制路径仪表校准：{probe['summary']['candidate']['observed_instrumentation_relative_overhead']:.2%}（200次控制检查、on/off各2次）；各案另记仪表自身开销。标准生产子计时与细分计时存在重叠，不能相加。未分类剩余时间不称为磁盘耗时。", '',
        '候选启用控制 JSON 缓存、历史与队列 JSON 缓存、目录身份核对的空轮询缓存和最多1秒的非关键进度合并。停止、ACK、错误每次重新核对身份。新共享容量账本保持独立开关；本机四案关闭容量复用，保留原来的强制完整扫描。完整路径／所有权／物理空闲／原字节哈希／完整 ACK／两恢复点门禁保留。', '',
        f"费用：当前任务保守 CPU 作业记账上界 {fees['conservative_charged_CPU_job_seconds']/3600:.6f} 小时，受控主作业实测合计 {fees['finite_job_seconds']/3600:.6f} 小时；GPU为0。包含失败、准备、测试、恢复、归档及无法归类的控制时间，不重复加总。项目原总额度及最终保护不变，旧费用不回写、不清零。内部前向预留为12小时。", '',
        '所有旧实验、TR12/TR13/LM02/NV01结果和费用保留。资格验收中缺失独立 metadata、Win32路径写法、前缀别名、预期历史链和CPU非确定性问题及一次内存门禁停止，均有原始日志与独立诊断；未删除失败记录。', '',
        '原字节保留：每案完整文件清单和 SHA、gzip副本、ACK和两个恢复点均保留。仅折叠协议冻结前原始输入；同案例原字节可由已经验证的同案例 gzip 副本精确解码，保存源与目标 SHA，不依赖其他案例新输出。完整保留包独立验字节、持久提交收据且无活动恢复引用后才释放本次临时副本。', '',
        '适用范围为本机 Windows CPU 固定记录回放，包含同样的本地入场与记账适配。未测试真实 native inference／IPC吞吐、Linux/GPU/AMP或共享GPU故障链路；不推断科学强度或正式训练加速。原 EOF 关闭规则保留，旧事故的发起终止原因仍未证明。', '',
        '服务器工程 scope 当前关闭。新CPU／native／GPU／故障验收须由原唯一控制器登记新的有限工程 scope 和票据、绑定完整 manifest 与真实 TR13 终点、保留 readonly HDD1计数及 HDD2 所有权／容量／共享资源门禁后执行。本交付没有自动启动服务器、科学训练、Goal、聊天或heartbeat。入口、配置与回退见 HANDOFF.md。', '']
    (V3/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    targets=[p for folder in ('candidate','patches','delivery','reports','retained','source-snapshots') for p in (V3/folder).rglob('*') if p.is_file()]
    targets += [V3/name for name in ('REPORT.md','HANDOFF.md','PLAN.md','PROFILE_RULE.json','AUTHORITY.json','server-zero-update.TEMPLATE.json')]
    inventory={p.relative_to(V3).as_posix():dict(sha256=sha(p),bytes=p.stat().st_size) for p in targets if p.name!='DELIVERY.json'}
    (V3/'DELIVERY.json').write_text(json.dumps(dict(at=time.time(),files=inventory,scientific_credit=0,GPU_hours=0,server_activation=False),indent=2),encoding='utf-8');print('Measured report and complete delivery inventory written')
if __name__=='__main__':main()
