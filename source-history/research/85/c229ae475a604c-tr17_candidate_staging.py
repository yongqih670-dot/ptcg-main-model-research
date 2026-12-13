"""Promote only newly owned canonical bytes after an independent full read.

No original checkpoint is linked. Publication adds an immutable name for the
same verified inode, retains both names, and accounts both logical path sizes.
Cold restore and the independent receiving machine still freshly hash bytes.
"""
import os,time
from pathlib import Path
from .fo_v2.durable import safe,identity,sync_dir

def stage(bridge,relative,source,digest,size):
 objects=bridge.objects;root=objects.root.resolve();source=Path(source)
 expected=safe(root,relative)
 if source.resolve()!=expected or source.is_symlink():raise ValueError('Promotion must use this new writer canonical path')
 if source.stat().st_nlink!=1:raise ValueError('Initial canonical promotion requires an independent new inode')
 old=bridge.reference_map.get(relative)
 if old:
  if (old['sha256'],old['bytes'])!=(digest,size):raise ValueError('Canonical immutable source changed')
  objects.evidence.verify(old);return old
 if type(size) is not int or not 0<size<=128*2**20:raise ValueError('Original128MiB immutable staging envelope')
 started=time.monotonic();before=identity(source)
 original={'path':relative,'sha256':digest,'bytes':size}
 if before[2]!=size:raise ValueError('Promoted canonical size changed')
 ref={'path':'objects/data-'+digest+'.bin','sha256':digest,'bytes':size};dest=safe(root,ref['path'])
 token=objects.capacity.reserve(size);created=False
 try:
  objects.stop();dest.parent.mkdir(exist_ok=True)
  if dest.exists():
   objects.evidence.verify(original,fresh=True);objects.evidence.verify(ref,fresh=True)
  else:
   os.link(source,dest);created=True;sync_dir(dest.parent)
   after=identity(dest)
   if after[:4]!=before[:4] or after[5:7]!=before[5:7] or identity(source)!=after:raise ValueError('Publication inode binding changed')
   # Fresh complete read AFTER durable publication, independently from the
   # original source-copy writer SHA, exactly as the ordinary object writer.
   objects.evidence.verify(ref,fresh=True)
   if identity(source)!=after:raise ValueError('Canonical bytes changed after durable publication')
   # Both names are this exact independently verified inode. The outbox may
   # reuse that process-local full-hash evidence for its canonical alias too.
   if identity(source)!=identity(dest):raise ValueError('Canonical alias inode changed')
   with objects.evidence.lock:objects.evidence.cache[relative]=(after,digest,size)
  bridge.reference_map[relative]=ref
  stats=objects.stats;stats['promotion_bytes_avoided']=stats.get('promotion_bytes_avoided',0)+size
  stats['promotion_independent_verify_seconds']=stats.get('promotion_independent_verify_seconds',0.)+time.monotonic()-started
  return ref
 finally:objects.capacity.finish(token,size if created else 0)
