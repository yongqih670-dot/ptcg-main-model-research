"""UNACCEPTED NT1-only candidate: publish immutable trajectory aliases.

This file is staged outside the delivered package. It is never imported by the
active science job. Actual controlled Linux CPU difference acceptance is required
before installing it or selecting the class in the NT1 driver.
"""
import os
from pathlib import Path
import re
import stat
import time

from .framework_v2_training import NativeCheckpoints
from .fo_v2.bridge import DriverCheckpoints
from .fo_v2.durable import identity,safe,sync_dir

TRAJECTORY=re.compile(r'rollouts/v[0-9]{4,}-s[0-9]{6,}\.pt')

def byte_identity(path):
 s=Path(path).stat()
 return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_uid,s.st_mode)

class ImmutableTrajectoryBridge(DriverCheckpoints):
 def __init__(self,previous):
  # Reuse the already independently verified Checkpoints instance and its exact
  # reference map; do not load, choose or recreate a recovery point.
  self.objects=previous.objects
  self.checkpoints=previous.checkpoints
  self.reference_map=previous.reference_map

 def stage(self,relative,source,digest,size):
  if not TRAJECTORY.fullmatch(relative):return super().stage(relative,source,digest,size)
  if not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest):raise ValueError('Invalid immutable trajectory SHA')
  if type(size) is not int or not 0<size<=128*2**20:raise ValueError('Invalid immutable trajectory size')
  original=safe(self.objects.root,relative);source=Path(source)
  if source.is_symlink() or source.resolve()!=original:raise ValueError('Trajectory source path differs')
  source_stat=source.lstat()
  if not stat.S_ISREG(source_stat.st_mode) or hasattr(os,'getuid') and source_stat.st_uid!=os.getuid():
   raise ValueError('Trajectory source is not an owned regular file')
  if source_stat.st_size!=size:raise ValueError('Trajectory source size differs')
  old=self.reference_map.get(relative)
  if old:
   if (old['sha256'],old['bytes'])!=(digest,size):raise ValueError('Immutable trajectory changed')
   self.objects.evidence.verify(old);return old
  self.objects.stop()
  before=identity(source);content_identity=byte_identity(source)
  source_ref={'path':relative,'sha256':digest,'bytes':size}
  self.objects.evidence.verify(source_ref,fresh=True)
  if identity(source)!=before:raise ValueError('Trajectory changed during fresh full hash')
  folder=safe(self.objects.root,'objects');folder.mkdir(exist_ok=True)
  if source_stat.st_dev!=folder.stat().st_dev:raise ValueError('Immutable aliases require the same admitted filesystem')
  ref={'path':f'objects/data-{digest}.bin','sha256':digest,'bytes':size};dest=safe(self.objects.root,ref['path'])
  # One new logical pathname is reserved. No temporary full data copy exists;
  # physical free20GiB and the full logical project quota remain checked.
  token=self.objects.capacity.reserve(size);published=False;accounted=False
  began=time.monotonic()
  try:
   self.objects.stop();self.objects.capacity.check()
   if dest.exists():
    self.objects.evidence.verify(ref,fresh=True)
    if identity(source)!=before:raise ValueError('Trajectory changed before existing-object reuse')
   else:
    with source.open('rb') as stream:os.fsync(stream.fileno())
    self.objects.stats['fsyncs']+=1
    if identity(source)!=before:raise ValueError('Trajectory changed before immutable alias publication')
    self.objects.fault('object_fsynced')
    os.link(source,dest,follow_symlinks=False);published=True;sync_dir(folder)
    after=source.stat();target=dest.stat()
    if byte_identity(source)!=content_identity or (after.st_dev,after.st_ino)!=(target.st_dev,target.st_ino):
     raise ValueError('Published immutable trajectory alias differs')
    if after.st_nlink!=source_stat.st_nlink+1:raise ValueError('Unexpected immutable trajectory link count')
    # Link creation changes ctime/nlink, never the original inode/mtime/bytes.
    # Both native outbox file identities therefore remain valid. Any prior
    # ctime-sensitive process-local evidence will naturally rehash next time.
   self.objects.fault('object_published')
   self.objects.capacity.finish(token,size if published else 0);accounted=True
   # Preserve an independent full read of the published object, separate from
   # the original source full hash. Readers and all byte-rate bounds are reused.
   verify_began=time.monotonic();self.objects.evidence.verify(ref,fresh=True)
   self.objects.stats['independent_verify_seconds']+=time.monotonic()-verify_began
   if byte_identity(source)!=content_identity:raise ValueError('Original trajectory bytes or owner changed')
   self.objects.fault('object_verified')
   self.objects.stats['objects']+=1
   self.objects.stats.setdefault('immutable_trajectory_hardlinks',0)
   self.objects.stats.setdefault('duplicate_physical_trajectory_bytes_avoided',0)
   if published:
    self.objects.stats['immutable_trajectory_hardlinks']+=1
    self.objects.stats['duplicate_physical_trajectory_bytes_avoided']+=size
   self.objects.stats['serialization_write_seconds']+=time.monotonic()-began
   self.reference_map[relative]=ref
   return ref
  except BaseException:
   if not accounted:
    self.objects.capacity.finish(token,size if published else 0);accounted=True
   self.objects.capacity.reconcile()
   raise
  finally:
   if not accounted:self.objects.capacity.finish(token,size if published else 0)

class NT1HardlinkCheckpoints(NativeCheckpoints):
 def __init__(self,*args,**kwargs):
  super().__init__(*args,**kwargs)
  self.bridge=ImmutableTrajectoryBridge(self.bridge)
