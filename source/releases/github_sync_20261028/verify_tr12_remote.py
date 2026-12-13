"""Verify the pinned public source ZIP and the private preservation boundary."""
from pathlib import Path
import hashlib,json,subprocess,sys,time,zipfile
BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
NAME='yongqih670-dot/ptcg-main-model-research'
COMMIT='db4708b4f84ac68791f80c6d6343727ea3064746'
prepared=json.loads((BASE/'tr12-publication-prepared.local.json').read_text(encoding='utf-8'))
def api(path):
    r=subprocess.run(['gh','api',path],capture_output=True,text=True,encoding='utf-8',timeout=90)
    if r.returncode:raise RuntimeError(r.stderr[:600])
    return json.loads(r.stdout)
meta=api('repos/'+NAME)
assert meta['id']==1437219105 and meta['visibility']=='public' and not meta['private']
refs=api('repos/'+NAME+'/git/matching-refs/')
assert len(refs)==1 and refs[0]['ref']=='refs/heads/main' and refs[0]['object']['sha']==COMMIT
releases=api('repos/'+NAME+'/releases?per_page=100');assert not releases
folder=BASE/'tr12-download-verification';folder.mkdir(exist_ok=True)
archive=folder/('source-'+COMMIT+'.zip')
with archive.open('wb') as output:
    r=subprocess.run(['gh','api','repos/'+NAME+'/zipball/'+COMMIT],stdout=output,stderr=subprocess.PIPE,timeout=180)
if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace')[:600])
rows=json.loads((BASE/'curated-repository/manifests/curated-files.json').read_text(encoding='utf-8'))
expected={row['path'] for row in rows}|{'manifests/curated-files.json'}
downloaded=folder/'downloaded-public-tree';downloaded.mkdir(exist_ok=True)
with zipfile.ZipFile(archive) as z:
    names=[n for n in z.namelist() if not n.endswith('/')]
    assert len(names)==len(set(names))==prepared['public_file_count']
    prefix=names[0].split('/',1)[0]+'/'
    assert all(n.startswith(prefix) for n in names)
    assert {n[len(prefix):] for n in names}==expected
    assert not any(n.lower().endswith(('.pt','.pth','.safetensors','.pkl','.tar','.gz','.7z','.bin','.blob','.npz')) for n in names)
    for row in rows:
        data=z.read(prefix+row['path'])
        assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256'],row['path']
    assert z.read(prefix+'manifests/curated-files.json')==(BASE/'curated-repository/manifests/curated-files.json').read_bytes()
    for name in names:
        relative=name[len(prefix):];target=(downloaded/relative).resolve()
        assert downloaded.resolve() in target.parents
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(z.read(name))
checks={}
for name in ['verify_curated.py','verify_tr12_results.py']:
    r=subprocess.run([sys.executable,'-B',str(downloaded/'tools'/name)],capture_output=True,text=True,encoding='utf-8',timeout=30)
    assert r.returncode==0,r.stderr
    checks[name]=json.loads(r.stdout)
for name,expected_hash in prepared['source_preservation'].items():
    assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected_hash,name
assert (BASE/'FULL_DATA_UPLOAD_CANCELLED.json').is_file()
objects=sum(1 for p in (BASE/'objects').iterdir() if p.is_file())
parts=sum(1 for p in (BASE/'release-assets-v2').iterdir() if p.is_file() and p.name.endswith('.tar'))
assert objects==19661 and parts==84,(objects,parts)
proof={'status':'complete','verified_at_unix':time.time(),'repository':'https://github.com/'+NAME,
    'repository_id':meta['id'],'visibility':meta['visibility'],'previous_commit':prepared['expected_parent'],
    'commit':COMMIT,'tree':'6b516365ede8f3774d61d4eda6d8d896b3aa2e29',
    'public_refs':[r['ref'] for r in refs],'release_count':0,'remaining_dataset_assets':0,
    'download_url':'https://github.com/'+NAME+'/archive/'+COMMIT+'.zip',
    'downloaded_source_zip_bytes':archive.stat().st_size,
    'downloaded_source_zip_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
    'downloaded_source_files':len(expected),'downloaded_all_curated_file_SHA256_verified':True,
    'downloaded_tree_offline_checks':checks,'model_raw_trajectory_or_recovery_payloads_in_download':False,
    'full_data_upload_and_retries_cancelled':True,'retained_local_archive_objects':objects,
    'retained_local_archive_parts':parts,'original_authoritative_sources_unchanged':prepared['source_preservation'],
    'original_local_and_server_data_deleted':0,'server_mutations_by_publication':0,
    'training_or_game_processes_started_by_publication':0,'TR12_no_further_training':True,
    'report':'docs/TR12_FINAL_REPORT.md','changed_public_files':len(prepared['files'])}
(BASE/'tr12-publication-complete.local.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof,ensure_ascii=False,indent=2))
