import os, json, collections, time, shutil
from pathlib import Path
ROOT=Path(r'D:/project')
OUT=ROOT/'research/storage-audit-20261209'
OUT.mkdir(exist_ok=True)
files=[]; errors=[]; skipped=[]; dirs=collections.Counter(); ext=collections.Counter()
def walk(path):
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    st=e.stat(follow_symlinks=False)
                    if e.is_symlink() or getattr(st,'st_file_attributes',0)&0x400:
                        skipped.append(e.path); continue
                    if e.is_dir(follow_symlinks=False): walk(e.path)
                    elif e.is_file(follow_symlinks=False):
                        rel=Path(e.path).relative_to(ROOT).as_posix()
                        files.append({'path':rel,'size':st.st_size,'mtime':st.st_mtime,'inode':st.st_ino,'links':st.st_nlink})
                        ext[Path(e.path).suffix.lower()]+=st.st_size
                        parts=rel.split('/')
                        for i in range(1,min(len(parts),6)): dirs['/'.join(parts[:i])]+=st.st_size
                except OSError as ex: errors.append([e.path,str(ex)])
    except OSError as ex: errors.append([str(path),str(ex)])
walk(ROOT)
(OUT/'inventory.json').write_text(json.dumps(files),encoding='utf-8')
summary={'file_count':len(files),'logical_bytes':sum(f['size'] for f in files),'disk_usage':dict(zip(('total','used','free'),shutil.disk_usage(ROOT))), 'largest_dirs':dirs.most_common(100),'extensions':ext.most_common(25),'largest_files':sorted(files,key=lambda f:f['size'],reverse=True)[:40],'skipped_reparse':skipped,'errors':errors}
(OUT/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps(summary,indent=2))
