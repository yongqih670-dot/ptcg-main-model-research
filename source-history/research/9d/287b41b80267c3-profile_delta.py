"""Bounded read-only wire-compression profile of two actual archived states."""
import gzip,hashlib,json,os,sys,time,zlib
from pathlib import Path
import numpy as np,psutil
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from archive_index import extended
from performance import read
process=psutil.Process();process.cpu_affinity([process.cpu_affinity()[0]])
if psutil.virtual_memory().available<8*2**30:raise MemoryError('Host8GiB reserve')
start=time.monotonic();input_spec=read(ROOT/'INPUT_SOURCES.json')['B'];archive=ROOT.parents[4]/'runs'/input_spec['run_id']/'online-archive';rows=[];seen=set()
for path in sorted((archive/input_spec['run_id']/'acks').glob('*.json'),reverse=True):
 ack=read(path)
 if ack['object'].startswith('objects/model-') and ack['sha256'] not in seen:
  seen.add(ack['sha256']);rows.append(ack)
pair=next(((a,b) for i,a in enumerate(rows) for b in rows[i+1:] if a['bytes']==b['bytes']),None)
if pair is None:raise ValueError('No two actual same-size archived model states')
a,b=pair;left=extended(archive)/a['archive_relative'];right=extended(archive)/b['archive_relative'];h1=hashlib.sha256();h2=hashlib.sha256();raw=plain=delta=selected=0;chunks=0
with gzip.open(left,'rb') as x,gzip.open(right,'rb') as y:
 while block:=x.read(2**20):
  other=y.read(len(block))
  if len(other)!=len(block):raise ValueError('Archived model lengths differ')
  h1.update(block);h2.update(other);xor=np.bitwise_xor(np.frombuffer(block,dtype=np.uint8),np.frombuffer(other,dtype=np.uint8)).tobytes()
  old_size=len(zlib.compress(block,1));new_size=len(zlib.compress(xor,1));plain+=old_size;delta+=new_size;selected+=min(old_size,new_size);raw+=len(block);chunks+=1
  if not np.array_equal(np.bitwise_xor(np.frombuffer(xor,dtype=np.uint8),np.frombuffer(other,dtype=np.uint8)),np.frombuffer(block,dtype=np.uint8)):raise ValueError('Lossless raw reconstruction failed')
  target=2*raw/(4*2**20)
  while time.monotonic()-start<target:
   if time.monotonic()-start>120:raise TimeoutError('Finite120s compression profile')
   time.sleep(min(.05,target-(time.monotonic()-start)))
  if psutil.virtual_memory().available<8*2**30 or process.memory_info().rss>512*2**20:raise MemoryError('Read-only profile envelope')
 if y.read():raise ValueError('Second original has extra bytes')
if (h1.hexdigest(),h2.hexdigest())!=(a['sha256'],b['sha256']):raise ValueError('Original archived full-byte checksum differs')
result={'status':'PASS','scope':'read-only two real same-size original B model/Adam byte streams; not a timing benchmark','raw_bytes':raw,'plain_zlib_bytes':plain,'xor_zlib_bytes':delta,'fallback_min_bytes':selected,'packed_byte_reduction':1-selected/plain,'chunks':chunks,'lossless_full_original_hashes':[a['sha256'],b['sha256']],'wall_seconds':time.monotonic()-start,'RSS_bytes':process.memory_info().rss,'science_credit':0}
with (ROOT/'reports/ACTUAL_DELTA_PROFILE.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
print(json.dumps(result))
