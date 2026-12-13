"""Retire only older unreferenced local snapshots after two complete SHA commits."""
from pathlib import Path
from .control import ROOT,read,sha,inside,atomic


def retire(run,points):
    if len(points)<3:return []
    protected={p['sha256'] for p in points[-2:]}
    # Configured resume inputs and endpoint receipts remain pinned as evidence.
    for folder in (ROOT/'configs',ROOT/'control'):
        for file in folder.glob('*.json'):
            try:
                item=read(file)
                if not isinstance(item,dict):continue
                ref=item.get('resume_checkpoint')
                if ref:protected.add(ref['sha256'])
                if 'path' in item and 'sha256' in item:protected.add(item['sha256'])
            except (ValueError,OSError):continue
    for ref in points[-2:]:
        if sha(inside(ref['path']))!=ref['sha256']:raise ValueError('Reliable checkpoint changed before rotation')
    retired=[]
    for ref in points[:-2]:
        path=inside(ref['path'])
        if path.parent!=run or not path.name.startswith('checkpoint-'):raise ValueError('Retirement scope differs')
        if ref['sha256'] in protected or not path.exists():continue
        before=path.stat()
        if sha(path)!=ref['sha256']:raise ValueError('Checkpoint bytes changed before local retirement')
        after=path.stat()
        if (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns):raise ValueError('Retirement identity changed')
        path.unlink();retired.append(ref)
    if retired:
        journal=run/'checkpoint-retirements.json';old=read(journal) if journal.exists() else []
        atomic(journal,old+retired)
    return retired
