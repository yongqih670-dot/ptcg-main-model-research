import json
from pathlib import Path
from maintain import HERE,GIB
s=json.loads((HERE/'FINAL_VERIFICATION.json').read_text(encoding='utf8'))
d=s['by_kind']['dedup'];c=s['by_kind']['compress']
total=d['saved_allocated_bytes']+c['saved_allocated_bytes']
report=f'''# 本地存储整理完成报告

日期：2026-12-09。用户授权：优先历史 source 快照去重和训练轨迹压缩，每批验收后释放原件。本轮仅本地文件存储维护，没有运行训练或评测、没有修改科学结果或远端数据。

## 实际空间变化

| 项目 | 文件数 | 批次 | 实际分配空间减少 |
|---|---:|---:|---:|
| 历史 source 快照去重 | {d['files']:,} | {d['batches']} | {d['saved_allocated_bytes']/GIB:.3f} GiB |
| 训练轨迹 NTFS 透明压缩 | {c['files']:,} | {c['batches']} | {c['saved_allocated_bytes']/GIB:.3f} GiB |
| 合计 | {s['files_verified']:,} | {s['completed_batches']} | **{total/GIB:.3f} GiB / {total/1e9:.3f} GB** |

D 盘实际空闲：**{s['disk_before']['free']/GIB:.3f} → {s['disk_after']['free']/GIB:.3f} GiB**，增加 **{s['observed_free_increase_bytes']/GIB:.3f} GiB / {s['observed_free_increase_bytes']/1e9:.3f} GB**。文件分配统计与磁盘整体空闲变化有少量差异，来源包括收据、对象索引、目录/硬链接元数据和系统其他写入；不把整个盘的变化全部归因于内容压缩。

## 保留与恢复验证

- 全部 {s['files_verified']:,} 个处理路径保留，结束后重新按文件 ID 对每个不同存储对象计算完整 SHA-256；共核查 {s['unique_file_ids_hashed']:,} 个不同文件对象。每个路径同时检查大小与对应哈希。
- source 副本共享 {s['canonical_objects']} 个专用只读归档对象。未与工作区 agents 主模型建立共享链接，已有多链接原件跳过。
- 轨迹透明压缩后仍由原路径正常读取，原始字节不变。
- 每批替换后、释放原件前，均独立复制恢复并校验 SHA-256。
- 完成后再次实际调用交付的 materialize.py，分别恢复模型和训练轨迹为独立文件，恢复原文件时间/权限，核对 SHA-256，并通过 PyTorch ZIP 容器 CRC 检查；未执行 pickle，也没有重跑实验。
- 没有遗留 `.storage-original-*` 临时原件。全部批次完成，最终校验见 FINAL_VERIFICATION.json。
- 原权限保护的 {s['protected_files_unchanged']} 个文件（{s['protected_bytes']/GIB:.3f} GiB）原样保留，文件标识和SHA-256再次核查通过；未修改其ACL。
- 失败历史保留：沙箱硬链接权限不足和 compact 长路径参数问题，首批均完整回滚后修复；没有绕过校验，也没有删失科学数据。

## 使用注意

项目按路径计算的逻辑大小可能仍接近整理前数字，因为所有原路径都还存在，硬链接和 NTFS 压缩减少的是物理存储。判断释放空间请看磁盘空闲量及本报告分配空间统计，不要仅把目录里文件大小再次相加。

历史 source 文件现在只读。需要编辑/续做工程时，先用 materialize.py 生成独立副本，不要解除共享对象只读后就地修改。完整操作说明见 README.md。

`research/storage-maintenance-20261209/objects/` 和 PLAN.json、batch 收据是新的归档组成部分，不能作为临时目录清理。普通跨盘复制可能展开硬链接或压缩，迁移时需重新计算目标容量并验收。

本轮未执行其余可选清理：未删除服务器备份的本地卷、旧发布导出、Python 环境、失败实验、唯一回放、恢复状态或最近正式评测数据。未把此前约80.55GiB的去重机会直接当作实绩；以上数字来自实际操作后的测量。
'''
(HERE/'完成报告.md').write_text(report,encoding='utf8')
print(report)
