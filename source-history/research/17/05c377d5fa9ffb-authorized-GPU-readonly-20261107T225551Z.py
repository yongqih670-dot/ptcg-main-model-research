
import subprocess,json,signal,os,resource
signal.alarm(20);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
a=subprocess.run(['nvidia-smi','-i','4,5,6,7','--query-gpu=index,uuid,name,driver_version,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=5)
rows=[[z.strip() for z in x.split(',')] for x in a.stdout.splitlines()];print(json.dumps({'authorized_GPU_rows':rows,'eligible_under_original_idle_gate':[int(q[0]) for q in rows if int(q[5])<128 and int(q[6])==0 and int(q[4])-int(q[5])>12288],'server_files_written':0,'GPU_work_or_signals':0}))
