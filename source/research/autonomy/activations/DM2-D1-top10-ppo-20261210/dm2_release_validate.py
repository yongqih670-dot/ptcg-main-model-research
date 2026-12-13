"""Exact action parity on independent evaluation trajectories and ten live CABT BO3."""
from collections import Counter
import gzip
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from dm2_common import ROOT, STAGE, digest, load, ref, save, verify
from dm2_evaluate import EVAL, FROZEN, actor_for, evaluation_specs, load_energy
from ptcg_lab.agents import ProtocolAgent, validate_action
from ptcg_lab.evaluate import load_official, play_series
from ptcg_lab.replay_data import actor_observation

DEST=ROOT/"releases/validation/dm2-d1-top10-ppo-20261210"
ENTRY=STAGE/"dm2_package_entry.py"


class PackagedActor(ProtocolAgent):
    def __init__(self,unpacked,seat,seed,errors):
        from dm2_common import deck
        super().__init__("first",deck(unpacked/"deck.csv"),seat,seed)
        self.name="DM2 packaged official agent"
        self.identity={"id":self.name,"source_manifest_sha256":digest(unpacked/"package-manifest.json")}
        self.CPU_round_seconds=Counter()
        self.diagnostics=[]
        self.errors=errors.open("ab")
        self.process=subprocess.Popen([sys.executable,"-I","-B","-u",str(ENTRY),str(unpacked)],
            cwd=unpacked,env={**os.environ,"CUDA_VISIBLE_DEVICES":"","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1"},
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.errors,text=True,encoding="utf-8",bufsize=1)
        try:
            if self.receive()!={"ready":True}:
                raise ValueError("The packed official entrypoint did not initialize")
        except BaseException:
            self.close()
            raise

    def receive(self):
        raw=self.process.stdout.readline()
        if not raw:
            raise RuntimeError(f"The isolated package exited with status {self.process.poll()}")
        return json.loads(raw)

    def choose(self,obs):
        self.process.stdin.write(json.dumps({"observation":actor_observation(obs)},separators=(",",":"))+"\n")
        self.process.stdin.flush()
        response=self.receive()
        seconds=response["CPU_seconds"]
        if not math.isfinite(seconds) or seconds<0:
            raise ValueError("Invalid measured package CPU time")
        round_id=obs["current"]["round"] if obs.get("select") is not None else 0
        self.CPU_round_seconds[int(round_id)]+=seconds
        return response["action"]

    def close(self):
        try:
            if self.process.poll() is None:
                self.process.stdin.write('{"stop":true}\n')
                self.process.stdin.flush()
                self.process.wait(timeout=12)
        except (OSError,subprocess.TimeoutExpired):
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait(timeout=12)
        finally:
            self.process.stdin.close()
            self.process.stdout.close()
            self.errors.close()


def parity_sources(selected):
    """Choose the smallest fixed slot ID, regardless of result, in each candidate cell."""
    cases=[]
    for panel in ("A","B","C"):
        grouped={}
        for row in sorted(load(EVAL/panel/"RESULT_INDEX.json"),key=lambda r:r["task"]["id"]):
            t=row["task"]
            key=t["opponent"],t["seat"]
            if t["arm"]==selected:
                grouped.setdefault(key,row)
        cases.extend(grouped.values())
    if len(cases)!=30:
        raise ValueError("Expect 30 full game-series identities spanning all cells and both direct seats")
    return cases


def parity(unpacked,logs,sources):
    rows=[]
    for r in sources:
        t=r["task"]; seat=t["seat"]
        with gzip.open(verify(r["replay"]),"rt",encoding="utf-8") as f:
            episode=json.load(f)
        agent=PackagedActor(unpacked,seat,t["policy_seed"]+seat,logs)
        n=0
        try:
            for i,pair in enumerate(episode["steps"][:-1]):
                item=pair[seat]
                if item["status"]!="ACTIVE":
                    continue
                obs=item["observation"]
                actual=episode["steps"][i+1][seat]["action"]
                if isinstance(actual,dict):
                    actual=actual["action"]
                got=agent.choose(obs)
                validate_action(obs,got)
                if got!=actual:
                    raise ValueError(f"Packed entry differs from the official recorded action: {t['id']}/{i}")
                n+=1
        finally:
            agent.close()
        rows.append({"task":t,"verified_legal_calls":n,"replay":r["replay"],
                     "package_CPU_seconds_by_round":dict(agent.CPU_round_seconds)})
    return rows


def live(unpacked,model_specs,logs):
    scope=STAGE/"package_validation_BO3"
    scope.mkdir(exist_ok=True)
    make=load_official(scope)
    rule=load_energy()
    rows=[]
    for k in range(10):
        ident=9400000+k
        seat=ident%2
        candidate_spec={"id":"packaged"}
        other=model_specs["D0_ENERGY"]
        packed=PackagedActor(unpacked,seat,202612108000+k,logs)
        checked=actor_for(other,1-seat,202612108000+k,rule=rule)
        row=play_series(make,{"candidate":candidate_spec,"reference":other["actor"],"cell_id":"release-vs-incumbent",
                             "policy_seed":202612108000+k-2*ident,"PF1_stream_replay":True,"save_all_replays":True},
                        ident,scope,candidate_factory=lambda *_:packed,reference_factory=lambda *_:checked)
        if (row["statuses"]!=["DONE","DONE"] or row["error"] or row["policy_invalid_count"]
                or row["internal_random_fallback_count"] or len(row["games"]) not in (2,3)):
            raise ValueError("The packaged official entrypoint failed complete official BO3")
        rows.append({"series":row,"package_CPU_seconds_by_round":dict(packed.CPU_round_seconds)})
    return rows


def materialize_package(unpacked,files):
    for relative,contents in files.items():
        path=unpacked/relative
        if not path.resolve().is_relative_to(unpacked):
            raise ValueError("Unsafe package extraction path")
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as f:
            f.write(contents)


def main():
    import torch
    torch.set_num_threads(1)
    sys.path.insert(0,str(DEST))
    from package import CAP_BYTES, freeze, verified_member_map
    package=freeze()
    selected=load(STAGE/"PANEL_C.json")["selected"]
    files,manifest=verified_member_map(package)
    package_ref=ref(package)
    models=evaluation_specs(load(FROZEN))
    if not {"main.py","deck.csv","agent-spec.json","bundle/model.pt"}<=files.keys():
        raise ValueError("Official top-level and model entries are missing")
    with tempfile.TemporaryDirectory(prefix="dm2-isolated-",dir=DEST) as d:
        unpacked=Path(d).resolve()
        if unpacked.parent!=DEST:
            raise ValueError("Temporary validation directory escaped authorized destination")
        materialize_package(unpacked,files)
        stderr=STAGE/"PACKAGE_ISOLATED_STDERR.log"
        proofs=parity(unpacked,stderr,parity_sources(selected))
        save(DEST/"PACKAGE_PARITY.json",{"exact":True,"archive":package_ref,"selected":selected,
              "package_model_sha256":manifest["model_sha256"],"exact_D1":manifest["exact_deck_sha256"],
              "isolated_extracted_official_entry":True,"network_process_and_external_asset_open_blocked":True,
              "full_replays":proofs,"actions_checked":sum(x["verified_legal_calls"] for x in proofs)})
        series=live(unpacked,models,stderr)
    worst=max(max(x["series"]["framework_round_seconds_max_observed"].values()) for x in series)
    worst_CPU=max(seconds for x in series for seconds in x["package_CPU_seconds_by_round"].values())
    if max(worst,worst_CPU)>=300:
        raise ValueError("Any single-round framework cost must stay below half the official budget")
    save(DEST/"RELEASE_VALIDATION.json",{"complete":True,"selected":selected,"archive":package_ref,
         "size_bytes":package.stat().st_size,"size_MiB":package.stat().st_size/2**20,"size_cap_bytes":CAP_BYTES,
         "top_level_main_and_deck_verified":True,"all_member_hashes_verified":True,
         "isolated_network_or_external_assets_guarded":True,"parity":ref(DEST/"PACKAGE_PARITY.json"),
         "live_complete_BO3":len(series),"policy_statuses":dict(Counter(status for x in series for status in x["series"]["statuses"])),
         "illegal_actions":0,"crashes":0,"timeouts":0,"fallbacks":0,"max_framework_seconds_any_small_game":worst,
         "max_package_CPU_seconds_any_small_game":worst_CPU,
         "half_official_round_budget_seconds":300,"submission_uploads":0,
         "series":[{"result":ref(STAGE/"package_validation_BO3/results"/f"{x['series']['series_id']}.json"),
                    "package_CPU_seconds_by_round":x["package_CPU_seconds_by_round"]} for x in series]})


if __name__=="__main__":
    main()
