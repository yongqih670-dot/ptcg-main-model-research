"""Single-worker, bounded, restartable full-byte dataset packaging.

Preserves raw payload bytes; gzip storage representations are normalized. Existing
full-hash archives are verified/reused. The live controller and originals are not
modified. No pickle/model is loaded or executed.
"""
from pathlib import Path
from collections import Counter
import os, json, hashlib, gzip, time, shutil, re, sys, contextlib

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
if os.name=='nt':ROOT=Path('\\\\?\\'+str(ROOT))
REPO=HERE/'repository';POOL=HERE/'objects';POOL.mkdir(exist_ok=True)
START=time.monotonic();DEADLINE=START+1800
def sha_file(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while b:=f.read(2**20):h.update(b)
    return h.hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.new')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');os.replace(tmp,p)
def stamp(p):
    s=p.stat();return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
plan=read(HERE/'data-candidates.local.json');rows=plan['files']
SECRET=re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----)')
connection=read(ROOT/'configs/TR12/segment-002.json')
private=[str(connection[k]).encode() for k in ('host','identity_file') if connection.get(k)]
private += [b'C:/Users/project_user',b'C:/Users/project_user']
DONE=HERE/'pack-journal.local.jsonl'
done={};objects={};failures=[];processed=0;inode_cache={}
if DONE.exists():
    for line in DONE.read_text(encoding='utf-8').splitlines():
        d=json.loads(line)
        if d.get('status')=='verified':
            if (POOL/d['object_name']).is_file():
                done[d['source_path']]=d;objects[d['raw_sha256']]=d
# Prefer archived inputs, then small records. All original occurrences retain
# their own source/run mapping even when the same raw bytes are shared.
rows.sort(key=lambda r:(0 if r.get('proof_path') else 1, r['bytes']))
pool_bytes=sum(p.stat().st_size for p in POOL.glob('*.gz'))
def guard(extra=0):
    if time.monotonic()>DEADLINE:raise TimeoutError('bounded_1800_seconds_reached')
    if pool_bytes+extra>12*2**30:raise RuntimeError('export_pool_12GiB_review_boundary')
    if shutil.disk_usage(HERE).free-extra<25*2**30:raise RuntimeError('physical_free_reserve')
    s=read(ROOT/'research/autonomy/state.json')
    if s['budget_used']['new_workspace_artifacts_gib']+extra/2**30>=99:raise RuntimeError('workspace_warning_reserve')
for row in rows:
    rel=row['path']
    if rel in done: continue
    p=ROOT/rel;tmp=POOL/'incoming.part'
    try:
        guard(128*2**20)
        st=stamp(p)
        if st[3]!=row['mtime_ns']:
            raise ValueError('changed_since_inventory_cutoff')
        # Cache applies only to an identical inode/size/mtime observed during this
        # pass; a durable prior row is rechecked separately on resume.
        cached=inode_cache.get((st,row.get('codec')))
        if cached:
            d={**cached,'source_path':rel,'proof_path':row.get('proof_path'),'proof_sha256':row.get('proof_sha256'),'source_run_id':row.get('source_run_id'),'source_object':row.get('source_object'),'physical_identity_reused':True}
        else:
            h=hashlib.sha256();n=0;tail=b'';unsafe=False
            codec=row.get('codec','raw')
            if codec=='gzip':
                encoded=sha_file(p)
                if row.get('encoded_sha256') and encoded!=row['encoded_sha256']:raise ValueError('encoded_SHA_mismatch')
            src=gzip.open(p,'rb') if codec=='gzip' else p.open('rb')
            with src, tmp.open('wb') as dst, (gzip.GzipFile(fileobj=dst,mode='wb',filename='',mtime=0,compresslevel=1) if codec!='gzip' else contextlib.nullcontext()) as packed:
                while b:=src.read(2**20):
                    if time.monotonic()>DEADLINE:raise TimeoutError('bounded_1800_seconds_reached')
                    h.update(b);n+=len(b);scan=tail+b
                    if SECRET.search(scan) or any(v in scan for v in private):unsafe=True
                    tail=scan[-256:]
                    if packed is not None:packed.write(b)
                    if n>4*2**30:raise ValueError('uncompressed_size_safety_boundary')
            if unsafe:raise ValueError('private_endpoint_or_credential_pattern_pending_review')
            digest=h.hexdigest()
            if row.get('sha256') and (digest!=row['sha256'] or n!=row['bytes']):raise ValueError('original_full_SHA_or_size_mismatch')
            if stamp(p)!=st:raise ValueError('source_changed_during_read')
            if codec=='gzip':
                shutil.copyfile(p,tmp)
                if sha_file(tmp)!=encoded:raise ValueError('reused_encoded_archive_changed')
            objname=digest+'.gz';target=POOL/objname
            if target.exists():
                # It was independently verified in this pass or a durable journal
                # commit; verify full encoded bytes before accepting reused disk.
                prior=objects.get(digest)
                if not prior or sha_file(target)!=prior['storage_sha256']:raise ValueError('existing_pool_missing_or_changed_receipt')
                tmp.unlink()
                storage_sha=prior['storage_sha256'];stored=prior['storage_bytes']
            else:
                # Independent decompression is mandatory before publication.
                check=hashlib.sha256();count=0
                with gzip.open(tmp,'rb') as f:
                    while b:=f.read(2**20):check.update(b);count+=len(b)
                if count!=n or check.hexdigest()!=digest:raise ValueError('roundtrip_full_SHA_mismatch')
                storage_sha=sha_file(tmp);stored=tmp.stat().st_size
                os.replace(tmp,target);pool_bytes+=stored
            d={'status':'verified','source_path':rel,'raw_sha256':digest,'raw_bytes':n,
               'object_name':objname,'storage_sha256':storage_sha,'storage_bytes':stored,
               'proof_path':row.get('proof_path'),'proof_sha256':row.get('proof_sha256'),
               'source_run_id':row.get('source_run_id'),'source_object':row.get('source_object'),
               'source_stat':list(st),'original_codec':codec,'complete_SHA_roundtrip':True,
               'category':'training_trajectory' if '/rollouts/' in rel else 'BO3_record' if '/series/' in rel else 'model_or_recovery' if '.pt' in rel else 'supporting_evidence_or_input'}
            inode_cache[(st,codec)]=d
        done[rel]=d;objects[d['raw_sha256']]=d
        with DONE.open('a',encoding='utf-8') as f:f.write(json.dumps(d,ensure_ascii=False)+'\n');f.flush()
        processed+=1
        if processed%100==0:
            save(HERE/'pack-progress.local.json',{'processed':len(done),'candidates':len(rows),'unique_objects':len(objects),'pool_bytes':pool_bytes,'elapsed_seconds':time.monotonic()-START,'failures':len(failures)})
    except (ValueError,OSError,RuntimeError,TimeoutError) as e:
        failures.append({'path':rel,'reason':str(e).split(':')[0]})
        if tmp.exists():tmp.unlink()
        if isinstance(e,(TimeoutError,RuntimeError)):break
unprocessed=[r['path'] for r in rows if r['path'] not in done]
save(REPO/'manifests/data-files.json',list(done.values()))
save(REPO/'manifests/data-objects.json',[{k:v for k,v in d.items() if k in ('object_name','raw_sha256','raw_bytes','storage_sha256','storage_bytes','complete_SHA_roundtrip')} for d in objects.values()])
save(REPO/'manifests/data-pending.json',{'failures':failures,'unprocessed':unprocessed,'active_run_after_cutoff':'Not included until separately fully ACKed; no future state implied.'})
summary={'candidate_occurrences':len(rows),'verified_occurrences':len(done),'unique_raw_objects':len(objects),'unique_raw_bytes':sum(d['raw_bytes'] for d in objects.values()),'encoded_object_bytes':pool_bytes,'pending_occurrences':len(unprocessed),'failures':len(failures),'wall_seconds':time.monotonic()-START,'cpu_process_seconds':time.process_time(),'all_exported_objects_full_SHA_roundtrip':True,'remote_uploaded_bytes':0,'protected_pool_contents_read':False}
save(HERE/'pack-summary.local.json',summary)
print(json.dumps(summary,indent=2))
