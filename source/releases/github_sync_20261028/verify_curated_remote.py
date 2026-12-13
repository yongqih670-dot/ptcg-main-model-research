from pathlib import Path
import subprocess,json,time,hashlib,zipfile
BASE=Path(__file__).resolve().parent;NAME='yongqih670-dot/ptcg-main-model-research';COMMIT='5863b20ce443a6b9e57de36d4ceb7063c36f6c13'
def api(path):
    for i in range(3):
        p=subprocess.run(['gh','api',path],capture_output=True,text=True,encoding='utf-8',timeout=90)
        if not p.returncode:return json.loads(p.stdout)
        if i==2:raise RuntimeError(p.stderr[:600])
        time.sleep(1)
meta=api('repos/'+NAME);assert meta['id']==1437219105 and not meta['private']
refs=api('repos/'+NAME+'/git/matching-refs/');assert len(refs)==1 and refs[0]['ref']=='refs/heads/main' and refs[0]['object']['sha']==COMMIT
releases=api('repos/'+NAME+'/releases?per_page=100');assert not releases
folder=BASE/'curated-download-verification';folder.mkdir(exist_ok=True);archive=folder/'source-main.zip'
for attempt in range(3):
    with archive.open('wb') as output:
        p=subprocess.run(['gh','api','repos/'+NAME+'/zipball/'+COMMIT],stdout=output,stderr=subprocess.PIPE,timeout=180)
    if p.returncode==0:break
    if attempt==2:raise RuntimeError(p.stderr.decode(errors='replace')[:600])
rows=json.loads((BASE/'curated-repository/manifests/curated-files.json').read_text(encoding='utf-8'))
with zipfile.ZipFile(archive) as z:
    names=[x for x in z.namelist() if not x.endswith('/')];prefix=names[0].split('/',1)[0]+'/'
    assert len(names)==610
    assert not any(x.endswith(('.pt','.pth','.tar','.gz','.7z')) for x in names)
    for row in rows:
        data=z.read(prefix+row['path']);assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256'],row['path']
    data=z.read(prefix+'manifests/curated-files.json');assert data==(BASE/'curated-repository/manifests/curated-files.json').read_bytes()
proof={'status':'complete','verified_at_unix':time.time(),'repository':'https://github.com/'+NAME,'repository_id':meta['id'],'visibility':meta['visibility'],'commit':COMMIT,'public_refs':[x['ref'] for x in refs],'release_count':0,'remaining_dataset_assets':0,'download_url':'https://github.com/'+NAME+'/archive/refs/heads/main.zip','downloaded_source_zip_bytes':archive.stat().st_size,'downloaded_source_zip_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'downloaded_source_files':610,'downloaded_all_curated_file_SHA256_verified':True,'model_raw_trajectory_or_recovery_payloads_in_download':False,'full_data_upload_and_retries_cancelled':True,'removed_release_assets':67,'original_local_and_server_data_deleted':0,'training_processes_stopped_by_cleanup':0}
(BASE/'curated-publication-complete.local.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof,indent=2))
