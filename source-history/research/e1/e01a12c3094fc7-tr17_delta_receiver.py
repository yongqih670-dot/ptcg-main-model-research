"""Lossless inverse before the unchanged original-byte gzip/ACK receiver."""
import base64,hashlib,zlib
import numpy as np
def reconstruct(result,base,base_sha256):
 if result['base_sha256']!=base_sha256 or len(base)!=result['base_bytes'] or not 0<=result['offset']<len(base) or not 0<result['raw_bytes']<=2**20 or result['offset']+result['raw_bytes']>len(base):raise ValueError('Delta base identity/offset/size differs')
 packed=base64.b64decode(result['base64'],validate=True)
 if hashlib.sha256(packed).hexdigest()!=result['packed_sha256']:raise ValueError('Delta encoded checksum differs')
 decoder=zlib.decompressobj();delta=decoder.decompress(packed,2**20+1)
 if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or len(delta)!=result['raw_bytes']:raise ValueError('Delta decompression envelope differs')
 offset=result['offset'];prior=memoryview(base)[offset:offset+len(delta)]
 raw=np.bitwise_xor(np.frombuffer(delta,dtype=np.uint8),np.frombuffer(prior,dtype=np.uint8)).tobytes()
 if hashlib.sha256(raw).hexdigest()!=result['raw_sha256']:raise ValueError('Delta reconstructed original chunk checksum differs')
 normal=zlib.compress(raw,1)
 return dict(result,codec='zlib',base64=base64.b64encode(normal).decode(),packed_sha256=hashlib.sha256(normal).hexdigest())

def inverse(result,row,base_sources,cache):
 from .archive_compressed import verify_archive
 from .archive_ack import archive_root,safe_target
 from .fo_v2.durable import identity
 source=(base_sources or {}).get(result['base_sha256'])
 if not isinstance(source,dict):raise ValueError('Delta base has no retained full original-byte ACK')
 ack=source['ack']
 if (result['base_run_id'],result['base_epoch'],result['base_sequence'],result['base_ACK_commit_id'])!=(row['run_id'],row['lease_epoch'],ack['sequence'],ack['commit_id']) or ack['run_id']!=row['run_id'] or ack['lease_epoch']!=row['lease_epoch'] or not 0<=ack['sequence']<row['sequence'] or ack['bytes']!=result['base_bytes'] or ack['bytes']!=row['bytes'] or not 0<=ack['bytes']<=128*2**20 or not row['object'].startswith('objects/model-') or not ack['object'].startswith('objects/model-'):raise ValueError('Delta base full ACK lease/sequence differs')
 path=safe_target(archive_root(source['archive_root']),ack['archive_relative']);before=identity(path)
 if cache.get('sha')!=ack['sha256'] or cache.get('identity')!=before or before[-1] is None:
  cache.clear();data=verify_archive(source['archive_root'],ack,collect=True)
  if identity(path)!=before:raise ValueError('Delta base changed during independent full reconstruction')
  cache.update(sha=ack['sha256'],identity=before,data=data)
 return reconstruct(result,cache['data'],ack['sha256'])
