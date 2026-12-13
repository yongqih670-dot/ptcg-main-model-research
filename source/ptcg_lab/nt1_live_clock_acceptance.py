"""Local CPU case invokes exactly one bounded isolated Linux clock fixture."""
import base64,hashlib,json,os,subprocess,time
from pathlib import Path
from .io import read_json,atomic_json,sha256,utcnow
from .server_boundary_audit import ssh_command

def run_linux_difference(root,config,output):
 root=Path(root);output=Path(output);fixture=config['linux_clock_fixture'];path=root/fixture['path']
 if sha256(path)!=fixture['sha256']:raise ValueError('Registered Linux clock fixture changed')
 names=['__init__.py','active_clock.py','nt1_clock_health.py','nt1_live_clock.py']
 files={name:(root/'ptcg_lab'/name).read_bytes() for name in names if name!='__init__.py'}
 source_id=config['source_run_id'];source_config=read_json(root/'runs'/source_id/'config.json')
 payload={'fixture':base64.b64encode(path.read_bytes()).decode(),'fixture_sha256':fixture['sha256'],
  'files':{name:{'base64':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest()} for name,data in files.items()},
  'run_id':output.name,'source_run_id':source_id,'root':source_config['server_project_root'],'project_id':source_config['project_id']}
 script="""import json,os,sys,base64,hashlib,subprocess,time
from pathlib import Path
p=PAYLOAD
r=Path(p['root']);old=r/'jobs'/p['source_run_id']
sys.path.insert(0,str(old/'control'))
from ptcg_lab.server_workspace import owned_root,inside,admit
r=owned_root(str(r),p['project_id']);admit(r,8*2**20,hard_max=240*2**30)
job=inside(r,r/'engineering'/'nt1-clock-live-difference'/p['run_id']);job.mkdir(parents=True,mode=0o700)
package=job/'control/ptcg_lab';package.mkdir(parents=True)
(package/'__init__.py').write_text('__path__.append('+repr(str(old/'control/ptcg_lab'))+')\\n')
for name,item in p['files'].items():
 data=base64.b64decode(item['base64']);assert hashlib.sha256(data).hexdigest()==item['sha256'];(package/name).write_bytes(data)
data=base64.b64decode(p['fixture']);assert hashlib.sha256(data).hexdigest()==p['fixture_sha256'];(job/'fixture.py').write_bytes(data)
unit='ptcg-nt1-clock-'+p['run_id'].rsplit('_',1)[-1]+'.service'
ticket=json.loads((old/'ticket.json').read_bytes());ticket.update(run_id=job.name,job_directory=str(job),unit=unit,lease_epoch=100000+ticket['lease_epoch'])
(job/'ticket.json').write_text(json.dumps(ticket))
env={'CUDA_VISIBLE_DEVICES':'','PYTHONDONTWRITEBYTECODE':'1','PTCG_JOB_RUN_ID':job.name,'PTCG_JOB_LEASE_EPOCH':str(ticket['lease_epoch'])}
command=['systemd-run','--user','--wait','--pipe','--collect','--unit='+unit,'--property=CPUQuota=100%',
 '--property=MemoryMax=1073741824','--property=RuntimeMaxSec=600','--property=TimeoutStopSec=10',
 '--property=KillMode=control-group','--property=TasksMax=64']
command += ['--setenv='+k+'='+v for k,v in env.items()]
command += [str(r/'.venv/bin/python'),'-B','-u',str(job/'fixture.py'),str(job)]
result=subprocess.run(command,capture_output=True,text=True,timeout=660)
(job/'fixture-stdout.log').write_text(result.stdout);(job/'fixture-stderr.log').write_text(result.stderr)
if result.returncode:raise RuntimeError('Owned CPU fixture failed:'+result.stderr[-3000:]+result.stdout[-3000:])
report=json.loads((job/'clock-difference-result.json').read_bytes());report['owned_unit']=unit;report['server_job']=str(job)
print(json.dumps(report))
""".replace('PAYLOAD',repr(payload))
 deadline=float(os.environ['PTCG_JOB_DEADLINE_UNIX']);timeout=min(800,deadline-time.time()-20)
 if timeout<660:raise ValueError('Insufficient bounded CPU difference time')
 result=subprocess.run(ssh_command(source_config)+['python3 -'],input=script,capture_output=True,text=True,encoding='utf8',timeout=timeout)
 (output/'Linux-clock-SSH-stderr.log').write_text(result.stderr,encoding='utf8')
 if result.returncode:raise RuntimeError(result.stderr[-5000:])
 report=json.loads(result.stdout)
 if not report['complete'] or report['GPU_used'] or report['scientific_optimizer_steps'] or report['actual_injected_durable_stall_seconds']<45 or report['CPU_max'].split()!=['100000','100000']:
  raise ValueError('Actual Linux slow-disk clock difference incomplete')
 atomic_json(output/'Linux-live-clock-difference.json',{'at':utcnow(),**report});return report
