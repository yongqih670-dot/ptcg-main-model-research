"""Optional lossless wire XOR; original stored bytes and ACK schema unchanged.

Only an earlier fully ACKed immutable file in the SAME writer lease may be
the base. Same-size models retain their accepted legacy path. Other large
model/data states use bounded byte alignment with original zlib fallback.
There is no learned tensor, hidden-state, gradient or cross-update math cache.
"""
import base64,hashlib,zlib
import numpy as np
from .archive_ack import safe_target
from .io import read_json
from .fo_v2.durable import identity
from .bounded_read import environment_read_context

def _legacy_chunk(outbox,sequence,offset,count,original):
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

def chunk(outbox,sequence,offset,count,original):
 row=read_json(outbox.root/'archive-outbox'/f'{sequence:08d}.json')
 if row['object'].startswith('objects/model-'):
  result=_legacy_chunk(outbox,sequence,offset,count,original)
  if outbox.__dict__.get('_delta_base_plans',{}).get(sequence) is not None:return result
 else:result=original(sequence,offset,count)
 if not row['object'].startswith(('objects/model-','objects/data-')) or not 16*2**20<=row['bytes']<=128*2**20:return result
 from .tr17_shift_codec import encode,frame,RADIUS
 from .tr17_byte_base_selector import choose
 stats=outbox.__dict__.setdefault('_delta_transport_stats',{'compared_chunks':0,'delta_chunks':0,'original_zlib_bytes':0,'actual_wire_bytes':0,'additional_base_read_bytes':0})
 plans=outbox.__dict__.setdefault('_shift_base_plans',{})
 if sequence not in plans:
  # The accepted sequential receiver indexes the most recently ACKed alias.
  # A later canonical alias must never be misrepresented as a sealed base.
  latest={}
  for old in outbox.records()[:sequence]:
   if outbox._ack(old) is not None:latest[old['sha256']]=old
  eligible=[old for old in latest.values() if old['object'].startswith(('objects/model-','objects/data-')) and 16*2**20<=old['bytes']<=128*2**20 and abs(old['bytes']-row['bytes'])<=RADIUS]
  def probe(record,start,size,key):
   ref={'path':record['object'],'sha256':record['sha256'],'bytes':record['bytes']};outbox.verified.verify(ref)
   path=safe_target(outbox.root,record['object']);before=identity(path);context=environment_read_context() or outbox.verified.reader
   if context is None:raise ValueError('Bounded read context required for opaque base probes')
   with context.open(path) as stream:stream.seek(start);data=stream.read(size)
   if identity(path)!=before or len(data)!=size:raise ValueError('Immutable original changed during bounded byte probe')
   stats[key]=stats.get(key,0)+len(data);return data
  plans[sequence],scores=choose(eligible,row['bytes'],lambda start,size:probe(row,start,size,'base_selection_target_probe_bytes'),lambda record,start,size:probe(record,start,size,'base_selection_base_probe_bytes'),encode,RADIUS)
  outbox.__dict__.setdefault('_shift_base_probe_scores',{})[sequence]=scores
  stats['base_selection_candidates_scored']=stats.get('base_selection_candidates_scored',0)+len(scores)
 base=plans[sequence]
 if base is None:return result
 ack=outbox._ack(base)
 if ack is None:raise ValueError('Shifted base lost its full original ACK')
 ref={'path':base['object'],'sha256':base['sha256'],'bytes':base['bytes']};outbox.verified.verify(ref)
 path=safe_target(outbox.root,base['object']);before=identity(path);lo=max(0,offset-RADIUS);hi=min(base['bytes'],offset+result['raw_bytes']+RADIUS);context=environment_read_context()
 with context.open(path) if context is not None else path.open('rb') as stream:
  stream.seek(lo);window=stream.read(hi-lo)
 if identity(path)!=before or len(window)!=hi-lo:raise ValueError('Shifted immutable base changed/truncated')
 ordinary=base64.b64decode(result['base64'],validate=True);raw=zlib.decompress(ordinary)
 if len(raw)!=result['raw_bytes'] or hashlib.sha256(raw).hexdigest()!=result['raw_sha256']:raise ValueError('Original chunk integrity differs before byte alignment')
 packed,offsets=encode(raw,window,lo,offset,base['bytes'])
 stats=outbox.__dict__.setdefault('_delta_transport_stats',{'compared_chunks':0,'delta_chunks':0,'original_zlib_bytes':0,'actual_wire_bytes':0,'additional_base_read_bytes':0})
 stats['compared_chunks']+=1;stats['original_zlib_bytes']+=len(ordinary);stats['additional_base_read_bytes']+=len(window)
 if len(packed)+1024>=len(ordinary):stats['actual_wire_bytes']+=len(ordinary);return result
 stats['delta_chunks']+=1;stats['actual_wire_bytes']+=len(packed);key='shifted_model_chunks' if row['object'].startswith('objects/model-') else 'shifted_data_chunks';stats[key]=stats.get(key,0)+1
 return dict(result,**frame(raw,packed,offsets,offset,base['bytes'],base['sha256']),base_sequence=base['sequence'],base_ACK_commit_id=ack['commit_id'],base_run_id=outbox.run_id,base_epoch=outbox.epoch)
