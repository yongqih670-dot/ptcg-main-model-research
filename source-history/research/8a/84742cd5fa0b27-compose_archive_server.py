"""Keep V15 owned source/census/hash code; add bounded byte-range exports."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
old=(ROOT.parent/'v15_20261108_remaining_cpu_archive/server_readonly.py').read_text(encoding='utf-8')
prefix=old.split("pid=os.getpid();ticks=")[0]
prefix=prefix.replace('resource.RLIMIT_CPU,(600,600)','resource.RLIMIT_CPU,(1800,1800)')
prefix=prefix.replace(" ticket=json.loads(original_path(root,'ticket.json').read_text())", " ticket=json.loads(original_path(root,'ticket.json').read_text())\n for name,key in [('B4_SCOPE.json','scope_sha256'),('B4_AUTHORITY.json','authority_sha256')]:\n  if hashlib.sha256(original_path(root,'packet/'+name).read_bytes()).hexdigest()!=P[key]:raise ValueError('New scope/authority binding differs')")
suffix=r'''
import gzip
pid=os.getpid();ticks=pathlib.Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19]
emit('READY',pid=pid,start_ticks=ticks,nonce=P['nonce'],uid=os.getuid(),CUDA_VISIBLE_DEVICES='',cores=len(os.sched_getaffinity(0)),server_files_written=0)
guard()
if P['action']=='census':
 for spec in P['sources']:emit('CENSUS',case=spec['case'],manifest_sha256=spec['manifest_sha256'],rows=census(spec))
elif P['action']=='hash_shard':
 root=source(P['source']);known=set(P['known_hashes']);rows=[]
 for expected in P['rows']:
  path=original_path(root,expected['path']);before=ident(path)
  if before!=expected['identity'] or before[2]!=expected['bytes']:raise ValueError('Original changed after census')
  h=hashlib.sha256()
  for block in chunks(path):h.update(block)
  digest=h.hexdigest()
  if ident(path)!=before:raise ValueError('Original changed during full hash')
  row={**expected,'sha256':digest,'full_server_hash_verified':True,'missing_original_exported':digest not in known}
  emit('HASHED_FILE',**row);rows.append(row)
 emit('SHARD_COMPLETE',case=P['source']['case'],shard_id=P['shard_id'],request_rows_sha256=P['request_rows_sha256'],rows=rows,read_bytes=READ)
elif P['action']=='export_ranges':
 root=source(P['source']);assert 0<=sum(part['bytes'] for part in P['parts'])<=8*2**20
 for part in P['parts']:
  row=part['row'];path=original_path(root,row['path']);before=ident(path);offset=part['offset'];left=part['bytes']
  assert before==row['identity'] and before[2]==row['bytes'] and row['full_server_hash_verified'] and row['missing_original_exported']
  assert 0<=offset<=row['bytes'] and 0<=left<=8*2**20 and offset+left<=row['bytes']
  if offset==0:emit('FILE',**row)
  with path.open('rb') as stream:
   stream.seek(offset)
   while left:
    guard();block=stream.read(min(2**20,left));assert block,'Truncated range'
    READ+=len(block);assert READ<=P['work_bytes_upper']
    target=START+READ/(4*2**20)
    while time.monotonic()<target:time.sleep(min(.05,target-time.monotonic()));guard()
    encoded=gzip.compress(block,compresslevel=3,mtime=0)
    emit('DATA',sha256=row['sha256'],offset=offset,codec='gzip',raw_chunk_bytes=len(block),raw_chunk_sha256=hashlib.sha256(block).hexdigest(),gzip_chunk_sha256=hashlib.sha256(encoded).hexdigest(),data=base64.b64encode(encoded).decode())
    offset+=len(block);left-=len(block)
  assert ident(path)==before,'Original changed during range export'
  emit('RANGE_END',sha256=row['sha256'],offset=offset,identity=before)
  if offset==row['bytes']:emit('FILE_END',sha256=row['sha256'],bytes=row['bytes'])
 emit('EXPORT_COMPLETE',read_bytes=READ)
else:raise ValueError('Only metadata census/full SHA/bounded byte export roles')
emit('TERMINAL',exitcode=0,nonce=P['nonce'],pid=pid,start_ticks=ticks,server_files_written=0,read_bytes=READ,wall_seconds=time.monotonic()-START)
'''
(ROOT/'serial_archive_server.py').write_text(prefix+suffix,encoding='utf-8')
print('V15_READ_HASH_CENSUS_COMPOSED_WITH_RANGE_EXPORT')
