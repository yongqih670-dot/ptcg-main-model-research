"""CPU-tested forward candidate; NOT installed in the failed real GPU case.

Bound decoded bytes, actual retained bytes, queue, live RAM and physical gzip bytes
separately. Retain every original stdout/stderr byte losslessly in the gzip stream.
"""
import collections,gzip,json,os,queue,threading,time
from pathlib import Path

class Audit:
    def __init__(self,path=None,max_bytes=None,write_hook=None,decoded_limit=256*2**20,physical_limit=32*2**20,retained_limit=2*2**20):
        self.path=Path(path) if path else None;self.decoded_limit=max_bytes if max_bytes is not None else decoded_limit
        self.physical_limit=physical_limit;self.retained_limit=retained_limit
        self.bytes=0;self.physical_bytes=0;self.retained_bytes=0;self.queue_high_watermark=0
        self.query_count=0;self.all_query_children_reaped=True;self.maximum_query_record_bytes=0;self.maximum_inventory_record_bytes=0
        self._records=collections.deque();self.errors=[];self.pending_since=None
        self.q=queue.Queue(16);self.stop=threading.Event();self.write_hook=write_hook;self.thread=None
        if self.path:
            self.thread=threading.Thread(target=self._write,name='bounded-lossless-gzip-diagnostics',daemon=True);self.thread.start()
    @property
    def records(self):return [r for r,_ in self._records]
    def _write(self):
        try:
            with self.path.open('xb') as file:
                with gzip.GzipFile(filename='',mode='wb',fileobj=file,compresslevel=3,mtime=0) as zipped:
                    while True:
                        try:data=self.q.get(timeout=.05)
                        except queue.Empty:
                            if self.stop.is_set():break
                            continue
                        self.pending_since=time.monotonic()
                        if self.write_hook:self.write_hook()
                        # Reserve worst-case raw record expansion + footer BEFORE write.
                        # Do not depend on an optimistic compression-ratio forecast.
                        if file.tell()+len(data)+1024>self.physical_limit:raise RuntimeError('Physical diagnostic quota reserve reached')
                        zipped.write(data);zipped.flush();file.flush()
                        self.physical_bytes=file.tell();self.pending_since=None;self.q.task_done()
                file.flush();os.fsync(file.fileno());self.physical_bytes=file.tell()
                if self.physical_bytes>self.physical_limit:raise RuntimeError('Physical diagnostic quota exceeded')
        except BaseException as error:self.errors.append(type(error).__name__+': '+str(error))
    def health(self):
        if self.errors:raise RuntimeError('Diagnostic writer failed: '+self.errors[0])
        if self.pending_since is not None and time.monotonic()-self.pending_since>1:raise RuntimeError('Diagnostic writer exceeded1second; fail closed')
    def emit(self,value):
        self.health();data=(json.dumps(value,separators=(',',':'),ensure_ascii=True)+'\n').encode()
        if len(data)>1024*1024:raise RuntimeError('Diagnostic individual record exceeds1MiB')
        if self.bytes+len(data)>self.decoded_limit:raise RuntimeError('Diagnostic memory limit reached (decoded stream quota)')
        self.bytes+=len(data)
        if value.get('event')=='query':
            self.query_count+=1;self.maximum_query_record_bytes=max(self.maximum_query_record_bytes,len(data))
            self.all_query_children_reaped &= bool(value.get('reaped') and value.get('readers_joined'))
        if value.get('event')=='complete_inventory':self.maximum_inventory_record_bytes=max(self.maximum_inventory_record_bytes,len(data))
        self._records.append((value,len(data)));self.retained_bytes+=len(data)
        while self.retained_bytes>self.retained_limit and self._records:
            _,n=self._records.popleft();self.retained_bytes-=n
        if self.thread:
            try:self.q.put_nowait(data)
            except queue.Full:raise RuntimeError('Diagnostic queue full; fail closed')
            self.queue_high_watermark=max(self.queue_high_watermark,self.q.qsize())
    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=2)
            if self.thread.is_alive():raise RuntimeError('Diagnostic writer cleanup exceeded2seconds')
        self.health()
