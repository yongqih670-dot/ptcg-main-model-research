"""Same fenced archive protocol; bounded queue work with reliable keepalives."""
import os,re,time,math
from .archive_outbox import ArchiveOutbox,identity
from .archive_ack import safe_target
from .archive_prefix import relative_path
from .fo_v2.durable import HashEvidence
from .fo_v2.io_budget import ReadEnvelope
from .io import atomic_json

def completion_reserve_seconds(pending_bytes,rate_floor=128*1024):
 """Leave measured archive drain time, one final bounded model and cold audit."""
 if type(pending_bytes) is not int or pending_bytes<0 or type(rate_floor) not in (int,float) or not math.isfinite(rate_floor) or not 0<rate_floor<=4*2**20:
  raise ValueError('Finite measured archive completion forecast required')
 return math.ceil(1.3*(pending_bytes+128*2**20)/rate_floor)+600

class PB2Outbox(ArchiveOutbox):
 def __init__(self,*args,hash_evidence=None,**kwargs):
  super().__init__(*args,**kwargs)
  self.verified=hash_evidence or HashEvidence(self.root,ReadEnvelope(4*2**20))
  if self.verified.root.resolve()!=self.root:raise ValueError('Archive evidence belongs to another writer/root')
 def _allowed(self,relative):
  if re.fullmatch(r'objects/(model|tail|data|manifest)-[0-9a-f]{64}\.bin',relative):
   from .pb2_scope import validate_remote
   from .io import read_json
   ticket_path=self.root/'ticket.json'
   ticket=self._json_evidence.get(ticket_path) if self._json_evidence else read_json(ticket_path)
   validate_remote(ticket['TR13_runtime_scope'],ticket['mode'],ticket['new_diagnostic_identity'])
   return (ticket['run_id'],ticket['lease_epoch'])==(self.run_id,self.epoch)
  return super()._allowed(relative)
 def queue(self,relative,expected_sha256=None,*,_records=None):
  # Only backend's process-local, full-content evidence can avoid a duplicate
  # read. verify() checks inode/size/mtime/ctime/UID/mode every time and rehashes
  # changed identities. Remote receive/decompress/ACK checks remain independent.
  relative=relative_path(relative)
  if not self._allowed(relative):raise ValueError('Only admitted immutable objects may be queued')
  path=safe_target(self.root,relative);before=identity(path)
  rows=self.records() if _records is None else _records
  if not 0<=before[2]<=128*2**20:raise ValueError('Archive file exceeds bounded envelope')
  previous=next((r for r in rows if r['object']==relative),None)
  if previous:
   if previous['file_identity']!=before or expected_sha256 and previous['sha256']!=expected_sha256:
    raise ValueError('Queued immutable object changed')
   return previous
  if expected_sha256 is None:
   return super().queue(relative,expected_sha256,_records=rows)
  self.verified.verify({'path':relative,'sha256':expected_sha256,'bytes':before[2]})
  if identity(path)!=before:raise ValueError('Archive source changed during verified queue admission')
  if len(rows)>=4096:raise ValueError('Archive metadata bound reached')
  row={'run_id':self.run_id,'lease_epoch':self.epoch,'sequence':len(rows),'object':relative,
   'sha256':expected_sha256,'bytes':before[2],'file_identity':before}
  atomic_json(self.root/'archive-outbox'/f"{row['sequence']:08d}.json",row)
  if _records is not None:_records.append(row)
  return row
 def queue_recovery(self,commit,*,keepalive=None):
  rows=self.records();todo={};done=set();result=[]
  def merge(record):
   for ref in [*record['archive_references'],record['prefix'],*record['pending']]:
    old=todo.get(ref['path'])
    if old is not None and old!=ref:raise ValueError('Conflicting immutable archive reference')
    todo[ref['path']]=ref
  merge(commit)
  while set(todo)-done:
   name=next(n for n in todo if n not in done);ref=todo[name]
   if keepalive is not None:
    refreshed=keepalive(max(15.,ref['bytes']/(4*2**20)+30.))
    if refreshed is not None:merge(refreshed)
   result.append(self.queue(name,ref['sha256'],_records=rows));done.add(name)
  return result
