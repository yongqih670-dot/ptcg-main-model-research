"""Finite one-time public snapshot upload, bounded parallel network I/O only."""
from pathlib import Path

if Path(__file__).with_name('FULL_DATA_UPLOAD_CANCELLED.json').exists():
    raise SystemExit('Full dataset/recovery upload cancelled by user; retries disabled.')
from concurrent.futures import ThreadPoolExecutor, as_completed
import subprocess,json,time,hashlib,threading,tarfile,gzip,datetime

HERE=Path(__file__).resolve().parent;REPO=HERE/'repository';DATA=HERE/'release-assets-v2'
NAME='yongqih670-dot/ptcg-main-model-research';REPO_ID=1437219105;RELEASE_ID=426803614;TAG='snapshot-20261028'
PLAN=json.loads((HERE/'public-publication-plan.json').read_text(encoding='utf-8'))
COMMIT=PLAN['source_commit'];START=time.time();DEADLINE=START+24*3600;LOCK=threading.RLock()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.new')
 tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(p)
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  while b:=f.read(2**20):h.update(b)
 return h.hexdigest()
def gh(args,timeout=120,check=True,stdout=None):
 if time.time()>=DEADLINE:raise TimeoutError('One-time publication safety window exhausted')
 p=subprocess.run(['gh',*args],cwd=HERE,stdout=stdout or subprocess.PIPE,stderr=subprocess.PIPE,text=stdout is None,encoding='utf-8' if stdout is None else None,errors='replace' if stdout is None else None,timeout=min(timeout,max(1,DEADLINE-time.time())))
 if check and p.returncode:raise RuntimeError('GitHub command failed: '+str(p.stderr)[:1000])
 return p
def api(path):
 for i in range(3):
  p=gh(['api',path],check=False)
  if not p.returncode:return json.loads(p.stdout)
  if i==2:raise RuntimeError('GitHub read failed: '+p.stderr[:1000])
  time.sleep(2)
def git(*args):
 p=subprocess.run(['git','-c','safe.directory='+REPO.as_posix(),*args],cwd=REPO,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace',timeout=180)
 if p.returncode:raise RuntimeError(p.stderr[:1200])
 return p.stdout.strip()
meta=api('repos/'+NAME)
assert meta['id']==REPO_ID and meta['owner']['login']=='yongqih670-dot' and not meta['private']
assert api('repos/'+NAME+'/git/ref/heads/main')['object']['sha']==COMMIT
release=api('repos/'+NAME+'/releases/'+str(RELEASE_ID))
assert release['tag_name']==TAG and release['target_commitish']==COMMIT
assets=read(REPO/'manifests/release-assets.json')
assert len(assets)<=1000 and max(r['bytes'] for r in assets)<=128*2**20
existing={a['name']:a for a in release['assets']}
PROGRESS={'started_unix':START,'repository_id':REPO_ID,'repository':NAME,'visibility':'public','source_commit':COMMIT,'release_id':RELEASE_ID,'tag':TAG,'status':'uploading','maximum_concurrent_network_uploads':8,'maximum_single_upload_seconds':10800,'fixed_publication_deadline_unix':DEADLINE,'assets':{}}
def status(name,**kw):
 with LOCK:
  PROGRESS['assets'].setdefault(name,{}).update(kw)
  PROGRESS['verified_uploaded_bytes']=sum(v.get('bytes',0) for v in PROGRESS['assets'].values() if v.get('status')=='verified')
  PROGRESS['verified_assets']=sum(v.get('status')=='verified' for v in PROGRESS['assets'].values())
  save(HERE/'public-upload-progress.local.json',PROGRESS)
def validate(a,row):
 return a and a.get('state')=='uploaded' and a.get('size')==row['bytes'] and a.get('digest')=='sha256:'+row['sha256']
def upload(row):
 name=row['name'];a=existing.get(name);started=time.time()
 if a and not validate(a,row):raise ValueError('Existing different/incomplete asset preserved: '+name)
 if not a:
  path=DATA/name;assert path.stat().st_size==row['bytes'] and digest(path)==row['sha256']
  for attempt in range(1,3):
   status(name,status='uploading',attempt=attempt,started_unix=started,bytes=row['bytes'])
   try:p=gh(['release','upload',TAG,str(path),'--repo',NAME],timeout=10800,check=False)
   except subprocess.TimeoutExpired:p=None
   current=api('repos/'+NAME+'/releases/'+str(RELEASE_ID))
   a=next((v for v in current['assets'] if v['name']==name),None)
   if validate(a,row):break
   if a:raise ValueError('Incomplete remote asset retained for explicit identity-checked repair: '+name)
   if attempt==2:raise RuntimeError('Upload did not commit after two bounded attempts: '+name)
   status(name,status='retry_pending',last_error=(p.stderr[:500] if p else 'per-file timeout'))
   time.sleep(2)
 if not validate(a,row):raise ValueError('Asset identity/hash mismatch: '+name)
 status(name,status='verified',id=a['id'],bytes=a['size'],sha256=row['sha256'],digest=a['digest'],url=a['browser_download_url'],completed_unix=time.time(),wall_seconds=time.time()-started)
 print(json.dumps({'verified':name,'bytes':row['bytes']}),flush=True)
 return a
errors=[]
with ThreadPoolExecutor(max_workers=8,thread_name_prefix='release_upload') as pool:
 futures={pool.submit(upload,r):r for r in assets}
 for future in as_completed(futures):
  row=futures[future]
  try:future.result()
  except Exception as e:
   errors.append({'name':row['name'],'error':str(e)[:1000]});status(row['name'],status='failed',error=str(e)[:1000])
if errors:
 PROGRESS.update(status='partial_upload_needs_attention',errors=errors,ended_unix=time.time());save(HERE/'public-upload-progress.local.json',PROGRESS);raise SystemExit(2)

# Download one complete, preselected smallest part and verify its full hash plus
# up to three reconstructed raw members. All remote assets have full digests.
sample=min(assets,key=lambda r:r['bytes']);folder=HERE/'download-verification';folder.mkdir(exist_ok=True);target=folder/sample['name']
PROGRESS.update(status='download_verification',download_sample=sample['name']);save(HERE/'public-upload-progress.local.json',PROGRESS)
if not target.exists() or target.stat().st_size!=sample['bytes'] or digest(target)!=sample['sha256']:
 gh(['release','download',TAG,'--repo',NAME,'--pattern',sample['name'],'--dir',str(folder),'--clobber'],timeout=10800)
assert target.stat().st_size==sample['bytes'] and digest(target)==sample['sha256']
objects={r['object_name']:r for r in read(REPO/'manifests/data-objects.json')};checked=[]
with tarfile.open(target,'r') as tar:
 members=tar.getmembers();selected=sorted(members,key=lambda m:m.size,reverse=True)[:3]
 for m in selected:
  assert m.isfile() and m.name.startswith('objects/')
  key=m.name[len('objects/'):];r=objects[key];h=hashlib.sha256();n=0
  with gzip.GzipFile(fileobj=tar.extractfile(m),mode='rb') as f:
   while b:=f.read(2**20):h.update(b);n+=len(b)
  assert h.hexdigest()==r['raw_sha256'] and n==r['raw_bytes']
  checked.append({'object':key,'raw_sha256':h.hexdigest(),'raw_bytes':n})
sample_proof={'asset':sample,'downloaded_full_SHA256_verified':True,'raw_members_verified':checked}
save(HERE/'remote-download-verification.local.json',sample_proof)
current=api('repos/'+NAME+'/releases/'+str(RELEASE_ID));byname={a['name']:a for a in current['assets']}
assert len(byname)==len(assets) and all(validate(byname.get(r['name']),r) for r in assets)
gh(['release','edit',TAG,'--repo',NAME,'--draft=false','--notes-file',str(HERE/'public-release-notes.local.md')])
current=api('repos/'+NAME+'/releases/'+str(RELEASE_ID));assert not current['draft']
receipt=read(REPO/'manifests/sync-receipt.json')
receipt.update(status='complete_for_declared_cutoff',repository_created=True,private=False,intended_visibility='public',repository_id=REPO_ID,repository_url='https://github.com/'+NAME,source_commit=COMMIT,release_id=RELEASE_ID,release_tag=TAG,release_url='https://github.com/'+NAME+'/releases/tag/'+TAG,remote_uploaded_objects=len(objects),remote_uploaded_bytes=sum(r['bytes'] for r in assets),remote_uploaded_assets=len(assets),verified_remote_assets=list(PROGRESS['assets'].values()),download_verification=sample_proof,completed_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),no_collaborators_added=True,one_time_publication=True,blockers=[])
save(REPO/'manifests/sync-receipt.json',receipt)
p=REPO/'README.md';text=p.read_text(encoding='utf-8');text=text.replace('框架、报告和完整数据索引已发布，数据附件状态以收据为准','框架、报告、完整数据索引与全部数据附件均已发布并核验');text+='\n\n完整数据：[snapshot-20261028 Release](https://github.com/'+NAME+'/releases/tag/'+TAG+')。全部附件远端大小和 SHA-256 通过；另完成整分包下载与原始成员解压抽验。详见 `manifests/sync-receipt.json`。\n';p.write_text(text,encoding='utf-8')
file_rows=[]
for p in REPO.rglob('*'):
 if p.is_file() and '.git' not in p.parts and p.name!='publication-file-list.json':file_rows.append({'path':p.relative_to(REPO).as_posix(),'bytes':p.stat().st_size,'sha256':digest(p)})
save(REPO/'manifests/publication-file-list.json',file_rows)
git('add','--','README.md','manifests/sync-receipt.json','manifests/publication-file-list.json')
git('-c','user.name=yongqih670-dot','-c','user.email=research@example.invalid','commit','-m','Record complete public dataset upload and download verification')
head=git('rev-parse','HEAD')
git('-c','credential.https://github.com.helper=','-c','credential.https://github.com.helper=!gh auth git-credential','push','https://github.com/'+NAME+'.git','main')
assert api('repos/'+NAME+'/git/ref/heads/main')['object']['sha']==head
assert not api('repos/'+NAME)['private']
PROGRESS.update(status='complete',final_commit=head,release_url=receipt['release_url'],ended_unix=time.time(),wall_seconds=time.time()-START,download_verification=sample_proof)
save(HERE/'public-upload-progress.local.json',PROGRESS)
local=read(HERE/'SYNC_RECEIPT.json');local.update(status='complete_for_declared_cutoff',repository_created=True,visibility='public',remote_commit=head,uploaded_bytes=receipt['remote_uploaded_bytes'],uploaded_assets=len(assets),release_url=receipt['release_url'],completed_at_utc=receipt['completed_at_utc'],remote_verification_receipt='repository/manifests/sync-receipt.json',publication_directory=str(HERE));save(HERE/'SYNC_RECEIPT.json',local)
print(json.dumps({'complete':True,'commit':head,'assets':len(assets),'bytes':receipt['remote_uploaded_bytes'],'release':receipt['release_url']}),flush=True)
