"""Transactional same-byte hardlink consolidation of closed immutable files."""
from pathlib import Path
import hashlib,os,stat

def inside(root,path,uid):
    root=Path(root).resolve();path=Path(path)
    if not path.is_absolute() or '..' in path.parts or path.resolve()!=path or root not in path.parents:
        raise ValueError('Archive path escaped the fixed private root')
    current=path
    while current!=root:
        if current.is_symlink():raise ValueError('Archive alias traverses a symlink')
        if current.exists() and current.stat().st_uid!=uid:raise ValueError('Archive alias ownership changed')
        current=current.parent
    return path

def file_hash(path,pacing):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        while True:
            block=stream.read(1024*1024)
            if not block:break
            digest.update(block);pacing(len(block))
    return digest.hexdigest()

def fsync_dir(path):
    if os.name=='posix':
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)

def verify_row(root,row,allowed,uid):
    aliases=row['aliases']
    if not aliases or len(set(aliases))!=len(aliases):raise ValueError('Missing or repeated immutable inode aliases')
    for name in aliases:
        path=inside(root,name,uid)
        if not any(path.is_relative_to(Path(prefix)) for prefix in allowed):raise ValueError('Archive path is not in a closed permitted snapshot')
        actual=path.stat()
        if (not stat.S_ISREG(actual.st_mode) or actual.st_dev!=Path(root).stat().st_dev
                or (actual.st_dev,actual.st_ino)!=(row['device'],row['inode'])
                or actual.st_size!=row['bytes'] or actual.st_uid!=uid or actual.st_gid!=row['gid']
                or actual.st_mode&0o7777!=row['mode'] or actual.st_mtime_ns!=row['mtime_ns']
                or actual.st_nlink!=len(aliases)):
            raise ValueError('Immutable inode fingerprint or complete alias set changed')

def merge_group(root,group,transaction,allowed,uid,pacing,guard,journal,after_replace=None):
    root=Path(root);transaction=inside(root,transaction,uid)
    if transaction.exists():raise ValueError('Never reuse a dedup transaction directory')
    rows=group['inodes'];good=[];ineligible=[]
    for row in rows:
        verify_row(root,row,allowed,uid)
        actual=file_hash(row['aliases'][0],pacing)
        if actual==group['sha256']:good.append(row)
        else:ineligible.append({'path':row['aliases'][0],'actual_sha256':actual,'expected_sha256':group['sha256'],
                               'original_mismatched_bytes_preserved':True})
    if len(good)<2:return {'status':'no_verified_duplicate_pair','ineligible':ineligible,'paths_changed':0}
    modes={(r['uid'],r['gid'],r['mode'],r['bytes']) for r in good}
    if len(modes)!=1:raise ValueError('Hardlinks cannot change per-file ownership, mode or size')
    guard();transaction.mkdir(parents=True,exist_ok=False)
    canonical=Path(good[0]['aliases'][0]);targets=good[1:];backups=[];changed=[]
    journal('verified_before_mutation',{'sha256':group['sha256'],'canonical':str(canonical),'ineligible':ineligible})
    try:
        # One additional link per original target inode retains the old bytes
        # until every alias and the complete canonical hash pass postflight.
        for index,row in enumerate(targets):
            backup=transaction/f'old-inode-{index:04d}.bin'
            os.link(row['aliases'][0],backup);backups.append((row,backup))
        fsync_dir(transaction)
        journal('rollback_links_durable',{'backups':[{'path':str(p),'aliases':r['aliases']} for r,p in backups]})
        for row,backup in backups:
            for name in row['aliases']:
                guard();path=inside(root,name,uid);actual=path.stat()
                if (actual.st_dev,actual.st_ino)!=(row['device'],row['inode']):raise ValueError('Original alias changed during transaction')
                temp=path.with_name('.pb1-samebytes-'+transaction.name+'-'+str(len(changed))+'.tmp')
                if temp.exists():raise ValueError('A dedup temporary path already exists')
                os.link(canonical,temp)
                try:
                    linked=temp.stat();source=canonical.stat()
                    if (linked.st_dev,linked.st_ino)!=(source.st_dev,source.st_ino) or linked.st_size!=group['bytes']:
                        raise ValueError('New link differs from the fully verified canonical inode')
                    os.replace(temp,path);changed.append((row,backup,path));fsync_dir(path.parent)
                finally:
                    if temp.exists():temp.unlink()
        if after_replace:after_replace()
        if file_hash(canonical,pacing)!=group['sha256']:raise ValueError('Postflight canonical full SHA256 differs')
        current=canonical.stat()
        for row in good:
            for name in row['aliases']:
                actual=inside(root,name,uid).stat()
                if ((actual.st_dev,actual.st_ino)!=(current.st_dev,current.st_ino)
                        or actual.st_size!=group['bytes'] or actual.st_uid!=uid
                        or actual.st_gid!=row['gid'] or actual.st_mode&0o7777!=row['mode']):
                    raise ValueError('Postflight original path, bytes or permissions differ')
        journal('all_original_paths_and_full_SHA_preserved',{'sha256':group['sha256'],'aliases':[n for r in good for n in r['aliases']]})
    except BaseException:
        for row,backup,path in reversed(changed):
            actual=path.stat()
            if (actual.st_dev,actual.st_ino)==(row['device'],row['inode']):continue
            source=canonical.stat()
            if (actual.st_dev,actual.st_ino)!=(source.st_dev,source.st_ino):
                raise RuntimeError('External alias mutation; retain rollback links for manual recovery')
            temp=path.with_name('.pb1-rollback-'+transaction.name+'.tmp')
            if temp.exists():raise RuntimeError('Unexpected rollback temporary; retain all old links')
            os.link(backup,temp);os.replace(temp,path);fsync_dir(path.parent)
        for row,backup in backups:
            if backup.exists():backup.unlink()
        fsync_dir(transaction);journal('rolled_back_original_inodes',{'sha256':group['sha256']})
        raise
    # These are newly created rollback aliases only. Every original archive
    # pathname is present with the exact same full original SHA and size.
    freed=sum(r['physical_allocated_bytes'] for r in targets)
    for row,backup in backups:backup.unlink()
    fsync_dir(transaction);journal('duplicate_physical_inodes_released',{'allocated_bytes':freed})
    return {'status':'consolidated','sha256':group['sha256'],'bytes':group['bytes'],
        'canonical_path':str(canonical),'original_aliases':[n for r in good for n in r['aliases']],
        'changed_aliases':len(changed),'physical_duplicate_allocations_released':freed,
        'ineligible_original_bytes_preserved':ineligible,'all_original_paths_bytes_owner_and_mode_preserved':True}
