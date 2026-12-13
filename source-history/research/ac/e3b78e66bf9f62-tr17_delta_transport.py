"""Optional lossless wire XOR; original stored bytes and ACK schema unchanged.

Only a same-size earlier fully ACKed model in the SAME writer lease may be
the base. Each chunk falls back to the original zlib bytes if XOR is larger.
There is no learned tensor, hidden-state, gradient or cross-update math cache.
"""
import base64,hashlib,zlib
import numpy as np
from .archive_ack import safe_target
from .io import read_json
from .fo_v2.durable import identity
from .bounded_read import environment_read_context

def chunk(outbox,sequence,offset,count,original):
 result=original(sequence,offset,count)
 row=read_json(outbox.root/'archive-outbox'/f'{sequence:08d}.json')
 if not row['object'].startswith('objects/model-'):return result
 plans=outbox.__dict__.setdefault('_delta_base_plans',{})
 if sequence not in plans:
  plans[sequence]=next((old for old in reversed(outbox.records()[:sequence]) if old['object'].startswith('objects/model-') and old['bytes']==row['bytes'] and outbox._ack(old)),None)
 base=plans[sequence]
 if base is None:return result
 ack=outbox._ack(base)
 if ack is None:raise ValueError('Delta base lost its original full ACK')
 ref={'path':base['object'],'sha256':base['sha256'],'bytes':base['bytes']}
 outbox.verified.verify(ref)  # re-stat full inode/ctime evidence; changed base rehashes
 path=safe_target(outbox.root,base['object']);before=identity(path);context=environment_read_context()
 with context.open(path) if context is not None else path.open('rb') as stream:
  stream.seek(offset);prior=stream.read(result['raw_bytes'])
 if identity(path)!=before or len(prior)!=result['raw_bytes']:raise ValueError('Delta base changed/truncated during read')
 raw=zlib.decompress(base64.b64decode(result['base64'],validate=True))
 if len(raw)!=result['raw_bytes'] or hashlib.sha256(raw).hexdigest()!=result['raw_sha256']:raise ValueError('Original wire chunk integrity differs')
 delta=np.bitwise_xor(np.frombuffer(raw,dtype=np.uint8),np.frombuffer(prior,dtype=np.uint8)).tobytes();packed=zlib.compress(delta,1)
 ordinary=base64.b64decode(result['base64'],validate=True)
 stats=outbox.__dict__.setdefault('_delta_transport_stats',{'compared_chunks':0,'delta_chunks':0,'original_zlib_bytes':0,'actual_wire_bytes':0,'additional_base_read_bytes':0})
 stats['compared_chunks']+=1;stats['original_zlib_bytes']+=len(ordinary);stats['additional_base_read_bytes']+=len(prior)
 if len(packed)+512>=len(ordinary):stats['actual_wire_bytes']+=len(ordinary);return result
 stats['delta_chunks']+=1;stats['actual_wire_bytes']+=len(packed)
 return dict(result,codec='zlib-xor',base64=base64.b64encode(packed).decode(),packed_sha256=hashlib.sha256(packed).hexdigest(),
             base_sha256=base['sha256'],base_bytes=base['bytes'],base_sequence=base['sequence'],base_ACK_commit_id=ack['commit_id'],base_run_id=outbox.run_id,base_epoch=outbox.epoch)
