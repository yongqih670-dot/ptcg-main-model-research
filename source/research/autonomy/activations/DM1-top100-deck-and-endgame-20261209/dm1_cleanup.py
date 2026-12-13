"""Read-only scan for redundant, completely archived transport and staging copies."""
from collections import defaultdict
from pathlib import Path, PurePosixPath
import hashlib
import os
import re
import shutil
import stat
import time
import zipfile

from dm1_common import AUTONOMY, GIB, ROOT, STAGE, digest, load, ref, save

MIN_TRANSPORT_BYTES = 8*2**20
IGNORED = {"__pycache__", ".git"}
PROTECTED_CONTEXT = re.compile(r"(checkpoint|/recovery|/online-archive|/postflight|/(?:model|tail|manifest)-|"
                               r"frozen.inputs|/shards|/resume|/pending|/objects/|/bc/|/bundled.input)",re.I)
REFERENCE_BASENAME = re.compile(r"(?:spec|provenance|endpoint|recovery|resume|sealed|"
                               r"handoff|continuation|champion|commit-index|index_latest|"
                               r"(^|[_.-])latest|restore|^ack|activation|freeze|frozen|authority)",re.I)


def windows_path(path):
    slash = chr(92)
    return slash*2 + "?" + slash + str(path) if os.name=="nt" else str(path)


def pruned_files(root, excluded=()):
    todo = [root]
    while todo:
        folder = todo.pop()
        with os.scandir(windows_path(folder)) as entries:
            for e in entries:
                path = folder/e.name
                if e.is_symlink() or e.name in IGNORED or str(path) in excluded:
                    continue
                info = e.stat(follow_symlinks=False)
                if getattr(info,"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    continue
                if e.is_dir(follow_symlinks=False):
                    todo.append(path)
                elif e.is_file(follow_symlinks=False):
                    yield path,info.st_size


def bytes_readable(path):
    try:
        with open(windows_path(path),"rb") as stream:
            return stream.read().lower().replace(b"\\\\", b"/").replace(b"\\", b"/")
    except OSError:
        return b""


def relative(path):
    return Path(path).relative_to(ROOT).as_posix()


def item_sequence(blob):
    if isinstance(blob,list):
        for x in blob:
            yield from item_sequence(x)
    elif isinstance(blob,dict):
        yield blob
        for x in blob.values():
            if isinstance(x,(list,dict)):
                yield from item_sequence(x)


def matching_receipt(path, expected=None):
    """Use the downloader receipt or a literal path/hash-bearing archive receipt."""
    fast = path.parent/"ARTIFACT_DOWNLOAD.json"
    if path.name=="artifacts.zip" and fast.exists():
        value = load(fast)
        hash_value = value.get("sha256")
        if value.get("exit_code")==0 and value.get("bytes")==path.stat().st_size and hash_value and (
                expected is None or expected==hash_value):
            return fast,hash_value
    trail = [p for p in path.parent.glob("*.json") if re.search(
        r"RECEIPT|TRANSFER|RETURN|CLOSURE|TERMINAL|FINAL|DOWNLOAD|METRICS|SOURCE_MANIFEST",p.name,re.I)]
    rel = relative(path).lower()
    for p in trail:
        if p.stat().st_size>16*2**20:
            continue
        try:
            value = load(p)
        except ValueError:
            continue
        for row in item_sequence(value):
            n = row.get("path",row.get("archive_path"))
            sha = row.get("sha256",row.get("archive_sha256"))
            if (isinstance(n,str) and n.replace("\\","/").lower() in (rel,path.name.lower())
                    and isinstance(sha,str) and re.fullmatch("[0-9a-f]{64}",sha or "")
                    and (expected is None or expected==sha)):
                return p,sha
    return None


def closed_receipt(path):
    parents = list(path.parents)
    for parent in parents[:4]:
        if parent in (ROOT,ROOT/"runs",AUTONOMY/"activations"):
            return None
        terminal = parent/"remote-terminal.json"
        attempts = parent/"attempts.json"
        if terminal.exists():
            d = load(terminal)
            if (d.get("terminal") is True and d.get("properties",{}).get("ExecMainStatus")=="0"
                    and d.get("properties",{}).get("SubState") in ("exited","dead")):
                return terminal
        if attempts.exists():
            d = load(attempts)
            if (isinstance(d,list) and d and
                    ((d[-1].get("exit_code")==0 and d[-1].get("result")=="completed") or
                     (d[-1].get("status")=="complete" and not d[-1].get("error")))):
                return attempts
        for name in ("USER_STOP_ARCHIVE.json","FINAL_RESULT.json","RESULT.json","GOAL_COMPLETION.json","METRICS_INDEX.json"):
            other = parent/name
            if not other.exists() or other.stat().st_size>64*2**20:
                continue
            d = load(other)
            if (d.get("status") in ("complete","completed","accepted","archived","user_stopped_partial_archive")
                    or d.get("complete") is True or d.get("all_normal_slots_complete") is True):
                return other
    return None


def match_members(path, planned_removals):
    count, total, checks = 0,0,hashlib.sha256()
    with zipfile.ZipFile(path) as z:
        seen = set()
        for info in z.infolist():
            if info.is_dir():
                continue
            member = PurePosixPath(info.filename.replace("\\","/"))
            if member.is_absolute() or ".." in member.parts or ":" in info.filename or member in seen:
                return None,f"unsafe or repeated member {member}"
            seen.add(member)
            matched = None
            for base in (ROOT,path.parent,path.parent/"originals",path.with_suffix("")):
                dest = base.joinpath(*member.parts)
                if not dest.is_file() or dest.stat().st_size!=info.file_size:
                    continue
                real = dest.resolve()
                if (real!=dest or not real.is_relative_to(ROOT) or real==path or real in planned_removals):
                    continue
                matched = dest
                break
            if matched is None:
                return None,f"no separate canonical local member: {member}"
            with z.open(info) as f:
                member_sha = hashlib.file_digest(f,"sha256").hexdigest()
            if digest(matched)!=member_sha:
                return None,f"canonical member bytes differ: {member}"
            checks.update(f"{relative(matched)}\0{member_sha}\0{info.file_size}\n".encode())
            total += info.file_size
            count += 1
    if not count:
        return None,"no nonempty member list"
    return {"verified_data_members":count,"canonical_member_bytes":total,
            "canonical_member_paths_sizes_and_SHA256_digest":checks.hexdigest()},None


def nts_allocated(path, size):
    """NTFS allocated size with hard links removed from the expected physical estimate."""
    if path.stat().st_nlink!=1:
        return 0
    if os.name!="nt":
        return getattr(path.stat(),"st_blocks",(size+511)//512)*512
    import ctypes
    from ctypes import wintypes
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.GetCompressedFileSizeW.argtypes=[wintypes.LPCWSTR,ctypes.POINTER(wintypes.DWORD)]
    k.GetCompressedFileSizeW.restype=wintypes.DWORD
    high=wintypes.DWORD()
    ctypes.set_last_error(0)
    low=k.GetCompressedFileSizeW(str(path),ctypes.byref(high))
    if low==0xFFFFFFFF and ctypes.get_last_error():
        raise ctypes.WinError(ctypes.get_last_error())
    return (high.value<<32)|low


def archived_source_members(path, receipt, terminal, directory_holds):
    """Verify each expanded replay against a retained sealed source archive member."""
    attestation, expected = receipt
    if digest(path)!=expected:
        return [],"Closed source archive differs from its independent recorded hash"
    rows = []
    archive_ref = {"path":relative(path),"sha256":expected}
    proof, closed = ref(attestation),ref(terminal)
    with zipfile.ZipFile(path) as zip_file:
        seen = set()
        for info in zip_file.infolist():
            match = re.fullmatch(r"runs/[^/]+/(source|remaining)/episode-\d+\.json\.gz", info.filename)
            if not match or info.filename in seen:
                return [],"Archive layout is not an exact independent replay roster"
            seen.add(info.filename)
            p = ROOT / info.filename
            if path in p.parents or directory_holds.get(p.parent):
                continue
            if not p.is_file() or p.resolve()!=p or p.stat().st_size!=info.file_size:
                continue
            with zip_file.open(info) as f:
                bound = hashlib.file_digest(f,"sha256").hexdigest()
            if digest(p)!=bound:
                return [],f"Expanded replay bytes disagree with the accepted archive: {info.filename}"
            rows.append({"path":info.filename,"logical_bytes":info.file_size,
                         "estimated_physical_bytes":nts_allocated(p,info.file_size),
                         "expanded_sha256":bound,"retained_archive":archive_ref,"archive_member":info.filename,
                         "archive_receipt":proof,"closed_receipt":closed,
                         "current_endpoint_or_recovery_references_found":0})
    return rows,None


def main():
    started = time.monotonic()
    stats = {}
    transports = {}
    references = {AUTONOMY/n for n in ("state.json","latest-continuation.json","CURRENT_VOLUME.json",
                                        "CURRENT_GOAL.md","evidence-locations.json","release-evidence-status.json")}
    for collection in (ROOT/"runs",AUTONOMY/"activations"):
        counts = defaultdict(lambda: {"files":0,"bytes":0})
        for path,size in pruned_files(collection,(str(STAGE),)):
            branch = path.relative_to(collection).parts[0]
            c = counts[branch]
            c["files"] += 1
            c["bytes"] += size
            if REFERENCE_BASENAME.search(path.name) and path.suffix.lower() in (".json",".md"):
                references.add(path)
            if size>=MIN_TRANSPORT_BYTES and path.suffix.lower()==".zip":
                transports[path] = size
        stats[relative(collection)] = {"file_count":sum(x["files"] for x in counts.values()),
                                        "logical_bytes":sum(x["bytes"] for x in counts.values()),
                                        "directories_by_logical_bytes":[{"name":k,**v} for k,v in
                                            sorted(counts.items(),key=lambda item:-item[1]["bytes"])]}
        print({"scanned":relative(collection),"files":stats[relative(collection)]["file_count"]},flush=True)
    for collection in (ROOT/"agents",ROOT/"releases",ROOT/"exports",AUTONOMY/"continuations",AUTONOMY/"handoffs"):
        for path,_ in pruned_files(collection):
            if path.suffix.lower() in (".json",".md") and REFERENCE_BASENAME.search(path.name):
                references.add(path)

    examined, excluded, possible, source_archives = 0, [], {}, {}
    for path,size in sorted(transports.items(),key=lambda item:-item[1]):
        examined += 1
        rel = relative(path)
        if PROTECTED_CONTEXT.search("/"+rel):
            excluded.append({"path":rel,"bytes":size,"why":"Recovery/model/input or checkpoint namespace retained"})
            continue
        receipt = matching_receipt(path)
        terminal = closed_receipt(path)
        if not receipt or not terminal:
            excluded.append({"path":rel,"bytes":size,"why":"No independent full archive-hash and terminal evidence together"})
            continue
        if path.name=="COMPLETE_SOURCE_REPLAYS.zip":
            source_archives[path] = (receipt,terminal)
            continue
        possible[path] = {"path":rel,"bytes":size,"receipt":receipt,"terminal":terminal}
    retained_ref_hits = defaultdict(list)
    direct_scope = {AUTONOMY/n for n in ("state.json","latest-continuation.json","CURRENT_VOLUME.json")}
    source_dirs = set()
    for path in source_archives:
        with zipfile.ZipFile(path) as z:
            source_dirs.update((ROOT/PurePosixPath(n).parent) for n in z.namelist()
                               if re.fullmatch(r"runs/[^/]+/(source|remaining)/episode-\d+\.json\.gz",n))
    directory_holds = defaultdict(list)
    for doc in sorted(references):
        raw = bytes_readable(doc)
        if not raw:
            continue
        if doc in direct_scope or doc.is_relative_to(ROOT/"agents") or re.search(
                r"checkpoint|recovery|resume|handoff|restore|endpoint",doc.name,re.I):
            for d in source_dirs:
                if (relative(d).lower()+"/").encode() in raw:
                    directory_holds[d].append(relative(doc))
        for p,item in possible.items():
            # A closed archive receipt may attest the copy itself. References
            # in present continuation roots or independent endpoint/recovery
            # contracts, including hash-only bindings, are treated as holds.
            if doc==item["receipt"][0] or doc==item["terminal"]:
                continue
            filename = item["path"].lower().encode()
            recorded_hash = item["receipt"][1].encode()
            scope = doc in direct_scope or doc.is_relative_to(ROOT/"agents") or (
                REFERENCE_BASENAME.search(doc.name) and doc.parent!=p.parent)
            if scope and (filename in raw or recorded_hash in raw):
                retained_ref_hits[p].append(relative(doc))
    directories = defaultdict(list)
    seen_expanded = set()
    for path,(receipt,terminal) in sorted(source_archives.items()):
        rows,reason = archived_source_members(path,receipt,terminal,directory_holds)
        if reason:
            excluded.append({"path":relative(path),"bytes":transports[path],"why":reason})
            continue
        for row in rows:
            if row["path"] not in seen_expanded:
                seen_expanded.add(row["path"])
                directories[(ROOT/row["path"]).parent].append(row)
    for path,item in possible.items():
        rel,size = item["path"],item["bytes"]
        receipt, registered = item["receipt"]
        if retained_ref_hits[path]:
            excluded.append({"path":rel,"bytes":size,"why":"Explicit present endpoint / recovery / continuation reference or hash",
                             "references":retained_ref_hits[path]})
            continue
        if digest(path)!=registered:
            excluded.append({"path":rel,"bytes":size,"why":"Original container SHA-256 fails its download/closure receipt"})
            continue
        try:
            members,reason = match_members(path,possible)
        except (OSError,ValueError,zipfile.BadZipFile,RuntimeError) as exc:
            members,reason = None,str(exc)
        if not members:
            excluded.append({"path":rel,"bytes":size,"why":reason})
            continue
        directories[path.parent].append({"path":rel,"logical_bytes":size,"estimated_physical_bytes":nts_allocated(path,size),
                                        "container_sha256":registered,"archive_receipt":ref(receipt),
                                        "closed_receipt":ref(item["terminal"]),"canonical_member_validation":members,
                                        "current_endpoint_or_recovery_references_found":0})
    listed = [{"directory":relative(folder),"files":items,
              "estimated_physical_bytes":sum(f["estimated_physical_bytes"] for f in items),
              "logical_bytes":sum(f["logical_bytes"] for f in items)}
              for folder,items in directories.items()]
    listed.sort(key=lambda node:(-node["estimated_physical_bytes"],node["directory"]))
    total = sum(n["estimated_physical_bytes"] for n in listed)
    save(STAGE/"CLEANUP_CANDIDATES.json", {
        "read_only":True,"deleted_paths":0,"deletion_unit":"Only the listed copies within each directory; retain the directory and all other files.",
        "roots":stats,"reference_receipts_scanned":len(references),
        "strategy":"Sealed expanded replay copies and >=8 MiB transports. Independent terminal and full container-hash receipts required. Full byte SHA-256 compared to the retained archive member or canonical extracted file. Present continuation and endpoint/recovery binding hits excluded. Unique originals, training data, recovery payloads and ambiguous folders held.",
        "archive_copies_examined":examined,"directories_descending":listed,
        "total_releasable_logical_bytes":sum(n["logical_bytes"] for n in listed),
        "estimated_total_releasable_physical_bytes":total,"estimated_total_releasable_GiB":total/GIB,
        "held_transport_candidates":sorted(excluded,key=lambda x:-x["bytes"]),
        "held_expanded_directories":[{"directory":relative(d),"recovery_or_endpoint_reference_evidence":proof}
                                     for d,proof in sorted(directory_holds.items()) if proof],
        "currently_free_GiB":shutil.disk_usage(ROOT).free/GIB,"elapsed_seconds":time.monotonic()-started,
    })


if __name__ == "__main__":
    main()
