"""Restore a maintained file as an independent writable copy, without changing archive.

python materialize.py ORIGINAL_PROJECT_RELATIVE_PATH NEW_PROJECT_RELATIVE_PATH
Destination must not exist. Original per-path metadata comes from the receipts.
"""
import json,os,shutil,sys
from pathlib import Path
from maintain import HERE,ROOT,path,digest,guard,save

def materialize(source,destination):
    guard();target=path(destination)
    if target.exists():raise RuntimeError('destination already exists')
    found=None
    for p in HERE.glob('batch-????.json'):
        r=json.loads(p.read_text(encoding='utf8'))
        if r['status']!='complete':continue
        for item in r['items']:
            if item['path']==source:found=item;break
        if found:break
    if not found:raise RuntimeError('source not in completed receipts')
    original=path(source)
    if digest(original)!=found['sha256']:raise RuntimeError('source hash mismatch')
    target.parent.mkdir(parents=True,exist_ok=True)
    staging=target.with_name(target.name+'.materializing')
    if staging.exists():raise RuntimeError('staging exists')
    shutil.copyfile(original,staging)
    if digest(staging)!=found['sha256']:raise RuntimeError('restored hash mismatch')
    os.chmod(staging,found['mode']);os.utime(staging,ns=(found['atime_ns'],found['mtime_ns']))
    os.replace(staging,target)
    if os.path.samefile(original,target):raise RuntimeError('not independent')
    return {'source':source,'destination':destination,'sha256':found['sha256'],'independent_copy':True,'metadata_restored':True,'bytes':target.stat().st_size}

if __name__=='__main__':print(json.dumps(materialize(sys.argv[1],sys.argv[2]),indent=2))
