"""Recover an interrupted maintenance transaction, only after maintain.py exited.

Before batch acceptance: restore original sibling backups.
After acceptance: verify all retained paths, then finish releasing proven backups.
"""
import json,os,stat,time,shutil
import psutil
from maintain import HERE,ROOT,path,digest,save,guard,restore_batch,log

if __name__=='__main__':
    for p in psutil.process_iter(['cmdline']):
        if p.pid==os.getpid():continue
        args=p.info['cmdline'] or []
        if any(str(a).replace('\\','/').endswith('/maintain.py') for a in args):
            raise SystemExit('Maintenance still running; no recovery changes made')
    guard()
    for receipt in sorted(HERE.glob('batch-????.json')):
        r=json.loads(receipt.read_text(encoding='utf8'))
        if r['status']=='complete':continue
        if r['status'] in ['accepted_before_original_release','accepted_release_interrupted']:
            checked={}
            for x in r['items']:
                p=path(x['path']);s=p.stat();key=(s.st_dev,s.st_ino)
                if key not in checked:checked[key]=digest(p)
                if checked[key]!=x['sha256']:raise RuntimeError('retained content changed; originals not released')
            for x in r['items']:
                b=path(x['backup'])
                if b.exists():
                    if digest(b)!=x['sha256'] or b.stat().st_nlink!=1:raise RuntimeError('backup changed')
                    os.chmod(b,stat.S_IREAD|stat.S_IWRITE);b.unlink()
            r['status']='complete';r['recovered_after_interruption']=True;r['end_unix']=time.time();r['free_after']=shutil.disk_usage(ROOT).free
            r['allocated_saving_bytes']=sum(x['allocated'] for x in r['items'])-(sum(x['allocated'] for x in r['new_objects']) if r['kind']=='dedup' else sum(x['new_allocated'] for x in r['items']))
            save(receipt,r)
        else:
            restore_batch(r)
            for x in r['items']:
                if digest(path(x['path']))!=x['sha256']:raise RuntimeError('rollback readback mismatch')
            r['status']='rolled_back';save(receipt,r)
            receipt.rename(receipt.with_name(receipt.stem+f'-recovered-{time.time_ns()}.json'))
        log({'event':'transaction_recovered','id':r['id'],'outcome':r['status']})
        print(r['id'],r['status'])
