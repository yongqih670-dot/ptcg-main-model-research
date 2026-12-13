"""Lossless winner-only BC compilation from the indexed official ZIP members."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import importlib.util
import os
import shutil
import sys
import time

from dm3_common import BC_ORIGIN, CORPUS, GIB, ROOT, STAGE, deck_hash, load, ref, save, utcnow, verify
from ptcg_lab.pb1_replays import extract_public_episode, trajectory_digest
from ptcg_lab.pb2_bc_data import compile_game, logical_digest, validate_arrays, write_lossless_game
from ptcg_lab.pb2_supervision import class_key_encoder

OUT=STAGE/"supervision"


def initialize():
    from ptcg_lab.tr17_rl_core import RLFeatures
    global FEATURES, ENCODER, READER
    FEATURES=RLFeatures(BC_ORIGIN)
    ENCODER=class_key_encoder(FEATURES.encode)
    spec=importlib.util.spec_from_file_location("dm3_original_indexed_reader",CORPUS/"replay_reader.py")
    READER=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(READER)


def materialize(path, arrays, metadata):
    if not path.exists():
        result=write_lossless_game(path,arrays,metadata)
    else:
        import numpy as np
        with np.load(path,allow_pickle=False) as f:
            restored={k:f[k] for k in f.files}
        validate_arrays(restored,metadata)
        logical=logical_digest(arrays)
        if logical_digest(restored)!=logical:
            raise ValueError("An original compiled shard conflicts with its audited BO3 bytes")
        result={**ref(path),"bytes":path.stat().st_size,"logical_array_sha256":logical,"lossless_restore_verified":True}
    result["path"]=path.relative_to(ROOT).as_posix()
    return result


def compile_one(task):
    selected,source=task
    eid=selected["episode_id"]
    if (selected["partition"] not in ("train","validation") or source["episode_id"]!=eid
            or not eid.isascii() or not eid.isdigit() or selected["raw_sha256"]!=source["raw_sha256"]):
        raise ValueError("The BC reader may open only individually frozen train or validation inputs")
    path=OUT/"groups"/f"{eid}.json"
    if path.exists():
        record=load(path)
        if record["selected"]!=selected:
            raise ValueError("A finished BC source crossed partition or winner seat")
        for row in record["games"]:
            verify(row["arrays"])
        return record
    if time.time()+90>=float(os.environ["DM3_CPU_DEADLINE"]) or shutil.disk_usage(ROOT).free<20.25*GIB:
        raise TimeoutError("Safe compilation headroom is exhausted")
    episode=READER.read_replay(ROOT,source)
    seat=selected["winner_seat"]
    if episode["rewards"][seat]!=1 or episode["rewards"].count(1)!=1:
        raise ValueError(f"Official reward is inconsistent with the frozen winner for {eid}")
    records,readout=extract_public_episode(episode,f"DM3/{eid}")
    if deck_hash(readout["own_decks"][seat])!=selected["winner_deck"]:
        raise ValueError(f"Official winner deck does not match the chosen exact list for {eid}")
    by_round=defaultdict(list)
    for row in records:
        if row["seat"]==seat:
            by_round[row["round"]].append(row)
    rounds=readout["rounds"]
    if sorted(by_round)!=rounds or rounds!=source["rounds"]:
        raise ValueError(f"Winner trajectory omitted a complete game for {eid}")
    games=[]
    for round_id,seq in sorted(by_round.items()):
        arrays,meta=compile_game(seq,FEATURES,ENCODER)
        if arrays is None:
            raise ValueError(f"No learnable decision in complete winner game {eid}/{round_id}")
        meta.update(partition=selected["partition"],teacher_identity=source["public_teacher_names"][seat],
                    exact_deck_sha256=selected["winner_deck"],source_raw_sha256=source["raw_sha256"],
                    source_winner_visible_game_sha256=trajectory_digest(seq))
        path_out=OUT/"arrays"/f"{eid}-s{seat}-g{round_id}.npz"
        games.append({"metadata":meta,"arrays":materialize(path_out,arrays,meta)})
    result={"episode_id":eid,"selected":selected,"games":games,"rounds":rounds,"all_source_actions_validated":True}
    save(path,result)
    return result


def main(workers):
    cohort_path=STAGE/"FROZEN_BC_COHORT.json"
    cohort=load(cohort_path)
    split=load(verify(cohort["split"]))["split"]
    holdout=load(STAGE/"DOUBLE_HOLDOUT_BEFORE_TRAINING.json")["heldout_exact_deck_sha256"]
    ranked=load(verify(cohort["ranked_source"]))
    permitted={ident:p for p in ("train","validation") for ident in split[p]}
    indexed={x["episode_id"]:x for x in ranked["sources"]}
    groups=cohort["groups"]
    if any(permitted.get(r["episode_id"])!=r["partition"] or r["winner_deck"] in holdout for r in groups):
        raise ValueError("A frozen group would open the test set or encode a held-out winner's view")
    (OUT/"groups").mkdir(parents=True,exist_ok=True)
    (OUT/"arrays").mkdir(exist_ok=True)
    began=time.monotonic()
    results=[]
    tasks=[(r,indexed[r["episode_id"]]) for r in groups]
    with ProcessPoolExecutor(max_workers=workers,initializer=initialize) as pool:
        for result in pool.map(compile_one,tasks,chunksize=1):
            results.append(result)
            if len(results)%16==0 or len(results)==len(tasks):
                progress={"at":utcnow(),"complete_BO3":len(results),"target_BO3":len(tasks),
                          "wall_seconds":time.monotonic()-began}
                save(OUT/"PROGRESS.json",progress)
                print(progress,flush=True)
    cohort_counts=Counter(x["selected"]["partition"] for x in results)
    if dict(cohort_counts)!=cohort["counts"]:
        raise ValueError("Compilation did not preserve the complete frozen cohort")
    exact_decks=set()
    sources={}
    partitions=defaultdict(list)
    totals=Counter()
    for r in results:
        trained=[]
        for g in r["games"]:
            a=g["arrays"]
            meta=g["metadata"]
            exact_decks.add(meta["exact_deck_sha256"])
            key=a["sha256"]
            remote=f"inputs/dm3-supervision/{key}.npz"
            sources.setdefault(key,{"local_path":a["path"],"remote_path":remote,"sha256":key,"bytes":a["bytes"]})
            trained.append({**g,"arrays":{**a,"path":remote}})
            totals.update(bytes=a["bytes"],actor_games=1,nonforced=meta["nonforced"],
                          source_actions=meta["source_visible_decisions"],remapped_picks=meta["remapped_picks"])
        partitions[r["selected"]["partition"]].append({"episode_id":r["episode_id"],"games":trained})
    if exact_decks & set(holdout):
        raise ValueError("Compiled winner metadata includes a held-out exact deck")
    train=partitions["train"]
    valid=partitions["validation"]
    dataset=OUT/"DATASET.json"
    src=OUT/"SOURCES.json"
    save(dataset,{"schema":"pb2_frozen_training_dataset_v1","frozen_supervision_manifest":ref(cohort_path),
          "contract":{"whole_BO3_isolation":True,"actor_only":True,"full_game_BPTT":True,
                      "winner_reward_filter":1,"heldout_exact_decks":holdout},
          "train_groups":train,"validation_groups":valid,"test_rows_included":False,
          "PPO_effective_unique_credit":0,"train_complete_BO3":len(train),"validation_complete_BO3":len(valid),
          "train_nonforced_decisions":sum(g["metadata"]["nonforced"] for b in train for g in b["games"]),
          "maximum_complete_actor_game_nonforced":max(g["metadata"]["nonforced"] for b in train for g in b["games"]),
          "supervision_exact_deck_filter":sorted(exact_decks)})
    save(src,list(sources.values()))
    save(OUT/"COMPLETE.json",{"at":utcnow(),"complete":True,"dataset":ref(dataset),"source_map":ref(src),
          "frozen_cohort":ref(cohort_path),"counts":dict(cohort_counts),"totals":dict(totals),
          "test_replays_opened":0,"heldout_own_exact_deck_overlap":[],"PPO_effective_unique_credit":0,
          "ZIP_raw_members_extracted_to_disk":0,"wall_seconds":time.monotonic()-began})
    print(ref(OUT/"COMPLETE.json"),flush=True)


if __name__=="__main__":
    main(int(sys.argv[1]))
