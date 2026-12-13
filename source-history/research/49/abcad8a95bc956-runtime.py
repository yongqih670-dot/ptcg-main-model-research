"""Finite engineering resource/source guards shared by all new workers."""
import hashlib,json,os,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent;TICKET=json.loads((ROOT.parent/'ticket.json').read_text())
PROJECT=Path(TICKET['project_root'])
os.environ.update(PTCG_PROJECT_ROOT=str(PROJECT),PTCG_PROJECT_ID=TICKET['project_id'],PTCG_JOB_DEADLINE_UNIX=str(TICKET['deadline_unix']))
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
os.sched_setaffinity(0,set(TICKET['CPU_affinity']))
os.environ['CUDA_VISIBLE_DEVICES']='' if TICKET['GPU_index'] is None else str(TICKET['GPU_index'])
def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  while data:=f.read(2**20):h.update(data)
 return h.hexdigest()
def bind(variant):
 global VARIANT
 VARIANT=variant
 sys.path.insert(0,str(ROOT/variant))
 import torch
 torch.set_num_threads(2 if len(TICKET['CPU_affinity'])>=2 else 1);torch.set_num_interop_threads(1)
 torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False;torch.set_float32_matmul_precision('highest')
 if TICKET.get('benchmark_case') is not None:
  expected=json.loads((ROOT/'PERFORMANCE_PROTOCOL.json').read_text())['environment']
  if environment()!=expected:raise ValueError('Frozen actual software/hardware environment drift')
 return torch
def live():
 cg=Path('/sys/fs/cgroup')/Path(Path('/proc/self/cgroup').read_text().strip().split('::')[-1]).relative_to('/')
 mem=int((cg/'memory.max').read_text());q,p=map(int,(cg/'cpu.max').read_text().split())
 if mem!=TICKET['memory_max_bytes'] or q>p*len(TICKET['CPU_affinity']):raise RuntimeError('Actual cgroup resource limit differs')
 props=subprocess.run(['systemctl','--user','show',TICKET['unit'],'--property=InvocationID,MainPID,RuntimeMaxUSec'],capture_output=True,text=True,timeout=5,check=True)
 d=dict(x.split('=',1) for x in props.stdout.splitlines() if '=' in x)
 if d['InvocationID']!=os.environ['INVOCATION_ID']:raise RuntimeError('Service invocation differs')
 return {'cgroup':str(cg),'memory_max':mem,'cpu_max':[q,p],'CPU_affinity':sorted(os.sched_getaffinity(0)),'service':d,'memory_peak':int((cg/'memory.peak').read_text())}
def guard(reserve=30):
 if time.time()>TICKET['deadline_unix']-reserve:raise TimeoutError('Finite ticket reserve reached')
 free=__import__('shutil').disk_usage(PROJECT).free
 if free<20*2**30:raise OSError('Physical free reserve reached')
 if TICKET['GPU_index'] is not None:
  from shared_gpu_policy import GPU,LIMITS,require_authorization,validate_foreign_sample,validate_processes
  from shared_gpu_entry import process_identity
  proposal=require_authorization(ROOT)
  if (TICKET['GPU_index'],TICKET['GPU_uuid'])!=(GPU['index'],GPU['uuid']):raise ValueError('Frozen shared GPU identity differs')
  validate_foreign_sample(json.loads((ROOT/'shared-load-latest.json').read_text()),time.time())
  lines=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_memory','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,check=True).stdout.splitlines();used=0
  rows=[];identities={};total=0
  for line in lines:
   a=[x.strip() for x in line.split(',')]
   if a[0]!=TICKET['GPU_uuid']:continue
   try:identity=process_identity(a[1]);group=identity['cgroup']
   except FileNotFoundError:continue
   identities[a[1]]=identity;rows.append({'pid':int(a[1]),'framebuffer_MiB':int(a[2])});total+=int(a[2])
   if TICKET['unit'] in group.strip().split('/'):used+=int(a[2])
  validate_processes(rows,identities,proposal['observed_basis']['external_processes'],TICKET['unit'],GPU['total_MiB']-total-128)
  if used>10240:raise MemoryError('Original10GiB GPU share exceeded')
def input_source(arm):
 d=json.loads((ROOT/'INPUT_SOURCES.json').read_text())[arm];source=PROJECT/'jobs'/d['run_id']
 if source.is_symlink() or source.resolve()!=source or source.stat().st_uid!=os.getuid():raise ValueError('Source path/owner changed')
 for name,key in [('recovery-v2.json','index_sha256'),('payload-config.json','config_sha256')]:
  if sha(source/name)!=d[key]:raise ValueError('Frozen source changed: '+name)
 return d,source
def environment():
 import platform,torch,numpy
 driver=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,name,driver_version,memory.total','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,check=True).stdout.splitlines()
 environment={'Python':sys.version,'executable':sys.executable,'executable_sha256':sha(sys.executable),'torch':torch.__version__,'torch_CUDA':torch.version.cuda,'numpy':numpy.__version__,
              'platform':platform.platform(),'torch_threads':torch.get_num_threads(),'torch_interop_threads':torch.get_num_interop_threads(),'TF32_matmul':torch.backends.cuda.matmul.allow_tf32,'TF32_cudnn':torch.backends.cudnn.allow_tf32,
              'autocast_cpu':torch.is_autocast_enabled('cpu'),'autocast_cuda':torch.is_autocast_enabled('cuda'),'GPU_driver_rows':driver}
 return environment
def write_summary(value):
 value.update(science_credit=0,live=live(),environment=environment());(ROOT/'summary.json').write_text(json.dumps(value,indent=2))
