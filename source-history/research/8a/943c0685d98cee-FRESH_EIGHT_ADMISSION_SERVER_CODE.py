import json,os,pathlib,resource,signal,shutil,subprocess,sys,time
signal.alarm(180);resource.setrlimit(resource.RLIMIT_AS,(256*2**20,256*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
connected_at=time.time();P=json.loads(sys.stdin.readline(2**20));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
if root.is_symlink() or root.resolve()!=root or root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077:raise ValueError('Owned private root differs')
owner=json.loads((root/'.ptcg-owner.json').read_text())
if owner!={'root':str(root),'uid':os.getuid(),'project_id':P['project_id']}:raise ValueError('Owner identity differs')
if abs(connected_at-P['client_time'])>10:raise ValueError('Clock binding differs')
if len(P['files'])>650 or sum(f['bytes'] for f in P['files'])>8*2**20:raise ValueError('Bounded packet exceeded')
def logical(path):
 total=0
 for d,dirs,files in os.walk(path,followlinks=False):
  for n in dirs+files:
   q=pathlib.Path(d)/n
   try:
    if q.is_symlink() or q.is_file():total+=q.lstat().st_size
   except FileNotFoundError:pass
 return total
retained=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3')
if retained.is_symlink() or retained.resolve()!=retained or retained.stat().st_uid!=os.getuid():raise ValueError('Readonly retained path differs')
old=json.loads((retained/'.ptcg-owner.json').read_text())
if old!={'root':str(retained),'uid':os.getuid(),'project_id':P['project_id']}:raise ValueError('Readonly retained owner differs')
sizes={'writable':logical(root),'retained':logical(retained)}
reserve=P['reserved_bytes'];free=shutil.disk_usage(root).free
if sum(sizes.values())+reserve>240*2**30 or free-reserve<20*2**30:raise OSError('Project or physical storage reserve insufficient')
mem={x.split(':')[0]:int(x.split()[1])*1024 for x in pathlib.Path('/proc/meminfo').read_text().splitlines() if x.startswith(('MemTotal:','MemAvailable:'))}
if mem['MemAvailable']<40*2**30:raise MemoryError('32GiB working plus8GiB host reserve unavailable')
lease=json.loads((root/'control/lease.json').read_text());unit=lease['unit']
if not unit.startswith('ptcg-') or any(x not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.@-' for x in unit):raise ValueError('Foreign lease unit')
owned=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,ControlGroup'],text=True,capture_output=True,timeout=5,check=True)
props=dict(x.split('=',1) for x in owned.stdout.splitlines() if '=' in x)
if props.get('MainPID')!='0' or props.get('ControlGroup'):raise RuntimeError('Original owned job remains active; do not interfere')
gpu=None
if P['kind']=='GPU':
 rows=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,check=True).stdout.splitlines()
 available={int(a[0]):a for line in rows if (a:=[x.strip() for x in line.split(',')])}
 gpu=next((available[i] for i in (6,7,4,5) if i in available and int(available[i][3])<128 and int(available[i][4])==0 and int(available[i][2])-int(available[i][3])>12288),None)
 if gpu is None:raise RuntimeError('No initially idle authorized GPU')
 if P.get('benchmark_case') is not None and (int(gpu[0])!=6 or gpu[1]!='GPU-00000000-0000-0000-0000-12b9377cbe7e'):raise RuntimeError('Frozen measurement requires original GPU6 identity')

mount=subprocess.run(['findmnt','-T',str(root),'--json','-o','TARGET,SOURCE,FSTYPE,OPTIONS'],capture_output=True,text=True,timeout=5,check=True)
print(json.dumps({'status':'PASS','project_root':str(root),'uid':os.getuid(),'root_device':root.stat().st_dev,'retained_root_device':retained.stat().st_dev,'capacity_bytes':sizes,'forecast_and_closure_reserved_bytes':reserve,'physical_free_bytes':free,'GPU':gpu,'host_memory':mem,'original_science_service_terminal':props,'mount':json.loads(mount.stdout),'server_files_written':0,'no_GPU_allocated':True}))
