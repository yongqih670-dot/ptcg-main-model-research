"""Render Chinese stage evidence and settle the local project ledger."""
from collections import Counter
import shutil
import sys

from dm1_common import AUTONOMY, BASELINE, GIB, ROOT, STAGE, STAGE_ID, cards, deck_digest, load, ref, save, verify
from dm1_control import BOOK, preparation_seconds, stage_bytes, used
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import utcnow

META = STAGE/"TOP100_META_AND_DECKS.json"
REPORT = STAGE/"STAGE_REPORT.md"
OPP = {
    "shared-888f4a92d894":"监视塔多龙 888f",
    "shared-7ae2b36fb609":"多龙 7ae2",
    "shared-ddb0c0c25290":"多龙 ddb0",
    "PB1-heldout-stock-grass":"纯草厄诡椪",
    "shared-27d93fec501f":"皮皮厄诡椪 TeraBox",
    "PB1-heldout-parent-kangaskhan":"袋兽",
    "PB1-heldout-lucario":"路卡利欧",
    "PB2-established-archaludon":"铝钢桥龙",
}


def pct(x):
    return f"{x*100:.2f}%" if x is not None else "—"


def pp(x):
    return f"{x*100:+.2f}" if x is not None else "—"


def ci(x, points=False):
    fmt = pp if points else pct
    return f"[{fmt(x[0])}, {fmt(x[1])}]" if x is not None else "—"


def table(cols, rows):
    return "\n".join("| " + " | ".join(map(str,r)) + " |" for r in (cols, ["---"]*len(cols), *rows))


def write(path, blocks):
    tmp = path.with_suffix(path.suffix+".partial")
    tmp.write_text("\n\n".join(blocks)+"\n",encoding="utf-8")
    tmp.replace(path)


def ladder(info):
    blocks = ["# 本地 10,093 场官方回放的环境和多龙牌表",
              "2026-11-16 冻结排名快照通过官方回放的物理席位队名完全匹配。每个入围席位记一次出场。镜像对局可产生两个出场，独立 BO3 按 ID 去重。胜率使用官方 BO3 结果。样本按观测频度统计，受回放日期和高频队伍影响。"]
    for label,band in info["rank_bands"].items():
        s = band["sample"]
        blocks += [f"## {label}",
                   f"覆盖 {s['unique_teams']} 队、{s['unique_BO3']:,} 场独立 BO3 和 {s['appearances']:,} 次出场。",
                   table(["攻击核心","出场","占比","独立队伍","BO3 胜率","面板覆盖"],
                         [(r["archetype"],r["appearances"],pct(r["appearance_share"]),r["unique_teams"],pct(r["win_rate"]),
                           "有" if r["panel_covers_archetype"] else "缺") for r in band["distribution"]])]
    top = info["rank_bands"]["Top-30"]
    names = [a["archetype"] for a in top["distribution"]]
    matrix = top["matrix_both_within_rank_cut"]
    blocks += ["## Top-30 互相交手",
               "单元格显示行原型对列原型的严格 BO3 胜率及出场分母。JSON 另含所有观测对手的分档矩阵。",
               table(["行／列",*names],[(a,*(
                   f"{pct(matrix[a][b]['win_rate'])} ({matrix[a][b]['appearances']})" if b in matrix.get(a,{}) else "—"
                   for b in names)) for a in names]),
               "面板里的袋兽策略与一套 TeraBox 策略使用同一份 27d93fec501f 牌表。三套多龙对手牌表均无火焰鸡 ex 进化线。51 套回放牌表均完整覆盖冻结的 1,431 卡、1,755 攻击表。元数据另含 470 种特性名称和文本组合。",
               "## Top-30 多龙精确牌表",
               "按 Top-100 胜率的 95% Wilson 下界排序。同分依次以 Top-30 独立 BO3 数、最高排名、哈希打破。胜方合法源是 ZIP 样本中该牌表坐在获胜席的唯一 BO3，复用已绑定的逐步合法性验收。",
               table(["SHA 前缀","Top-30 BO3","最佳名次","Top-30 独立队均分","Top-100 胜率","Wilson 下界","胜方合法 BO3"],
                     [(r["deck_sha256"][:12],r["Top-30"]["unique_BO3"],r["best_snapshot_rank"],
                       f"{r['mean_snapshot_rating_distinct_Top30_teams']:.1f}",pct(r["Top-100"]["win_rate"]),
                       pct(r["Top-100_wilson_lower_95"]),r["legal_winner_trajectory_BO3"]) for r in info["Top30_dragapult_ranked"]]),
               "## 相对 D0 的逐卡增减",
               "牌表按官方 Card ID 对照。Top-3 中的 6237e143a5c3 同时是指定的本地参照。"]
    for h,rows in info["baseline_diffs"].items():
        blocks += [f"### {h[:12]}",table(["Card ID","卡名","D0","候选","增减"],
                   [(r["card_id"],r["card_name"],r["baseline_count"],r["candidate_count"],f"{r['delta']:+d}") for r in rows])]
    blocks += ["[所有精确 60 张牌表与完整统计](TOP100_META_AND_DECKS.json)"]
    write(STAGE/"TOP100_META_SUMMARY_ZH.md",blocks)


def render(c,f,e,p,m,cpu,jobs,free):
    masks, a, direct, w = p["overall"],e["total"],f["direct"],f["winner"]
    selected = m["selected"]
    missing=[]
    for r in m["rank_bands"]["Top-30"]["distribution"]:
        if not r["panel_covers_archetype"] and r["appearances"]>=30:
            missing.append((r["archetype"],r["appearances"],r["unique_teams"],pct(r["win_rate"]),r["all_exact_decks_supported"]))
        if r["archetype"]=="多龙巴鲁托 ex":
            missing.extend((v["variant"],v["appearances"],v["unique_teams"],pct(v["win_rate"]),r["all_exact_decks_supported"])
                           for v in r["variants"] if not v["panel_covers_variant"])
    mirror=m["rank_bands"]["Top-30"]["matrix_both_within_rank_cut"]["多龙巴鲁托 ex"]
    threats=[(name,mirror[name]["appearances"],pct(mirror[name]["win_rate"]))
             for name,_,_,_,_ in missing if name in mirror and mirror[name]["appearances"]>=30]
    blocks = [
        "# DM1 阶段一结案报告",
        "权重为用户指定的 PB2-D 3b83bc378406a7bcb62be19e04c28e8a5a48905a7a20d8e1109ac637f41bb0e3。线上背景排名 129/1003 由用户提供。本阶段使用本机 Windows CPU。",
        table(["任务","结果"],[
            ("清账",f"{len(c['directories_descending'])} 个目录下的已核验副本可释放约 {c['estimated_total_releasable_GiB']:.3f} GiB。删除 0 个文件。"),
            ("天梯环境","10,093 场。Top-30 最大面板缺口是超级龙头地鼠 ex／金属怪，最多的多龙缺口是火焰鸡 ex 混合分支。"),
            ("换牌表",f"聚焦 1,600 场，最高分新牌表 {w}。另 200 场内战胜率 {pct(direct['win_rate'])}，95% CI {ci(direct['strict_win_CI95'])}。"),
            ("残局",f"{a['triggered_BO3']:,}/5,600 场触发 ({pct(a['trigger_rate_BO3'])})。配对得分差 {pp(masks['root_cluster_average_delta'])} 点，95% CI {ci(masks['source_BO3_cluster_CI95'],True)} 点。")]),
        "## 1. 只读空间清账",
        f"卷可用 {free:.2f} GiB。清单按物理释放估计排序，只标记目录中的特定副本。哈希、封存凭证、保留原件和引用核验均在清单内。",
        table(["目录","副本数","估计 GiB"],[(r["directory"],len(r["files"]),f"{r['estimated_physical_bytes']/GIB:.3f}")
               for r in c["directories_descending"][:12]]),
        "[完整候选清单](CLEANUP_CANDIDATES.json)",
        "## 2. 天梯原型与换牌表选择",
        table(["Top-30 未覆盖攻击核心／分支","出场","独立队伍","BO3 胜率","词表兼容"],
              [(a,n,t,s,"是" if sup else "有缺项") for a,n,t,s,sup in missing]),
        table(["Top-30 双方入围的未覆盖对阵","多龙出场","多龙严格胜率"],threats),
        table(["臂","精确 SHA 前缀","分支","相对 D0 替换卡位"],[(arm,v["deck_sha256"][:12],v["variant"],
               sum(max(0,r["delta"]) for r in m["baseline_diffs"].get(v["deck_sha256"],[]))) for arm,v in selected.items()]),
        "[完整天梯分布、克制矩阵、牌表排行和逐卡增减](TOP100_META_SUMMARY_ZH.md) · [机器可读结果](TOP100_META_AND_DECKS.json)",
        "## 3. 冻结权重的正式 CPU BO3",
        "核心及全量得分均在指定对手和物理席位上等权，平局计半。原生 RNG 由引擎控制。区间以 20,000 次在臂／对手／席位格内独立重抽整场 BO3 得到。",
        table(["牌表","6 核心得分与 95% CI","相对 D0 点数与 95% CI","8 对手等权分与 95% CI"],[
              (arm,f"{pct(v['core_equal_weight_score'])} {ci(v['core_score_CI95'])}",
               f"{pp(v['core_delta_vs_D0'])} {ci(v['core_delta_CI95'],True)}",
               f"{pct(v['eight_equal_weight_score'])} {ci(v['eight_score_CI95'])}") for arm,v in f["panel"].items()]),
        "每格为严格胜率，顺序为合计／席 0／席 1。核心对手每席 30 场，优势防退步对手每席 10 场。物理席位与小局先后手分别记录，先后手由官方赛制决定。",
        table(["对手",*f["panel"]],[(name,*("／".join(pct(v["per_opponent"][key][piece]["win_rate"])
               for piece in ("combined","seat_0","seat_1")) for v in f["panel"].values())) for key,name in OPP.items()]),
        f"{w} 对 D0 直接内战 {direct['wins']} 胜、{direct['draws']} 平、{direct['losses']} 负，胜率 {pct(direct['win_rate'])}，95% CI {ci(direct['strict_win_CI95'])}。正式 1,800 场的非法动作、崩溃和回退均为 0。",
        table(["物理席位","胜／平／负","胜率"],[(s,f"{v['wins']}／{v['draws']}／{v['losses']}",pct(v["win_rate"]))
              for s,v in direct["seat_results"].items()]),
        "[正式评测协议](FORMAL_BO3_PREREGISTRATION.json) · [统计与逐场证据索引](FORMAL_BO3_RESULTS.json)",
        "## 4. 残局禁拍喵喵 ex 与吉雉鸡 ex",
        f"核验 {e['all_complete_small_games']:,} 个小局。{a['triggered_BO3']:,} 个 BO3 有 {a['exposures']:,} 次拍下，{a['KO_with_opponent_prize']:,} 次被击倒且对手取奖 ({pct(a['KO_fraction_per_exposure'])})。受影响小局严格胜率 {pct(a['small_game_win_rate'])}。",
        table(["卡","触发 BO3","拍下次数","击倒拿奖","受影响小局胜／平／负"],[(name,v["triggered_BO3"],v["exposures"],
               f"{v['KO_with_opponent_prize']}/{v['exposures']} ({pct(v['KO_fraction_per_exposure'])})",
               f"{v['small_game_wins']}／{v['small_game_draws']}／{v['small_game_losses']}") for name,v in e["by_card"].items()]),
        table(["对手","物理席","触发 BO3","拍下","击倒拿奖","小局胜率"],[
              (OPP[v["opponent"]],v["seat"],f"{v['triggered_BO3']}/{v['source_BO3']} ({pct(v['trigger_rate_BO3'])})",
               v["exposures"],v["KO_with_opponent_prize"],pct(v["small_game_win_rate"])) for v in e["by_opponent_seat"]]),
        "每对从同一原生决策、同一公开相容抽样世界和同一原生分叉 RNG 起步。护栏仅在根步屏蔽两种目标 ex，在原完整合法菜单上选冻结 D 评分最高的剩余动作。后续双方均沿用原策略。喵喵子组按所拍卡种定义，事实实际取到支援者的描述性子集另存 JSON。",
        table(["根步卡种","独立 BO3","双臂终局对","原招完成率","护栏完成率","护栏减原招点数","整源 BO3 聚类 95% CI"],[
              (name,v["sources"],f"{v['paired_complete']}/{v['planned_pairs']}",pct(v["completion_rate"]["original"]),
               pct(v["completion_rate"]["masked"]),pp(v["root_cluster_average_delta"]),ci(v["source_BO3_cluster_CI95"],True))
              for name,v in [("全量",masks),*p["by_card"].items(),
                             ("事实中喵喵成功取支援者（描述性）",p["meowth_factually_obtained_a_supporter_descriptive_only"])]
              if v["sources"]]),
        "全量事实的击倒率属于已经发生的对局。配对收益适用于抽样的首个触发局面和该公开相容世界分布。",
        "[全量事实结果](ENDGAME_FACTS.json) · [配对及终局原始证据](ENDGAME_PAIRED_RESULTS.json)",
        "## 计算与停机",
        f"累计 {cpu/3600:.3f} CPU 作业墙钟小时。GPU 作业、训练更新、Kaggle 提交均为 0。PB2-D 原文件逐一重哈希一致。最终预留 8 GPUh、12 CPUh、6 raw。已核验本阶段无残留计算子进程及活动作业锁。",
        f"最初的牌表摘要探针发现旧清单使用带空格的 JSON 序列化。重跑先验证清单原哈希，再按项目标准换算。清账首轮遇到旧归档的 Windows 长路径，已验证扩展路径枚举后重扫。{sum(j['status']!='complete' for j in jobs)} 个失败本地 raw 已计入实际用时。阶段工程额度按实际需要增加 1 个 raw。",
        "[只读清账前向修订回执](FORWARD_CLEANUP_RAW_AMENDMENT.json)",
        "[阶段终态和预算收据](STAGE_CLOSURE.json)",
    ]
    write(REPORT,blocks)


def close():
    if (AUTONOMY/"job.lock").exists():
        raise RuntimeError("Project job interlock still present")
    ledger=load(BOOK)
    for record in ledger["pb2_D_original_files"].values():
        verify(record)
    actual={p.relative_to(BASELINE).as_posix():ref(p) for p in BASELINE.rglob("*") if p.is_file()}
    if actual!=ledger["pb2_D_original_files"]:
        raise ValueError("Original protected PB2-D tree changed")
    m=load(META)
    inference_files={n:r["sha256"] for n,r in actual.items() if n=="model.pt" or
                     (n.startswith(("ptcg/","data/")) and "/__pycache__/" not in n and not n.endswith(".pyc"))}
    for arm,d in m["selected"].items():
        folder=STAGE/"candidates"/arm
        for name,h in inference_files.items():
            if ref(folder/name)["sha256"]!=h:
                raise ValueError(f"{arm} altered frozen inference file {name}")
        if deck_digest(cards(folder/"deck.csv"))!=d["deck_sha256"]:
            raise ValueError(f"{arm} deck differs from the registered selection")
    verify(ledger["policy"])
    jobs=used()
    start=list((STAGE/"jobs").glob("*-start.json"))
    if len(start)!=len(jobs) or any(r["remaining_child_pids"] or r["gpu_job_wall_seconds"] for r in jobs):
        raise ValueError("Incomplete child closure or GPU work")
    if {r["mode"] for r in jobs if r["status"]=="complete"}!={"meta","cleanup","audit","panel","pairs"}:
        raise ValueError("No complete CPU job receipt for a required stage operation")
    s_file,l_file=AUTONOMY/"state.json",AUTONOMY/"latest-continuation.json"
    state,latest=load(s_file),load(l_file)
    if state.get("active_job") or state.get("active_run_id") or latest.get("active_run_id"):
        raise ValueError("Global project state has an active job")
    raw=Counter(r["classification"] for r in jobs)
    cpu=preparation_seconds()+sum(r["cpu_job_wall_seconds"] for r in jobs)
    files=("CLEANUP_CANDIDATES.json","FORMAL_BO3_RESULTS.json","ENDGAME_FACTS.json","ENDGAME_PAIRED_RESULTS.json")
    c,f,e,p=[load(STAGE/name) for name in files]
    if (f["complete_BO3"]!=1800 or any(f[k] for k in ("invalid_actions","crashes","fallbacks"))
            or e["total"]["source_BO3"]!=5600 or p["overall"]["sources"]!=64
            or p["overall"]["planned_pairs"]!=1024 or c["deleted_paths"]!=0):
        raise ValueError("Requested numerical acceptance is incomplete")
    dst=STAGE/"STAGE_CLOSURE.json"
    free=shutil.disk_usage(ROOT).free/GIB
    if dst.exists():
        for item in load(dst)["results"]:
            verify(item)
    else:
        ladder(m)
        render(c,f,e,p,m,cpu,jobs,free)
        frozen_before=STAGE/"before_settlement"
        frozen_before.mkdir(exist_ok=True)
        for name in ("state_before","continuation_before","policy"):
            original=verify(ledger[name])
            target=frozen_before/original.name
            if not target.exists():
                shutil.copyfile(original,target)
            if ref(target)["sha256"]!=ledger[name]["sha256"]:
                raise ValueError("The pre-stage state snapshot changed")
    payload=stage_bytes()
    if payload > ledger["artifact_growth_cap_GiB"]*GIB or free<20 or cpu>ledger["phase_cpu_job_wall_seconds_cap"]:
        raise ValueError("A phase budget has exceeded its frozen bound")
    before=ledger["budget_before"]
    after={**before,"cpu_job_wall_hours":before["cpu_job_wall_hours"]+cpu/3600,
           "executed_research_experiments":before["executed_research_experiments"]+raw["research"],
           "new_workspace_artifacts_gib":before["new_workspace_artifacts_gib"]+payload/GIB}
    if not dst.exists():
        save(dst,{"phase":STAGE_ID,"status":"archived","at":utcnow(),"stage_ledger":ref(BOOK),
                  "results":[ref(STAGE/name) for name in (*files,META.name,"TOP100_META_SUMMARY_ZH.md",REPORT.name)],
                  "CPU_job_wall_seconds":cpu,"GPU_job_wall_seconds":0,"training_updates":0,"Kaggle_submissions":0,
                  "original_model_and_bundle_verified":True,"deleted_existing_files":0,
                  "candidate_inference_files_match_original_D":len(inference_files),
                  "raw_counts":dict(raw),"remaining_child_processes":[],"physical_free_GiB_after":free,
                  "minimum_free_GiB_at_guards":min(r["minimum_physical_free_GiB"] for r in jobs),
                  "new_stage_artifact_bytes_before_closure":payload,"unchanged_final_reserves":ledger["reserves"],
                  "global_budget_before":before,"global_budget_after":after,
                  "raw_terminal_receipts":[ref(path) for path in sorted((STAGE/"jobs").glob("*-terminal.json"))],
                  "forward_cleanup_amendment":ref(STAGE/"FORWARD_CLEANUP_RAW_AMENDMENT.json"),
                  "pre_settlement_snapshots":[ref(path) for path in sorted((STAGE/"before_settlement").glob("*.json"))],
                  "read_only_preparations":ref(STAGE/"PREPARATION_ACCOUNTING.json")})
    closure=load(dst)
    if state["budget_used"] not in (closure["global_budget_before"],closure["global_budget_after"]):
        raise ValueError("Independent project accounting changed")
    stage="DM1_TOP100_DECK_AND_ENDGAME"
    phase={"stage_identity":stage,"status":"archived","owner_chat":ledger["controller_chat"],
           "closure":ref(dst),"report":ref(REPORT),"CPU_job_wall_seconds":cpu,
           "raw_counts":dict(raw),"previous_stages_stay_sealed":True}
    state["budget_used"]=closure["global_budget_after"]
    state["forward_phases"][stage]=phase
    state.update(current_phase=stage+"_ARCHIVED",updated_at=closure["at"],
                 next_action="DM1 archived and stopped. This receipt does not authorize a new stage or revival of older tasks.")
    latest[stage]=phase
    latest.update(current_phase=state["current_phase"],at=closure["at"],budget_snapshot=state["budget_used"],
                  next_action=state["next_action"])
    save(s_file,state)
    save(l_file,latest)


if __name__=="__main__":
    if sys.argv[1:]==["meta"]:
        ladder(load(META))
    else:
        with exclusive(AUTONOMY/"hs4-controller.lock"):
            close()
