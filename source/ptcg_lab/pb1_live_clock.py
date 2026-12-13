"""Fixed-size, process-bound anonymous live clock; no shared filesystem writes."""
import hashlib,json,os,stat,struct,threading,time
from pathlib import Path
from .io import atomic_json,read_json

MAGIC=b'PTCGMF01';HEADER=struct.Struct('<8sQQ32s');MAXIMUM=16384;TOTAL=HEADER.size+MAXIMUM
POINTER='active-clock-live-source.json';_bindings={}

class ClockNotReady(RuntimeError):pass

def ticks(pid):return (Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()[19]
def signature(path):
 s=path.stat()
 if path.is_symlink() or not stat.S_ISREG(s.st_mode) or s.st_size>16384 or s.st_uid!=os.getuid():raise ValueError('Live clock binding owner/envelope differs')
 return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_uid,s.st_mode)

class LiveClock:
 def __init__(self,job,run,epoch):
  import fcntl
  self.job=Path(job).resolve();self.run=run;self.epoch=epoch;self.sequence=0;self.lock=threading.Lock()
  ticket=read_json(self.job/'ticket.json')
  if self.job.name!=run or ticket['run_id']!=run or ticket['lease_epoch']!=epoch or ticket['new_diagnostic_identity']!='PB1':raise ValueError('Live clock ticket identity differs')
  cgroup=Path('/proc/self/cgroup').read_text()
  if '/'+ticket['unit'] not in cgroup:raise ValueError('Clock producer is outside its exact owned unit')
  self.fd=os.memfd_create('ptcg-owned-clock',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
  os.ftruncate(self.fd,TOTAL)
  fcntl.fcntl(self.fd,fcntl.F_ADD_SEALS,fcntl.F_SEAL_GROW|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_SEAL)
  s=os.fstat(self.fd)
  pointer=self.job/POINTER
  if pointer.exists():os.close(self.fd);raise ValueError('Existing live clock producer cannot be replaced')
  atomic_json(pointer,{'schema':'owned_memfd_clock_v1','run_id':run,'lease_epoch':epoch,'pid':os.getpid(),
   'start_ticks':ticks(os.getpid()),'fd':self.fd,'fd_device':s.st_dev,'fd_inode':s.st_ino,'bytes':TOTAL,
   'uid':os.getuid(),'unit':ticket['unit'],'cgroup':cgroup,'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
   'invocation_id':os.environ.get('INVOCATION_ID'),'maximum_record_bytes':MAXIMUM})
 def publish(self,data):
  if not 0<len(data)<=MAXIMUM:raise ValueError('Live clock record exceeds fixed envelope')
  row=json.loads(data)
  if (row.get('run_id'),row.get('lease_epoch'))!=(self.run,self.epoch):raise ValueError('Foreign live clock record')
  digest=hashlib.sha256(data).digest()
  with self.lock:
   self.sequence+=2
   if os.pwrite(self.fd,HEADER.pack(MAGIC,self.sequence-1,len(data),digest),0)!=HEADER.size:raise OSError('Partial live clock header')
   if os.pwrite(self.fd,data,HEADER.size)!=len(data):raise OSError('Partial live clock payload')
   if os.pwrite(self.fd,struct.pack('<Q',self.sequence),8)!=8:raise OSError('Partial live clock commit')

def read_live_record(job,run,epoch):
 import fcntl
 job=Path(job).resolve();path=job/POINTER;sig=signature(path);key=str(path)
 cached=_bindings.get(key)
 if cached:
  if cached[0]!=sig:raise ValueError('Live clock producer binding changed')
  b=cached[1]
 else:
  b=read_json(path);ticket=read_json(job/'ticket.json')
  if b.get('schema')!='owned_memfd_clock_v1' or b.get('bytes')!=TOTAL or b.get('maximum_record_bytes')!=MAXIMUM:raise ValueError('Live clock schema/bounds differ')
  if ticket['new_diagnostic_identity']!='PB1' or (ticket['run_id'],ticket['lease_epoch'],ticket['unit'])!=(run,epoch,b['unit']):raise ValueError('Live clock ticket differs')
  if signature(path)!=sig:raise ValueError('Live clock binding changed during read')
  _bindings[key]=(sig,b)
 if (b.get('run_id'),b.get('lease_epoch'),b.get('uid'))!=(run,epoch,os.getuid()):raise ValueError('Foreign live clock identity')
 if type(b.get('pid')) is not int or b['pid']<2 or type(b.get('fd')) is not int or b['fd']<3:raise ValueError('Invalid producer descriptor')
 proc=Path('/proc')/str(b['pid'])
 if proc.stat().st_uid!=os.getuid() or ticks(b['pid'])!=b['start_ticks']:raise ValueError('Clock producer PID identity changed')
 if (proc/'cgroup').read_text()!=b['cgroup'] or '/'+b['unit'] not in b['cgroup']:raise ValueError('Clock producer unit changed')
 if Path('/proc/sys/kernel/random/boot_id').read_text().strip()!=b['boot_id']:raise ValueError('Clock producer boot changed')
 identity=job/'identity.json'
 if identity.exists() and read_json(identity).get('invocation_id')!=b['invocation_id']:raise ValueError('Clock producer invocation changed')
 fd=os.open(proc/'fd'/str(b['fd']),os.O_RDONLY|os.O_CLOEXEC)
 try:
  s=os.fstat(fd);seals=fcntl.fcntl(fd,fcntl.F_GET_SEALS)
  required=fcntl.F_SEAL_GROW|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_SEAL
  if (s.st_dev,s.st_ino,s.st_size,s.st_uid)!=(b['fd_device'],b['fd_inode'],TOTAL,os.getuid()) or seals&required!=required:raise ValueError('Clock descriptor changed or lost fixed-size seals')
  for _ in range(32):
   first=os.pread(fd,HEADER.size,0)
   if first==b'\0'*HEADER.size:raise ClockNotReady('Initial live clock record not published')
   if len(first)!=HEADER.size:raise ValueError('Truncated live clock header')
   magic,sequence,length,digest=HEADER.unpack(first)
   if magic!=MAGIC or not 0<length<=MAXIMUM:raise ValueError('Invalid live clock header')
   if sequence%2:time.sleep(.01);continue
   data=os.pread(fd,length,HEADER.size);second=os.pread(fd,HEADER.size,0)
   if first!=second:time.sleep(.01);continue
   if len(data)!=length or hashlib.sha256(data).digest()!=digest:raise ValueError('Live clock full record hash differs')
   row=json.loads(data)
   if (row.get('run_id'),row.get('lease_epoch'))!=(run,epoch):raise ValueError('Foreign live clock record')
   return row
  raise RuntimeError('Bounded live clock read could not obtain a committed record')
 finally:os.close(fd)
