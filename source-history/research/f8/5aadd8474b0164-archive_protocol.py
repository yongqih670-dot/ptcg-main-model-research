"""Exact terminal-source census, fixed bounded shards, no algorithm changes."""
import hashlib,json,math,re
from pathlib import PurePosixPath
READ_RATE=4*2**20
SHARD_WORK_MAX=128*2**20
PER_FILE_WORK=64*2**10
FILE_MAX=128*2**20
JOB_WHOLE_MAX=180
ORIGINAL_CPU_JOB_MAX=1800

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def safe_name(name):
 if not isinstance(name,str) or not name or '\\' in name or any(ord(c)<32 for c in name):raise ValueError('Invalid original path')
 path=PurePosixPath(name)
 if path.is_absolute() or '..' in path.parts or str(path)!=name:raise ValueError('Escaping/noncanonical original path')
 return name
def validate_rows(rows,hashed=False):
 seen=set()
 for row in rows:
  name=safe_name(row['path'])
  if name in seen or type(row['bytes']) is not int or not 0<=row['bytes']<=FILE_MAX:raise ValueError('Duplicate/invalid original file')
  seen.add(name)
  if not isinstance(row['identity'],list) or len(row['identity'])!=7 or row['identity'][2]!=row['bytes']:raise ValueError('Original inode identity differs')
  if hashed and (not re.fullmatch('[0-9a-f]{64}',row.get('sha256','')) or row.get('full_server_hash_verified') is not True):raise ValueError('Fresh full original SHA missing')
 if len(rows)>10000:raise ValueError('Census envelope exceeded')
 return True
def plan(rows):
 validate_rows(rows);shards=[];group=[];weight=0
 for row in sorted(rows,key=lambda x:x['path']):
  work=2*row['bytes']+PER_FILE_WORK
  if work>SHARD_WORK_MAX:raise ValueError('One original cannot fit shard')
  if group and (weight+work>SHARD_WORK_MAX or len(group)>=1000):
   shards.append({'id':len(shards),'rows':group,'work_bytes_upper':weight});group=[];weight=0
  group.append(row);weight+=work
 if group:shards.append({'id':len(shards),'rows':group,'work_bytes_upper':weight})
 for shard in shards:
  shard['predicted_seconds_with30pct_and60s_start_close']=math.ceil(shard['work_bytes_upper']/READ_RATE*1.3+60)
  shard['sha256']=digest(shard['rows'])
  if shard['predicted_seconds_with30pct_and60s_start_close']>JOB_WHOLE_MAX:raise ValueError('Shard does not fit bounded job')
 return shards
def complete(initial,final,shards,results):
 validate_rows(initial);validate_rows(final)
 if initial!=final or len(shards)!=len(results):raise ValueError('Source census changed or shard missing')
 actual=[]
 for shard,result in zip(shards,results):
  if result['shard_id']!=shard['id'] or result['request_rows_sha256']!=shard['sha256']:raise ValueError('Wrong shard binding')
  rows=result['rows'];validate_rows(rows,True)
  if len(rows)!=len(shard['rows']) or [{k:r[k] for k in expected} for r,expected in zip(rows,shard['rows'])]!=shard['rows']:raise ValueError('Shard original inventory differs')
  if result['read_bytes']>shard['work_bytes_upper'] or not result['all_exact_local_bytes_verified']:raise ValueError('I/O envelope or independent original proof failed')
  actual.extend(rows)
 if sorted(r['path'] for r in actual)!=sorted(r['path'] for r in initial):raise ValueError('Missing or overlapping final originals')
 return {'files':sorted(actual,key=lambda x:x['path']),'all_original_server_bytes_freshly_hashed':True,'all_exact_local_original_bytes_verified':True,'census_exact':True,'originals_evicted':0,'science_credit':0}
