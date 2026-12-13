"""Inventory closed-job immutable blob aliases; no remote mutations or hashes."""
from pathlib import Path
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
REMOTE=r'''import json,os,re,signal,subprocess,shutil
from pathlib import Path
from collections import defaultdict
signal.alarm(50)
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005 and root.stat().st_mode&0o077==0
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
p=subprocess.run(['systemctl','--user','list-units','--type=service','--state=running','--all','--plain','--no-pager','--no-legend','ptcg-hybrid-trial-*'],text=True,capture_output=True,timeout=10,check=True)
assert not p.stdout.strip(),'An owned project service is running'
def checked(path):
 assert path.resolve()==path and root in path.parents and not path.is_symlink()
 st=path.stat();assert st.st_uid==1005 and st.st_dev==root.stat().st_dev
 return st
groups=defaultdict(dict);allowed=defaultdict(set);bad=[];jobs=0
for job in sorted((root/'jobs').iterdir()):
 if not job.is_dir() or job.is_symlink():continue
 stage=job/'stage';manifest=job/'training-manifest.raw.json'
 if not stage.is_dir() or not manifest.is_file():continue
 checked(manifest);m=json.loads(manifest.read_text());jobs+=1
 candidates=list(stage.glob('*.blob'))+list((job/'objects').glob('*.bin'))
 for path in candidates:
  if path.parent.name=='stage' and re.fullmatch(r'[0-9a-f]{64}\.blob',path.name):digest=path.stem
  else:
   match=re.fullmatch(r'(?:model|data|tail|manifest)-([0-9a-f]{64})\.bin',path.name)
   if not match or path.parent.name!='objects':continue
   digest=match.group(1)
  st=checked(path);key=(digest,st.st_size,st.st_uid,st.st_gid,st.st_mode&0o7777)
  inode=(st.st_dev,st.st_ino)
  row=groups[key].setdefault(inode,{'device':st.st_dev,'inode':st.st_ino,'nlink':st.st_nlink,'physical_allocated_bytes':st.st_blocks*512,
      'bytes':st.st_size,'uid':st.st_uid,'gid':st.st_gid,'mode':st.st_mode&0o7777,'mtime_ns':st.st_mtime_ns,'aliases':[]})
  row['aliases'].append(str(path));allowed[inode].add(str(path))
 for item in m.get('file_map',[]):
  relative=Path(item['path'])
  if relative.is_absolute() or '..' in relative.parts:raise ValueError('Unsafe original input mapping')
  path=job/'control'/relative
  if not path.exists():continue
  st=checked(path);inode=(st.st_dev,st.st_ino)
  key=(item['sha256'],item['bytes'],st.st_uid,st.st_gid,st.st_mode&0o7777)
  # Only register a control alias if its exact inode belongs to the original
  # content-addressed stage object; independently verify all bytes later.
  if inode in groups.get(key,{}):
   row=groups[key][inode]
   if str(path) not in allowed[inode]:row['aliases'].append(str(path));allowed[inode].add(str(path))
extra_roots=[root/'engineering',root/'tmp/tr16-full-CPU-prepare-k__gpf9w']
extra_files=[]
for extra in extra_roots:
 if not extra.exists():continue
 assert extra.resolve()==extra and extra.stat().st_uid==1005
 for directory,dirs,files in os.walk(extra,followlinks=False):
  dirs[:]=[name for name in dirs if not (Path(directory)/name).is_symlink()]
  for name in files:
   path=Path(directory)/name
   if path.is_symlink():continue
   st=checked(path);extra_files.append((path,st))
   match=re.fullmatch(r'(?:model|data|tail|manifest)-([0-9a-f]{64})\.bin',name) if path.parent.name=='objects' else None
   if not match:continue
   digest=match.group(1);key=(digest,st.st_size,st.st_uid,st.st_gid,st.st_mode&0o7777);inode=(st.st_dev,st.st_ino)
   row=groups[key].setdefault(inode,{'device':st.st_dev,'inode':st.st_ino,'nlink':st.st_nlink,'physical_allocated_bytes':st.st_blocks*512,
       'bytes':st.st_size,'uid':st.st_uid,'gid':st.st_gid,'mode':st.st_mode&0o7777,'mtime_ns':st.st_mtime_ns,'aliases':[]})
   if str(path) not in row['aliases']:row['aliases'].append(str(path))
# These additional aliases are confined to closed pre-PB1 engineering/CPU
# preparation snapshots, not the active venv or current compilation caches.
extra_inodes={(r['device'],r['inode']):r for g in groups.values() for r in g.values()}
for path,st in extra_files:
 row=extra_inodes.get((st.st_dev,st.st_ino))
 if row and str(path) not in row['aliases']:row['aliases'].append(str(path))
plans=[]
for key,inodes in groups.items():
 rows=sorted(inodes.values(),key=lambda r:r['aliases'][0])
 # Reused input capsules can link control files from later jobs. Inspect all
 # original mappings once more below before any unknown alias is accepted.
 if len(rows)>1:plans.append({'sha256':key[0],'bytes':key[1],'mode':key[4],'inodes':rows})
candidate_inodes={(r['device'],r['inode']):r for g in plans for r in g['inodes']}
inode_digest={(r['device'],r['inode']):g['sha256'] for g in plans for r in g['inodes']}
for job in sorted((root/'jobs').iterdir()):
 manifest=job/'training-manifest.raw.json'
 if not job.is_dir() or job.is_symlink() or not manifest.is_file():continue
 for item in json.loads(manifest.read_text()).get('file_map',[]):
  relative=Path(item['path'])
  if relative.is_absolute() or '..' in relative.parts:raise ValueError('Unsafe old mapping')
  path=job/'control'/relative
  if not path.exists():continue
  st=checked(path);row=candidate_inodes.get((st.st_dev,st.st_ino))
  if row and st.st_size==item['bytes']:
   group=next(g for g in plans if row in g['inodes'])
   if group['sha256']!=item['sha256']:raise ValueError('One inode has conflicting original content addresses')
   if str(path) not in row['aliases']:row['aliases'].append(str(path))
 # Native immutable trajectory and league aliases are also referenced by
 # original JSON summaries. They are not mutable checkpoint.pt aliases.
 refs=[]
 league=job/'league.json'
 if league.is_file():
  refs.extend((r.get('path'),r.get('sha256')) for r in json.loads(league.read_text()).get('snapshots',[]))
 for summary in (job/'series').glob('*.json'):
  row=json.loads(summary.read_text());refs.append((row.get('trajectory_path'),row.get('trajectory_sha256')))
 for name in ('metrics.json','trial-metrics.json'):
  metrics=job/name
  if metrics.is_file():
   row=json.loads(metrics.read_text())
   if row.get('complete') and row.get('model_sha256'):refs.append(('model.pt',row['model_sha256']))
 for relative,digest in refs:
  if not relative or not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest):continue
  relative=Path(relative)
  if relative.is_absolute() or '..' in relative.parts:raise ValueError('Unsafe immutable original graph alias')
  path=job/relative
  if not path.exists():continue
  st=checked(path);inode=(st.st_dev,st.st_ino);row=candidate_inodes.get(inode)
  if row:
   if inode_digest[inode]!=digest:raise ValueError('Original graph alias digest conflict')
   if str(path) not in row['aliases']:row['aliases'].append(str(path))
accepted=[]
for group in plans:
 rows=[r for r in group['inodes'] if len(set(r['aliases']))==r['nlink']]
 if len(rows)<2:continue
 group['inodes']=rows;group['canonical_path']=rows[0]['aliases'][0]
 group['physical_reclaim_upper_bound_bytes']=sum(r['physical_allocated_bytes'] for r in rows[1:])
 group['bytes_to_independently_full_hash']=sum(r['bytes'] for r in rows)
 accepted.append(group)
accepted.sort(key=lambda g:g['physical_reclaim_upper_bound_bytes']/max(1,g['bytes_to_independently_full_hash']),reverse=True)
print(json.dumps({'root':str(root),'uid':1005,'same_filesystem_device':root.stat().st_dev,'jobs_read':jobs,
    'read_only_no_remote_changes':True,'no_running_owned_project_services':True,
    'all_candidate_inode_aliases_in_closed_hash_objects_original_graphs_or_pre_PB1_frozen_snapshots':True,
    'full_content_hash_validation_still_required_before_any_mutation':True,
    'physical_free_bytes':shutil.disk_usage(root).free,'groups':accepted,
    'physical_reclaim_upper_bound_bytes':sum(g['physical_reclaim_upper_bound_bytes'] for g in accepted),
    'full_hash_read_bytes':sum(g['bytes_to_independently_full_hash'] for g in accepted),
    'no_bytes_or_original_paths_removed':True}))
'''
def main():
    began=time.monotonic();state=read_json(ROOT/'research/autonomy/state.json')
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Idle sole controller only')
    folder=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/immutable-input-physical-dedup-20261110'
    out=folder/'READONLY_INVENTORY_005.json';config=read_json(ROOT/'configs/pb1-main-bc-science-001.json')
    if out.exists():raise FileExistsError('Immutable read-only inventory')
    attempts=[]
    for index in range(3):
        response=subprocess.run(ssh_command(config),input=REMOTE,text=True,capture_output=True,timeout=60)
        attempts.append({'readonly_connection':index+1,'exit_code':response.returncode,'stderr':response.stderr[-400:]})
        if not response.returncode:break
        if index<2:time.sleep(2)
    cost=time.monotonic()-began+2
    if response.returncode:
        atomic_json(out,{'at':utcnow(),'complete':False,'CPU_seconds':cost,'error':response.stderr[-2000:]})
    else:
        value=json.loads(response.stdout);atomic_json(out,{**value,'at':utcnow(),'complete':True,'CPU_seconds':cost,'source_sha256':sha256(__file__),'readonly_connection_attempts':attempts})
    state=read_json(ROOT/'research/autonomy/state.json');ph=state['forward_phases']['PB1'];ph['CPU_seconds_charged']+=cost;state['budget_used']['cpu_job_wall_hours']+=cost/3600
    ph['support_CPU_receipts'].append({'path':out.relative_to(ROOT).as_posix(),'sha256':sha256(out)})
    state.update(updated_at=utcnow(),last_completed_action='Read-only immutable input duplicate inventory; no server mutation')
    atomic_json(ROOT/'research/autonomy/state.json',state)
    if response.returncode:raise RuntimeError('Finite read-only inventory failed; original fees retained')
    print({'inventory':out.relative_to(ROOT).as_posix(),'groups':len(value['groups']),
        'physical_reclaim_upper_bound_GiB':value['physical_reclaim_upper_bound_bytes']/2**30,
        'full_hash_read_GiB':value['full_hash_read_bytes']/2**30,'CPU_seconds':cost})
if __name__=='__main__':main()
