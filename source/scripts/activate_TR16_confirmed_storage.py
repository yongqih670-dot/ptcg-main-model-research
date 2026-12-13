"""Activate only the directly confirmed private storage profile; preserve old tickets."""
from pathlib import Path
import ast,base64,json,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103'
def main():
 s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR16'];assert not s.get('active_job') and not s.get('active_run_id')
 source=R/'runs'/phase['latest_full_state_source'];lease=read_json(source/'remote-job.json');cfg=read_json(source/'config.json')
 tree=ast.parse((R/'ptcg_lab/tr16_framework.py').read_text());fn=ast.unparse(next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='storage_ceiling'))
 p={'lease':lease,'profile':base64.b64encode((D/'SERVER_STORAGE_PROFILE.json').read_bytes()).decode(),
  'validator':base64.b64encode((R/'ptcg_lab/storage_profile.py').read_bytes()).decode(),
  'previous_sha256':read_json(D.parent/'SERVER_STORAGE_ACTIVATED.json')['active_profile_sha256'],'function':fn}
 code='P='+repr(p)+r'''
import os,json,sys,types,hashlib,base64,signal,subprocess,time,shutil,copy
from pathlib import Path
signal.alarm(50)
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');old=Path('/srv/storage1/project_user/ptcg-hybrid-v3');job=r/'jobs'/P['lease']['run_id']
for f in [r,old,job,r/'control',r/'control/ptcg_lab']:
 assert f.resolve()==f and not f.is_symlink() and f.stat().st_uid==os.getuid()==1005
assert json.loads((r/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(r)}
mount=subprocess.run(['findmnt','-T',str(r),'-n','-o','TARGET,SOURCE,FSTYPE'],capture_output=True,text=True,check=True,timeout=5).stdout.strip()
assert mount.split()==['/srv/storage2','/dev/sde1','ext4']
sys.path.insert(0,str(job/'control'))
from ptcg_lab import systemd_job
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(P['lease']['unit'])
assert systemd_job.identity(props,boot)==P['lease']['identity'] and systemd_job.terminal(props) and not props['ControlGroup']
backup=r/'control/TR16-storage-revision-20261103';backup.mkdir(mode=0o700)
def write(f,raw):
 assert f.resolve().is_relative_to(r) and not f.is_symlink() and f.parent.resolve().is_relative_to(r)
 tmp=f.with_name(f.name+'.revision-partial');tmp.parent.mkdir(parents=True,exist_ok=True)
 with tmp.open('xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
 os.replace(tmp,f);fd=os.open(str(f.parent),os.O_RDONLY|os.O_DIRECTORY);os.fsync(fd);os.close(fd)
profile=r/'.ptcg-storage.json';before=profile.read_bytes();assert hashlib.sha256(before).hexdigest()==P['previous_sha256']
validator=r/'control/ptcg_lab/storage_profile.py';write(backup/'before.ptcg-storage.json',before);write(backup/'before.storage_profile.py',validator.read_bytes())
code=base64.b64decode(P['validator'],validate=True);raw=base64.b64decode(P['profile'],validate=True)
module=types.ModuleType('ptcg_lab.storage_profile');exec(compile(code,'confirmed-storage','exec'),module.__dict__)
new=json.loads(raw);previous=json.loads(before);assert module.validate(new,r)['hard_max_bytes']==240*2**30
assert module.ticket_ceiling({'storage_profile':previous,'project_root':str(r)})==192*2**30
for key in ['hard_max_bytes','warning_bytes','free_reserve_bytes','retained_roots','authority_canonical_sha256']:
 bad=copy.deepcopy(new);bad[key]=0
 try:module.validate(bad,r)
 except (ValueError,TypeError):pass
 else:raise AssertionError('Invalid storage field accepted: '+key)
write(validator,code);write(profile,raw);sys.modules['ptcg_lab.storage_profile']=module
from ptcg_lab.server_workspace import owned_root,logical_bytes,admit
from ptcg_lab.framework_v2_training import ProjectCapacity
from ptcg_lab.tr16_scope import validate_remote
owned_root(r,new['project_id']);owned_root(old,new['project_id']);retained=logical_bytes(old)
live=admit(r,112*2**30);assert live['hard_max_bytes']==240*2**30 and live['retained_old_bytes']==retained
try:admit(r,112*2**30,hard_max=192*2**30)
except OSError:old_project_reject=True
else:raise AssertionError('Old192 forecast did not reject')
ticket=json.loads((job/'ticket.json').read_text());old_ticket=copy.deepcopy(ticket)
ticket.update(storage_profile=new,workspace_hard_max_bytes=240*2**30)
env={'__package__':'ptcg_lab','validate_remote':validate_remote};exec(compile(P['function'],'confirmed-native-capacity','exec'),env)
assert env['storage_ceiling'](old_ticket)==192*2**30 and env['storage_ceiling'](ticket)==240*2**30
if (r/'capacity.json').exists():write(backup/'before.capacity.json',(r/'capacity.json').read_bytes())
gate=ProjectCapacity(r,240*2**30,retained_bytes=retained,external_reserve=256*2**20)
token=gate.reserve(112*2**30);gate.finish(token,0)
try:gate.reserve(240*2**30)
except OSError:hard_rejected=True
else:raise AssertionError('240GiB hard ceiling failed')
original=gate.disk_free;gate.disk_free=lambda:19*2**30
try:gate.check()
except OSError:free_rejected=True
else:raise AssertionError('20GiB reserve failed')
finally:gate.disk_free=original
bad=copy.deepcopy(ticket);bad['workspace_hard_max_bytes']=192*2**30
try:env['storage_ceiling'](bad)
except ValueError:mixed_rejected=True
else:raise AssertionError('Mixed ticket accepted')
gate.check()
receipt={'at_unix':time.time(),'complete':True,'CPU_only':True,'GPU_used':False,'new_scientific_decisions':0,
 'uid':1005,'root':str(r),'mount':mount,'backup_root':str(backup),'previous_profile_sha256':hashlib.sha256(before).hexdigest(),
 'active_profile_sha256':hashlib.sha256(raw).hexdigest(),'validator_sha256':hashlib.sha256(code).hexdigest(),
 'new240GiB_actual_project_admission':live,'old192GiB_ticket_preserved':True,'old192GiB_112growth_rejected':old_project_reject,
 'new240GiB_native_112growth_passed':True,'native240GiB_hard_rejected':hard_rejected,'physical20GiB_rejected':free_rejected,
 'mixed_ticket_rejected':mixed_rejected,'all_invalid_profiles_rejected':True,'retained_HDD1_counted_and_not_written':True,
 'native_class_unchanged_sha256':hashlib.sha256((job/'control/ptcg_lab/framework_v2_training.py').read_bytes()).hexdigest(),
 'physical_free_bytes':shutil.disk_usage(r).free,'native_cap_function':P['function']}
write(backup/'activation-receipt.json',(json.dumps(receipt,indent=2)+'\n').encode());print(json.dumps(receipt))
'''
 # Native capacity imports torch from the unchanged private environment.
 command=ssh_command(cfg);command[-3]='/srv/storage2/project_user/ptcg-hybrid-v3/.venv/bin/python'
 began=time.monotonic();x=subprocess.run(command,input=code,text=True,capture_output=True,timeout=60)
 if x.returncode:raise RuntimeError(x.stderr[-2500:])
 result=json.loads(x.stdout);result.update(observed_at=utcnow(),CPU_preparation_wall_seconds=time.monotonic()-began)
 atomic_json(D/'SERVER_STORAGE_ACTIVATED.json',result);print(json.dumps(result))
if __name__=='__main__':main()
