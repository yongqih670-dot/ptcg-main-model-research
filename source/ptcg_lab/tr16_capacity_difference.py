"""Bounded CPU proof that TR16 native checkpoint capacity uses its192GiB ticket."""
from pathlib import Path
import ast,base64,json,subprocess,time
from .io import read_json,atomic_json,sha256,utcnow
from .server_boundary_audit import ssh_command

def run(root,source,output):
 root=Path(root);source=Path(source);output=Path(output)
 cfg=read_json(source/'config.json');lease=read_json(source/'remote-job.json')
 code=(root/'ptcg_lab/tr16_framework.py').read_text(encoding='utf-8-sig')
 tree=ast.parse(code);node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='storage_ceiling')
 function=ast.unparse(node)
 params={'run_id':source.name,'identity':lease['identity'],'epoch':lease['lease_epoch'],
         'function':function,'framework_sha256':sha256(root/'ptcg_lab/tr16_framework.py')}
 remote=r'''
import os,sys,json,signal,subprocess,hashlib,copy
from pathlib import Path
signal.alarm(110)
os.environ['OMP_NUM_THREADS']='1';os.environ['MKL_NUM_THREADS']='1';os.environ['CUDA_VISIBLE_DEVICES']=''
p=PARAMETERS;r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');job=r/'jobs'/p['run_id']
assert r.resolve()==r and r.stat().st_uid==os.getuid()==1005 and not r.is_symlink()
assert job.resolve()==job and job.stat().st_uid==1005
ticket=json.loads((job/'ticket.json').read_text());assert ticket['lease_epoch']==p['epoch'] and ticket['run_id']==job.name
assert json.loads((job/'identity.json').read_text())==p['identity']
out=subprocess.run(['systemctl','--user','show',ticket['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10).stdout
props=dict(row.split('=',1) for row in out.splitlines() if '=' in row)
assert props['InvocationID']==p['identity']['invocation_id'] and props['ExecMainStartTimestampMonotonic']==p['identity']['start_monotonic']
assert props['ActiveState'] in ('failed','inactive') or props['ActiveState']=='active' and props['SubState']=='exited'
if props.get('ControlGroup'):
 g=Path('/sys/fs/cgroup')/props['ControlGroup'].lstrip('/');assert not g.exists() or not (g/'cgroup.procs').read_text().strip()
sys.path.insert(0,str(job/'control'))
from ptcg_lab.server_workspace import owned_root,logical_bytes
from ptcg_lab.framework_v2_training import ProjectCapacity
from ptcg_lab.tr16_scope import validate_remote
owned_root(r,ticket['project_id']);old=owned_root('/srv/storage1/project_user/ptcg-hybrid-v3',ticket['project_id'])
env={'__package__':'ptcg_lab','validate_remote':validate_remote};exec(compile(p['function'],'bound-TR16-storage-ceiling','exec'),env)
ceiling=env['storage_ceiling'](ticket);assert ceiling==192*2**30
retained=logical_bytes(old)
backup=r/'control/TR16-storage-activation-20261102/before-native-capacity-configuration.json'
if not backup.exists() and (r/'capacity.json').exists():backup.write_bytes((r/'capacity.json').read_bytes())
try:
 old_gate=ProjectCapacity(r,80*2**30,retained_bytes=retained,external_reserve=256*2**20)
 old_gate.reserve(16*2**30)
except OSError:old_rejected=True
else:raise AssertionError('Legacy80GiB native gate unexpectedly admitted future16GiB growth')
live=ProjectCapacity(r,ceiling,retained_bytes=retained,external_reserve=256*2**20)
token=live.reserve(16*2**30);live.finish(token,0)
try:live.reserve(192*2**30)
except OSError:hard_rejected=True
else:raise AssertionError('Native hard quota failed')
original=live.disk_free;live.disk_free=lambda:19*2**30
try:live.check()
except OSError:free_rejected=True
else:raise AssertionError('Native physical20GiB reserve failed')
finally:live.disk_free=original
bad=copy.deepcopy(ticket);bad['workspace_hard_max_bytes']=80*2**30
try:env['storage_ceiling'](bad)
except ValueError:bad_ticket_rejected=True
else:raise AssertionError('Mixed old/new native ticket accepted')
live.check()
print(json.dumps({'complete':True,'CPU_only':True,'optimizer_steps_executed':0,'new_scientific_decisions':0,
 'root':str(r),'source_run_id':job.name,'source_service_terminal_identity_verified':True,
 'hard_max_bytes':ceiling,'actual_project_bytes_including_HDD1':live.used,'retained_HDD1_bytes':retained,
 'next16GiB_native_reservation_passed':True,'legacy80GiB_reservation_rejected':old_rejected,
 'hard_ceiling_rejected':hard_rejected,'physical20GiB_reserve_rejected':free_rejected,
 'mixed_ticket_rejected':bad_ticket_rejected,'configuration_function':p['function'],
 'prospective_framework_sha256':p['framework_sha256'],'unchanged_capacity_class_sha256':hashlib.sha256((job/'control/ptcg_lab/framework_v2_training.py').read_bytes()).hexdigest()}))
'''.replace('PARAMETERS',repr(params))
 command=ssh_command(cfg)
 assert command[-3:]==['/usr/bin/python3','-B','-']
 command[-3]='/srv/storage2/project_user/ptcg-hybrid-v3/.venv/bin/python'
 began=time.monotonic();result=subprocess.run(command,input=remote,text=True,capture_output=True,timeout=125)
 if result.returncode:raise RuntimeError(result.stderr[-3000:])
 value=json.loads(result.stdout);value.update(at=utcnow(),bounded_CPU_job_wall_seconds=time.monotonic()-began)
 atomic_json(output/'TR16-native-capacity-difference.json',value)
 return value
