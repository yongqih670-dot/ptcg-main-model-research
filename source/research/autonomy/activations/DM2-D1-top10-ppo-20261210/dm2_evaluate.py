"""Frozen DM2 CPU BO3 evaluation and predeclared whole-series inference."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import argparse
import importlib.util
from pathlib import Path
import os
import time
import tarfile

from dm2_common import AUTONOMY, BASE, KEY, MODEL, ROOT, STAGE
from dm2_common import deck, deck_hash, load, ref, save, verify
from dm2_panels import ARMS, A_FROZEN, B_COMMON, freeze_a

RULE=STAGE/"ENERGY_RULE_FROM_LIVE_ENTRY.py"
FROZEN=STAGE/"FROZEN_EVALUATION_SCHEDULE.json"
EVAL=STAGE/"formal"


def load_energy(path=RULE):
    spec=importlib.util.spec_from_file_location("dm2_live_energy_rule",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def evaluation_specs(plan):
    state=load(AUTONOMY/"state.json")
    phase=state["forward_phases"][KEY]
    if not phase["arms"]["D"]["training_finished"]:
        raise ValueError("The fixed scientific endpoint is not sealed")
    target=phase["arms"]["D"]["exported_endpoint"]
    verify(target["model"])
    base=load(BASE/"spec.json")
    d1=load(ROOT/"agents/learned/dm2-D1-bundle/spec.json")
    dm2=load(verify(target["spec"]))
    with tarfile.open(verify(plan["D0_live_archive"]),"r:gz") as tar:
        rule=tar.extractfile("energy_rule.py").read()
        import hashlib
        manifest=__import__("json").loads(tar.extractfile("package-manifest.json").read())
        if hashlib.sha256(rule).hexdigest()!=manifest["files"]["energy_rule.py"] or (
                hashlib.sha256(tar.extractfile("bundle/model.pt").read()).hexdigest()!=MODEL
                or tar.extractfile("deck.csv").read()!=(BASE/"deck.csv").read_bytes()):
            raise ValueError("Official incumbent's exact assets changed")
        if RULE.exists() and RULE.read_bytes()!=rule:
            raise ValueError("Frozen ENERGY rule bytes changed")
        if not RULE.exists():
            RULE.write_bytes(rule)
    return {a:{"actor":{**s,"id":a},"deck_sha256":deck_hash(deck(ROOT/s["path"]/"deck.csv")),
               "energy":a.endswith("ENERGY")} for a,s in zip(ARMS,(base,d1,dm2,dm2),strict=True)}


def actor_for(spec,seat,seed,cache=None,rule=None):
    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent

    class BoundActor(ZoneMemoryAgent):
        def choose(self,obs):
            action=super().choose(obs)
            if rule is not None and obs.get("select") and rule.basic_manual(obs,action):
                offer=rule.choose_active_energy(obs,action)
                if offer:
                    return offer["action"]
            return action

    actor=BoundActor(spec["actor"],seat,seed)
    h=spec["actor"]["model_sha256"]
    if cache is not None and h in cache:
        actor.model,actor.features=cache[h]
    if deck_hash(actor.deck)!=spec["deck_sha256"]:
        raise ValueError("Evaluation candidate has the wrong 60-card deck")
    actor.identity.update(exact_deck_sha256=spec["deck_sha256"],energy_rule=rule is not None)
    return actor


def init_worker(folder,plan,specs):
    import torch
    from ptcg_lab.evaluate import load_official
    torch.set_num_threads(1)
    global WORK
    WORK=(Path(folder),plan,specs,load_official(folder,suffix=f"-{os.getpid()}"),load_energy(),{})


def evaluate(task):
    from ptcg_lab.direct_hand_agent import DirectHandOpponent
    from ptcg_lab.evaluate import play_series
    folder,plan,specs,engine,rule,cache=WORK
    ident,seat=task["id"],task["seat"]
    done=folder/"accepted"/f"{ident}.json"
    result=folder/"results"/f"{ident}.json"
    raw=folder/f"episode-{ident}.json.gz"
    if done.exists():
        row=load(done)
        if row["task"]!=task:
            raise ValueError("Resumed official BO3 slot differs")
        verify(row["series"])
        verify(row["replay"])
        return row
    if time.time()+120>=float(os.environ["DM2_CPU_DEADLINE"]):
        raise TimeoutError("No remaining hard wall for another complete BO3")
    challenger=specs[task["arm"]]
    direct=task["panel"]=="C"
    other=specs["D0_ENERGY"]["actor"] if direct else next(x for x in plan["opponents"][task["panel"]] if x["id"]==task["opponent"])
    start=folder/"started"/f"{ident}.json"
    if start.exists() and not result.exists():
        raise ValueError("A formerly started BO3 requires explicit original-failure reconciliation")
    if not start.exists():
        save(start,{"task":task,"at_unix":time.time(),"pid":os.getpid()})
    if not result.exists():
        actor=actor_for(challenger,seat,task["policy_seed"]+seat,cache,rule if challenger["energy"] else None)
        other_actor=actor_for(specs["D0_ENERGY"],1-seat,task["policy_seed"]+1-seat,cache,rule) if direct else None
        settings={"candidate":challenger["actor"],"reference":other,"policy_seed":task["policy_seed"]-2*ident,
                  "cell_id":task["opponent"],"PF1_stream_replay":True,"save_all_replays":True}
        output=play_series(engine,settings,ident,folder,candidate_factory=lambda *_:actor,
                           reference_factory=(lambda *_:other_actor) if direct else DirectHandOpponent)
        for a in (actor,other_actor):
            if a is not None and a.model is not None:
                cache.setdefault(a.spec["model_sha256"],(a.model,a.features))
    else:
        output=load(result)
    a,b=output["identities"][seat],output["identities"][1-seat]
    if (output["candidate_seat"]!=seat or output["cell_id"]!=task["opponent"] or output["statuses"]!=["DONE","DONE"]
            or output["error"] or output["policy_invalid_count"] or output["internal_random_fallback_count"]
            or len(output["games"]) not in (2,3) or output["result"] not in ("win","loss","draw")
            or a["id"]!=task["arm"] or a["model_sha256"]!=challenger["actor"]["model_sha256"]
            or a["exact_deck_sha256"]!=challenger["deck_sha256"] or a["energy_rule"]!=challenger["energy"]
            or b["id"]!=other["id"] or (other.get("model_sha256") and b["model_sha256"]!=other["model_sha256"])):
        raise ValueError(f"Official protocol or immutable actor failed for series {ident}")
    row={"task":task,"outcome":output["result"],"series":ref(result),"replay":ref(raw),
         "framework_round_seconds":max(output["framework_round_seconds_max_observed"].values(),default=0)}
    save(done,row)
    return row


def run_grid(tasks,plan,specs,folder,workers,*,index="RESULT_INDEX.json",progress="PROGRESS.json"):
    path=folder/index
    if path.exists():
        rows=load(path)
        if len(rows)!=len(tasks) or {r["task"]["id"] for r in rows}!={t["id"] for t in tasks}:
            raise ValueError("Existing BO3 completion index differs from the frozen slots")
        return rows
    folder.mkdir(parents=True,exist_ok=True)
    started=time.monotonic()
    rows=[]
    with ProcessPoolExecutor(max_workers=workers,initializer=init_worker,initargs=(str(folder),plan,specs)) as pool:
        for x in pool.map(evaluate,tasks):
            rows.append(x)
            if len(rows)%32==0 or len(rows)==len(tasks):
                obj={"completed":len(rows),"scheduled":len(tasks),"seconds":time.monotonic()-started}
                save(folder/progress,obj)
                print(obj,flush=True)
    save(path,rows)
    return rows


def counts(rows):
    n=len(rows)
    c=Counter(r["outcome"] for r in rows)
    if not n:
        raise ValueError("A scheduled stratum is empty")
    return {"BO3":n,"wins":c["win"],"draws":c["draw"],"losses":c["loss"],
            "strict_win_rate":c["win"]/n,"score":(c["win"]+c["draw"]/2)/n}


def resample(x,rng,strict=False):
    import numpy as np
    n=x["BO3"]
    draws=rng.multinomial(n,np.asarray([x["wins"],x["draws"],x["losses"]])/n,size=20000)
    return (draws[:,0] if strict else draws[:,0]+0.5*draws[:,1])/n


def interval(array):
    import numpy as np
    return np.percentile(array,(2.5,97.5)).tolist()


def calculate(label,rows,plan):
    import numpy as np
    rng=np.random.default_rng(2026121001 if label=="A" else 2026121002)
    cells=defaultdict(list)
    opponents=[o["id"] for o in plan["opponents"][label]]
    for row in rows:
        t=row["task"]
        cells[t["arm"],t["opponent"],t["seat"]].append(row)
    summary={}
    draws={}
    for arm in ARMS:
        per,sim={},{}
        for o in opponents:
            seats={str(s):counts(cells[arm,o,s]) for s in (0,1)}
            if [x["BO3"] for x in seats.values()]!=[40,40]:
                raise ValueError("Cell must have exactly 40 official BO3 per physical seat")
            combined=counts(cells[arm,o,0]+cells[arm,o,1])
            sims=np.mean([resample(x,rng) for x in seats.values()],axis=0)
            per[o]={"by_seat":seats,"combined":combined,"score_CI95":interval(sims)}
            sim[o]=sims
        draws[arm]={"equal":np.mean(list(sim.values()),axis=0)}
        values={"equal_weight_score":sum(per[o]["combined"]["score"] for o in opponents)/len(opponents),
                "equal_weight_score_CI95":interval(draws[arm]["equal"]),"opponents":per}
        if label=="A":
            weights=plan["archetype_weights_A_counts"]
            n=sum(weights.values())
            draws[arm]["weighted"]=sum(sim[o]*weights[o] for o in opponents)/n
            values.update(weighted_score=sum(per[o]["combined"]["score"]*weights[o] for o in opponents)/n,
                          weighted_score_CI95=interval(draws[arm]["weighted"]))
        summary[arm]=values
    for arm,v in summary.items():
        v["relative_to"]={}
        for base in ("D0_ENERGY","D1_ZERO"):
            x=summary[base]
            fields={"equal_delta":v["equal_weight_score"]-x["equal_weight_score"],
                    "equal_delta_CI95":interval(draws[arm]["equal"]-draws[base]["equal"])}
            if label=="A":
                fields.update(weighted_delta=v["weighted_score"]-x["weighted_score"],
                              weighted_delta_CI95=interval(draws[arm]["weighted"]-draws[base]["weighted"]))
            v["relative_to"][base]=fields
    return summary


def main():
    import numpy as np
    p=argparse.ArgumentParser()
    p.add_argument("panel",choices=("A","B_common","B","C"))
    p.add_argument("--workers",type=int,default=8)
    args=p.parse_args()
    state=load(AUTONOMY/"state.json")
    phase=state["forward_phases"][KEY]
    if args.panel=="A":
        plan=freeze_a(phase)
        frozen=A_FROZEN
    elif args.panel=="B_common":
        frozen=verify(phase["frozen_B_common"])
        if frozen!=B_COMMON or phase.get("holdout_resolution"):
            raise ValueError("Common slots require their unresolved, independent Panel B schedule")
        plan=load(frozen)
    else:
        frozen=verify(phase["frozen_evaluation"])
        if frozen!=FROZEN:
            raise ValueError("Evaluation schedule path differs")
        plan=load(frozen)
    specs=evaluation_specs(plan)
    if args.panel=="B_common":
        tasks=plan["A_B_tasks"]
        rows=run_grid(tasks,plan,specs,EVAL/"B",args.workers,
                      index="COMMON_RESULT_INDEX.json",progress="COMMON_PROGRESS.json")
        if len(rows)!=1280:
            raise ValueError("The common Panel B subset must contain 1,280 accepted BO3s")
        save(STAGE/"PANEL_B_COMMON_COMPLETION.json",{"complete_BO3":len(rows),"schedule":ref(frozen),
             "raw":ref(EVAL/"B/COMMON_RESULT_INDEX.json"),"statistics_published":False,
             "illegal_actions":0,"crashes":0,"fallbacks":0})
        return
    if args.panel in ("A","B"):
        x=args.panel
        tasks=[t for t in plan["A_B_tasks"] if t["panel"]==x]
        reused={}
        inherited=phase.get("B_common_completion") if x=="B" else None
        if inherited:
            complete=load(verify(inherited))
            fixed=load(verify(complete["schedule"]))["A_B_tasks"]
            common=load(verify(complete["raw"]))
            pool={t["id"]:t for t in tasks}
            if (len(common)!=1280 or [row["task"] for row in common]!=fixed
                    or any(pool.get(t["id"])!=t for t in fixed)):
                raise ValueError("The complete Panel B must preserve all 1,280 accepted common BO3s")
            reused={r["task"]["id"]:r for r in common}
            for ident,row in reused.items():
                if load(EVAL/x/"accepted"/f"{ident}.json")!=row:
                    raise ValueError("An accepted common Panel B result differs from its frozen index")
        rows=run_grid(tasks,plan,specs,EVAL/x,args.workers)
        if any(reused.get(r["task"]["id"],r)!=r for r in rows):
            raise ValueError("Panel B aggregation replaced an already accepted BO3")
        save(STAGE/f"PANEL_{x}.json",{"complete_BO3":len(rows),"schedule":ref(frozen),
              "raw":ref(EVAL/x/"RESULT_INDEX.json"),"statistics":calculate(x,rows,plan),
              "reused_common_BO3":len(reused),"new_BO3_in_final_panel_raw":len(rows)-len(reused),
              "illegal_actions":0,"crashes":0,"fallbacks":0})
        return
    ap,bp=(STAGE/f"PANEL_{x}.json" for x in ("A","B"))
    compare=[load(x)["statistics"] for x in (ap,bp)]
    totals={a:sum(x[a]["equal_weight_score"] for x in compare) for a in ("DM2_D1","DM2_D1_ENERGY")}
    winner="DM2_D1_ENERGY" if totals["DM2_D1_ENERGY"]-totals["DM2_D1"]>=0.003 else "DM2_D1"
    tasks=[{"id":9200000+2*r+s,"arm":winner,"opponent":"D0_ENERGY","panel":"C","seat":s,
            "replicate":r,"policy_seed":202612109000+2*r} for r in range(200) for s in (0,1)]
    selection=STAGE/"PANEL_C_SELECTION.json"
    save(selection,{"selected":winner,"equal_totals_A_plus_B":totals,"direct_schedule":tasks,"source":[ref(ap),ref(bp)]})
    rows=run_grid(tasks,plan,specs,EVAL/"C",args.workers)
    both=counts(rows)
    seats={str(s):counts([r for r in rows if r["task"]["seat"]==s]) for s in (0,1)}
    rng=np.random.default_rng(2026121003)
    save(STAGE/"PANEL_C.json",{"selected":winner,"selection":ref(selection),"complete_BO3":400,
           "strict_win_CI95":interval(np.mean([resample(v,rng,strict=True) for v in seats.values()],axis=0)),
           "combined":both,"by_seat":seats,"raw":ref(EVAL/"C/RESULT_INDEX.json"),
           "illegal_actions":0,"crashes":0,"fallbacks":0})


if __name__=="__main__":
    main()
