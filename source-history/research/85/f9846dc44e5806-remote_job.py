import math
"""One exact full-lifecycle ticket; immutable packet and original guards."""
import base64,hashlib,json,os,pathlib,shutil,subprocess,sys,time,signal,re
signal.alarm(10230);connected_at=time.time()
P=json.loads(sys.stdin.readline(16*2**20));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
ORDER=['baseline', 'candidate', 'candidate', 'baseline']
PLAN_SHA='fe8deaac09ddce87361083581f4ab572bde9dae21199b3663fea3d24c7e4ccf0'
def validate_scope(s):
    fixed = {'schema': 1, 'scope': 'framework-v23-same-approved-unstarted-B4-after-local-harness-repair', 'plan_sha256': PLAN_SHA, 'GPU_jobs_max': 4, 'order': ORDER, 'GPU_whole_seconds_max': 10200, 'GPU_runtime_seconds': 9960, 'GPU_total_seconds_max': 40800, 'CPU_archival_job_seconds_max': 1800, 'CPU_archival_jobs_max': 8, 'other_CPU_job_seconds_max': 1800, 'attempts_max': 1, 'project_GPU_cap': 184, 'final_GPU_hours': 8, 'final_CPU_hours': 12, 'final_raw': 6, 'local_GiB': 240, 'server_GiB': 256, 'physical_free_GiB': 20, 'science_credit': 0, 'performance_sample': True, 'automatic_replacement_round': False}
    if not isinstance(s, dict) or any((type(s.get(k)) is not type(v) or s[k] != v for k, v in fixed.items())):
        raise ValueError('Exact new fixed B4 scope required')
    if type(s.get('CPU_total_seconds_max')) is not int or s['CPU_total_seconds_max'] <= 0 or type(s.get('project_CPU_cap')) not in (int, float) or (not math.isfinite(s['project_CPU_cap'])) or (s['project_CPU_cap'] < 77):
        raise ValueError('Explicit prospective CPU bounds required')
    if s['CPU_total_seconds_max'] != 9480 or s['project_CPU_cap'] != 79 + 14 / 60 or s['CPU_request_seconds_max'] != 600 or (s['CPU_case_archive_seconds_max'] != 2100) or (s['CPU_requests_case_max'] != 32) or (s['CPU_requests_round_max'] != 128) or (s['extra_archive_preauth_attempts_max'] != 2) or (s['preauth_backoff_seconds'] != [30, 60]):
        raise ValueError('Exact approved forward caps')
    if s['CPU_prior_same_authorized_round_seconds'] != 198.75 or s['GPU_prior_same_authorized_round_seconds'] != 0 or s['local_repair_total_seconds_max'] != 900:
        raise ValueError('Original same-round fees and repair ceiling cannot reset')
    return s
def validate_authority(a, scope_sha, s):
    validate_scope(s)
    fixed = {'schema': 1, 'status': 'CONFIRMED_BY_PRIMARY_HUMAN', 'source_kind': 'primary_user_message_or_reply', 'scope': s['scope'], 'scope_sha256': scope_sha, 'plan_sha256': PLAN_SHA, 'GPU_jobs_max': 4, 'GPU_whole_seconds_max': 10200, 'GPU_total_seconds_max': 40800, 'CPU_total_seconds_max': s['CPU_total_seconds_max'], 'project_CPU_cap': s['project_CPU_cap'], 'attempts_max': 1, 'science_credit': 0, 'automatic_replacement_round': False}
    if not isinstance(a, dict) or any((type(a.get(k)) is not type(v) or a[k] != v for k, v in fixed.items())) or (not a.get('direct_user_text')) or (not a.get('source_event')):
        raise PermissionError('Primary approval of exact new round and CPU bounds required')
    if a['CPU_archival_jobs_max'] != s['CPU_archival_jobs_max'] or a['CPU_archival_job_seconds_max'] != s['CPU_archival_job_seconds_max'] or a['CPU_request_seconds_max'] != s['CPU_request_seconds_max'] or (a['CPU_case_archive_seconds_max'] != s['CPU_case_archive_seconds_max']):
        raise PermissionError('Canonical job/request layer metadata differs')
    return True
def validate_role(kind, worker, arguments, seconds, cores, interactive, index):
    if kind != 'GPU' or worker != 'checkpoint_watchdog.py' or type(index) is not int or (not 0 <= index < 4) or (arguments != ['B', ORDER[index]]) or (type(seconds) is not int) or (seconds != 9960) or (cores != 4) or (interactive is not True):
        raise ValueError('Only fixed B4 GPU role; CPU archival has separate bounded read-only entry')
    return True
def bound_json(name):
 rows=[r for r in P['files'] if r['path']==name]
 if len(rows)!=1:raise ValueError('Exactly one bound scope source required')
 row=rows[0];data=base64.b64decode(row['data'],validate=True)
 if len(data)>512*1024 or len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('Scope source bytes differ')
 return json.loads(data),row['sha256']
scope,scope_sha=bound_json('B4_SCOPE.json');validate_scope(scope)
authority,_=bound_json('B4_AUTHORITY.json');validate_authority(authority,scope_sha,scope)
validate_role(P['kind'],P['worker'],P['arguments'],P['maximum_seconds'],P['CPU_cores'],P['interactive_archive'],P.get('benchmark_case'))
if P.get('lifecycle_single') or P.get('qualification') or P.get('control_preaccept') or P.get('archive_reuse'):raise ValueError('No old role, CPU worker, qualification or extra trial')
if not re.fullmatch(r'framework-v23-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{10}',P['case']) or P['suffix']!=P['case'][-10:]:raise ValueError('Exact new owned namespace required')
if P['end_to_end_deadline_unix']!=P['case_started_unix']+10200:raise ValueError('Unchanged whole GPU10200s')
protocol,protocol_sha=bound_json('PERFORMANCE_PROTOCOL.json')
if protocol_sha!=P['protocol_sha256'] or protocol['status']!='FROZEN_BEFORE_MEASUREMENT' or protocol['scope_sha256']!=scope_sha:raise ValueError('Exact frozen B4 protocol required')
manifest={r['path']:{'bytes':r['bytes'],'sha256':r['sha256']} for r in P['files'] if r['path']!='PERFORMANCE_PROTOCOL.json'}
if manifest!=protocol['source_files']:raise ValueError('Frozen complete source set differs')
signal.alarm(max(1,int(P['end_to_end_deadline_unix']-time.time())))
scope_exception=None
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
if sum(sizes.values())+reserve>256*2**30 or free-reserve<20*2**30:raise OSError('Project or physical storage reserve insufficient')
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
 gpu=available.get(4)
 if gpu is not None and (int(gpu[3])>64 or int(gpu[4])!=0 or int(gpu[2])-int(gpu[3])<20480):gpu=None
 if gpu is None:raise RuntimeError('No GPU4 share satisfies authorized memory reserve')
 if P.get('benchmark_case') is not None and (int(gpu[0])!=4 or gpu[1]!='GPU-00000000-0000-0000-0000-12b9377cbe7e'):raise RuntimeError('Frozen shared measurement requires authorized GPU4 identity')
if P['kind']=='GPU' and gpu[1]!='GPU-00000000-0000-0000-0000-12b9377cbe7e':raise ValueError('Fixed GPU4 UUID differs')
if P['kind']=='CPU' and not (P['CPU_cores']==1 and not P['arguments'] and (P['worker']=='archive_case_worker.py' and P['interactive_archive'] and P.get('archive_reuse') and 0<P['maximum_seconds']<=1800 or P['worker']=='capacity_scope_worker.py' and not P['interactive_archive'] and P['maximum_seconds']==300)):
 raise ValueError('Only exact CPU original archive or bounded capacity acceptance role is authorized')
case=root/'engineering'/P['case'];case.mkdir(mode=0o700);packet=case/'packet';packet.mkdir()
manifest=[{k:v for k,v in row.items() if k!='data'} for row in P['files']]
if hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()!=P['manifest_sha256']:raise ValueError('Complete source manifest differs')
(case/'source-manifest.json').write_text(json.dumps(manifest,indent=2))
for row in P['files']:
 rel=pathlib.PurePosixPath(row['path'])
 if rel.is_absolute() or '..' in rel.parts:raise ValueError('Packet path escaped')
 data=base64.b64decode(row['data'],validate=True)
 if len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('Source hash differs')
 path=packet/rel;path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
if P.get('benchmark_case') is not None:
 path=packet/'PERFORMANCE_PROTOCOL.json';protocol=json.loads(path.read_text())
 if hashlib.sha256(path.read_bytes()).hexdigest()!=P['protocol_sha256'] or protocol['status']!='FROZEN_BEFORE_MEASUREMENT':raise ValueError('Frozen protocol hash differs')
 wanted=protocol['order'][P['benchmark_case']]
 if P['arguments']!=[wanted['arm'],wanted['variant']] or P['maximum_seconds']!=protocol['cost_forecast'][wanted['arm']]['bounded_case_seconds']:raise ValueError('Server frozen case order/bound differs')
 if protocol['new_ticket_policy'].get('scope_exception')!=scope_exception:raise ValueError('Frozen protocol forward scope authority differs')
 received={row['path']:{'bytes':row['bytes'],'sha256':row['sha256']} for row in manifest if row['path']!='PERFORMANCE_PROTOCOL.json'}
 if received!=protocol['source_files']:raise ValueError('Server exact frozen input/source set differs')
if P.get('benchmark_case') is not None and time.time()-P['case_started_unix']>210:raise TimeoutError('New benchmark startup exceeded210s; retain30s terminal reserve, never start an overlong job')
cpus=sorted(os.sched_getaffinity(0))[:P['CPU_cores']];unit='ptcg-framework-v23-'+P['suffix']+'.service'
ticket={k:P[k] for k in ('case','kind','project_id','maximum_seconds','reserved_bytes','manifest_sha256','authority','arguments','interactive_archive')}
if P.get('benchmark_case') is not None:ticket.update(benchmark_case=P['benchmark_case'],protocol_sha256=P['protocol_sha256'])
if P.get('benchmark_case') is not None and scope_exception is not None:ticket['scope_exception']=scope_exception
if P.get('benchmark_case') is not None:ticket.update(case_started_unix=P['case_started_unix'],end_to_end_deadline_unix=P['end_to_end_deadline_unix'],startup_and_terminal_reserve_seconds=240)
if P.get('lifecycle_single'):ticket.update(lifecycle_single=True,protocol_sha256=P['protocol_sha256'],scope_sha256=scope_sha,case_started_unix=P['case_started_unix'],end_to_end_deadline_unix=P['end_to_end_deadline_unix'])
ticket.update(project_root=str(root),unit=unit,CPU_affinity=cpus,CPU_quota_percent=len(cpus)*100,memory_max_bytes=32*2**30,
 deadline_unix=time.time()+P['maximum_seconds'],science_credit=0,attempt=1,GPU_index=int(gpu[0]) if gpu else None,GPU_uuid=gpu[1] if gpu else None,
 initial_capacity_bytes=sizes,physical_free_bytes=free,host_memory=mem,original_service_terminal=props)
if P['kind']=='CPU':ticket.update(CPU_whole_started_unix=P['CPU_whole_started_unix'],CPU_whole_deadline_unix=P['CPU_whole_deadline_unix']);ticket['deadline_unix']=min(ticket['deadline_unix'],P['CPU_whole_deadline_unix']-5)
with (case/'ticket.json').open('x') as f:json.dump(ticket,f,indent=2);f.flush();os.fsync(f.fileno())
command=['systemd-run','--user','--unit='+unit,'--wait','--pipe','--quiet','--property=Type=exec',
 '--property=CPUQuota='+str(len(cpus)*100)+'%','--property=AllowedCPUs='+','.join(map(str,cpus)),
 '--property=MemoryMax='+str(32*2**30),'--property=TasksMax=128','--property=RuntimeMaxSec='+str(P['maximum_seconds']),
 '--property=TimeoutStopSec=5','--property=KillMode=control-group','--property=SendSIGKILL=yes','--property=NoNewPrivileges=yes',
 '--setenv=CUDA_VISIBLE_DEVICES='+('' if gpu is None else gpu[0]),'--setenv=OMP_NUM_THREADS=1','--setenv=MKL_NUM_THREADS=1','--setenv=OPENBLAS_NUM_THREADS=1',
 str(root/'.venv/bin/python'),'-I','-B',str(packet/('shared_gpu_entry.py' if gpu is not None else P['worker']))]+([P['worker']] if gpu is not None else [])+P['arguments']
started=time.monotonic()
if not P['interactive_archive']:
 result=subprocess.run(command,capture_output=True,text=True,timeout=P['maximum_seconds']+20)
else:
 import selectors
 with (case/'unit.stderr').open('w') as stderr:
  child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,bufsize=0)
  selector=selectors.DefaultSelector();selector.register(child.stdout,selectors.EVENT_READ,'child');selector.register(sys.stdin.buffer,selectors.EVENT_READ,'client')
  try:
   while child.poll() is None:
    if time.monotonic()-started>P['maximum_seconds']+20:raise TimeoutError('Finite relay deadline')
    for key,_ in selector.select(timeout=1):
     data=os.read(key.fileobj.fileno(),65536)
     if not data:
      selector.unregister(key.fileobj)
      if key.data=='client':child.stdin.close()
      continue
     if key.data=='child':sys.stdout.buffer.write(data);sys.stdout.buffer.flush()
     elif child.poll() is None:child.stdin.write(data);child.stdin.flush()
   # Drain the tail after the owned unit reaches its actual terminal state.
   while data:=child.stdout.read(65536):sys.stdout.buffer.write(data);sys.stdout.buffer.flush()
   child.wait(timeout=5)
  finally:selector.close()
 result=subprocess.CompletedProcess(command,child.returncode,'',(case/'unit.stderr').read_text()[-32768:])
terminal=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,ControlGroup,Result,ExecMainStatus,InvocationID'],capture_output=True,text=True,timeout=5)
properties=dict(x.split('=',1) for x in terminal.stdout.splitlines() if '=' in x)
if properties.get('MainPID')!='0':raise RuntimeError('New owned service is not terminal')
report={'returncode':result.returncode,'wall_seconds':time.monotonic()-started,'ticket':ticket,'terminal':properties,'stderr':result.stderr[-32768:],'stdout':result.stdout[-8192:]}
summary=packet/'summary.json'
if summary.exists():report['summary']=json.loads(summary.read_text())
watchdog=packet/'watchdog-terminal.json'
if watchdog.exists():report['watchdog']=json.loads(watchdog.read_text())
shared_summary=packet/'shared-load-summary.json'
if shared_summary.exists():report['shared_GPU_load']=json.loads(shared_summary.read_text())
(case/'result.json').write_text(json.dumps(report,indent=2));print(json.dumps({'event':'final','report':report} if P['interactive_archive'] else report))
