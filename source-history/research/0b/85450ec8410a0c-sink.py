from common import *
import base64,zlib
from accepted_client import Sink
def unpack(row):
    assert row['codec']=='gzip' and 0<row['raw_chunk_bytes']<=2**20
    encoded=base64.b64decode(row['data'],validate=True)
    assert len(encoded)<=2**20+4096 and hashlib.sha256(encoded).hexdigest()==row['gzip_chunk_sha256']
    decoder=zlib.decompressobj(16+zlib.MAX_WBITS);raw=decoder.decompress(encoded,row['raw_chunk_bytes']+1)
    assert decoder.eof and not decoder.unconsumed_tail and not decoder.unused_data
    assert len(raw)==row['raw_chunk_bytes'] and hashlib.sha256(raw).hexdigest()==row['raw_chunk_sha256']
    return raw
class GzipSink(Sink):
    def data(self,row):
        raw=unpack(row);return super().data({**row,'data':base64.b64encode(raw).decode()})

