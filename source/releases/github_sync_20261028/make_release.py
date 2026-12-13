"""Build <=1 GiB release parts from verified immutable objects, with receipts."""
from pathlib import Path
from collections import Counter
import tarfile, gzip, json, hashlib, shutil, time, ast, zipfile, re

HERE=Path(__file__).resolve().parent;REPO=HERE/'repository';POOL=HERE/'objects';ASSETS=HERE/'release-assets'
ASSETS.mkdir(exist_ok=True);START=time.monotonic()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while b:=f.read(2**20):h.update(b)
    return h.hexdigest()
summary=read(HERE/'pack-summary.local.json');rows=read(REPO/'manifests/data-files.json');objects=read(REPO/'manifests/data-objects.json')
hashes={r['raw_sha256'] for r in objects};seen=set();complete=0;linked=0;missing=[];incomplete=0
for r in rows:
    if r['category']!='BO3_record' or r['raw_sha256'] in seen:continue
    seen.add(r['raw_sha256'])
    try:
        with gzip.open(POOL/r['object_name'],'rt',encoding='utf-8') as f:d=json.load(f)
    except (ValueError,UnicodeError):continue
    if d.get('statuses')==['DONE','DONE']:
        complete+=1
        if d.get('trajectory_sha256'):
            if d['trajectory_sha256'] in hashes:linked+=1
            else:missing.append({'source_path':r['source_path'],'trajectory_sha256':d['trajectory_sha256']})
    else:incomplete+=1
save(REPO/'manifests/BO3-link-audit.json',{'unique_summary_payloads_examined':len(seen),'complete_BO3_summary_payloads':complete,'complete_summaries_with_present_trajectory_hash':linked,'missing_trajectory_references':missing,'other_or_incomplete_payloads':incomplete,'scope':'Content-level link check, not a count of unique scientific BO3 across inherited lineages.'})

# Existing teacher artifact is an explicitly historical companion. Inspect text
# entries and verify its original manifest before copying; never modify originals.
src=HERE.parents[1]/'output/teacher_handoff_20261028/PTCG_teacher_handoff_20261028'
historic=REPO/'docs/historical-20261028T105731Z';historic.mkdir(exist_ok=True)
m=read(src/'MANIFEST.json');allowed={r['path']:r for r in m['files']}
for name in ('PTCG_基础框架实验交接.html','PTCG_基础框架实验交接.pdf'):
    p=src/name
    if sha(p)!=allowed[name]['sha256']:raise ValueError('Historical handoff hash changed')
    shutil.copyfile(p,historic/name)
zip_src=src.parent/'PTCG_基础框架资料包_20261028.zip'
secret=re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----)')
with zipfile.ZipFile(zip_src) as z:
    for n in z.namelist():
        if n.endswith(('.json','.py','.txt','.html','.md','.ps1','.sh')) and secret.search(z.read(n)):
            raise ValueError('Historical ZIP credential pattern')
shutil.copyfile(zip_src,historic/zip_src.name)
save(historic/'snapshot-metadata.json',{'original_snapshot_created_at_utc':m['created_at_utc'],'historical_only':True,'current_status_is_repository_README':True,'files':[{'name':p.name,'bytes':p.stat().st_size,'sha256':sha(p)} for p in historic.iterdir() if p.is_file() and p.name!='snapshot-metadata.json']})

parts=[];batch=[];size=0;limit=1024**3
def flush():
    global batch,size
    if not batch:return
    name=f'ptcg-data-{len(parts)+1:03d}.tar';target=ASSETS/name
    # A new complete part replaces only this task's own unpublished artifact.
    with tarfile.open(target.with_suffix('.part'),'w') as tar:
        for r in batch:
            p=POOL/r['object_name']
            if p.stat().st_size!=r['storage_bytes'] or sha(p)!=r['storage_sha256']:raise ValueError('Object changed before release')
            info=tarfile.TarInfo('objects/'+r['object_name']);info.size=r['storage_bytes'];info.mode=0o644;info.mtime=0
            with p.open('rb') as f:tar.addfile(info,f)
    target.with_suffix('.part').replace(target)
    parts.append({'name':name,'kind':'data_objects_tar','bytes':target.stat().st_size,'sha256':sha(target),'objects':len(batch)})
    save(HERE/'release-progress.local.json',{'parts':len(parts),'objects':sum(p['objects'] for p in parts),'elapsed_seconds':time.monotonic()-START})
    batch=[];size=0
for r in sorted(objects,key=lambda r:r['object_name']):
    estimate=512+((r['storage_bytes']+511)//512)*512
    if size+estimate>limit:flush()
    if shutil.disk_usage(HERE).free<25*2**30:raise RuntimeError('Free-space reserve')
    if time.monotonic()-START>1800:raise TimeoutError('Release packaging ceiling')
    batch.append(r);size+=estimate
flush()
save(REPO/'manifests/release-assets.json',parts)
save(REPO/'manifests/sync-receipt.json',{'at_unix':time.time(),'target_owner':'yongqih670-dot','target_name':'ptcg-main-model-research','intended_visibility':'private','repository_created':False,'remote_commit':None,'remote_uploaded_objects':0,'remote_uploaded_bytes':0,'status':'prepared_locally_remote_blocked','blockers':['GitHub connector has no create_repository or release upload operation','Existing gh authentication was invalid; not retried','Chrome page control unavailable (debugger unattached); in-app navigation unavailable (constraints error)'],'cutoff':read(HERE/'inventory.local.json')['cutoff_unix'],'data':summary,'pending_data':read(REPO/'manifests/data-pending.json'),'assets_ready':parts,'no_collaborators_added':True,'final_holdout_contents_read':False,'live_training_code_state_policy_unchanged':True})
save(HERE/'release-build.local.json',{'parts':len(parts),'asset_bytes':sum(p['bytes'] for p in parts),'wall_seconds':time.monotonic()-START,'cpu_seconds':time.process_time(),'BO3_missing_trajectory_references':len(missing)})
print(json.dumps(read(HERE/'release-build.local.json'),indent=2))
