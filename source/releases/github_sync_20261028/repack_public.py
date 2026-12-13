from pathlib import Path
import tarfile,json,hashlib,shutil,time
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];REPO=HERE/'repository';POOL=HERE/'objects';DEST=HERE/'release-assets-v2';DEST.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  while b:=f.read(2**20):h.update(b)
 return h.hexdigest()
started=time.monotonic();objects=read(REPO/'manifests/data-objects.json');old=read(REPO/'manifests/release-assets.json')
save(HERE/'release-assets-original-1GiB.local.json',old)
current=read(ROOT/'research/autonomy/state.json')['budget_used']['new_workspace_artifacts_gib']
assert current+sum(r['storage_bytes'] for r in objects)/2**30+.2<99,'Publication repack forecast reaches warning reserve'
batch=[];size=0;parts=[];limit=128*2**20
def flush():
 global batch,size
 if not batch:return
 name=f'ptcg-data-part-{len(parts)+1:03d}.tar';p=DEST/name
 with tarfile.open(p,'w') as t:
  for r in batch:
   obj=POOL/r['object_name'];assert sha(obj)==r['storage_sha256']
   info=tarfile.TarInfo('objects/'+r['object_name']);info.size=r['storage_bytes'];info.mode=0o644;info.mtime=0
   with obj.open('rb') as f:t.addfile(info,f)
 assert p.stat().st_size<=limit
 parts.append({'name':name,'kind':'data_objects_tar','bytes':p.stat().st_size,'sha256':sha(p),'objects':len(batch)})
 save(HERE/'repack-progress.local.json',{'parts':len(parts),'objects':sum(x['objects'] for x in parts),'elapsed_seconds':time.monotonic()-started})
 batch=[];size=0
for r in sorted(objects,key=lambda r:r['object_name']):
 estimate=512+((r['storage_bytes']+511)//512)*512
 if size+estimate+10240>limit:flush()
 if shutil.disk_usage(HERE).free<25*2**30:raise RuntimeError('Free-space reserve')
 if time.monotonic()-started>1800:raise TimeoutError('Repack wall ceiling')
 batch.append(r);size+=estimate
flush();save(REPO/'manifests/release-assets.json',parts)
summary={'parts':len(parts),'bytes':sum(x['bytes'] for x in parts),'wall_seconds':time.monotonic()-started,'cpu_seconds':time.process_time(),'max_part_bytes':max(x['bytes'] for x in parts),'no_new_compression_or_original_changes':True}
save(HERE/'repack-summary.local.json',summary)
v=read(REPO/'manifests/verification-report.json');v.update(release_parts=len(parts),release_bytes=summary['bytes'],all_release_part_SHA256_verified=True,all_tar_members_encoded_SHA256_verified=False);save(REPO/'manifests/verification-report.json',v)
s=read(REPO/'manifests/sync-receipt.json');s.update(repository_created=True,repository_url='https://github.com/yongqih670-dot/ptcg-main-model-research',repository_id=1437219105,intended_visibility='public',private=False,visibility_authorization='用户明确指示：直接设置为公开仓库即可',status='public_repository_code_published_data_upload_pending',assets_ready=parts,blockers=[]);save(REPO/'manifests/sync-receipt.json',s)
for rel in ('README.md','docs/DATA.md','docs/THIRD_PARTY.md'):
 p=REPO/rel;text=p.read_text(encoding='utf-8')
 text=text.replace('一次私有研究交接快照','一次公开研究交接快照').replace('本私有研究快照','本研究快照').replace('仓库保持私有，未增加协作者','仓库已按用户明确要求公开，未添加协作者').replace('本地准备完成不等于已经同步 GitHub','框架、报告和完整数据索引已发布，数据附件状态以收据为准').replace('用户自己的私有研究仓库','用户明确要求公开的研究仓库').replace('在有权限访问私有仓库的 GitHub 账户下','公开仓库的下载命令').replace('单个附件控制在1GiB左右','单个附件控制在128MiB以内')
 p.write_text(text,encoding='utf-8')
print(json.dumps(summary,indent=2))
