"""Return only the stopped DM2 writer's original read-only evidence."""
import argparse
import base64
import hashlib
import json
import subprocess
import time

from dm2_common import AUTONOMY, KEY, ROOT, exclusive, idle, load, publish, ref, save, utcnow, verify
from ptcg_lab.pb2_server_agent import DM2_AUTH, DM2_TARGET
from scripts.ptcg_ssh_transfer import approved_ssh_command

FILES = (
    "metrics.json","recovery-v2.json","framework-v2-cadence.jsonl","latest-exact-GPU-restore.json",
    "complete-inherited-state-restore.json","DM2-own-deck-binding.json","training-updates.json","progress.json",
    "derived-inheritance.json","manual-training-control.json","inflight.json",
)


def recover(run_id):
    began=time.monotonic()
    state=idle()
    phase=state["forward_phases"][KEY]
    if state["last_run_id"]!=run_id or phase["training_run_ids"][-1]!=run_id:
        raise ValueError("Only the current DM2 scientific segment may be recovered")
    run=ROOT/"runs"/run_id
    config=load(run/"config.json")
    lease=load(run/"remote-job.json")
    terminal_ref={"path":lease["terminal_receipt_path"],"sha256":lease["terminal_receipt_sha256"]}
    terminal=load(verify(terminal_ref))
    props=terminal["service_properties"]
    intent=run/"DM2_LOGICAL_STORAGE_CHECKPOINT_REQUEST.json"
    note=load(intent)
    attempts=load(run/"attempts.json")
    if (config["PB2_authorization"]!=DM2_AUTH or config["engineering_only"] or lease["run_id"]!=run_id
            or props["Result"]!="exit-code" or props["ExecMainStatus"]!="1" or props["ControlGroup"]
            or note["intent"]["identity"]!=lease["identity"]
            or len(attempts)!=1 or attempts[0]["status"]!="failed"
            or "ptcg_lab/pb2_cold_recovery.py" not in (run/"remote-results/payload.log").read_text(encoding="utf-8")
            or "ControlledTrainingStop: Verified experiment stop request" not in (run/"remote-results/payload.log").read_text(encoding="utf-8")):
        raise ValueError("Terminal cold-reader stop is outside this exact recovery scope")
    params=(run_id,lease["unit"],lease["identity"],note["intent"]["manifest_sha256"],FILES,lease["lease_epoch"])
    code="RUN,UNIT,IDENTITY,MANIFEST,FILES,EPOCH="+repr(params)+"\n"+r'''
import base64,hashlib,json,os,signal,subprocess
from pathlib import Path
signal.alarm(35)
root=Path('/srv/storage4/project_user/ptcg-hybrid-v3')
job=root/'jobs'/RUN
for folder in (root,root/'jobs',job):
 if folder.resolve()!=folder or folder.stat().st_uid!=os.getuid() or os.getuid()!=1005:
  raise ValueError('Unexpected ownership or path')
def read(rel):
 p=job/rel
 if p.resolve()!=p or not p.is_file() or p.stat().st_uid!=os.getuid() or p.stat().st_size>4*2**20:
  raise ValueError('Out of scope evidence: '+rel)
 return p.read_bytes()
if json.loads(read('identity.json'))!=IDENTITY or hashlib.sha256(read('training-manifest.raw.json')).hexdigest()!=MANIFEST:
 raise ValueError('Exact original run identity changed')
props=dict(x.split('=',1) for x in subprocess.check_output(['systemctl','--user','show',UNIT,
 '--no-pager','-p','InvocationID,ActiveState,Result,ExecMainStatus,ControlGroup,MainPID'],text=True,timeout=8).splitlines())
if (props['InvocationID'],props['ActiveState'],props['Result'],props['ExecMainStatus'],props['ControlGroup'],props['MainPID']) != (
 IDENTITY['invocation_id'],'failed','exit-code','1','','0'):
 raise ValueError('Original terminal, empty cgroup proof changed')
if (job/'framework-v2-cold-recovery.json').exists():
 raise ValueError('Unexpected post-stop cold evidence')
index=json.loads(read('recovery-v2.json'))
if (index['run_id'],index['epoch'],len(index['points']))!=(RUN,EPOCH,2):
 raise ValueError('The original two recovery points were not retained')
data={}
for name in FILES:
 raw=read(name);data[name]={'sha256':hashlib.sha256(raw).hexdigest(),'b64':base64.b64encode(raw).decode()}
print(json.dumps({'properties':props,'files':data}))
'''
    reply=subprocess.run(approved_ssh_command(config),input=code,text=True,encoding="utf-8",
                         capture_output=True,timeout=45,check=True)
    result=json.loads(reply.stdout)
    files={}
    for name in FILES:
        raw=base64.b64decode(result["files"][name]["b64"],validate=True)
        if hashlib.sha256(raw).hexdigest()!=result["files"][name]["sha256"]:
            raise ValueError("Original terminal evidence failed full byte identity")
        path=run/"remote-results"/name
        if path.exists() and path.read_bytes()!=raw:
            raise ValueError("An original artifact cannot be replaced")
        if not path.exists():
            with path.open("xb") as f:
                f.write(raw)
        files[name]=ref(path)
    values={k:load(ROOT/files[k]["path"]) for k in ("metrics.json","progress.json","recovery-v2.json","manual-training-control.json","inflight.json")}
    metrics=values["metrics.json"]
    progress=values["progress.json"]
    newest=values["recovery-v2.json"]["points"][-1]
    if (metrics["complete"] or progress["stage"]!="checkpointed_for_control"
            or progress["partial_PPO_in_progress"] or not 32810<newest["cursor"]["trained_decisions"]<DM2_TARGET
            or not progress["unfinished_BO3_excluded"]
            or values["inflight.json"]["series_id"]!=progress["next_series_id"]
            or progress["next_series_id"]+1!=newest["cursor"]["next_series_id"]
            or progress["version"]!=newest["cursor"]["version"]
            or progress["recovery_generation"]!=newest["generation"]
            or values["manual-training-control.json"]!=note["remote"]["control"]):
        raise ValueError("The final original point does not match the acknowledged cooperative stop")
    receipt=run/"DM2_ORIGINAL_STORAGE_BOUNDARY_RECONCILIATION.json"
    if not receipt.exists():
        elapsed=time.monotonic()-began
        save(receipt,{"at":utcnow(),"source_run_id":run_id,"terminal":terminal_ref,
                      "read_only_remote_terminal":result["properties"],"original_attempts":ref(run/"attempts.json"),
                      "original_runtime_unchanged":config["framework_v3_manifest"],
                      "source_v2_index_sha256":files["recovery-v2.json"]["sha256"],
                      "exact_storage_control_request":ref(intent),"original_files":files,
                      "actual_worker_cold_restore_stopped_by_inherited_control":True,
                      "latest_original_complete_update_and_pending_only":True,
                      "unfinished_BO3_excluded":values["inflight.json"]["series_id"],
                      "next_GPU_restore_required_inline_before_any_optimizer":True,
                      "original_payload_failure":ref(run/"remote-results/payload.log"),
                      "CPU_seconds":elapsed,"GPU_seconds":0})
        state["budget_used"]["cpu_job_wall_hours"]+=elapsed/3600
        phase["storage_boundary_evidence"]=ref(receipt)
        publish(state,"DM2 read-only terminal recovery evidence returned; CPU full archive/semantic audit pending.")
    print(ref(receipt),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--run",required=True)
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        recover(p.parse_args().run)
