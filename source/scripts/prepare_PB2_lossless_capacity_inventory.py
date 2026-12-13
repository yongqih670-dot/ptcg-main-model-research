"""Read-only plan: retain every current recovery dependency, compact closed raw data."""
from pathlib import Path
import json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=ROOT/'research/autonomy/activations/PB2-coverage-20261111/science010-recovery-20261112/lossless-capacity';D.mkdir(exist_ok=True);rid='20261031T111127Z_tr14-volume-segment-001_e112d1';run=ROOT/'runs'/rid
source=read_json(run/'remote-job.json');terminal=read_json(run/'remote-terminal.json')
assert terminal['identity']==source['identity'] if 'identity' in terminal else True
phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['TR14'];catalog=read_json(ROOT/phase['latest_archive_catalog']['path'])
assert sha256(ROOT/phase['latest_archive_catalog']['path'])==phase['latest_archive_catalog']['sha256']
known={row['sha256'] for row in catalog['objects']}
archive=run/'online-archive'/rid/'acks';acks={}
for p in archive.glob('*.json'):
 a=read_json(p)
 if a['object'].startswith('rollouts/') and a['sha256'] in known:acks[a['object']]={'sha256':a['sha256'],'bytes':a['bytes']}
params={'run_id':rid,'identity':source['identity'],'expected_latest_index_sha256':'db65661092c9a88ecd610167d041f00a819e2b8aad49c7bcedfc2f8bb0fac8c4','ACKs':acks}
code='''import json,os,subprocess,hashlib,re
from pathlib import Path
p=PARAMETERS;root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');uid=os.getuid();assert uid==1005 and root.resolve()==root and root.stat().st_uid==uid
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':uid,'root':str(root)}
job=root/'jobs'/p['run_id'];assert job.resolve()==job and not job.is_symlink() and job.stat().st_uid==uid
assert json.loads((job/'identity.json').read_text())==p['identity']
text=subprocess.run(['systemctl','--user','show',p['identity']['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=15).stdout
service=dict(line.split('=',1) for line in text.splitlines() if '=' in line)
assert service['InvocationID']==p['identity']['invocation_id'] and service['ExecMainStartTimestampMonotonic']==p['identity']['start_monotonic']
assert service['ActiveState'] in ('inactive','failed') or (service['ActiveState']=='active' and service['SubState']=='exited')
if service['ControlGroup']:
 group=Path('/sys/fs/cgroup')/service['ControlGroup'].lstrip('/');assert not group.exists() or not (group/'cgroup.procs').read_text().strip()
assert hashlib.sha256((job/'recovery-v2.json').read_bytes()).hexdigest()==p['expected_latest_index_sha256']
protected_hashes=set();protected_inodes=set();indices=[]
def protect(base,ref):
 if not isinstance(ref,dict):return
 if 'sha256' in ref:protected_hashes.add(ref['sha256'])
 name=ref.get('path')
 if not name:return
 f=base/name
 if f.exists():
  assert f.resolve().is_relative_to(root) and not f.is_symlink() and f.stat().st_uid==uid
  s=f.stat();protected_inodes.add((s.st_dev,s.st_ino))
for base in (root/'jobs').iterdir():
 if not base.is_dir() or base.is_symlink():continue
 for relative in ['recovery-v2.json','checkpoint-commits/index.json']:
  f=base/relative
  if not f.exists():continue
  raw=f.read_bytes();indices.append({'path':f.relative_to(root).as_posix(),'sha256':hashlib.sha256(raw).hexdigest()})
  value=json.loads(raw)
  for point in value.get('points',[]):
   for ref in point.get('references',[]):protect(base,ref)
   for ref in point.get('pending',[]):protect(base,ref)
   for key in ['checkpoint','prefix','tail','manifest']:
    if isinstance(point.get(key),dict):protect(base,point[key])
   model=point.get('model',{});protect(base,model.get('object',{}))
objects={};objects_by_hash={}
for f in (job/'objects').glob('data-*.bin'):
 s=f.stat();objects.setdefault((s.st_dev,s.st_ino),[]).append(f);objects_by_hash[f.name[5:-4]]=f
rows=[];logical=0;raw_bytes=0
for f in sorted((job/'rollouts').glob('v*.pt')):
 match=re.fullmatch(r'v([0-9]+)-s([0-9]+)\\.pt',f.name)
 if not match or int(match[1])>=40:continue
 rel=f.relative_to(job).as_posix();ack=p['ACKs'].get(rel)
 if not ack:continue
 s=f.stat();inode=(s.st_dev,s.st_ino)
 if inode in protected_inodes or ack['sha256'] in protected_hashes:continue
 summary=job/'series'/('%06d.json'%int(match[2]));value=json.loads(summary.read_text())
 if value['statuses']!=['DONE','DONE'] or value['trajectory_sha256']!=ack['sha256']:continue
 aliases=[f]+objects.get(inode,[])
 named=objects_by_hash.get(ack['sha256'])
 if named is not None and named not in aliases:aliases.append(named)
 if any(x.is_symlink() or not x.resolve().is_relative_to(job) or x.stat().st_uid!=uid for x in aliases):raise ValueError('Unowned or escaped alias')
 alias_counts={}
 for x in aliases:
  t=x.stat();alias_counts[(t.st_dev,t.st_ino)]=alias_counts.get((t.st_dev,t.st_ino),0)+1
 if any(x.stat().st_nlink!=alias_counts[(x.stat().st_dev,x.stat().st_ino)] for x in aliases):continue
 if s.st_size!=ack['bytes']:raise ValueError('Complete ACK byte size differs')
 rows.append({'canonical':f.relative_to(root).as_posix(),'aliases':[x.relative_to(root).as_posix() for x in aliases],
  'sha256':ack['sha256'],'bytes':ack['bytes'],'inode':[s.st_dev,s.st_ino],'mtime_ns':s.st_mtime_ns,'mode':s.st_mode,
  'series_id':int(match[2]),'policy_version':int(match[1]),'complete_local_full_hash_archive_proven':True})
 logical+=s.st_size*len(aliases);raw_bytes+=s.st_size
 if raw_bytes>=1.25*2**30 or len(rows)>=256:break
print(json.dumps({'root':str(root),'uid':uid,'source_run_id':p['run_id'],'source_identity':p['identity'],'terminal_service':service,
 'rows':rows,'candidate_original_bytes':raw_bytes,'candidate_logical_bytes':logical,'all_current_recovery_indices':indices,
 'protected_hash_count':len(protected_hashes),'protected_inode_count':len(protected_inodes),'model_optimizer_checkpoint_and_series_logs_untouched':True}))
'''.replace('PARAMETERS',repr(params))
out=subprocess.run(ssh_command(read_json(run/'config.json')),input=code,text=True,capture_output=True,timeout=90)
if out.returncode:raise RuntimeError(out.stderr)
plan=json.loads(out.stdout);plan['at']=utcnow();plan['authority']=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['PB2']['authority'];plan['previous_full_catalog']=phase['latest_archive_catalog']
atomic_json(D/'CLOSED_SERVER_TRAJECTORY_PLAN.json',plan)
print({'files':len(plan['rows']),'original_GiB':plan['candidate_original_bytes']/2**30,'logical_GiB':plan['candidate_logical_bytes']/2**30,
 'protected_hashes':plan['protected_hash_count'],'all_recovery_indices':len(plan['all_current_recovery_indices'])})
