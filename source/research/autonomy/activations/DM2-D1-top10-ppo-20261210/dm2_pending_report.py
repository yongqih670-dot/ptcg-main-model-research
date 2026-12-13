"""Audit the completed independent work while awaiting the Panel B choice."""
from collections import Counter
import shutil
import sys
import time

import psutil

from dm2_common import AUTONOMY, BASE, GIB, KEY, ORIGIN, PARENT, RELEASE, ROOT, STAGE
from dm2_common import exclusive, idle, load, publish, ref, save, utcnow, verify
from dm2_report import describe_panel, tab
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


def main():
    started=time.monotonic()
    state=idle()
    phase=state["forward_phases"][KEY]
    if phase.get("holdout_resolution") or not phase["arms"]["D"]["training_finished"]:
        raise ValueError("The interim report only applies to the frozen unresolved Panel B state")
    actual={p.relative_to(ROOT).as_posix():ref(p) for root in (BASE,ORIGIN,RELEASE)
            for p in root.rglob("*") if p.is_file()}
    if actual!=load(verify(phase["activation"]))["protected_files"]:
        raise ValueError("Protected original workspace assets differ")
    receipts=[]
    for run_id in phase["engineering_run_ids"]+phase["training_run_ids"]:
        path=ROOT/"runs"/run_id/"remote-job.json"
        if path.exists():
            lease=load(path)
            validate_no_unreconciled_remote(ROOT,{"remote_job":lease})
            terminal=ref(ROOT/lease["terminal_receipt_path"])
            if load(verify(terminal))["service_properties"]["ControlGroup"]:
                raise ValueError("An owned terminal lease still has a cgroup")
            receipts.append(terminal)
    for item in phase["local_terminal_receipts"]:
        terminal=load(verify(item))
        if terminal["status"]!="complete" or terminal["remaining_child_pids"]:
            raise ValueError("Local panel A failed to complete")
        for pid,created in [[terminal["pid"],terminal["created"]],*terminal["observed_process_identities"]]:
            try:
                if psutil.Process(pid).create_time()==created:
                    raise RuntimeError("A local panel process remains active")
            except psutil.NoSuchProcess:
                pass
    sys.path.insert(0,str(ROOT/"scripts"))
    from ac1_register import observe
    server=observe(load(PARENT/"config.json"))
    free=shutil.disk_usage(ROOT).free
    if server["owned_running_services"] or min(free,server["server_free_bytes"])<20*GIB:
        raise ValueError("Interim state must have no owned server service and full physical reserves")
    a_path=STAGE/"PANEL_A.json"
    a=load(a_path)
    plan=load(verify(a["schedule"]))
    raw=load(verify(a["raw"]))
    slots={t["id"]:t for t in plan["A_B_tasks"]}
    if a["complete_BO3"]!=2560 or len(raw)!=len(slots) or Counter(r["task"]["id"] for r in raw)!=Counter(slots.keys()):
        raise ValueError("Panel A is missing its complete frozen BO3 schedule")
    for row in raw:
        task=row["task"]
        if slots[task["id"]]!=task:
            raise ValueError("A raw evaluation result does not match its preregistered task")
        result=load(verify(row["series"]))
        verify(row["replay"])
        if (result["statuses"]!=["DONE","DONE"] or result["error"] or result["policy_invalid_count"]
                or result["internal_random_fallback_count"] or len(result["games"]) not in (2,3)):
            raise ValueError("A required Panel A BO3 did not pass all validity checks")
    raw_by_deck={r["exact_deck_sha256"]:r for r in load(verify(phase["frozen_PPO_opponents"]))["opponents"]}
    opponents=plan["opponents"]["A"]
    overlaps=[(r["id"],raw_by_deck[r["exact_deck_sha256"]]["id"],
               r["model_sha256"]==raw_by_deck[r["exact_deck_sha256"]]["model_sha256"])
              for r in opponents if r["exact_deck_sha256"] in raw_by_deck]
    clean=load(verify(phase["cleanup_receipt"]))
    model=load(verify(phase["arms"]["D"]["latest_state_seal"]))
    train=load(STAGE/"TRAINING_CURVE.json")["updates"]
    readout=STAGE/"INTERIM_REPORT.md"
    gpu=state["budget_used"]["gpu_job_wall_hours"]-phase["baseline_budget_used"]["gpu_job_wall_hours"]
    brief=[
        "# DM2 阶段进展",
        "清理、PPO 续训及面板 A 已完成。面板 B 名单待确认，后续正面对决、候选选定和提交包验收尚未执行。",
        "## 清理与容量",
        f"复核后删除 {clean['deleted_file_count']:,} 个副本，实际物理空闲增加 {clean['physical_free_delta_bytes_including_local_activity']/GIB:.3f} GiB。当前本机和服务器分别剩余 {free/GIB:.2f} GiB、{server['server_free_bytes']/GIB:.2f} GiB。",
        "## 训练",
        f"从原本 32,810 决策继续到 {model['actual_effective_unique']:,}，新增 {model['DM2_new_effective_unique']:,} 个有效唯一决策、{model['DM2_new_PPO_updates']} 次完整更新，自然越过阈值 {model['whole_BO3_minibatch_overshoot']} 个决策。本阶段计入 GPU 作业账本 {gpu:.4f} 小时。",
        f"8 次更新的平均 KL 范围为 {min(r['mean_KL'] for r in train):.6f}–{max(r['mean_KL'] for r in train):.6f}，KL 跳过 {sum(r['kl_stopped_steps'] for r in train)} 步。策略熵均值范围 {min(r['mean_entropy'] for r in train):.3f}–{max(r['mean_entropy'] for r in train):.3f}。",
        f"终点模型 SHA-256 为 `{model['export']['model']['sha256']}`。终点状态、Adam 与 RNG 的原生冷恢复已通过。首段保存完整状态后，冷验进程继承停止指令而退出失败。续段从同一原始恢复点先完成精确恢复，另一次本机预检失败未启动服务器 GPU。失败、原始费用和归档均保留。",
        *describe_panel("A",a),
        "2,560 场原始结果及回放哈希逐一复核。非法动作、崩溃、随机回退均为 0。",
        f"{len(overlaps)}/{len(opponents)} 个对手与训练池的精确牌表重叠，其中 {sum(x[2] for x in overlaps)} 个也使用相同模型权重。本地袋兽别名的精确牌表为 TeraBox，按两种策略平分其环境权重。",
        tab(["面板 A 对手","同牌表训练对手","同模型权重"],[(x,y,"是" if z else "否") for x,y,z in overlaps]),
        "## 当前作业状态",
        "已核验本机作业锁释放、受控子进程退出及服务器拥有的训练作业 cgroup 为空。最终预留 8 GPUh、12 CPUh、6 raw 保持有效。Kaggle 上传次数为 0。",
    ]
    readout.write_text("\n\n".join(brief)+"\n",encoding="utf-8")
    elapsed=time.monotonic()-started
    receipt=STAGE/"INTERIM_COMPLETION_RECEIPT.json"
    save(receipt,{"at":utcnow(),"report":ref(readout),"panel_A":ref(a_path),"panel_A_full_hash_verified_BO3":len(raw),
              "server":server,"remote_terminal_receipts":receipts,"local_free_bytes":free,
              "local_owned_children":0,"job_lock_present":False,"unresolved_panel_B":True,"Kaggle_uploads":0,
              "CPU_seconds":elapsed,"GPU_seconds":0})
    state["budget_used"]["cpu_job_wall_hours"]+=elapsed/3600
    phase.update(status="awaiting_panel_B_confirmation",interim_completion=ref(receipt))
    publish(state,"DM2 cleanup, exact PPO endpoint, and full Panel A completed. Await explicit decision for two contradictory exact-deck Panel B entries.")
    print(ref(receipt),flush=True)


if __name__=="__main__":
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        main()
