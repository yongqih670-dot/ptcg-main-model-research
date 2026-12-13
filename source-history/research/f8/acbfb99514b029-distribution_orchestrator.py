import json,os,pathlib,subprocess,sys,time
root=pathlib.Path(__file__).resolve().parent;ticket=json.loads((root.parent/'ticket.json').read_text())
os.environ['CUDA_VISIBLE_DEVICES']=str(ticket['GPU_index'])
os.sched_setaffinity(0,{ticket['CPU_affinity']})
sys.path.insert(0,str(root));from case_guard import run_case
cg=pathlib.Path('/sys/fs/cgroup')/pathlib.Path(pathlib.Path('/proc/self/cgroup').read_text().strip().split('::')[-1]).relative_to('/')
summary={'status':'RUNNING','mode':'read_only_distribution_supplement','cases':[],'GPU_index':ticket['GPU_index'],'science_credit':0,'positive_steps_executed':0}
for arm in ('A','B'):
 for variant in ('baseline','candidate'):
  result=run_case([sys.executable,'-I','-B',str(root/'distribution_worker.py'),'--variant',variant,'--arm',arm],deadline_unix=ticket['deadline_unix'],maximum_seconds=60)
  output=root/'distribution-results';output.mkdir(exist_ok=True)
  (output/(variant+'-'+arm+'.stderr')).write_text(result.stderr)
  if result.returncode:summary.update(status='FAIL',error=result.stderr[-12000:]);break
  summary['cases'].append(json.loads((output/(variant+'-'+arm+'.json')).read_text()))
 if summary['status']=='FAIL':break
if len(summary['cases'])==4:summary['status']='PASS'
summary.update(cgroup_memory_peak_bytes=int((cg/'memory.peak').read_text()),cgroup_memory_max=(cg/'memory.max').read_text().strip(),cgroup_cpu_max=(cg/'cpu.max').read_text().strip())
(root/'gpu-summary.json').write_text(json.dumps(summary,indent=2));raise SystemExit(0 if summary['status']=='PASS' else 1)
