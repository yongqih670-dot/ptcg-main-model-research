"""Bounded opaque-byte XOR alignment. No tensors or learning state."""
import base64,hashlib,math,zlib
import numpy as np
SEGMENT=64*1024
RADIUS=512*1024
MAX_CHUNK=1024*1024

def encode(raw,window,window_start,target_offset,base_size):
 """One bounded base window, sampled alignment, exact XOR and zlib fallback."""
 if not 0<len(raw)<=MAX_CHUNK or not 0<=window_start<base_size or window_start+len(window)>base_size:raise ValueError('Bounded raw/base window required')
 target=np.frombuffer(raw,dtype=np.uint8);prior=np.frombuffer(window,dtype=np.uint8);delta=np.empty(len(raw),dtype=np.uint8);offsets=[]
 for start in range(0,len(raw),SEGMENT):
  length=min(SEGMENT,len(raw)-start);position=target_offset+start
  low=max(window_start,0,position-RADIUS);high=min(window_start+len(window)-length,base_size-length,position+RADIUS)
  if low>high:raise ValueError('No bounded base segment available')
  starts=np.arange(((low+63)//64)*64,(high//64)*64+1,64,dtype=np.int64)
  # Boundaries remain valid when the two complete files differ in length.
  extra=[low,high]
  if low<=position<=high:extra.append(position)
  starts=np.unique(np.concatenate((starts,np.asarray(extra,dtype=np.int64))))
  samples=np.concatenate([np.arange(byte,length,1024,dtype=np.int64) for byte in range(min(4,length))])
  scores=np.count_nonzero(prior[(starts-window_start)[:,None]+samples[None,:]]==target[start+samples][None,:],axis=1)
  best=np.lexsort((np.abs(starts-position),-scores))[0];offset=int(starts[best]);offsets.append(offset)
  delta[start:start+length]=np.bitwise_xor(target[start:start+length],prior[offset-window_start:offset-window_start+length])
 shifted=zlib.compress(delta.tobytes(),1)
 # Preserve the efficient same-offset candidate if sample alignment was poor.
 if window_start<=target_offset and target_offset+len(raw)<=window_start+len(window):
  aligned=zlib.compress(np.bitwise_xor(target,prior[target_offset-window_start:target_offset-window_start+len(raw)]).tobytes(),1)
  if len(aligned)<=len(shifted):return aligned,[target_offset+s for s in range(0,len(raw),SEGMENT)]
 return shifted,offsets

def frame(raw,packed,offsets,target_offset,base_size,base_sha):
 return {'codec':'zlib-xor-shift','offset':target_offset,'raw_bytes':len(raw),'raw_sha256':hashlib.sha256(raw).hexdigest(),
         'base_bytes':base_size,'base_sha256':base_sha,'segment_bytes':SEGMENT,'base_offsets':offsets,
         'packed_sha256':hashlib.sha256(packed).hexdigest(),'base64':base64.b64encode(packed).decode()}

def reconstruct(result,base,base_sha):
 if result.get('codec')!='zlib-xor-shift' or result.get('base_sha256')!=base_sha or result.get('base_bytes')!=len(base):raise ValueError('Base identity differs')
 size=result.get('raw_bytes');position=result.get('offset');offsets=result.get('base_offsets')
 if type(size) is not int or not 0<size<=MAX_CHUNK or type(position) is not int or position<0 or result.get('segment_bytes')!=SEGMENT or not isinstance(offsets,list) or len(offsets)!=math.ceil(size/SEGMENT):raise ValueError('Bounded shifted frame differs')
 if not isinstance(result.get('base64'),str) or len(result['base64'])>2*MAX_CHUNK:raise ValueError('Encoded archive chunk envelope differs')
 packed=base64.b64decode(result['base64'],validate=True)
 if hashlib.sha256(packed).hexdigest()!=result['packed_sha256']:raise ValueError('Shifted wire checksum differs')
 decoder=zlib.decompressobj();data=decoder.decompress(packed,MAX_CHUNK+1)
 if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or len(data)!=size:raise ValueError('Shifted decompression envelope differs')
 delta=np.frombuffer(data,dtype=np.uint8);prior=np.frombuffer(base,dtype=np.uint8);original=np.empty(size,dtype=np.uint8)
 for number,offset in enumerate(offsets):
  start=number*SEGMENT;length=min(SEGMENT,size-start);expected=position+start
  if type(offset) is not int or not 0<=offset<=len(base)-length or abs(offset-expected)>RADIUS:raise ValueError('Shifted base segment escaped its bounded window')
  original[start:start+length]=np.bitwise_xor(delta[start:start+length],prior[offset:offset+length])
 raw=original.tobytes()
 if hashlib.sha256(raw).hexdigest()!=result['raw_sha256']:raise ValueError('Reconstructed original chunk differs')
 normal=zlib.compress(raw,1)
 return dict(result,codec='zlib',base64=base64.b64encode(normal).decode(),packed_sha256=hashlib.sha256(normal).hexdigest())
