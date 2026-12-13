"""Actual approved host metadata only. No job start, upload, lease or writes."""
import datetime,hashlib,json,subprocess,sys,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
REMOTE=r'''
import hashlib,json,os,pathlib,resource,shutil,subprocess,time
resource.setrlimit(resource.RLIMIT_CPU,(10,10))
resource.setrlimit(resource.RLIMIT_AS,(256*2**20,256*2**20))
started=time.monotonic();root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
if root.is_symlink() or root.resolve()!=root or root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077:raise ValueError('Owned private root binding differs')
marker=root/'.ptcg-owner.json'
if marker.is_symlink() or marker.stat().st_size>4096 or marker.stat().st_uid!=os.getuid():raise ValueError('Owner marker differs')
owner=json.loads(marker.read_text())
if owner.get('root')!=str(root) or owner.get('uid')!=os.getuid():raise ValueError('Owner proof differs')
lease=root/'control/lease.json';service=None;unit=None
if lease.exists():
 if lease.is_symlink() or lease.stat().st_size>16384:raise ValueError('Lease metadata differs')
 bound=json.loads(lease.read_text());unit=bound['unit']
 if not unit.startswith('ptcg-') or not unit.endswith('.service') or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.@' for c in unit):raise ValueError('Foreign service name')
 r=subprocess.run(['systemctl','--user','show',unit,'--property=ActiveState,SubState,MainPID,Result,InvocationID,ControlGroup,ExecMainStatus,MemoryMax,CPUQuotaPerSecUSec'],capture_output=True,text=True,timeout=5)
 service={'returncode':r.returncode,'properties':dict(line.split('=',1) for line in r.stdout.splitlines() if '=' in line)}
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,name,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5)
mem={}
for line in pathlib.Path('/proc/meminfo').read_text().splitlines():
 if line.split(':')[0] in ('MemTotal','MemAvailable'):mem[line.split(':')[0]]=int(line.split()[1])*1024
env=[]
for p in sorted(root.iterdir()):
 if len(env)>=50:break
 if p.is_symlink():continue
 if p.is_dir() and any(k in p.name.lower() for k in ('env','venv','runtime')):
  env.append({'name':p.name,'python_exists':(p/'bin/python').exists(),'real_path':str(p.resolve())})
result={'observed_unix':time.time(),'root':str(root),'owner':owner,'owner_sha256':hashlib.sha256(marker.read_bytes()).hexdigest(),
 'free_bytes':shutil.disk_usage(root).free,'host_memory':mem,'CPU_count':os.cpu_count(),'latest_owned_unit':unit,'owned_service':service,
 'GPU_probe_returncode':gpu.returncode,'approved_GPU_rows':[s for s in gpu.stdout.splitlines() if s.split(',')[0].strip() in ('4','5','6','7')],
 'environment_candidates':env,'root_directory_names':[p.name for p in sorted(root.iterdir()) if p.is_dir()][:35],
 'wall_seconds':time.monotonic()-started,'read_only':True,'job_started':False,'scientific_credit':0}
print(json.dumps(result))
'''
def main():
 output=ROOT/'reports'/('server-readonly-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]);output.mkdir(parents=True)
 command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes',
          '-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-']
 started=time.monotonic();result=subprocess.run(command,input=REMOTE,text=True,capture_output=True,timeout=30,check=False)
 receipt={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'exit_code':result.returncode,'wall_seconds':time.monotonic()-started,
  'remote_script_sha256':hashlib.sha256(REMOTE.encode()).hexdigest(),'read_only':True,'GPU_job_seconds':0,'scientific_credit':0,'output':str(output)}
 (output/'stdout.json').write_text(result.stdout,encoding='utf-8');(output/'stderr.log').write_text(result.stderr,encoding='utf-8')
 (output/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 print(json.dumps(receipt))
 if result.returncode:raise SystemExit(result.returncode)
 d=json.loads(result.stdout);print(json.dumps(d,ensure_ascii=False))
if __name__=='__main__':main()
