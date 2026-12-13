"""Bounded read-only metadata accounting, restricted to this exact owned job."""
from pathlib import Path
import sys
R=Path(r'D:/project');p=R/'scripts/inspect_NT1_job.py';s=p.read_text(encoding='utf-8')
extra=r'''
import stat,collections,shutil,time
inodes={};file_count=0
for directory,dirs,names in os.walk(j,followlinks=False):
 for name in names:
  path=Path(directory)/name
  try:meta=path.lstat()
  except FileNotFoundError:continue
  assert meta.st_uid==1005
  if not stat.S_ISREG(meta.st_mode):continue
  relative=path.relative_to(j);category=relative.parts[0] if len(relative.parts)>1 else 'root_metadata'
  entry=inodes.setdefault((meta.st_dev,meta.st_ino),{'bytes':meta.st_size,'allocated_bytes':meta.st_blocks*512,'nlink':meta.st_nlink,'observed_links':0,'categories':set()})
  entry['observed_links']+=1;entry['categories'].add(category);file_count+=1
categories={}
for item in inodes.values():
 key='+'.join(sorted(item['categories']));row=categories.setdefault(key,{'unique_inodes':0,'logical_bytes_once':0,'allocated_bytes_once':0,'no_external_hardlinks_allocated_bytes':0,'externally_shared_allocated_bytes':0})
 row['unique_inodes']+=1;row['logical_bytes_once']+=item['bytes'];row['allocated_bytes_once']+=item['allocated_bytes']
 if item['observed_links']==item['nlink']:row['no_external_hardlinks_allocated_bytes']+=item['allocated_bytes']
 else:row['externally_shared_allocated_bytes']+=item['allocated_bytes']
result['footprint']={'at_unix':time.time(),'physical_free_bytes':shutil.disk_usage(r).free,'files_counted':file_count,'unique_inodes':len(inodes),'category_combination_totals':categories,'scope':'Current exact owned job only; external hardlinks separated. Physical free includes all filesystem users; changes are not attributed to this job without evidence.'}
'''
needle="for name in ['progress.json',";assert needle in s;s=s.replace(needle,extra+'\n'+needle,1)
s=s.replace('print(x.stdout)', '''d=json.loads(x.stdout)
from ptcg_lab.io import atomic_json,utcnow,sha256
folder=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109/science-d0-001-live-20261109'
target=folder/'CURRENT_JOB_ALLOCATED_FOOTPRINT_001.json'
assert not target.exists()
atomic_json(target,{'at':utcnow(),'run_id':d['run_id'],'service':d['service'],'footprint':d['footprint']})
print(json.dumps({'service':d['service'],'footprint':d['footprint'],'receipt_sha256':sha256(target)}))
''')
sys.argv=[str(p),'20261109T112313Z_nt1-d0-science-001_7aea65']
exec(compile(s,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
