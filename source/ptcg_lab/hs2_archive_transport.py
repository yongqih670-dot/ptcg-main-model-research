"""Disjoint official archive ranges with bounded writes and durable receipts."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import hashlib,json,os,threading,time,urllib.request,urllib.parse
from .io import atomic_json,read_json,sha256,utcnow


def download(url, destination, expected, deadline, progress, prefix=None):
    destination=Path(destination);assert not destination.exists() and destination.parent.resolve()==destination.parent
    parsed=urllib.parse.urlparse(url);assert parsed.scheme=='https' and parsed.hostname=='storage.googleapis.com'
    length=expected['bytes'];chunk=4*2**20;count=(length+chunk-1)//chunk
    target=destination.with_name(destination.name+'.'+expected['sha256'][:12]+'.range.partial')
    receipts=destination.with_name(destination.name+'.range-receipts');receipts.mkdir(mode=0o700,exist_ok=True)
    assert not receipts.is_symlink() and receipts.stat().st_uid==os.getuid()
    if not target.exists():
        fd=os.open(target,os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600)
        try:os.ftruncate(fd,length);os.fsync(fd)
        finally:os.close(fd)
    assert target.is_file() and not target.is_symlink() and target.stat().st_size==length and target.stat().st_uid==os.getuid()
    fd=os.open(target,os.O_RDWR|os.O_NOFOLLOW);limit_lock=threading.Lock();next_write=[time.monotonic()]
    def write_at(data,offset):
        # Bound aggregate writes across all streams to the existing4MiB/s
        # accounting envelope, including restored prefix bytes.
        with limit_lock:
            scheduled=max(next_write[0],time.monotonic());next_write[0]=scheduled+len(data)/(4*2**20)
        delay=scheduled-time.monotonic()
        if delay>0:time.sleep(delay)
        assert time.time()<deadline-60
        while data:
            n=os.pwrite(fd,data,offset);assert n>0;offset+=n;data=data[n:]
    complete=set();stored=0
    def commit(i,digest,size):
        os.fsync(fd);atomic_json(receipts/f'{i:06d}.json',{'archive_sha256':expected['sha256'],'index':i,'offset':i*chunk,'bytes':size,'sha256':digest,'at':utcnow()})
    try:
        for file in receipts.glob('*.json'):
            row=read_json(file);i=row['index'];assert 0<=i<count and row['archive_sha256']==expected['sha256'];size=min(chunk,length-i*chunk);assert row['bytes']==size
            assert hashlib.sha256(os.pread(fd,size,i*chunk)).hexdigest()==row['sha256'];complete.add(i);stored+=size
        if prefix:
            source=Path(prefix['path']);assert source.parent==destination.parent and source.is_file() and not source.is_symlink() and source.stat().st_size==prefix['bytes'] and sha256(source)==prefix['sha256']
            with source.open('rb') as stream:
                for i in range(min(count,prefix['bytes']//chunk)):
                    data=stream.read(chunk)
                    if i in complete:continue
                    assert len(data)==chunk;write_at(data,i*chunk);commit(i,hashlib.sha256(data).hexdigest(),len(data));complete.add(i);stored+=len(data)
        progress(stored)
        def transfer(i):
            begin=i*chunk;end=min(length,(i+1)*chunk)-1
            request=urllib.request.Request(url,headers={'Range':f'bytes={begin}-{end}'})
            digest=hashlib.sha256();done=0
            try:
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request,timeout=30) as response:
                    assert response.status==206 and response.headers.get('Content-Range')==f'bytes {begin}-{end}/{length}'
                    while True:
                        data=response.read(min(262144,end-begin+1-done)) if done<end-begin+1 else b''
                        if not data:break
                        write_at(data,begin+done);done+=len(data);digest.update(data)
                    assert done==end-begin+1
                commit(i,digest.hexdigest(),done);return done
            except Exception as exc:raise RuntimeError('Official range failed: '+type(exc).__name__) from None
        with ThreadPoolExecutor(max_workers=16) as pool:
            futures=[pool.submit(transfer,i) for i in range(count) if i not in complete]
            try:
                for future in as_completed(futures):stored+=future.result();progress(stored)
            except BaseException:
                for future in futures:future.cancel()
                raise
        os.fsync(fd);assert stored==length
    finally:os.close(fd)
    assert sha256(target)==expected['sha256'];target.replace(destination)
    return {'bytes':length,'sha256':expected['sha256'],'parallel_streams_max':16,'aggregate_write_limit_bytes_per_second':4*2**20,'original_partial_prefix_preserved':bool(prefix),'whole_archive_SHA_verified':True}
