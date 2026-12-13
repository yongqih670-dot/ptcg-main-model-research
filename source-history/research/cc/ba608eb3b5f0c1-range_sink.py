"""V15 durable Sink, V20 per-chunk gzip integrity; preserve offset across ranges."""
import base64,hashlib,zlib
from bounded_cpu_client import Sink

def unpack(row):
    if row['codec']!='gzip' or not 0<row['raw_chunk_bytes']<=2**20:raise ValueError('Gzip chunk envelope')
    encoded=base64.b64decode(row['data'],validate=True)
    if len(encoded)>2**20+4096 or hashlib.sha256(encoded).hexdigest()!=row['gzip_chunk_sha256']:raise ValueError('Wire chunk SHA')
    decoder=zlib.decompressobj(16+zlib.MAX_WBITS);raw=decoder.decompress(encoded,row['raw_chunk_bytes']+1)
    if not decoder.eof or decoder.unconsumed_tail or decoder.unused_data or len(raw)!=row['raw_chunk_bytes'] or hashlib.sha256(raw).hexdigest()!=row['raw_chunk_sha256']:raise ValueError('Raw chunk integrity')
    return raw

class RangeSink(Sink):
    def data(self,row):
        raw=unpack(row)
        return super().data({**row,'data':base64.b64encode(raw).decode()})
    def range_end(self,row):
        if self.current is None or row['sha256']!=self.current['sha256'] or row['identity']!=self.current['identity'] or row['offset']!=self.offset:raise ValueError('Range offset/identity')
        if self.stream:
            self.stream.flush()
            __import__('os').fsync(self.stream.fileno())
        return {'sha256':row['sha256'],'durable_partial_offset':self.offset,'complete_original':False}
