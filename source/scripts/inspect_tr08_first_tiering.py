"""Read-only full-byte proof for the terminal original TR08 forensic duplicates."""
import hashlib
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_ack import publication_path
from ptcg_lab.evidence_tiering import TR08_FIRST_ARCHIVE,owned_path,source_blocks
from ptcg_lab.local_cache_retirement import windows_security,identity
from ptcg_lab.local_forensic_retirement import delete_access

p=Path(__file__).resolve().parents[1];state=read_json(p/'research/autonomy/state.json')
if state.get('active_job'):raise RuntimeError('Collect active heavy job first')
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
validate_no_unreconciled_remote(p,{'remote_job':read_json(p/'runs/20261026T085757Z_tr08-actor-lr3e6-CPU-sampling_868ff0/remote-job.json')})
tokens=read_json(p/'research/autonomy/evidence-locations.json')['trusted_execution_tokens'];sid,owner=windows_security()
if hashlib.sha256(sid.encode()).hexdigest() not in tokens.values():raise ValueError('Unknown current OS identity')
source='20261026T085757Z_tr08-actor-lr3e6-CPU-sampling_868ff0';ar=p/'runs'/source/'online-archive';acks={}
for f in ar.rglob('acks/*.json'):
    a=read_json(f)
    if a.get('storage',{}).get('codec')=='gzip':acks[(a['object'],a['sha256'])]=a
archive=p/'runs'/TR08_FIRST_ARCHIVE;rows=[]
for receipt in read_json(archive/'file-receipts.json'):
    key=(receipt['path'],receipt['sha256'])
    if not receipt['path'].endswith('.pt') or key not in acks:continue
    path=owned_path(p,archive/'archive'/receipt['path'],tokens,owner)
    row={'target':path.relative_to(Path(publication_path(p))).as_posix(),
         'sha256':receipt['sha256'],'bytes':receipt['bytes'],'file_identity':identity(path),
         'owner_token_sha256':hashlib.sha256(owner(path).encode()).hexdigest(),
         'retained_source':{'kind':'durable_gzip_ACK','archive_root':ar.relative_to(p).as_posix(),'ACK':acks[key]}}
    if path.stat().st_size!=row['bytes'] or sha256(path)!=row['sha256']:raise ValueError('Original forensic copy changed')
    for _ in source_blocks(p,row,tokens,owner):pass
    delete_access(path);rows.append(row)
if len(rows)!=32 or sum(r['bytes'] for r in rows)!=320608724:raise ValueError('Exact readonly duplicate inventory changed')
proof={'at':utcnow(),'actual_full_recovery_audit':{'path':'runs/20261026T110518Z_tr08-cold-audit-schema-repair_8008b9/analysis.json','sha256':sha256(p/'runs/20261026T110518Z_tr08-cold-audit-schema-repair_8008b9/analysis.json')},'inspection_only':True,'any_file_removed':False,'trusted_execution_tokens':tokens,'rows':rows,
    'archive_evidence':{TR08_FIRST_ARCHIVE:{n:sha256(archive/n) for n in ['config.json','attempts.json','metrics.json','inventory.json','file-receipts.json']}},
    'exact_reconstructible_logical_bytes':sum(r['bytes'] for r in rows),'all_32_raw_and_encoded_and_reconstructed_full_hashes_verified':True}
out=p/'research/autonomy/engineering/TR08-first-forensic-replica-readonly-20261026.json';atomic_json(out,proof)
print({'files':len(rows),'duplicate_bytes':proof['exact_reconstructible_logical_bytes'],'any_file_removed':False,'proof':str(out)})
