"""Two-stage BO3 comparison for future approved sprint studies only.

No model selection on the confirmation pool. Both arms use the same five-point
average, or the comparison stops. Accounting and launch belong to the owner.
"""
from pathlib import Path
from hashlib import sha256
import gzip
import json
import os

from .fast_evaluation import dump_episode, open_replay


def check(ok, message):
    if not ok:
        raise ValueError(message)


def tasks(split, phase, arms, target, guard):
    """IDs are local to arm folders. Policy seeds and seat allocation match across arms."""
    check(set(split) == {"screen", "confirm"} and phase in split, "Unknown phase")
    check(len(target) == 4 and len(guard) == 6 and len(set(target + guard)) == 10, "Panel identities")
    check(len(arms) == len(set(arms)) == 2, "One baseline and one predeclared combination")
    panel = {"target": target, "guard": guard}
    result = []
    used = set()
    for p, size in (("screen", 500), ("confirm", 2400)):
        count = 0
        slots = set()
        for c in split[p]["cells"]:
            family, idx = c["family"], c["operator"]
            n = (80 if family == "target" else 30) if p == "screen" else (300 if family == "target" else 200)
            check(c["first"] >= 0 and c["first"] % 2 == 0 and c["stop"] - c["first"] == n
                  and c["n_per_seat"] == n//2 and 0 <= idx < len(panel[family])
                  and (family, idx) not in slots, "Unbalanced cell")
            slots.add((family, idx))
            for i in range(c["first"], c["stop"]):
                seed = c["seed_base"] + 2*i
                check(("id",i) not in used and ("seed",seed) not in used and ("seed",seed+1) not in used,
                      "Screening and confirmation must be disjoint")
                used.update([("id",i), ("seed",seed), ("seed",seed+1)])
                count += 1
                if phase == p:
                    for arm in arms:
                        result.append(dict(phase=phase,id=i,arm=arm,opponent=panel[family][idx],
                                           family=family,seat=i%2,policy_seed=seed))
        check(count == size and len(slots)==10, "Incomplete panel")
    return result


def keep_replay(task, result):
    check(task["phase"] in ("screen", "confirm"), "Unspecified evaluation role")
    if task["phase"] == "confirm" or result != "win":
        return True
    # One of each ten within each seat. Same prespecified sample in the two arms.
    return (task["id"]//2) % 10 == 0


def play(make, config, task, output, **factories):
    """Keep every result and failed game. Avoid encoding most screen wins entirely."""
    from .evaluate import play_series, official_replay_view
    from .io import atomic_json
    output = Path(output)
    uid = task["id"]
    check(uid%2 == task["seat"] and not (output/"results"/f"{uid:05d}.json").exists(),
          "Use the controller to reconcile completed slots before dispatch")
    envs = []
    def make_one(*args, **kwargs):
        check(not envs, "More than one native series")
        envs.append(make(*args, **kwargs))
        return envs[0]
    cfg = dict(config, save_replays_first=0, save_all_replays=False, PF1_stream_replay=True,
               policy_seed=task["policy_seed"]-2*uid, cell_id=task["opponent"])
    check(cfg.get("forward_phase") != "TR17", "The legacy TR17 stream is independent")
    doc = play_series(make_one, cfg, uid, output, **factories)
    path = output/f"episode-{uid:05d}.json.gz"
    valid = (doc["result"] in ("win","loss","draw") and doc["statuses"]==["DONE","DONE"]
             and not any(doc[k] for k in ("error","internal_random_fallback_count","policy_invalid_count"))
             and len(doc["games"]) in (2,3) and doc["candidate_seat"] == task["seat"]
             and doc["series_id"]==uid and doc["cell_id"]==task["opponent"]
             and max(doc["framework_round_seconds_max_observed"].values(),default=0)<600)
    if (not valid or keep_replay(task,doc["result"])) and not path.exists():
        tmp = path.with_suffix(".tmp")
        with open_replay(tmp, "xt", encoding="utf-8") as stream:
            dump_episode(official_replay_view(envs[0]), stream, ensure_ascii=False, separators=(",",":"))
        os.replace(tmp,path)
        atomic_json(output/f"agent-logs-{uid:05d}.json",envs[0].logs)
    check(valid, "Invalid BO3. Preserve result, investigate, never substitute")
    check(path.exists() == keep_replay(task, doc["result"]), "Unexpected replay policy")
    return doc, path if path.exists() else None


def compare(split, phase, arms, target, guard, results, *, screen=None):
    """One predeclared challenge. Uncertainty is conditional on the two policies."""
    import numpy as np
    if phase == "confirm":
        check(screen is not None and screen["phase"]=="screen" and screen["decision"]=="advance"
              and screen["arms"]==arms and screen["panel"]==target+guard, "Not admitted by screening")
    schedule = tasks(split, phase, arms, target, guard)
    expected = {(t["arm"],t["id"]):t for t in schedule}
    cells = {}
    for r in results:
        t = r["task"]
        check(t == expected.pop((t["arm"],t["id"]),None) and r["outcome"] in ("win","draw","loss"),
              "Missing, unexpected, or duplicate BO3")
        cells.setdefault((t["arm"],t["opponent"],t["seat"]),[]).append(
            {"win":1., "loss":0., "draw":.5}[r["outcome"]])
    check(not expected,"Missing BO3")
    rng = np.random.default_rng(261226500 if phase=="screen" else 2612262400)
    def cell(key):
        values = cells[key]
        p = [values.count(x)/len(values)for x in [1.,.5,0.]]
        counts = rng.multinomial(len(values),p,20000)
        return np.r_[float(np.mean(values)),(counts[:,0]+.5*counts[:,1])/len(values)]
    contrasts = {op:sum((cell((arms[1],op,seat))-cell((arms[0],op,seat)))/2 for seat in (0,1))
                 for op in target+guard}
    def measure(sub):
        a = np.mean([contrasts[k] for k in sub],axis=0)
        lo,one,hi = np.quantile(a[1:],[.025,.05,.975])
        return dict(delta=float(a[0]),lo=float(lo),one_sided_lower=float(one),hi=float(hi))
    main,safety = measure(target),measure(guard)
    if phase=="screen":
        passed = main["delta"]>-.05 and safety["delta"]>-.08
        decision = "advance" if passed else "stop"
    else:
        passed = (main["delta"]>=.05 and main["lo"]>0 and safety["one_sided_lower"]>-.03
                  and sum(contrasts[x][0]>0 for x in target)>=3 and min(contrasts[x][0] for x in guard)>=-.08)
        decision = "eligible_for_review" if passed else "do_not_promote"
    return dict(phase=phase,arms=arms,panel=target+guard,per_arm=len(schedule)//2,
                target=main,guard=safety,by_opponent={x:measure([x])for x in target+guard},decision=decision)


def mean_five(states):
    """Equally weight the final five complete updates, never average a schema buffer."""
    import torch
    check(len(states)==5 and states[0] and all(set(s)==set(states[0]) for s in states), "Five matching snapshots required")
    out = {}
    with torch.no_grad():
        for key, first in states[0].items():
            col = [s[key] for s in states]
            check(all(x.dtype==first.dtype and x.shape==first.shape and torch.isfinite(x).all()
                      for x in col), "Shape, dtype, or nonfinite tensor")
            if first.is_floating_point():
                out[key]=torch.stack(col).double().mean(0).to(first.dtype)
            else:
                check(all(torch.equal(x, first)for x in col),"Nonfloating schema changed")
                out[key]=first.clone()
    return out


def load_window(branch):
    import torch
    from .dm4_io import sha256 as file_hash
    folder = Path(branch).resolve(strict=True)
    receipt=json.loads((folder/"DM_BRANCH_ARCHIVE.json").read_bytes())
    result_path=folder/"DM4_PPO_RESULT.json"
    check(receipt["complete"] and receipt["file_and_full_SHA256_verified"]
          and receipt["entries"]["DM4_PPO_RESULT.json"]["sha256"]==file_hash(result_path),
          "Only sealed science endpoints")
    result=json.loads(result_path.read_bytes())
    n=result["updates"]
    check(not result["engineering_only"] and result["complete"] and result["scientific_credit"]>0
          and len(result["history_models"])==n+1 and len(result["model_health"])==n and n>=5
          and not result["pending_objects"],"Missing full scientific updates")
    source=result["history_models"][-5:]
    states=[]
    for version, item in enumerate(source,n-4):
        rel=item["path"]
        f=(folder/rel).resolve(strict=True)
        check(f.is_relative_to(folder) and f.parent.name==f"v{version:05d}"
              and item["sha256"]==receipt["entries"][rel]["sha256"]==file_hash(f)
              and item["bytes"]==f.stat().st_size and result["model_health"][version-1]["version"]==version,
              "Unbound SWA snapshot")
        states.append(torch.load(f,map_location="cpu",weights_only=True))
    return mean_five(states),dict(branch=result["branch"],versions=list(range(n-4,n+1)),sources=source,
                                  covered=sum(v["new_effective_unique"]for v in result["model_health"][-5:]),
                                  total=result["scientific_credit"],receipt=file_hash(folder/"DM_BRANCH_ARCHIVE.json"))


def publish_pair(arms, destination):
    """Stage both results together in a separate directory, leaving native endpoints intact."""
    from .dm4_io import atomic_torch_save, atomic_json, sha256 as file_hash
    check(set(arms)=={"A","B"},"Both arms required")
    dest=Path(destination)
    check(not dest.exists() and all(not dest.resolve().is_relative_to(Path(x).resolve()) for x in arms.values()),
          "Write a fresh SWA directory outside both archives")
    snapshots={k:load_window(v)for k,v in arms.items()}
    check(all(proof["branch"]==a for a,(_,proof) in snapshots.items()), "Crossed arms")
    stage=dest.with_name(dest.name+".pending")
    stage.mkdir(parents=True,exist_ok=False)
    proof={}
    for a,(model,meta) in snapshots.items():
        f=stage/(a+"_swa5.pt")
        atomic_torch_save(f,model,replace=False)
        proof[a]=dict(meta,model=f.name,sha256=file_hash(f),weights=[.2]*5)
    atomic_json(stage/"SWA.json",proof,replace=False)
    stage.rename(dest)
    return proof
