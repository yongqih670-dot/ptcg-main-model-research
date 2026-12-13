
import json,os,pathlib,subprocess,sys,time
root=pathlib.Path(__file__).resolve().parent;ticket=json.loads((root.parent/'ticket.json').read_text())
if ticket['kind']!='framework_candidate_GPU_difference' or ticket['science_credit']!=0:raise ValueError('New engineering-only ticket required')
os.environ['CUDA_VISIBLE_DEVICES']=str(ticket['GPU_index'])
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
os.sched_setaffinity(0,{ticket['CPU_affinity']})
cg=pathlib.Path('/sys/fs/cgroup')/pathlib.Path(pathlib.Path('/proc/self/cgroup').read_text().strip().split('::')[-1]).relative_to('/')
props=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=InvocationID,MainPID,RuntimeMaxUSec,MemoryMax,CPUQuotaPerSecUSec'],capture_output=True,text=True,timeout=5)
live=dict(s.split('=',1) for s in props.stdout.splitlines() if '=' in s)
if live.get('MainPID')!=str(os.getpid()) or live.get('InvocationID')!=os.environ.get('INVOCATION_ID'):raise RuntimeError('Actual GPU service identity differs')
summary={'status':'RUNNING','cases':[],'live_service':live,'GPU_index':ticket['GPU_index'],'science_credit':0,'native_or_original_checkpoint':False}
for arm in ('A','B'):
 for variant in ('baseline','candidate'):
  command=[sys.executable,'-I','-B',str(root/'gpu_worker.py'),'--variant',variant,'--arm',arm]
  result=subprocess.run(command,capture_output=True,text=True,timeout=min(120,max(1,ticket['deadline_unix']-time.time()-10)),check=False)
  out=root/'gpu-results';out.mkdir(exist_ok=True)
  (out/(variant+'-'+arm+'.stdout')).write_text(result.stdout);(out/(variant+'-'+arm+'.stderr')).write_text(result.stderr)
  if result.returncode:
   summary.update(status='FAIL',failed_case=variant+'-'+arm,error=result.stderr[-12000:]);break
  summary['cases'].append(json.loads((out/(variant+'-'+arm)/'summary.json').read_text()))
 if summary.get('status')=='FAIL':break
if len(summary['cases'])==4:
 sys.path.insert(0,str(root));import gpu_worker as worker
 comparisons=[]
 for arm in ('A','B'):
  a=worker.torch.load(root/'gpu-results'/('baseline-'+arm)/'final.pt',map_location='cpu',weights_only=False)
  b=worker.torch.load(root/'gpu-results'/('candidate-'+arm)/'final.pt',map_location='cpu',weights_only=False)
  delta=worker.error(a,b)
  if delta>5e-6:raise RuntimeError('Candidate/baseline full-state difference exceeds5e-6')
  comparisons.append({'arm':arm,'full_state_max_error':delta})
 summary.update(status='PASS',baseline_candidate=comparisons)
summary.update(cgroup_memory_peak_bytes=int((cg/'memory.peak').read_text()),cgroup_memory_max=(cg/'memory.max').read_text().strip(),
 cgroup_cpu_max=(cg/'cpu.max').read_text().strip(),scope='Real CUDA; original small Transformer code; synthetic tables/rows; NativeCheckpoints+full hash ACK+2 fresh-process cold points per variant/arm. No native sampling or original model checkpoint claim.')
(root/'gpu-summary.json').write_text(json.dumps(summary,indent=2));raise SystemExit(0 if summary['status']=='PASS' else 1)
