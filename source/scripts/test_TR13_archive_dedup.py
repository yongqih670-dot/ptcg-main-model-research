"""Real gzip/ACK receiver test: same bytes under two names transfer once."""
import base64
import hashlib
from pathlib import Path
import sys
import tempfile
import zlib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.archive_outbox import drain_once
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.io import atomic_json,utcnow

data=b'tr13-full-byte-dedup-test\n'*4096;digest=hashlib.sha256(data).hexdigest()
rows=[{'run_id':'tr13-dedup-test-run','lease_epoch':1,'sequence':i,'object':name,'sha256':digest,'bytes':len(data)}
      for i,name in enumerate([f'objects/data-{digest}.bin','rollouts/v0015-s000700.pt'])]
class Stream:
    def __init__(self):self.acks={};self.chunks=0
    def request(self,op,body=None,timeout=None):
        if op=='archive_pending':
            pending=[r for r in rows if r['sequence'] not in self.acks]
            return {'objects':pending[:1],'pending_objects':len(pending)}
        if op=='archive_ack':self.acks[body['ack']['sequence']]=body['ack'];return {'acknowledged':True}
        if op=='archive_chunk':
            self.chunks+=1;part=data[body['offset']:body['offset']+body['count']];packed=zlib.compress(part,1)
            return {'sequence':body['object_sequence'],'offset':body['offset'],'raw_bytes':len(part),
                    'raw_sha256':hashlib.sha256(part).hexdigest(),'codec':'zlib','packed_sha256':hashlib.sha256(packed).hexdigest(),
                    'base64':base64.b64encode(packed).decode()}
        raise ValueError(op)

(ROOT/'tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix='tr13-dedup-',dir=ROOT/'tmp') as folder:
    assert Path(folder).resolve().is_relative_to((ROOT/'tmp').resolve())
    stream=Stream();sources={}
    for _ in rows:drain_once(stream,Path(folder),'tr13-dedup-test-run',1,sources,storage_codec='gzip')
    assert stream.chunks==1 and len(stream.acks)==2
    for ack in stream.acks.values():assert verify_archive(folder,ack)
atomic_json(ROOT/'research/autonomy/activations/TR13-volume-100000-20261030/archive-dedup-test.json',
    {'at':utcnow(),'passed':True,'full_raw_and_encoded_hash_verified':True,'names':2,'network_object_reads':stream.chunks,'distinct_fenced_ACKs':2})
print('PASS: two immutable names, one network object read, two original-byte verified ACKs.')
