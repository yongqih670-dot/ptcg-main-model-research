"""One bounded, owned server storage activation and live difference checks."""
from pathlib import Path
import base64,json,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/TR16-volume-600000-20261102'
def main():
 began=time.monotonic();s=read_json(R/'research/autonomy/state.json')
 assert s.get('active_job') is None and s.get('active_run_id') is None and 'TR16' not in s['forward_phases']
 cfg=read_json(R/'runs'/s['forward_phases']['TR15']['latest_full_state_source']/'config.json')
 p={'profile':base64.b64encode((D/'SERVER_STORAGE_PROFILE.json').read_bytes()).decode(),
    'validator':base64.b64encode((R/'ptcg_lab/storage_profile.py').read_bytes()).decode(),
    'expected_old_profile_sha256':'9fa44ba5973261784a02c9c732c97f45b3313d807cd056a844e5b9be0f59a34a',
    'workspace_code':base64.b64encode((R/'ptcg_lab/server_workspace.py').read_bytes()).decode()}
 remote=r'''
import os,json,hashlib,base64,subprocess,signal,shutil,time,types,sys,copy
from pathlib import Path
signal.alarm(110)
p=PARAMETERS;r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');old=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
assert r.resolve()==r and not r.is_symlink() and r.stat().st_uid==os.getuid()==1005 and not r.stat().st_mode&0o077
assert json.loads((r/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(r)}
assert old.resolve()==old and old.stat().st_uid==1005 and not old.is_symlink()
mount=subprocess.run(['findmnt','-T',str(r),'-n','-o','TARGET,SOURCE,FSTYPE'],capture_output=True,text=True,check=True,timeout=10).stdout.strip()
assert mount.split()==['/srv/storage2','/dev/sde1','ext4']
lease=json.loads((r/'control/lease.json').read_text())
shown=subprocess.run(['systemctl','--user','show',lease['unit'],'-p','InvocationID','-p','ActiveState','-p','SubState','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10).stdout
props=dict(row.split('=',1) for row in shown.splitlines() if '=' in row)
ident=json.loads((r/'jobs'/lease['run_id']/'identity.json').read_text());assert props['InvocationID']==ident['invocation_id']
assert props['ActiveState'] in ('inactive','failed') or (props['ActiveState']=='active' and props['SubState']=='exited')
if props.get('ControlGroup'):
 group=Path('/sys/fs/cgroup')/props['ControlGroup'].lstrip('/');assert not group.exists() or not (group/'cgroup.procs').read_text().strip()
profile=r/'.ptcg-storage.json';before=profile.read_bytes();assert hashlib.sha256(before).hexdigest()==p['expected_old_profile_sha256']
pkg=r/'control/ptcg_lab';assert pkg.resolve()==pkg and pkg.stat().st_uid==1005 and not pkg.is_symlink()
backup=r/'control/TR16-storage-activation-20261102';assert not backup.exists();backup.mkdir(mode=0o700)
def write(path,data):
 assert path.resolve().is_relative_to(r) and not path.is_symlink()
 if path.exists():assert path.stat().st_uid==1005
 tmp=path.with_name(path.name+'.TR16.tmp');assert not tmp.exists()
 with tmp.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
 os.chmod(tmp,0o600);tmp.replace(path)
 fd=os.open(str(path.parent),os.O_RDONLY|os.O_DIRECTORY);os.fsync(fd);os.close(fd)
write(backup/'before.ptcg-storage.json',before)
validator=pkg/'storage_profile.py'
if validator.exists():write(backup/'before.storage_profile.py',validator.read_bytes())
else:write(backup/'validator-previously-absent.json',b'{"absent":true}\n')
code=base64.b64decode(p['validator'],validate=True);new=base64.b64decode(p['profile'],validate=True)
module=types.ModuleType('ptcg_lab.storage_profile');exec(compile(code,'prospective-storage','exec'),module.__dict__)
candidate=json.loads(new);old_profile=json.loads(before)
assert module.validate(candidate,r)['hard_max_bytes']==192*2**30
assert module.ticket_ceiling({'storage_profile':old_profile,'project_root':str(r)})==80*2**30
for change in ('hard_max_bytes','root','free_reserve_bytes','retained_roots'):
 bad=copy.deepcopy(candidate);bad[change]=0
 try:module.validate(bad,r)
 except (ValueError,TypeError):pass
 else:raise AssertionError('Invalid profile accepted: '+change)
write(validator,code);write(profile,new)
package=types.ModuleType('ptcg_lab');package.__path__=[str(pkg)];sys.modules['ptcg_lab']=package;sys.modules['ptcg_lab.storage_profile']=module
workspace=types.ModuleType('ptcg_lab.server_workspace');exec(compile(base64.b64decode(p['workspace_code']),'unchanged-workspace','exec'),workspace.__dict__)
workspace.owned_root(r,candidate['project_id']);workspace.owned_root(old,candidate['project_id'])
live=workspace.admit(r,16*2**30)
assert live['hard_max_bytes']==192*2**30 and live['retained_old_bytes']>0 and live['free_bytes']-16*2**30>=20*2**30
# Actual observed80GiB old-ticket ceiling still rejects the same16GiB growth.
try:workspace.admit(r,16*2**30,hard_max=80*2**30)
except OSError:old_ticket_rejects=True
else:raise AssertionError('Expected old80GiB gate did not reject')
receipt={'at_unix':time.time(),'complete':True,'scope':'TR16_owned_storage_difference','uid':1005,'root':str(r),'mount':mount,
 'previous_profile_sha256':hashlib.sha256(before).hexdigest(),'active_profile_sha256':hashlib.sha256(profile.read_bytes()).hexdigest(),
 'validator_sha256':hashlib.sha256(validator.read_bytes()).hexdigest(),'new_192GiB_admission':live,
 'old_ticket_80GiB_limit_preserved':old_ticket_rejects,'invalid_authority_scope_rejected':True,
 'physical_free_reserve_20GiB':True,'retained_HDD1_counted_and_not_written':True,'no_live_controlled_service':True,
 'backup_root':str(backup),'GPU':subprocess.run(['nvidia-smi','--query-gpu=index,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout.strip()}
write(backup/'activation-receipt.json',(json.dumps(receipt,indent=2)+'\n').encode());print(json.dumps(receipt))
'''.replace('PARAMETERS',repr(p))
 result=subprocess.run(ssh_command(cfg),input=remote,text=True,capture_output=True,timeout=125)
 if result.returncode:raise RuntimeError(result.stderr[-3500:])
 receipt=json.loads(result.stdout);receipt.update(observed_at=utcnow(),local_coordinator_wall_seconds=time.monotonic()-began)
 atomic_json(D/'SERVER_STORAGE_ACTIVATED.json',receipt)
 print(json.dumps(receipt,ensure_ascii=False))
if __name__=='__main__':main()
