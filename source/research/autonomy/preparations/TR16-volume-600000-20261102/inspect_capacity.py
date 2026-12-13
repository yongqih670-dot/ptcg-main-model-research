"""Preparation-only inventory: remote reads, local receipts, no job or deletion."""
from pathlib import Path
import ast
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[4]
DEST = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.server_boundary_audit import ssh_command

REMOTE = r'''
import os,json,re,hashlib,shutil,subprocess,time,signal
from pathlib import Path
signal.alarm(110)
p=PARAMETERS
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3')
old=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
uid=os.getuid()
assert uid==1005 and root.resolve()==root and not root.is_symlink() and root.stat().st_uid==uid
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':uid,'root':str(root)}
assert old.resolve()==old and not old.is_symlink()
def size(base):
 return sum((Path(d)/n).lstat().st_size for d,_,names in os.walk(base,followlinks=False) for n in names)
indices=[];protected_hashes=set();protected_inodes=set()
def protect(base,ref):
 if not isinstance(ref,dict):return
 if ref.get('sha256'):protected_hashes.add(ref['sha256'])
 name=ref.get('path')
 if name and (base/name).exists():
  f=base/name
  assert f.resolve().is_relative_to(root) and not f.is_symlink() and f.stat().st_uid==uid
  s=f.stat();protected_inodes.add((s.st_dev,s.st_ino))
for base in (root/'jobs').iterdir():
 if not base.is_dir() or base.is_symlink():continue
 for relative in ('recovery-v2.json','checkpoint-commits/index.json'):
  f=base/relative
  if not f.exists():continue
  raw=f.read_bytes();v=json.loads(raw)
  indices.append({'path':f.relative_to(root).as_posix(),'sha256':hashlib.sha256(raw).hexdigest()})
  for point in v.get('points',[]):
   for ref in point.get('references',[]):protect(base,ref)
   for ref in point.get('pending',[]):protect(base,ref)
   for key in ('checkpoint','prefix','tail','manifest'):protect(base,point.get(key))
   protect(base,point.get('model',{}).get('object'))
sources=[];rows=[]
for rid,proof in p['sources'].items():
 job=root/'jobs'/rid
 if not job.exists():continue
 handle=json.loads((job/'identity.json').read_text())
 cmd=['systemctl','--user','show',handle['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','ControlGroup']
 out=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
 service=dict(line.split('=',1) for line in out.stdout.splitlines() if '=' in line)
 terminal=(out.returncode==0 and service.get('InvocationID')==handle['invocation_id'] and service.get('ExecMainStartTimestampMonotonic')==handle['start_monotonic'] and (service.get('ActiveState') in ('inactive','failed') or service.get('ActiveState')=='active' and service.get('SubState')=='exited'))
 group=service.get('ControlGroup')
 if group:
  cgroup=Path('/sys/fs/cgroup')/group.lstrip('/')
  terminal=terminal and (not cgroup.exists() or not (cgroup/'cgroup.procs').read_text().strip())
 source={'run_id':rid,'identity':handle,'terminal_verified':terminal,'service':service,'catalog':proof['catalog'],'candidate_files':0,'logical_original_bytes':0}
 sources.append(source)
 if not terminal:continue
 aliases_by_inode={};aliases_by_hash={}
 for f in (job/'objects').glob('data-*.bin'):
  st=f.stat();aliases_by_inode.setdefault((st.st_dev,st.st_ino),[]).append(f);aliases_by_hash[f.name[5:-4]]=f
 for f in sorted((job/'rollouts').glob('v*.pt')):
  match=re.fullmatch(r'v([0-9]+)-s([0-9]+)\.pt',f.name)
  if not match:continue
  rel=f.relative_to(job).as_posix();ack=proof['acks'].get(rel)
  if not ack:continue
  st=f.stat();inode=(st.st_dev,st.st_ino)
  if ack['sha256'] in protected_hashes or inode in protected_inodes:continue
  summary=job/'series'/('%06d.json'%int(match[2]))
  if not summary.exists():continue
  v=json.loads(summary.read_text())
  if v.get('statuses')!=['DONE','DONE'] or v.get('trajectory_sha256')!=ack['sha256']:continue
  aliases=[f]+aliases_by_inode.get(inode,[])
  named=aliases_by_hash.get(ack['sha256'])
  if named is not None and named not in aliases:aliases.append(named)
  if st.st_size!=ack['bytes']:raise ValueError('ACK size differs')
  for a in aliases:
   assert a.resolve().is_relative_to(job) and not a.is_symlink() and a.stat().st_uid==uid and a.stat().st_size==st.st_size
  row={'source_run_id':rid,'canonical':f.relative_to(root).as_posix(),'aliases':[a.relative_to(root).as_posix() for a in aliases],
       'sha256':ack['sha256'],'bytes':st.st_size,'inode':list(inode),'mtime_ns':st.st_mtime_ns,
       'series_id':int(match[2]),'policy_version':int(match[1]),'local_full_hash_catalog':proof['catalog'],
       'existing_local_encoded_path':ack['local_encoded_path'],'existing_local_encoded_sha256':ack['encoded_sha256'],
       'raw_hash_recheck_required_before_release':True}
  rows.append(row);source['candidate_files']+=1;source['logical_original_bytes']+=st.st_size*len(aliases)
def run(args):
 r=subprocess.run(args,capture_output=True,text=True,timeout=12)
 return {'returncode':r.returncode,'stdout':r.stdout.strip(),'stderr':r.stderr.strip()[:500]}
lease=root/'control/lease.json'
lease_value=json.loads(lease.read_text()) if lease.exists() else None
lease_service=run(['systemctl','--user','show',lease_value['unit'],'-p','ActiveState','-p','SubState','-p','InvocationID']) if lease_value else None
print(json.dumps({'at_unix':time.time(),'readonly':True,'uid':uid,'canonical_root':str(root),'root_realpath':str(root.resolve()),
 'root_device':root.stat().st_dev,'mount':run(['findmnt','-T',str(root),'-n','-o','TARGET,SOURCE,FSTYPE']),
 'project_logical_bytes':{str(root):size(root),str(old):size(old)},'physical_free_bytes':shutil.disk_usage(root).free,
 'lease':lease_value,'lease_service':lease_service,'source_jobs':sources,'all_current_recovery_indices':indices,
 'protected_hash_count':len(protected_hashes),'protected_inode_count':len(protected_inodes),
 'candidate_files':len(rows),'candidate_raw_bytes':sum(r['bytes'] for r in rows),
 'candidate_logical_bytes':sum(r['bytes']*len(r['aliases']) for r in rows),'candidate_rows':rows,
 'GPU':run(['nvidia-smi','--query-gpu=index,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'])}))
'''


def main():
    started = time.monotonic()
    state_file = ROOT / 'research/autonomy/state.json'
    state_hash = sha256(state_file)
    state = read_json(state_file)
    assert state.get('active_run_id') is None and state.get('active_job') is None
    sources = {}
    for name in ('TR13', 'TR14', 'TR15'):
        phase = state['forward_phases'][name]
        ref = phase['latest_archive_catalog']
        assert sha256(ROOT / ref['path']) == ref['sha256']
        catalog = read_json(ROOT / ref['path'])
        assert catalog['all_full_raw_and_encoded_SHA256_verified'] is True
        acks = {}
        for obj in catalog['objects']:
            ack = obj.get('ack', {})
            if not ack.get('object', '').startswith('rollouts/'):
                continue
            encoded = ROOT / obj['archive_root'] / ack['archive_relative']
            if not encoded.is_file() or encoded.stat().st_size != ack['storage']['bytes']:
                continue
            acks[ack['object']] = {
                'sha256': ack['sha256'], 'bytes': ack['bytes'],
                'local_encoded_path': encoded.relative_to(ROOT).as_posix(),
                'encoded_sha256': ack['storage']['sha256'],
            }
        sources[catalog['source_run_id']] = {'catalog': ref, 'acks': acks}
    cfg = read_json(ROOT / 'runs' / state['forward_phases']['TR15']['latest_full_state_source'] / 'config.json')
    remote = REMOTE.replace('PARAMETERS', repr({'sources': sources}))
    result = subprocess.run(ssh_command(cfg), input=remote, text=True, encoding='utf-8', capture_output=True, timeout=125)
    if result.returncode:
        raise RuntimeError(result.stderr[-4000:])
    server = json.loads(result.stdout)
    source = (ROOT / 'scripts/run_experiment.py').read_text(encoding='utf-8-sig')
    tree = ast.parse(source)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'artifact_gib')
    env = {'ROOT': ROOT, 'os': os, 'stat': stat, 'Path': Path}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), 'existing_artifact_counter', 'exec'), env)
    local = env['artifact_gib']()
    assert sha256(state_file) == state_hash, 'Controller state changed during read-only inspection'
    value = {'at': utcnow(), 'preparation_only': True, 'state_sha256': state_hash,
             'local_project_GiB': local, 'local_physical_free_GiB': shutil.disk_usage(ROOT).free / 2**30,
             'local_counter_source_sha256': sha256(ROOT / 'scripts/run_experiment.py'),
             'server': server, 'inspection_wall_seconds': time.monotonic() - started,
             'candidate_is_inventory_only_not_deletion_authority': True}
    atomic_json(DEST / 'CAPACITY_INVENTORY.json', value)
    print(json.dumps({'local_GiB': local, 'local_free_GiB': value['local_physical_free_GiB'],
                      'server_GiB': sum(server['project_logical_bytes'].values()) / 2**30,
                      'server_free_GiB': server['physical_free_bytes'] / 2**30,
                      'candidate_files': server['candidate_files'],
                      'candidate_original_GiB': server['candidate_raw_bytes'] / 2**30,
                      'candidate_logical_GiB': server['candidate_logical_bytes'] / 2**30,
                      'source_jobs': [{k: j[k] for k in ('run_id', 'terminal_verified', 'candidate_files')} for j in server['source_jobs']]}, indent=2))


if __name__ == '__main__':
    main()
