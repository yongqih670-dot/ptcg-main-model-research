"""Full original-byte closeout of one terminal case; no old writes/evictions."""
import hashlib,json,os,struct,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
r.bind('candidate');r.live();r.guard(120)
from ptcg_lab.io import atomic_json
from ptcg_lab.fo_v2.durable import Capacity,identity,safe
from ptcg_lab.fo_v2.transactional import TransactionalObjects
from ptcg_lab.fo_v2.io_budget import ReadEnvelope
from archive_session import EngineeringOutbox,drain
request=json.loads((r.ROOT/'ARCHIVE_REQUEST.json').read_text());case=request['case']
if not case.startswith('framework-v10-') or '/' in case or '\\' in case or case==r.TICKET['case']:raise ValueError('Only another completed V4 case may be sealed')
source=r.PROJECT/'engineering'/case
if source.is_symlink() or source.resolve()!=source or source.stat().st_uid!=os.getuid():raise ValueError('Original new-case root identity differs')
ticket=json.loads((source/'ticket.json').read_text())
if ticket['case']!=case or ticket['manifest_sha256']!=request['manifest_sha256'] or ticket['science_credit']!=0:raise ValueError('Original engineering case binding differs')
import subprocess
props=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,LoadState'],capture_output=True,text=True,timeout=5)
terminal=dict(x.split('=',1) for x in props.stdout.splitlines() if '=' in x)
if terminal.get('LoadState')=='not-found':
 old=json.loads((source/'result.json').read_text())
 old_group=Path('/sys/fs/cgroup/user.slice')/('user-'+str(os.getuid())+'.slice')/('user@'+str(os.getuid())+'.service')/'app.slice'/ticket['unit']
 if old['terminal']['MainPID']!='0' or old_group.exists() and any(p.read_text().split() for p in old_group.rglob('cgroup.procs')):raise ValueError('Old absent-unit terminal/cgroup proof incomplete')
 terminal.update(MainPID='0',ControlGroup='',proof='original terminal receipt + currently absent/empty owned cgroup',systemctl_returncode=props.returncode)
if terminal.get('MainPID')!='0' or terminal.get('ControlGroup'):raise ValueError('Never archive an active case')
work=r.ROOT/r.TICKET['case'];work.mkdir()
capacity=Capacity(work,256*2**30,retained_bytes=sum(r.TICKET['initial_capacity_bytes'].values()))
last=0
def guard():
 global last
 if time.monotonic()-last>2:r.guard(60);last=time.monotonic()
reader=ReadEnvelope(4*2**20,stop=guard)
objects=TransactionalObjects(work,capacity,reader=reader,stop=guard)
outbox=EngineeringOutbox(work,hash_evidence=objects.evidence,optimizations={'outbox_cache':True});outbox._candidate_queue_index=True;outbox._candidate_delta_transport=True
known={x['sha256']:x['bytes'] for x in request['known_local_hashes']};records=[];fresh={};new_bytes=0
small_locations={};bundle=bytearray();bundle_rows=[];bundle_refs=[]
SMALL_MAX=2**20;BUNDLE_MAX=4*2**20

def flush_bundle():
 global bundle,bundle_rows,new_bytes
 if not bundle:return
 data=bytes(bundle);ref=objects.put(lambda stream:stream.write(data),len(data),'data')
 if ref['bytes']!=len(data) or ref['sha256']!=hashlib.sha256(data).hexdigest():raise ValueError('Original-byte bundle copy differs')
 outbox.queue(ref['path'],ref['sha256']);new_bytes+=ref['bytes'];bundle_refs.append(ref)
 for row in bundle_rows:row['bundle_reference']=ref
 bundle=bytearray();bundle_rows=[]
try:
 for path in sorted(source.rglob('*')):
  if path.is_symlink():raise ValueError('Linked file in immutable engineering closeout')
  if not path.is_file():continue
  relative=path.relative_to(source).as_posix();safe(source,relative);before=identity(path)
  if before[2]>128*2**20:raise ValueError('Original per-file archive envelope exceeded')
  content=None
  if before[2]<=SMALL_MAX:
   with reader.open(path) as stream:content=stream.read(before[2]+1)
   if len(content)!=before[2]:raise ValueError('Small original size differs')
   digest=hashlib.sha256(content).hexdigest()
  else:digest=reader.sha256(path)
  if identity(path)!=before:raise ValueError('Terminal engineering file changed during independent full hash')
  row={'path':relative,'sha256':digest,'bytes':before[2],'full_server_hash_verified':True}
  if known.get(digest)==before[2]:row['retention']='reuse_independently_verified_local_original_hash'
  elif content is not None:
   if digest not in small_locations:
    if len(bundle)+8+len(content)>BUNDLE_MAX:flush_bundle()
    bundle.extend(struct.pack('<Q',len(content)));offset=len(bundle);bundle.extend(content)
    row.update(retention='new_bundled_original_full_hash_ACK_required',bundle_offset=offset)
    small_locations[digest]=row;bundle_rows.append(row)
   else:
    original=small_locations[digest];row.update(retention='new_bundled_original_full_hash_ACK_required',bundle_offset=original['bundle_offset'])
    if 'bundle_reference' in original:row['bundle_reference']=original['bundle_reference']
    else:bundle_rows.append(row)
  else:
   if digest not in fresh:
    def copy(stream):
     with reader.open(path) as src:
      while data:=src.read(2**20):stream.write(data)
    ref=objects.put(copy,max(1,before[2]),'data')
    if ref['sha256']!=digest or ref['bytes']!=before[2] or identity(path)!=before:raise ValueError('New closeout copy differs')
    fresh[digest]=ref;outbox.queue(ref['path'],ref['sha256']);new_bytes+=ref['bytes']
   row.update(retention='new_full_hash_ACK_required',new_reference=fresh[digest])
  records.append(row)
  if len(records)%100==0:atomic_json(work/'closeout-progress.json',{'source_case':case,'files_hashed':len(records),'bytes_hashed':reader.total,'science_credit':0})
 flush_bundle()
 manifest={'schema':2,'source_case':case,'original_source_manifest_sha256':request['manifest_sha256'],'terminal_identity':terminal,'files':records,'small_original_bundles':bundle_refs,'small_bundle_format':'repeated little-endian uint64 original length followed by exact original bytes; catalog offsets point after headers',
           'all_original_server_bytes_freshly_hashed':True,'original_source_unchanged':True,'originals_evicted':0,'science_credit':0}
 atomic_json(work/'complete-original-byte-catalog.json',manifest)
 catalog=work/'complete-original-byte-catalog.json'
 ref=objects.put(lambda stream:stream.write(catalog.read_bytes()),catalog.stat().st_size,'data');outbox.queue(ref['path'],ref['sha256'])
 result=drain(outbox)
 own_identities={row['object']:{'sha256':row['sha256'],'bytes':row['bytes'],'identity':list(identity(work/row['object']))} for row in outbox.records()}
 r.write_summary({'status':'PASS','catalog_schema':2,'small_original_bundle_references':bundle_refs,'small_original_file_count':sum('bundle_reference' in row for row in records),'archived_source_case':case,'all_original_file_count':len(records),'all_original_bytes':sum(x['bytes'] for x in records),'new_unique_bytes_copied':new_bytes,
                  'catalog_reference':ref,'actual_full_ACK':result,'source_retained':True,'server_fresh_full_hash_bytes':reader.total,'new_data_retained_bytes':sum(p.stat().st_size for p in work.rglob('*') if p.is_file()),'own_full_ACK_object_identities':own_identities})
finally:objects.close()
