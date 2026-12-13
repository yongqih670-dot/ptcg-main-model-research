"""New finite engineering ticket only; receives bounded hash-bound sources."""
import base64,hashlib,json,os,pathlib,shutil,subprocess,sys,time,signal
signal.alarm(5520);connected_at=time.time()
P=json.loads(sys.stdin.readline(16*2**20));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
def validate_authority(value, parent_sha256):
    required = {'schema': 2, 'status': 'AUTHORIZED_BY_DIRECT_USER', 'scope': 'framework-v9-reuse-all-A4-and-exactly-four-new-B-engineering-measurements', 'revision': 'v8_20261108_idle_GPU4', 'project_id': '00000000-0000-0000-0000-4000ec5b6d9f', 'qualified_cases': {'A': 'framework-v4-20261107T030632Z-f225d94804', 'B': 'framework-v4-20261107T035132Z-7c9182e2fc'}, 'original_whole_job_seconds': 7200, 'new_whole_job_seconds': 8100, 'runtime_seconds': 7860, 'startup_terminal_reserve_seconds': 240, 'allowed_indices': list(range(4)), 'allowed_arm': 'B', 'exact_new_order': ['baseline', 'candidate', 'candidate', 'baseline'], 'scientific_credit': 0, 'project_budgets_and_final_reserves_unchanged': True, 'storage_and_all_correctness_performance_gates_unchanged': True, 'old_tickets_unchanged': True, 'old_eight_protocol_remains_invalid': True, 'old_135minute_scope_not_reused': True, 'local_server_hard_GiB': 240, 'local_server_warning_GiB': 200, 'physical_free_GiB': 20, 'RAM_admission_GiB': 11, 'RAM_runtime_reserve_GiB': 8, 'parent_invalid_closeout_sha256': 'ceb047592216fac757f283a73132014afff5bdf530744954e2b70f41e2b52410', 'historical_A_eligibility_sha256': '105ae6f48e982ba8468a6c78dd37819252b83e4c6d02e434cc352c82abc1c47e', 'approved_draft_sha256': 'fe81e86778c183f51ff857e63024c70f2d8e80d7ecf0d465ea14557ba616b20a', 'historical_four_B_reply': '允许复用 A 四例，新增 B 四案（推荐）', 'prior_invalid_V6_protocol_sha256': '9e898cd601eed58d303b5bfede813afd9bb0eb30986096b85e7266b525ac7bca', 'prior_invalid_V7_protocol_sha256': 'bf691421f8ece987453d9abfb9abfdfb277d50c3ab0b9866232d7a78bd811161', 'new_complete_B4_confirmation_required': True}
    if not isinstance(value, dict) or any((type(value.get(k)) is not type(v) or value.get(k) != v for k, v in required.items())):
        raise ValueError('Exact new B4 direct-user authority required')
    if not isinstance(value.get('direct_user_reply'), str) or not value['direct_user_reply'].strip():
        raise ValueError('Actual fresh-complete-round direct-user reply required')
    if value.get('parent_authority_sha256') != parent_sha256 or len(parent_sha256) != 64:
        raise ValueError('Original completion authority differs')
    if any((type(i) is not int for i in value['allowed_indices'])):
        raise ValueError('Integer indices required')
    return 8100
def validate_authorization(value, proposal_sha256):
    exact = {'schema': 1, 'status': 'DIRECT_USER_CONFIRMED', 'scope': 'v8-GPU4-idle-B4-after-invalid-v7', 'source_kind': 'primary_user_reply', 'proposal_sha256': proposal_sha256, 'new_B_cases': 4, 'whole_case_seconds': 8100, 'new_GPU_seconds_max': 32400, 'new_scientific_training': False, 'all_old_results_originals_and_fees_retained': True}
    if not isinstance(value, dict) or any((type(value.get(k)) is not type(v) or value.get(k) != v for k, v in exact.items())):
        raise PermissionError('Explicit primary-user confirmation of this exact shared proposal is required')
    if not isinstance(value.get('direct_user_reply'), str) or not value['direct_user_reply'].strip():
        raise PermissionError('Actual primary-user reply missing; delegated suggestions do not authorize shared execution')
    return True

def shared_bound_json(name):
 rows=[x for x in P['files'] if x['path']==name]
 if len(rows)!=1:raise ValueError('Exactly one shared admission source required: '+name)
 row=rows[0];data=base64.b64decode(row['data'],validate=True)
 if len(data)>65536 or len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('Shared admission source hash differs')
 return json.loads(data),row['sha256']
shared_proposal=None
if P['kind']=='GPU':
 shared_proposal,proposal_sha=shared_bound_json('GPU_SHARED_PROPOSAL.json');shared_authority,_=shared_bound_json('GPU_SHARED_AUTHORITY.json')
 validate_authorization(shared_authority,proposal_sha)
 if shared_proposal['GPU']!={'index':4,'uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e','name':'NVIDIA GeForce RTX 4090 D','driver':'615.71.09','total_MiB':49140}:raise ValueError('Exact forward GPU4 model/UUID required')
scope_exception=None;whole_limit=7200
if P['kind']!='CPU':raise ValueError('CPU-only inactive repair; GPU has no forward authority')
if P['kind'] not in ('CPU','GPU') or (P['kind']=='GPU' and P.get('benchmark_case') is None):raise ValueError('Only scoped B4 GPU tickets are authorized')
import re
if not re.fullmatch(r'framework-v9-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{10}',P['case']) or P['suffix']!=P['case'][-10:]:raise ValueError('New owned namespace differs')
if P.get('benchmark_case') is not None:
 if type(P['benchmark_case']) is not int or not 0<=P['benchmark_case']<4:raise ValueError('Only the exact eight unissued indices are eligible')
 authority_rows=[row for row in P['files'] if row['path']=='FORWARD_BENCHMARK_AUTHORITY.json']
 if authority_rows:
  if len(authority_rows)!=1:raise ValueError('One exact forward scope authority required')
  row=authority_rows[0];data=base64.b64decode(row['data'],validate=True)
  if len(data)!=row['bytes'] or len(data)>65536 or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('Forward scope authority bytes differ')
  parents=[entry for entry in P['files'] if entry['path']=='AUTHORITY.json']
  if len(parents)!=1:raise ValueError('Original completion authority missing')
  parent_data=base64.b64decode(parents[0]['data'],validate=True)
  if len(parent_data)!=parents[0]['bytes'] or hashlib.sha256(parent_data).hexdigest()!=parents[0]['sha256']:raise ValueError('Original authority bytes differ')
  whole_limit=validate_authority(json.loads(data),parents[0]['sha256'])
  scope_exception={'path':row['path'],'sha256':row['sha256'],'whole_seconds':whole_limit,'runtime_seconds':whole_limit-240,'allowed_indices':list(range(4))}
 if P.get('scope_exception')!=scope_exception:raise ValueError('Requested forward scope binding differs')
 if P['kind']!='GPU' or P['CPU_cores']!=4 or not 0<P['maximum_seconds']<=whole_limit-240 or P['end_to_end_deadline_unix']!=P['case_started_unix']+P['maximum_seconds']+240 or P['end_to_end_deadline_unix']-P['case_started_unix']>whole_limit:raise ValueError('New benchmark exceeds original or exactly authorized forward whole-job bound')
 signal.alarm(max(1,int(P['end_to_end_deadline_unix']-time.time())))
if P.get('wire_fixture_no_cache') and (P['worker'] not in ('archive_tail_worker.py','transport_delta_worker.py','repair_fixture_worker.py','data_shift_wire_worker.py','base_selection_wire_worker.py') or P['kind']!='CPU' or P['maximum_seconds']>1800):raise ValueError('Only bounded CPU wire fixture may disable original reuse')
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
 gpu=available.get(4)
 if gpu is not None and (int(gpu[3])>64 or int(gpu[4])!=0 or int(gpu[2])-int(gpu[3])<20480):gpu=None
 if gpu is None:raise RuntimeError('No GPU4 share satisfies authorized memory reserve')
 if P.get('benchmark_case') is not None and (int(gpu[0])!=4 or gpu[1]!='GPU-00000000-0000-0000-0000-12b9377cbe7e'):raise RuntimeError('Frozen shared measurement requires authorized GPU4 identity')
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
cpus=sorted(os.sched_getaffinity(0))[:P['CPU_cores']];unit='ptcg-framework-v9-'+P['suffix']+'.service'
ticket={k:P[k] for k in ('case','kind','project_id','maximum_seconds','reserved_bytes','manifest_sha256','authority','arguments','interactive_archive')}
if P.get('benchmark_case') is not None:ticket.update(benchmark_case=P['benchmark_case'],protocol_sha256=P['protocol_sha256'])
if P.get('benchmark_case') is not None and scope_exception is not None:ticket['scope_exception']=scope_exception
if P.get('benchmark_case') is not None:ticket.update(case_started_unix=P['case_started_unix'],end_to_end_deadline_unix=P['end_to_end_deadline_unix'],startup_and_terminal_reserve_seconds=240)
ticket.update(project_root=str(root),unit=unit,CPU_affinity=cpus,CPU_quota_percent=len(cpus)*100,memory_max_bytes=32*2**30,
 deadline_unix=time.time()+P['maximum_seconds'],science_credit=0,attempt=1,GPU_index=int(gpu[0]) if gpu else None,GPU_uuid=gpu[1] if gpu else None,
 initial_capacity_bytes=sizes,physical_free_bytes=free,host_memory=mem,original_service_terminal=props)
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
