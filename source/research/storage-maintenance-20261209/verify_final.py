import json,os,shutil,time,zipfile
from pathlib import Path
from maintain import ROOT,HERE,path,digest,allocated,save,GIB,guard
from materialize import materialize

guard()
plan=json.loads((HERE/'PLAN.json').read_text(encoding='utf8'))
receipts=[]; by_kind={}; seen={}; count=0; backups=[]; unique_canon={}
for batch in plan['batches']:
    r=json.loads((HERE/f'batch-{batch["id"]:04d}.json').read_text(encoding='utf8'))
    if r['status']!='complete':raise RuntimeError('incomplete batch')
    receipts.append(r)
    for x in r['items']:
        p=path(x['path']);s=p.stat(); key=(s.st_dev,s.st_ino)
        if key not in seen:seen[key]=digest(p)
        if seen[key]!=x['sha256'] or s.st_size!=x['size']:raise RuntimeError('final readback failed '+x['path'])
        if path(x['backup']).exists():backups.append(x['backup'])
        if r['kind']=='dedup':
            c=path(x['canonical'])
            if not os.path.samefile(p,c) or not getattr(s,'st_file_attributes',0)&1:raise RuntimeError('bad readonly hardlink')
            unique_canon[x['canonical']]=allocated(c)
        else:
            if not getattr(s,'st_file_attributes',0)&0x800:raise RuntimeError('not NTFS compressed')
        count+=1
    by_kind.setdefault(r['kind'],{'files':0,'batches':0,'original_allocated_bytes':0,'retained_allocated_bytes':0})
    k=by_kind[r['kind']];k['files']+=len(r['items']);k['batches']+=1;k['original_allocated_bytes']+=sum(x['allocated'] for x in r['items'])
    if r['kind']=='compress':k['retained_allocated_bytes']+=sum(allocated(path(x['path'])) for x in r['items'])
if backups:raise RuntimeError('leftover original backups')
protected=[]
if (HERE/'PROTECTED_EXCLUSIONS.json').exists():
    protected=json.loads((HERE/'PROTECTED_EXCLUSIONS.json').read_text(encoding='utf8'))['items']
    for x in protected:
        p=path(x['path'])
        if p.stat().st_ino!=x['file_id'] or digest(p)!=x['sha256']:raise RuntimeError('protected original changed')
by_kind['dedup']['retained_allocated_bytes']=sum(unique_canon.values())
for k in by_kind.values():k['saved_allocated_bytes']=k['original_allocated_bytes']-k['retained_allocated_bytes']
# Exercise delivered recovery tool and validate PyTorch ZIP container CRCs, no pickle execution.
drills=[]
for kind in ['dedup','compress']:
    item=next(x for r in receipts if r['kind']==kind for x in r['items'] if x['path'].endswith('.pt'))
    dest=f'research/storage-maintenance-20261209/recovery-drill/{kind}.pt'
    result=materialize(item['path'],dest)
    p=path(dest)
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            if z.testzip() is not None:raise RuntimeError('restored PyTorch ZIP corrupt')
            result['zip_crc_valid']=True;result['zip_members']=len(z.infolist())
    drills.append(result)
    # Only freshly created drill output is released, originals untouched.
    os.chmod(p,0o666);p.unlink()
summary={'verified_unix':time.time(),'completed_batches':len(receipts),'files_verified':count,'unique_file_ids_hashed':len(seen),'leftover_original_backups':backups,'by_kind':by_kind,'canonical_objects':len(unique_canon),'recovery_drills':drills,'disk_before':plan['disk_before'],'disk_after':shutil.disk_usage(ROOT)._asdict(),'observed_free_increase_bytes':shutil.disk_usage(ROOT).free-plan['disk_before']['free'],'all_original_paths_and_content_hashes_preserved':True,'scope':'Historical source deduplication and NTFS rollout compression only; no scientific checkpoints, agents, metadata, remote data or experiment state modified.'}
summary['protected_files_unchanged']=len(protected)
summary['protected_bytes']=sum(x['size'] for x in protected)
save(HERE/'FINAL_VERIFICATION.json',summary)
print(json.dumps(summary,indent=2),flush=True)
