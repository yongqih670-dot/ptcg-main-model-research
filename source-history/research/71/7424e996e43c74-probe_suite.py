"""Two serial pilot subprocesses under one finite engineering cgroup."""
import json,os,signal,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
r.live();reports=[]
for variant in ('baseline','candidate'):
 r.guard(300)
 child=subprocess.Popen([sys.executable,'-I','-B',str(r.ROOT/'probe_worker.py'),variant],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
 try:stdout,stderr=child.communicate(timeout=min(2400,r.TICKET['deadline_unix']-time.time()-60))
 except subprocess.TimeoutExpired:
  if child.poll() is None and os.getpgid(child.pid)==child.pid:os.killpg(child.pid,signal.SIGKILL)
  child.wait(timeout=5);raise
 (r.ROOT/(variant+'.stdout')).write_text(stdout);(r.ROOT/(variant+'.stderr')).write_text(stderr)
 if child.returncode:raise RuntimeError(variant+' pilot failed: '+stderr[-4000:])
 s=r.ROOT/'summary.json';report=json.loads(s.read_text());reports.append(report);s.rename(r.ROOT/(variant+'-summary.json'))
torch=r.bind('baseline')
from ptcg_lab.tr17_gpu_checks import error
a=torch.load(r.ROOT/'pilot-baseline/actual-next-step.pt',map_location='cpu',weights_only=False)
b=torch.load(r.ROOT/'pilot-candidate/actual-next-step.pt',map_location='cpu',weights_only=False)
delta=error(a,b)
if delta>5e-6:raise ValueError('Actual model/Adam/RNG/partial/metrics exceeds original5e-6: '+str(delta))
r.write_summary({'status':'PASS','pilot_reports':reports,'same_input_original_full_size_GPU_next_step_max_error':delta,'formal_eight_case_performance':False})
