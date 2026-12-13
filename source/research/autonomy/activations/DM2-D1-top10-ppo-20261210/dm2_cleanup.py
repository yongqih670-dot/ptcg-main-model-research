"""Revalidate DM1's exact file allowlist, then unlink only verified redundant bytes."""
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
import hashlib
import os
import shutil
import stat
import time
import zipfile

from dm2_common import AUTONOMY, GIB, KEY, PARENT, PARENT_RUN, ROOT, STAGE
from dm2_common import digest, exclusive, idle, load, publish, ref, safe, save, utcnow, verify


def landmark(path):
    x=path.lstat()
    if not stat.S_ISREG(x.st_mode) or getattr(x,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Candidate or retained object is not an ordinary local file")
    return x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns,x.st_nlink


def clean_target(rel):
    path=safe(rel)
    parts=[p.casefold() for p in path.relative_to(ROOT).parts]
    if (parts[0]!="runs" and parts[:3]!=["research","autonomy","activations"]) or (
            PARENT_RUN.casefold() in parts or "official-packages" in parts or
            path.is_relative_to(PARENT) or path.is_relative_to(STAGE)):
        raise ValueError(f"Protected or unregistered deletion scope: {rel}")
    return path


def bound(path, sha, size=None):
    before=landmark(path)
    if (size is not None and before[2]!=size) or digest(path)!=sha or landmark(path)!=before:
        raise ValueError("SHA-256, size, or file identity mismatch")
    return before


def entry_path(member, roots, removed):
    logical=PurePosixPath(member.replace(chr(92),"/"))
    if logical.is_absolute() or ".." in logical.parts or ":" in member:
        raise ValueError("A recorded archive member has an unsafe path")
    for root in roots:
        dest=root.joinpath(*logical.parts)
        if dest not in removed and dest.is_relative_to(ROOT) and dest.is_file() and dest.resolve()==dest:
            yield dest


def verify_transport(record, target, removed):
    ids={}
    n,total=0,0
    row_hash=hashlib.sha256()
    with zipfile.ZipFile(target) as original:
        seen=set()
        for item in original.infolist():
            if item.is_dir(): continue
            if item.filename in seen:
                raise ValueError("Ambiguous retained ZIP member")
            seen.add(item.filename)
            options=entry_path(item.filename,(ROOT,target.parent,target.parent/"originals",target.with_suffix("")),removed)
            chosen=next((p for p in options if p!=target and p.stat().st_size==item.file_size),None)
            if chosen is None:
                raise ValueError(f"No independently retained ZIP member {item.filename}")
            with original.open(item) as f:
                sha=hashlib.file_digest(f,"sha256").hexdigest()
            ids[chosen]=bound(chosen,sha,item.file_size)
            row_hash.update(f"{chosen.relative_to(ROOT).as_posix()}\0{sha}\0{item.file_size}\n".encode())
            n+=1
            total+=item.file_size
    result={"verified_data_members":n,"canonical_member_bytes":total,
            "canonical_member_paths_sizes_and_SHA256_digest":row_hash.hexdigest()}
    if result!=record["canonical_member_validation"]:
        raise ValueError("Current canonical originals disagree with the DM1 member map")
    return ids


def normalized(blob):
    return blob.lower().replace(bytes([92,92]),b"/").replace(bytes([92]),b"/")


def perform(state):
    started=time.monotonic()
    finish=started+1800
    phase=state["forward_phases"][KEY]
    manifest=verify(phase["cleanup_manifest"])
    obj=load(manifest)
    records={clean_target(x["path"]):x for group in obj["directories_descending"] for x in group["files"]}
    if len(records)!=sum(len(x["files"]) for x in obj["directories_descending"]):
        raise ValueError("Duplicate deletion references in DM1")
    protect_docs=(AUTONOMY/"state.json",AUTONOMY/"latest-continuation.json",PARENT/"config.json",
                  PARENT/"remote-results/recovery-v2.json",PARENT/"SCIENTIFIC_PPO_STATE_SEALED.json")
    roots=tuple((ref(p),normalized(p.read_bytes())) for p in protect_docs)
    base=shutil.disk_usage(ROOT).free
    if base<20*GIB:
        raise OSError("Protected physical free space was breached")
    checked_proofs=set()
    survivor_ids={}
    retained=defaultdict(list)
    transports=[]
    approved=[]
    held=[]
    planned_set=set(records)
    receipt=STAGE/"CLEANUP_EXECUTED_RECEIPT.json"
    plan=STAGE/"CLEANUP_REVALIDATED_PLAN.json"
    journal=STAGE/"CLEANUP_UNLINK_JOURNAL.jsonl"
    if any(p.exists() for p in (receipt,plan,journal)):
        raise RuntimeError("An existing DM2 unlink transaction needs exact reconciliation")
    for target, r in records.items():
        if r.get("current_endpoint_or_recovery_references_found")!=0:
            raise ValueError("DM1 did not admit the candidate's reference check")
        if "retained_archive" in r:
            retained[(r["retained_archive"]["path"],r["retained_archive"]["sha256"])].append((target,r))
        else:
            transports.append((target,r))

    def check_record(path,r):
        if time.monotonic()>=finish-30:
            raise TimeoutError("Remaining cleanup ticket cannot admit another byte-verification step")
        h=r.get("expanded_sha256",r.get("container_sha256"))
        needle=r["path"].lower().encode()
        hits=[source["path"] for source,raw in roots if needle in raw or h.encode() in raw]
        if hits:
            raise ValueError(f"Blocked by current parent/controller references {hits}")
        for k in ("archive_receipt","closed_receipt"):
            proof=r[k]
            identity=(proof["path"],proof["sha256"])
            if identity not in checked_proofs:
                verify(proof)
                checked_proofs.add(identity)
        return h,bound(path,h,r["logical_bytes"])

    for (archive_rel,archive_sha), rows in sorted(retained.items()):
        archive=safe(archive_rel)
        try:
            if archive in planned_set:
                raise ValueError("Member's canonical archive is itself scheduled for deletion")
            archive_id=survivor_ids.setdefault(archive,bound(archive,archive_sha))
            with zipfile.ZipFile(archive) as z:
                for target,r in rows:
                    try:
                        sha,identity=check_record(target,r)
                        member=r["archive_member"]
                        if member!=r["path"] or z.getinfo(member).file_size!=r["logical_bytes"]:
                            raise ValueError("Member identity differs from the registered replay copy")
                        with z.open(member) as data:
                            if hashlib.file_digest(data,"sha256").hexdigest()!=sha:
                                raise ValueError("Preserved ZIP member SHA-256 differs")
                        approved.append((target,r,sha,identity,{archive:archive_id}))
                    except (OSError,ValueError,KeyError,zipfile.BadZipFile) as exc:
                        held.append({"path":r["path"],"reason":str(exc)})
        except (OSError,ValueError,zipfile.BadZipFile) as exc:
            held.extend({"path":r["path"],"reason":str(exc)} for _,r in rows)
    for target,r in transports:
        try:
            sha,identity=check_record(target,r)
            keep=verify_transport(r,target,planned_set)
            approved.append((target,r,sha,identity,keep))
        except (OSError,ValueError,KeyError,zipfile.BadZipFile) as exc:
            held.append({"path":r["path"],"reason":str(exc)})
    save(plan,{"at":utcnow(),"DM1_manifest":phase["cleanup_manifest"],"previous_reference_documents":[r for r,_ in roots],
               "file_count_revalidated":len(approved),"held":held,"expected_physical_bytes":sum(x[1]["estimated_physical_bytes"] for x in approved),
               "files":[{"path":r["path"],"sha256":h,"identity":list(identity),
                         "survivor_count":len(keep),"retained_archive":r.get("retained_archive"),
                         "member_evidence":r.get("canonical_member_validation")}
                        for _,r,h,identity,keep in approved]})
    print({"revalidated":len(approved),"held":len(held),"before_free_GiB":base/GIB},flush=True)
    deleted=[]
    with journal.open("xb") as f:
        for target,r,h,identity,keep in approved:
            try:
                if time.monotonic()>=finish or shutil.disk_usage(ROOT).free<20*GIB:
                    raise TimeoutError("Cleanup reached its hard deadline or protected physical reserve")
                if landmark(target)!=identity or any(landmark(p)!=s for p,s in keep.items()):
                    raise ValueError("A candidate or survivor changed after revalidation")
                target.unlink()
            except (OSError,ValueError) as exc:
                held.append({"path":r["path"],"reason":str(exc)})
                continue
            row={"path":r["path"],"sha256_before_unlink":h,"logical_bytes":r["logical_bytes"],
                 "verified_physical_bytes":r["estimated_physical_bytes"],"at":utcnow()}
            deleted.append(row)
            import json
            f.write((json.dumps(row,separators=(",",":"))+"\n").encode())
            if len(deleted)%64==0:
                f.flush()
                os.fsync(f.fileno())
        f.flush()
        os.fsync(f.fileno())
    free=shutil.disk_usage(ROOT).free
    seconds=time.monotonic()-started
    save(receipt,{"at":utcnow(),"plan":ref(plan),"journal":ref(journal),"DM1_manifest":phase["cleanup_manifest"],
                  "deleted_file_count":len(deleted),"held_files":held,"verified_proof_count":len(checked_proofs),
                  "deleted_logical_bytes":sum(r["logical_bytes"] for r in deleted),
                  "deleted_verified_allocated_bytes":sum(r["verified_physical_bytes"] for r in deleted),
                  "physical_free_bytes_before":base,"physical_free_bytes_after":free,
                  "physical_free_delta_bytes_including_local_activity":free-base,
                  "CPU_wall_seconds":seconds,"GPU_wall_seconds":0,"protected_workspace_roots_excluded":True})
    phase["cleanup_receipt"]=ref(receipt)
    state["budget_used"]["cpu_job_wall_hours"]+=seconds/3600
    phase["status"]="preflight"
    publish(state,"Cleanup sealed. Continue with parent full-state and exact D1 remotely bound preparation.")
    print({"deleted":len(deleted),"held":len(held),"GiB_free_delta":(free-base)/GIB,"receipt":ref(receipt)},flush=True)


if __name__=="__main__":
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        perform(idle())
