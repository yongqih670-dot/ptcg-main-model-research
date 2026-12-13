"""Capture exact small terminal evidence for the direct user pause; read-only."""
from pathlib import Path
import sys
R=Path(r'D:/project');p=R/'scripts/inspect_NT1_job.py';s=p.read_text(encoding='utf-8')
extra=r'''
import hashlib,base64
assert props['ActiveState'] in ('failed','inactive') and not props['ControlGroup']
cg=Path('/sys/fs/cgroup/user.slice/user-1005.slice/research@example.invalid/app.slice')/P['lease']['unit']
procs=(cg/'cgroup.procs').read_text().split() if (cg/'cgroup.procs').exists() else []
assert not procs
result['owned_cgroup_terminal']={'path':str(cg),'exists':cg.exists(),'process_ids':procs}
result['original_small_evidence']={}
names=['recovery-v2.json','metrics.json','progress.json','framework-v2-cadence.jsonl','NT1-real-input-parity.json',
 'NT1-selfplay-snapshot-audit.json','phase-timing-train.json','active-clock-server.json','manual-training-control.json',
 'failure.json','logs/payload.log','training-updates.json','league.json','framework-v2-cold-recovery.json',
 'latest-exact-GPU-restore.json','complete-inherited-state-restore.json','source-hashes.json']
for name in names:
 path=j/name
 if not path.exists():continue
 assert not path.is_symlink() and path.resolve().is_relative_to(j)
 before=path.stat();assert before.st_uid==1005 and before.st_size<=8*2**20
 data=path.read_bytes();after=path.stat()
 assert (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns)
 result['original_small_evidence'][name]={'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'base64':base64.b64encode(data).decode()}
'''
needle="for name in ['progress.json',";assert needle in s;s=s.replace(needle,extra+'\n'+needle,1)
s=s.replace('print(x.stdout)', '''d=json.loads(x.stdout)
import base64
from ptcg_lab.io import atomic_json,utcnow,sha256
folder=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109/user-pause-20261109';files={}
for name,item in d['original_small_evidence'].items():
 target=folder/'remote-evidence'/name;target.parent.mkdir(parents=True,exist_ok=True);assert not target.exists()
 data=base64.b64decode(item['base64'],validate=True);assert len(data)==item['bytes'];target.write_bytes(data);assert sha256(target)==item['sha256']
 files[name]={'path':target.relative_to(R).as_posix(),'sha256':item['sha256'],'bytes':item['bytes']}
target=folder/'TERMINAL_ORIGINAL_EVIDENCE_CAPTURE.json';assert not target.exists()
atomic_json(target,{'at':utcnow(),'run_id':d['run_id'],'service':d['service'],'owned_cgroup_terminal':d['owned_cgroup_terminal'],'files':files,'read_only':True})
print(json.dumps({'service':d['service'],'cgroup':d['owned_cgroup_terminal'],'original_files_captured':len(files),'missing_cold_recovery_expected_due_to_user_stop':'framework-v2-cold-recovery.json' not in files,'receipt_sha256':sha256(target)}))
''')
sys.argv=[str(p),'20261109T112313Z_nt1-d0-science-001_7aea65']
exec(compile(s,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
