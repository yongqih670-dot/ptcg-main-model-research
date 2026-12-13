"""Read-only full-byte proof for the newly closed TR07 forensic duplicates."""
import hashlib
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_ack import publication_path
from ptcg_lab.evidence_tiering import TR07_ARCHIVE,owned_path,source_blocks
from ptcg_lab.local_cache_retirement import windows_security,identity
from ptcg_lab.local_forensic_retirement import delete_access

p=Path(__file__).resolve().parents[1];state=read_json(p/'research/autonomy/state.json')
if state.get('active_job'):raise RuntimeError('Collect active heavy job first')
h=state['research_stage']['hypotheses']['TR07']
if h['status']!='invalid' or h.get('remaining_original_training_attempts')!=0:raise ValueError('TR07 must remain closed')
tokens=read_json(p/'research/autonomy/evidence-locations.json')['trusted_execution_tokens'];sid,owner=windows_security()
if hashlib.sha256(sid.encode()).hexdigest() not in tokens.values():raise ValueError('Unknown current OS identity')
source='20261025T235005Z_tr07-original-second-CPU-sampling_0611aa';ar=p/'runs'/source/'online-archive';acks={}
for f in ar.rglob('acks/*.json'):
    a=read_json(f)
    if a.get('storage',{}).get('codec')=='gzip':acks[(a['object'],a['sha256'])]=a
archive=p/'runs'/TR07_ARCHIVE;rows=[]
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
if len(rows)!=54 or sum(r['bytes'] for r in rows)!=523836800:raise ValueError('Exact readonly duplicate inventory changed')
proof={'at':utcnow(),'inspection_only':True,'any_file_removed':False,'trusted_execution_tokens':tokens,'rows':rows,
    'archive_evidence':{TR07_ARCHIVE:{n:sha256(archive/n) for n in ['config.json','attempts.json','metrics.json','inventory.json','file-receipts.json']}},
    'exact_reconstructible_logical_bytes':sum(r['bytes'] for r in rows),'all_54_raw_and_encoded_and_reconstructed_full_hashes_verified':True}
out=p/'research/autonomy/engineering/TR07-forensic-replica-readonly-20261026.json';atomic_json(out,proof)
print({'files':len(rows),'duplicate_bytes':proof['exact_reconstructible_logical_bytes'],'any_file_removed':False,'proof':str(out)})
