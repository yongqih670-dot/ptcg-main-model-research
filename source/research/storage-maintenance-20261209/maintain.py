"""Local, bounded-batch, lossless storage maintenance. No scientific jobs."""
import ctypes, gzip, hashlib, json, os, shutil, stat, subprocess, sys, time
from pathlib import Path

ROOT = Path(r'D:/project').resolve()
HERE = ROOT / 'research/storage-maintenance-20261209'
AUDIT = ROOT / 'research/storage-audit-20261209'
GIB = 2**30
HERE.mkdir(exist_ok=True)
K = ctypes.WinDLL('kernel32', use_last_error=True)
K.GetCompressedFileSizeW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)]
K.GetCompressedFileSizeW.restype = ctypes.c_ulong

def path(rel):
    p = (ROOT / rel).resolve()
    if not p.is_relative_to(ROOT): raise ValueError('outside workspace')
    return Path('\\\\?\\' + str(p))

def digest(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        while b := f.read(4*1024*1024): h.update(b)
    return h.hexdigest()

def allocated(p):
    hi = ctypes.c_ulong(); ctypes.set_last_error(0)
    lo = K.GetCompressedFileSizeW(str(p), ctypes.byref(hi))
    if lo == 0xffffffff and ctypes.get_last_error(): raise ctypes.WinError(ctypes.get_last_error())
    return (hi.value << 32) | lo

def save(p, data):
    p = Path(p); temp = p.with_name(p.name+'.writing')
    with temp.open('w', encoding='utf8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(temp, p)

def log(event):
    with (HERE/'events.jsonl').open('a', encoding='utf8') as f:
        f.write(json.dumps({'time_unix':time.time(), **event}, ensure_ascii=False)+'\n'); f.flush(); os.fsync(f.fileno())

def guard():
    for filename in ['state.json','latest-continuation.json']:
        s = json.loads((ROOT/'research/autonomy'/filename).read_text(encoding='utf8'))
        if s.get('active_run_id') is not None: raise RuntimeError('active experiment; stop')
    if shutil.disk_usage(ROOT).free < 20*GIB: raise RuntimeError('free-space floor')

def inventory():
    with gzip.open(AUDIT/'inventory.json.gz','rt',encoding='utf8') as f: return json.load(f)

def build_plan():
    guard()
    if (HERE/'PLAN.json').exists():raise RuntimeError('Existing frozen plan must not be overwritten')
    groups=json.loads((AUDIT/'verified-duplicates.json').read_text(encoding='utf8'))
    plan=[]; excluded={'already_linked':0,'not_historical_source':0}
    for g in groups:
        candidates=[]
        for rel in g['paths']:
            parts=rel.split('/')
            if len(parts)<4 or parts[0]!='runs' or parts[2]!='source' or not parts[1][:8].isdigit() or parts[1][:8]>='20261201':
                excluded['not_historical_source']+=1; continue
            p=path(rel); s=p.stat()
            if s.st_nlink != 1: excluded['already_linked']+=1; continue
            if s.st_size != g['size']: raise RuntimeError('audit size changed: '+rel)
            candidates.append({'path':rel,'size':s.st_size,'mtime_ns':s.st_mtime_ns,'atime_ns':s.st_atime_ns,'mode':s.st_mode,'file_id':s.st_ino,'allocated':allocated(p)})
        if len(candidates)<2: continue
        # Stay below NTFS per-file hard-link limit (1024).
        for n in range(0,len(candidates),900):
            shard=candidates[n:n+900]
            if len(shard)<2: continue
            canonical=f'research/storage-maintenance-20261209/objects/{g["sha256"]}-{n//900:02d}.blob'
            for c in shard: plan.append({**c,'sha256':g['sha256'],'canonical':canonical})
    rollouts=[]
    for f in inventory():
        rel=f['path']
        if not rel.startswith('runs/') or '/rollouts/' not in rel or not rel.endswith('.pt'): continue
        if rel.split('/')[1][:8]>='20261201': continue
        if rel.split('/')[2]=='source': continue
        p=path(rel); s=p.stat()
        # Never alter externally linked originals or already NTFS-compressed files.
        if s.st_nlink!=1 or getattr(s,'st_file_attributes',0)&0x800:continue
        rollouts.append({'path':rel,'size':s.st_size,'allocated':allocated(p),'mtime_ns':s.st_mtime_ns,'atime_ns':s.st_atime_ns,'mode':s.st_mode,'file_id':s.st_ino})
    batches=[]
    for kind,items in [('dedup',plan),('compress',rollouts)]:
        part=[]; size=0
        for item in items:
            if part and size+item['size']>GIB:
                batches.append({'kind':kind,'items':part}); part=[];size=0
            part.append(item);size+=item['size']
        if part:batches.append({'kind':kind,'items':part})
    for i,b in enumerate(batches):b['id']=i+1
    result={'created_unix':time.time(),'disk_before':shutil.disk_usage(ROOT)._asdict(),'scope':'closed pre-20261201 runs source duplicates and non-source rollouts; original paths and bytes retained','excluded':excluded,'dedup_files':len(plan),'dedup_logical_bytes':sum(x['size'] for x in plan),'canonical_objects':len(set(x['canonical'] for x in plan)),'compression_files':len(rollouts),'compression_logical_bytes':sum(x['size'] for x in rollouts),'batches':batches}
    save(HERE/'PLAN.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='batches'},indent=2),flush=True)

def remove_link(p):
    # Used only for rollback of a newly created readonly link, never for original data.
    os.chmod(p,stat.S_IWRITE|stat.S_IREAD)
    p.unlink()

def restore_batch(receipt):
    for x in receipt['items']:
        original=path(x['path']); backup=path(x['backup'])
        if backup.exists():
            if original.exists():
                if receipt['kind']=='dedup': remove_link(original)
                else:
                    os.chmod(original,stat.S_IWRITE|stat.S_IREAD);original.unlink()
            os.replace(backup,original)
        if x.get('canonical') and path(x['canonical']).exists(): os.chmod(path(x['canonical']),stat.S_IREAD)

def perform_batch(batch):
    guard(); bid=batch['id']; dest=HERE/f'batch-{bid:04d}.json'
    if dest.exists():
        old=json.loads(dest.read_text(encoding='utf8'))
        if old['status']=='complete': return old
        raise RuntimeError('Unfinished receipt requires recovery: '+str(dest))
    r={'id':bid,'kind':batch['kind'],'status':'preparing','start_unix':time.time(),'free_before':shutil.disk_usage(ROOT).free,'items':[],'new_objects':[]}
    try:
        canonical_checked=set()
        for item in batch['items']:
            p=path(item['path']); s=p.stat()
            if s.st_size!=item['size'] or s.st_mtime_ns!=item['mtime_ns'] or s.st_ino!=item['file_id'] or s.st_nlink!=1:
                raise RuntimeError('changed original '+item['path'])
            h=digest(p)
            if item.get('sha256',h)!=h:raise RuntimeError('source hash mismatch')
            x={**item,'sha256':h,'backup':item['path']+f'.storage-original-{bid:04d}'}
            if path(x['backup']).exists():raise RuntimeError('backup exists')
            if batch['kind']=='dedup':
                c=path(item['canonical']); c.parent.mkdir(parents=True,exist_ok=True)
                if not c.exists():
                    tmp=c.with_suffix('.staging'); shutil.copyfile(p,tmp)
                    with tmp.open('r+b') as f: os.fsync(f.fileno())
                    if digest(tmp)!=h:raise RuntimeError('canonical copy mismatch')
                    os.replace(tmp,c); os.chmod(c,stat.S_IREAD)
                    r['new_objects'].append({'path':item['canonical'],'allocated':allocated(c)})
                elif item['canonical'] not in canonical_checked and digest(c)!=h:raise RuntimeError('existing canonical mismatch')
                canonical_checked.add(item['canonical'])
            r['items'].append(x)
        r['status']='prepared';save(dest,r)
        # Originals remain under explicit sibling backups until whole batch acceptance.
        for x in r['items']:
            p=path(x['path']); backup=path(x['backup'])
            os.replace(p,backup)
            if batch['kind']=='dedup':os.link(path(x['canonical']),p)
            else:
                shutil.copy2(backup,p)
                cp=subprocess.run(['compact.exe','/C','/A','/Q',str(ROOT/x['path'])],capture_output=True)
                if cp.returncode:raise RuntimeError('compact failed '+repr(cp.stdout[-500:])+repr(cp.stderr[-500:]))
        r['status']='replaced_pending_validation';save(dest,r)
        seen={}
        for x in r['items']:
            p=path(x['path']); s=p.stat(); key=(s.st_dev,s.st_ino)
            if key not in seen:seen[key]=digest(p)
            if s.st_size!=x['size'] or seen[key]!=x['sha256']:raise RuntimeError('post replacement hash mismatch')
            if batch['kind']=='dedup':
                if not os.path.samefile(p,path(x['canonical'])):raise RuntimeError('link identity mismatch')
                if not getattr(s,'st_file_attributes',0)&1:raise RuntimeError('canonical not readonly')
            x['new_allocated']=allocated(p)
        # Independent materialization/readback per unique content in the batch.
        checked=set(); restore_dir=HERE/'restore-validation';restore_dir.mkdir(exist_ok=True)
        for x in r['items']:
            if x['sha256'] in checked:continue
            target=restore_dir/(x['sha256']+'.restored')
            shutil.copyfile(path(x['path']),target)
            if digest(target)!=x['sha256']:raise RuntimeError('materialization mismatch')
            target.unlink(); checked.add(x['sha256'])
        r['materialized_verified_contents']=len(checked)
        r['status']='accepted_before_original_release';save(dest,r)
        for x in r['items']:
            p=path(x['backup'])
            # Before unlink: original still matches identity and size, no external links.
            st=p.stat()
            if st.st_ino!=x['file_id'] or st.st_size!=x['size'] or st.st_nlink!=1:raise RuntimeError('original changed before release')
            if getattr(st,'st_file_attributes',0)&1: os.chmod(p,stat.S_IWRITE|stat.S_IREAD)
            p.unlink()
        r['status']='complete';r['end_unix']=time.time();r['free_after']=shutil.disk_usage(ROOT).free
        if batch['kind']=='dedup':r['allocated_saving_bytes']=sum(x['allocated'] for x in r['items'])-sum(x['allocated'] for x in r['new_objects'])
        else:r['allocated_saving_bytes']=sum(x['allocated']-x['new_allocated'] for x in r['items'])
        save(dest,r);log({'event':'batch_complete','id':bid,'kind':batch['kind'],'files':len(r['items']),'allocated_saving_bytes':r['allocated_saving_bytes']})
        print(json.dumps({'batch':bid,'kind':batch['kind'],'files':len(r['items']),'saved_GiB':round(r['allocated_saving_bytes']/GIB,3),'free_GiB':round(r['free_after']/GIB,3)}),flush=True)
        return r
    except BaseException as ex:
        r['error']=repr(ex)
        if r['status'] not in ['accepted_before_original_release','complete']:
            restore_batch(r);r['status']='rolled_back'
        else:r['status']='accepted_release_interrupted'
        save(dest,r);raise

def run(limit=None):
    plan=json.loads((HERE/'PLAN.json').read_text(encoding='utf8')); done=0
    e=HERE/'PROTECTED_EXCLUSIONS.json'
    excluded={x['path'] for x in json.loads(e.read_text(encoding='utf8'))['items']} if e.exists() else set()
    for batch in plan['batches']:
        target=HERE/f'batch-{batch["id"]:04d}.json'
        if target.exists() and json.loads(target.read_text(encoding='utf8'))['status']=='complete':continue
        batch={**batch,'items':[x for x in batch['items'] if x['path'] not in excluded]}
        perform_batch(batch);done+=1
        if limit and done>=limit:break

if __name__=='__main__':
    if sys.argv[1]=='plan':build_plan()
    elif sys.argv[1]=='run':run(int(sys.argv[2]) if len(sys.argv)>2 else None)
    elif sys.argv[1]=='pilot-compression':
        plan=json.loads((HERE/'PLAN.json').read_text(encoding='utf8'))
        perform_batch(next(b for b in plan['batches'] if b['kind']=='compress'))
    else:raise SystemExit('plan | run [batch_limit] | pilot-compression')
