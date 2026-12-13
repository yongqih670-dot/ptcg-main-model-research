
import os,subprocess,json,signal,pathlib,resource
signal.alarm(20);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
a=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=5)
b=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_memory,process_name','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=5)
rows=[]
for line in b.stdout.splitlines():
 q=[x.strip() for x in line.split(',')]
 if len(q)<4:continue
 p=pathlib.Path('/proc')/q[1];x={'gpu_uuid':q[0],'pid':int(q[1]),'memory_MiB':q[2],'process_name':q[3]}
 try:
  x['uid']=p.stat().st_uid;x['same_uid_as_controller']=x['uid']==os.getuid()
  if x['same_uid_as_controller']:x['cgroup']=(p/'cgroup').read_text()[:2000]
 except FileNotFoundError:x['exited']=True
 rows.append(x)
print(json.dumps({'gpu_rows':a.stdout.strip().splitlines(),'compute_processes':rows,'server_files_written':0,'GPU_allocations_or_signals':0}))
