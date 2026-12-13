"""Opaque-byte base selection, eight bounded probes, at most16 candidates."""
PROBES=8
PROBE_BYTES=64*1024
MAX_BASES=16

def cohort(candidates,target_size):
 rows=sorted(candidates,key=lambda x:x['sequence'])
 if len(rows)<=MAX_BASES:return rows
 preferred=[*rows[:4],*rows[-8:],*sorted(rows,key=lambda x:(abs(x['bytes']-target_size),-x['sequence']))[:4]]
 result=[];seen=set()
 for row in [*preferred,*reversed(rows)]:
  if row['sequence'] not in seen:result.append(row);seen.add(row['sequence'])
  if len(result)==MAX_BASES:break
 return result

def choose(candidates,target_size,read_target,read_base,encode,radius):
 import zlib
 rows=cohort(candidates,target_size)
 if not rows:return None,[]
 if len(rows)==1:return rows[0],[]
 probes=[]
 for number in range(PROBES):
  offset=((target_size*number//PROBES)//PROBE_BYTES)*PROBE_BYTES
  size=min(PROBE_BYTES,target_size-offset);raw=read_target(offset,size)
  if len(raw)!=size:raise ValueError('Bounded target probe truncated')
  probes.append((offset,raw,len(zlib.compress(raw,1))))
 scores=[]
 for row in rows:
  score=0
  for offset,raw,ordinary in probes:
   lo=max(0,offset-radius);hi=min(row['bytes'],offset+len(raw)+radius)
   window=read_base(row,lo,hi-lo)
   if len(window)!=hi-lo:raise ValueError('Bounded base probe truncated')
   packed,_=encode(raw,window,lo,offset,row['bytes']);score+=min(len(packed)+1024,ordinary)
  scores.append({'sequence':row['sequence'],'object':row['object'],'sha256':row['sha256'],'bytes':row['bytes'],'probe_wire_score':score})
 best=min(scores,key=lambda x:(x['probe_wire_score'],abs(x['bytes']-target_size),-x['sequence']))
 return next(row for row in rows if row['sequence']==best['sequence']),scores
