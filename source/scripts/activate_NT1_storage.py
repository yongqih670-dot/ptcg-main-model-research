"""Finite owned-root storage amendment and real native capacity gate proof."""
from pathlib import Path
import base64,copy,hashlib,json,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.nt1_scope import AUTH
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109/storage-amendment-001'

def main():
 s=read_json(R/'research/autonomy/state.json');assert not s.get('active_job') and not s.get('active_run_id');assert not D.exists()
 obs=read_json(D.parent/'INITIAL_SERVER_RESOURCE_OBSERVATION.json');before=obs['storage_profile']
 assert before['hard_max_bytes']==240*2**30
 profile={**before,'schema':'ptcg_HDD2_NT1_storage_v1','hard_max_bytes':304*2**30,'warning_bytes':264*2**30,'authority':AUTH,
  'authority_canonical_sha256':hashlib.sha256(json.dumps(AUTH,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
 from ptcg_lab.storage_profile import validate
 validate(profile,profile['root']);D.mkdir()
 atomic_json(D/'SERVER_STORAGE_PROFILE.json',profile)
 cfg=read_json(R/'runs/20261104T053354Z_tr16-s008_3c5203/config.json')
 payload={'profile':profile,'previous':before,'lease':obs['lease'],'identity':obs['terminal_identity'],
  'validator':base64.b64encode((R/'ptcg_lab/storage_profile.py').read_bytes()).decode()}
 code='P='+repr(payload)+r'''
import os,json,sys,base64,hashlib,signal,subprocess,shutil,copy,time,types
from pathlib import Path
signal.alarm(55)
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');old=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
for path in [root,old,root/'control',root/'control/ptcg_lab']:
 assert path.resolve()==path and not path.is_symlink() and path.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
mount=subprocess.run(['findmnt','-T',str(root),'-n','-o','TARGET,SOURCE,FSTYPE'],capture_output=True,text=True,check=True,timeout=5).stdout.strip()
assert mount.split()==['/srv/storage2','/dev/sde1','ext4']
job=root/'jobs'/P['lease']['run_id'];sys.path.insert(0,str(job/'control'))
from ptcg_lab import systemd_job
props=systemd_job.inspect_service(P['lease']['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
assert systemd_job.identity(props,boot)==P['identity'] and systemd_job.terminal(props) and not props['ControlGroup']
units=json.loads(subprocess.run(['systemctl','--user','list-units','--all','--type=service','--no-pager','--output=json','ptcg-hybrid-*.service'],capture_output=True,text=True,check=True,timeout=10).stdout)
assert not [u for u in units if u.get('active') in ('active','activating','reloading','deactivating') and u.get('sub')!='exited']
assert json.loads((root/'.ptcg-storage.json').read_bytes())==P['previous']
backup=root/'control/NT1-storage-amendment-001';backup.mkdir(mode=0o700)
def write(path,raw):
 assert path.resolve().is_relative_to(root) and not path.is_symlink()
 temp=path.with_name(path.name+'.partial')
 with temp.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 os.replace(temp,path);fd=os.open(str(path.parent),os.O_RDONLY|os.O_DIRECTORY);os.fsync(fd);os.close(fd)
for name,path in [('before.profile.json',root/'.ptcg-storage.json'),('before.validator.py',root/'control/ptcg_lab/storage_profile.py')]:write(backup/name,path.read_bytes())
module=types.ModuleType('ptcg_lab.storage_profile');raw=base64.b64decode(P['validator'],validate=True);exec(compile(raw,'NT1-storage-validator','exec'),module.__dict__)
new=P['profile'];module.validate(new,root);module.validate(P['previous'],root)
for key in ['hard_max_bytes','warning_bytes','free_reserve_bytes','retained_roots','authority_canonical_sha256']:
 bad=copy.deepcopy(new);bad[key]=0
 try:module.validate(bad,root)
 except (ValueError,TypeError):pass
 else:raise AssertionError('Invalid profile accepted: '+key)
write(root/'control/ptcg_lab/storage_profile.py',raw);write(root/'.ptcg-storage.json',(json.dumps(new,indent=2)+'\n').encode());sys.modules['ptcg_lab.storage_profile']=module
from ptcg_lab.server_workspace import owned_root,logical_bytes,admit
from ptcg_lab.framework_v2_training import ProjectCapacity
owned_root(root,new['project_id']);owned_root(old,new['project_id']);retained=logical_bytes(old)
live=admit(root,8*2**30);assert live['hard_max_bytes']==304*2**30
try:admit(root,8*2**30,hard_max=240*2**30)
except OSError:old_reject=True
else:raise AssertionError('Old240 cap unexpectedly passed8GiB growth')
gate=ProjectCapacity(root,304*2**30,retained_bytes=retained,external_reserve=256*2**20)
token=gate.reserve(8*2**30);gate.finish(token,0)
try:gate.reserve(304*2**30)
except OSError:hard_reject=True
else:raise AssertionError('Hard ceiling ineffective')
original=gate.disk_free;gate.disk_free=lambda:19*2**30
try:gate.check()
except OSError:free_reject=True
else:raise AssertionError('20GiB physical reserve ineffective')
finally:gate.disk_free=original
gate.check()
result={'at_unix':time.time(),'complete':True,'CPU_only':True,'no_GPU_or_science':True,'root':str(root),'uid':1005,'mount':mount,
 'old240_tickets_still_validate':True,'actual_old240_growth8_rejected':old_reject,'actual_new304_growth8_passed':True,
 'native304_hard_rejected':hard_reject,'physical20GiB_rejected':free_reject,'all_invalid_profiles_rejected':True,
 'actual_admission':live,'physical_free_bytes':shutil.disk_usage(root).free,'active_profile':new,
 'validator_sha256':hashlib.sha256(raw).hexdigest(),'backup_root':str(backup),'retained_HDD1_not_written':True,'old_tickets_not_changed':True}
write(backup/'ACCEPTANCE.json',(json.dumps(result,indent=2)+'\n').encode());print(json.dumps(result))
'''
 command=ssh_command(cfg);command[-3]='/srv/storage2/project_user/ptcg-hybrid-v3/.venv/bin/python'
 began=time.monotonic();result=subprocess.run(command,input=code,text=True,capture_output=True,timeout=60)
 if result.returncode:
  atomic_json(D/'FAILURE.json',{'at':utcnow(),'stderr':result.stderr[-3000:],'exit_code':result.returncode,'seconds':time.monotonic()-began});raise RuntimeError(result.stderr[-3000:])
 value=json.loads(result.stdout);value['measured_CPU_control_seconds']=time.monotonic()-began;atomic_json(D/'ACCEPTANCE.json',value)
 s=read_json(R/'research/autonomy/state.json');p=read_json(R/'research/autonomy/policy.json');phase=s['forward_phases']['NT1']
 phase['storage_amendment']={'path':(D/'ACCEPTANCE.json').relative_to(R).as_posix(),'sha256':sha256(D/'ACCEPTANCE.json')}
 phase['server_storage_profile']=profile
 p['execution']['hybrid'].update(server_workspace_target_gib=264,server_workspace_hard_max_gib=304)
 s['budget_used']['cpu_job_wall_hours']+=value['measured_CPU_control_seconds']/3600
 atomic_json(R/'research/autonomy/policy.json',p);atomic_json(R/'research/autonomy/state.json',s)
 print(json.dumps({k:value[k] for k in ['complete','actual_old240_growth8_rejected','actual_new304_growth8_passed','native304_hard_rejected','physical20GiB_rejected','physical_free_bytes']}))

if __name__=='__main__':main()
