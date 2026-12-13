"""Verify completion, seal DM2, and write its Chinese quantitative report."""
import os
import shutil
import sys
import time

from dm2_common import AUTONOMY, BASE, GIB, KEY, ORIGIN, PARENT, RELEASE, ROOT, STAGE
from dm2_common import exclusive, idle, load, publish, ref, save, utcnow, verify
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

DEST=ROOT/"releases/validation/dm2-d1-top10-ppo-20261210"


def tab(head, rows):
    return "\n".join("| "+" | ".join(map(str,x))+" |" for x in (head,["---"]*len(head),*rows))


def pct(x):
    return f"{100*x:.2f}%"


def pp(x):
    return f"{100*x:+.2f}"


def interval(x,delta=False):
    f=pp if delta else pct
    return f"［{f(x[0])}, {f(x[1])}］"


def describe_panel(label, data):
    stats=data["statistics"]
    arms=list(stats)
    opp=stats[arms[0]]["opponents"]
    table=[]
    for o in opp:
        table.append((o,*("／".join([pct(stats[a]["opponents"][o]["combined"]["strict_win_rate"]),
                                          *[pct(v["strict_win_rate"]) for v in stats[a]["opponents"][o]["by_seat"].values()]])
                         for a in arms)))
    scores=[]
    for a in arms:
        r=stats[a]
        row=[a,pct(r["equal_weight_score"])+" "+interval(r["equal_weight_score_CI95"])]
        for base in ("D0_ENERGY","D1_ZERO"):
            q=r["relative_to"][base]
            row.append(pp(q["equal_delta"])+" "+interval(q["equal_delta_CI95"],True))
        if label=="A":
            row.append(pct(r["weighted_score"])+" "+interval(r["weighted_score_CI95"]))
            for base in ("D0_ENERGY","D1_ZERO"):
                q=r["relative_to"][base]
                row.append(pp(q["weighted_delta"])+" "+interval(q["weighted_delta_CI95"],True))
        scores.append(row)
    head=["策略","等权分","相对 D0_ENERGY 点数","相对 D1_ZERO 点数"]
    if label=="A":
        head.extend(["Top-30 加权分","加权相对 D0_ENERGY 点数","加权相对 D1_ZERO 点数"])
    return [f"## 面板 {label}",
            "每格为严格胜率，依次是合计／物理席位 0／物理席位 1。每席每对手 40 场。",
            tab(["冻结对手",*arms],table),tab(head,scores)]


def summarize_updates(folder):
    rows=load(folder/"remote-results/training-updates.json")[4:]
    result=[]
    for u in rows:
        logs=u["steps"]
        def mean(key):
            choices=[m[key] for m in logs if key in m and isinstance(m[key],(int,float))]
            return sum(choices)/len(choices) if choices else None
        result.append({"version":u["version"],"decisions":u["decisions"],"unique":u["unique_PPO_trained_decisions"],
                       "positive_steps":u["positive_optimizer_steps"],"kl_stopped_steps":sum(bool(x.get("skipped_for_kl")) for x in logs),
                       "mean_KL":mean("approx_kl"),"mean_entropy":mean("entropy"),
                       "mean_value_loss":mean("value_loss"),"mean_policy_loss":mean("policy_loss")})
    return result


def close():
    started=time.monotonic()
    state=idle()
    phase=state["forward_phases"][KEY]
    if not phase["arms"]["D"]["training_finished"] or phase["status"]!="release_validation":
        raise ValueError("DM2 cannot seal before all scientific and local package steps")
    activation=load(verify(phase["activation"]))
    actual={p.relative_to(ROOT).as_posix():ref(p) for root in (BASE,ORIGIN,RELEASE)
            for p in sorted(root.rglob("*")) if p.is_file()}
    if actual!=activation["protected_files"]:
        raise ValueError("Protected original assets changed")
    folder=ROOT/"runs"/phase["arms"]["D"]["latest_scientific_source"]
    remote=[]
    ticket_rows=[]
    for run_id in phase["engineering_run_ids"]+phase["training_run_ids"]:
        run=ROOT/"runs"/run_id
        attempt,=load(run/"attempts.json")
        control="已启动"
        if (run/"remote-job.json").exists():
            lease=load(run/"remote-job.json")
            validate_no_unreconciled_remote(ROOT,{"remote_job":lease})
            remote.append(ref(ROOT/lease["terminal_receipt_path"]))
        elif run_id in phase.get("local_preview_failures",{}):
            verify(phase["local_preview_failures"][run_id])
            control="本机预检退出，服务器未启动"
        if (run/"DM2_ORIGINAL_STORAGE_BOUNDARY_RECONCILIATION.json").exists():
            control="训练写出恢复点，停止指令被冷验进程继承"
        ticket_rows.append((run_id,attempt["status"],f"{attempt['counted_execution_seconds']/3600:.4f}",control))
    for item in phase["local_terminal_receipts"]:
        if load(verify(item))["remaining_child_pids"]:
            raise ValueError("A local CPU job still has live children")
    validation=load(DEST/"RELEASE_VALIDATION.json")
    parity=load(verify(validation["parity"]))
    verify(validation["archive"])
    if not validation["complete"] or not parity["exact"] or validation["live_complete_BO3"]<10:
        raise ValueError("Release acceptance incomplete")
    from dm2_common import PARENT_RUN
    sys.path.insert(0,str(ROOT/"scripts"))
    from ac1_register import observe
    from run_experiment import artifact_gib
    observed=observe(load(PARENT/"config.json"))
    if observed["owned_running_services"] or observed["server_free_bytes"]<20*GIB or shutil.disk_usage(ROOT).free<20*GIB:
        raise ValueError("Final owned service and storage verification failed")
    final_server=STAGE/"FINAL_SERVER_NO_ACTIVE_SERVICES.json"
    save(final_server,{"at":utcnow(),**observed,"terminal_per_invocation":remote})
    cleanup=load(verify(phase["cleanup_receipt"]))
    full=load(verify(phase["arms"]["D"]["latest_state_seal"]))
    plan=load(verify(phase["frozen_evaluation"]))
    holdout=load(verify(phase["holdout_resolution"]))
    train=load(verify(phase["frozen_PPO_opponents"]))["opponents"]
    train_by_deck={r["exact_deck_sha256"]:r["id"] for r in train}
    a_seen=[(r["id"],train_by_deck[r["exact_deck_sha256"]]) for r in plan["opponents"]["A"]
            if r["exact_deck_sha256"] in train_by_deck]
    a,b,c=[load(STAGE/f"PANEL_{x}.json") for x in ("A","B","C")]
    if [a["complete_BO3"],b["complete_BO3"],c["complete_BO3"]]!=[2560,1920,400]:
        raise ValueError("Final BO3 schedule is incomplete")
    selection=load(verify(c["selection"]))
    if selection["selected"]!=c["selected"] or validation["selected"]!=c["selected"]:
        raise ValueError("Release, panel C and the declared selection identify different arms")
    totals=selection["equal_totals_A_plus_B"]
    updates=summarize_updates(folder)
    if not updates or sum(x["unique"] for x in updates)!=full["DM2_new_effective_unique"]:
        raise ValueError("Effective unique counts do not reconcile with the newest immutable update log")
    save(STAGE/"TRAINING_CURVE.json",{"source":ref(folder/"remote-results/training-updates.json"),"updates":updates})
    data=state["budget_used"]
    base=phase["baseline_budget_used"]
    policy=load(AUTONOMY/"policy.json")["budget"]
    data["new_workspace_artifacts_gib"]=artifact_gib()
    if data["new_workspace_artifacts_gib"]>policy["new_workspace_artifacts_gib_max"]:
        raise ValueError("The final measured logical working set exceeded its forward-authorized ceiling")
    regular_gpu=policy["gpu_job_wall_hours_max"]-policy["gpu_job_wall_hours_reserved_final"]-data["gpu_job_wall_hours"]
    regular_cpu=policy["cpu_job_wall_hours_max"]-policy["cpu_job_wall_hours_reserved_final"]-data["cpu_job_wall_hours"]
    regular_raw=policy["executed_research_experiments_max"]-6-data["executed_research_experiments"]
    free=shutil.disk_usage(ROOT).free/GIB
    blocks=["# DM2 D1 Top-10 PPO 结案报告",
            f"已复核并删除 {cleanup['deleted_file_count']:,} 个冗余文件。磁盘实测增加 {cleanup['physical_free_delta_bytes_including_local_activity']/GIB:.3f} GiB，本机剩余 {free:.2f} GiB，服务器活动卷剩余 {observed['server_free_bytes']/GIB:.2f} GiB。",
            f"原始父本 {PARENT_RUN} 的 actor、blind critic、Adam、CUDA／CPU RNG 和采样游标均按完整状态恢复。终点累计 {full['actual_effective_unique']:,} 有效唯一决策，DM2 新增 {full['DM2_new_effective_unique']:,} 决策与 {full['DM2_new_PPO_updates']} 次完整更新，超过固定阈值 {full['whole_BO3_minibatch_overshoot']} 决策。",
            f"本阶段累计 {data['gpu_job_wall_hours']-base['gpu_job_wall_hours']:.3f} GPU 作业小时，常规额度剩余 GPU {regular_gpu:.3f}h、CPU {regular_cpu:.3f}h、研究 raw {regular_raw} 个。最终预留 8 GPUh／12 CPUh／6 raw。",
            f"本机逻辑工作集 {data['new_workspace_artifacts_gib']:.2f} GiB，阶段上限 {policy['new_workspace_artifacts_gib_max']} GiB。",
            tab(["原始票据","原始终态","计入 GPU 账本的小时","终态说明"],ticket_rows),
            "## 训练健康",tab(["版本","决策","有效唯一","成功步","KL 跳过步","平均 KL","熵","价值损失"],[
                (r["version"],r["decisions"],r["unique"],r["positive_steps"],r["kl_stopped_steps"],
                 str(r["mean_KL"]),str(r["mean_entropy"]),str(r["mean_value_loss"])) for r in updates]),
            "只按固定有效唯一定量终点导出。原生数值校验和恢复凭证随逐段档案保留。",
            *describe_panel("A",a),
            f"面板 A 的 Top-30 加权在已代表的 {int(plan['A_represented_archetype_appearances']):,}/{plan['Top30_total_appearances']:,} 次出场上归一化。TeraBox 同精确牌表的两种策略平分该原型权重。",
            f"面板 A 有 {len(a_seen)}/{len(plan['opponents']['A'])} 个对手使用了训练池中的精确牌表。",
            tab(["面板 A 对手","使用同一精确牌表的训练对手"],a_seen),
            *describe_panel("B",b),
            "面板 B 对本次 DM2 PPO 的精确牌表零重叠已核验。" if holdout["strict_B_DM2_deck_holdout"] else
            "面板 B 保留指定对手，存在两套与 DM2 PPO 重叠的精确牌表。",
            "面板 B 先执行两种名单方案共享的 1,280 场冻结对局，其余 640 场在名单确认后执行，按完整面板一次性汇总。"
            if phase.get("B_common_completion") else "面板 B 的全部对手与赛程在开赛前冻结。",
            "## 面板 C",
            f"选臂使用面板 A 与 B 等权分之和。纯模型为 {pct(totals['DM2_D1'])}，补能版为 {pct(totals['DM2_D1_ENERGY'])}，补能版相对差值 {pp(totals['DM2_D1_ENERGY']-totals['DM2_D1'])} 个百分点。分差小于 0.3 个百分点时选择纯模型。",
            f"{c['selected']} 对 D0_ENERGY 严格胜率 {pct(c['combined']['strict_win_rate'])} {interval(c['strict_win_CI95'])}。"
            f"{c['combined']['wins']} 胜、{c['combined']['draws']} 平、{c['combined']['losses']} 负。",
            tab(["物理席位","完整 BO3","胜／平／负","严格胜率"],[(s,r["BO3"],f"{r['wins']}／{r['draws']}／{r['losses']}",pct(r["strict_win_rate"]))
                for s,r in c["by_seat"].items()]),
            "## 待上传包",
            f"{validation['archive']['path']}，{validation['size_MiB']:.3f} MiB，SHA-256 {validation['archive']['sha256']}。",
            f"完整终局复放动作逐帧一致 {parity['exact']}，共 {parity['actions_checked']:,} 步。官方本地入口验收 {validation['live_complete_BO3']} 场完整 BO3，单小局最大模型 CPU 累计用时 {validation['max_package_CPU_seconds_any_small_game']:.3f} 秒，最大框架累计用时 {validation['max_framework_seconds_any_small_game']:.3f} 秒。非法动作、崩溃、超时、随机回退及上传均为 0。",
            "已验收所有本阶段拥有的远端作业终态为空 cgroup、本地子进程终止及作业锁释放。"]
    report=STAGE/"STAGE_REPORT.md"
    report.write_text("\n\n".join(blocks)+"\n",encoding="utf-8")
    state["budget_used"]["cpu_job_wall_hours"]+=(time.monotonic()-started)/3600
    phase["status"]="archived"
    receipt=STAGE/"STAGE_CLOSURE.json"
    save(receipt,{"at":utcnow(),"controller":state["controller_thread_id"],"report":ref(report),
                  "package":validation["archive"],"validation":ref(DEST/"RELEASE_VALIDATION.json"),
                  "remote_servers_idle":ref(final_server),"local_owned_child_processes":0,
                  "upstream_originals_verified":True,"prior_paused_stages_kept":True,"Kaggle_uploads":0,
                  "final_budget":state["budget_used"],"final_reserves":{"GPU_hours":8,"CPU_hours":12,"raw":6}})
    phase["closure"]=ref(receipt)
    publish(state,"DM2 completed and archived. Stop all work; package awaiting manual user action.")
    print(ref(receipt),flush=True)


if __name__=="__main__":
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        close()
