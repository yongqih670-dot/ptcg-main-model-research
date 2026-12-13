"""One-time sequential publication of already verified private research assets.

Uses the user's normal GitHub CLI authentication without reading or exposing
credentials. No background monitor, training process, collaborator or paid LFS.
"""
from pathlib import Path

if Path(__file__).with_name('FULL_DATA_UPLOAD_CANCELLED.json').exists():
    raise SystemExit('Full dataset/recovery upload cancelled by user; retries disabled.')
import subprocess, json, time, hashlib, sys

HERE=Path(__file__).resolve().parent;REPO=HERE/'repository'
OWNER_REPO='yongqih670-dot/ptcg-main-model-research';EXPECTED_ID=1437219105
TAG='snapshot-20261028';COMMIT='fa2ce55e772b8555d984b7e7d7c07fe48d55971c'
START=time.time()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):
    temp=p.with_suffix(p.suffix+'.new');temp.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temp.replace(p)
def gh(args,timeout=120,check=True):
    p=subprocess.run(['gh',*args],cwd=HERE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace',timeout=timeout)
    if check and p.returncode:raise RuntimeError('GitHub command failed: '+p.stderr[:1200])
    return p
def api(path):
    for attempt in range(3):
        result=gh(['api',path],check=False)
        if result.returncode==0:return json.loads(result.stdout)
        if attempt==2:raise RuntimeError('GitHub read failed: '+result.stderr[:1200])
        time.sleep(2)
meta=api('repos/'+OWNER_REPO)
if meta['id']!=EXPECTED_ID or meta['owner']['login']!='yongqih670-dot' or not meta['private']:raise ValueError('Private repository identity changed')
head=api('repos/'+OWNER_REPO+'/git/ref/heads/main')['object']['sha']
if head!=COMMIT:raise ValueError('Remote main differs from reviewed snapshot')
matching=[r for r in api('repos/'+OWNER_REPO+'/releases') if r['tag_name']==TAG]
if len(matching)>1:raise ValueError('Multiple releases have the intended tag')
if not matching:
    gh(['release','create',TAG,'--repo',OWNER_REPO,'--target',COMMIT,'--title','PTCG verified research snapshot 2026-10-28','--notes-file',str(HERE/'release-notes.local.md'),'--draft'])
    matching=[r for r in api('repos/'+OWNER_REPO+'/releases') if r['tag_name']==TAG]
if len(matching)!=1:raise ValueError('Cannot identify the private draft release')
release=matching[0]
if release['tag_name']!=TAG:raise ValueError('Release tag differs')
assets=read(REPO/'manifests/release-assets.json')
progress={'started_unix':START,'repository_id':EXPECTED_ID,'repository':OWNER_REPO,'private':True,'source_commit':COMMIT,'release_id':release['id'],'tag':TAG,'uploaded':[],'status':'uploading'}
save(HERE/'upload-progress.local.json',progress)
for i,row in enumerate(assets):
    progress.update(current_asset=row['name'],current_asset_bytes=row['bytes'],asset_started_unix=time.time(),index=i+1)
    save(HERE/'upload-progress.local.json',progress)
    print(json.dumps({'starting':row['name'],'index':i+1,'total':len(assets),'bytes':row['bytes']}),flush=True)
    release=api('repos/'+OWNER_REPO+'/releases/'+str(release['id']))
    existing=next((a for a in release['assets'] if a['name']==row['name']),None)
    if existing is None:
        path=HERE/'release-assets'/row['name']
        if path.stat().st_size!=row['bytes']:raise ValueError('Local asset size changed')
        # A single upload at a time; a fixed per-command ceiling and no clobber.
        result=gh(['release','upload',TAG,str(path),'--repo',OWNER_REPO],timeout=1800,check=False)
        if result.returncode:
            progress.update(status='upload_failed',error=result.stderr[:1200],ended_unix=time.time());save(HERE/'upload-progress.local.json',progress)
            raise RuntimeError('Asset upload failed; remote state preserved for identity-checked retry')
        release=api('repos/'+OWNER_REPO+'/releases/'+str(release['id']))
        existing=next((a for a in release['assets'] if a['name']==row['name']),None)
    if existing is None or existing['state']!='uploaded' or existing['size']!=row['bytes']:raise ValueError('Remote asset incomplete or size differs')
    if existing.get('digest')!='sha256:'+row['sha256']:raise ValueError('Remote asset SHA-256 differs or unavailable')
    progress['uploaded'].append({'name':row['name'],'id':existing['id'],'bytes':existing['size'],'sha256':row['sha256'],'digest':existing['digest'],'url':existing['browser_download_url'],'completed_unix':time.time(),'seconds_this_observation':time.time()-progress['asset_started_unix']})
    progress['verified_uploaded_bytes']=sum(a['bytes'] for a in progress['uploaded'])
    save(HERE/'upload-progress.local.json',progress)
    print(json.dumps({'verified':row['name'],'uploaded_assets':len(progress['uploaded']),'verified_bytes':progress['verified_uploaded_bytes']}),flush=True)
progress.update(status='all_remote_assets_hash_verified_draft',ended_unix=time.time(),wall_seconds=time.time()-START)
save(HERE/'upload-progress.local.json',progress)
print(json.dumps({'status':progress['status'],'assets':len(progress['uploaded']),'bytes':progress['verified_uploaded_bytes']}),flush=True)
