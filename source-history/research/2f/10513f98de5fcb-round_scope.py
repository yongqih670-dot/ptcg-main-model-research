"""Strict new B4 scope; no closed authorization or implicit numeric approval."""
import hashlib,json,pathlib,os,math
ROOT=pathlib.Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
ORDER=['baseline','candidate','candidate','baseline']
PLAN_SHA='fe8deaac09ddce87361083581f4ab572bde9dae21199b3663fea3d24c7e4ccf0'
def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def save(p,x):
 with pathlib.Path(p).open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False);f.flush();os.fsync(f.fileno())
def validate_scope(s):
 fixed={'schema':1,'scope':'framework-v23-same-approved-unstarted-B4-after-local-harness-repair','plan_sha256':PLAN_SHA,'GPU_jobs_max':4,'order':ORDER,'GPU_whole_seconds_max':10200,'GPU_runtime_seconds':9960,'GPU_total_seconds_max':40800,'CPU_archival_job_seconds_max':1800,'CPU_archival_jobs_max':8,'other_CPU_job_seconds_max':1800,'attempts_max':1,'project_GPU_cap':184,'final_GPU_hours':8,'final_CPU_hours':12,'final_raw':6,'local_GiB':240,'server_GiB':256,'physical_free_GiB':20,'science_credit':0,'performance_sample':True,'automatic_replacement_round':False}
 if not isinstance(s,dict) or any(type(s.get(k)) is not type(v) or s[k]!=v for k,v in fixed.items()):raise ValueError('Exact new fixed B4 scope required')
 if type(s.get('CPU_total_seconds_max')) is not int or s['CPU_total_seconds_max']<=0 or type(s.get('project_CPU_cap')) not in (int,float) or not math.isfinite(s['project_CPU_cap']) or s['project_CPU_cap']<77:raise ValueError('Explicit prospective CPU bounds required')
 if s['CPU_total_seconds_max']!=9480 or s['project_CPU_cap']!=79+14/60 or s['CPU_request_seconds_max']!=600 or s['CPU_case_archive_seconds_max']!=2100 or s['CPU_requests_case_max']!=32 or s['CPU_requests_round_max']!=128 or s['extra_archive_preauth_attempts_max']!=2 or s['preauth_backoff_seconds']!=[30,60]:raise ValueError('Exact approved forward caps')
 if s['CPU_prior_same_authorized_round_seconds']!=198.75 or s['GPU_prior_same_authorized_round_seconds']!=0 or s['local_repair_total_seconds_max']!=900:raise ValueError('Original same-round fees and repair ceiling cannot reset')
 return s
def validate_authority(a,scope_sha,s):
 validate_scope(s)
 fixed={'schema':1,'status':'CONFIRMED_BY_PRIMARY_HUMAN','source_kind':'primary_user_message_or_reply','scope':s['scope'],'scope_sha256':scope_sha,'plan_sha256':PLAN_SHA,'GPU_jobs_max':4,'GPU_whole_seconds_max':10200,'GPU_total_seconds_max':40800,'CPU_total_seconds_max':s['CPU_total_seconds_max'],'project_CPU_cap':s['project_CPU_cap'],'attempts_max':1,'science_credit':0,'automatic_replacement_round':False}
 if not isinstance(a,dict) or any(type(a.get(k)) is not type(v) or a[k]!=v for k,v in fixed.items()) or not a.get('direct_user_text') or not a.get('source_event'):raise PermissionError('Primary approval of exact new round and CPU bounds required')
 if a['CPU_archival_jobs_max']!=s['CPU_archival_jobs_max'] or a['CPU_archival_job_seconds_max']!=s['CPU_archival_job_seconds_max'] or a['CPU_request_seconds_max']!=s['CPU_request_seconds_max'] or a['CPU_case_archive_seconds_max']!=s['CPU_case_archive_seconds_max']:raise PermissionError('Canonical job/request layer metadata differs')
 return True
def authority(root=ROOT):
 root=pathlib.Path(root);s=read(root/'B4_SCOPE.json');a=read(root/'B4_AUTHORITY.json');validate_authority(a,sha(root/'B4_SCOPE.json'),s)
 remote_ticket=root.parent/'ticket.json'
 if remote_ticket.exists():
  t=read(remote_ticket);i=t.get('benchmark_case');protocol=read(root/'PERFORMANCE_PROTOCOL.json')
  if t.get('project_root')!='/srv/storage2/project_user/ptcg-hybrid-v3' or t.get('kind')!='GPU' or type(i) is not int or not 0<=i<4 or t.get('arguments')!=['B',ORDER[i]] or t.get('maximum_seconds')!=9960 or not t.get('case','').startswith('framework-v23-') or protocol.get('scope_sha256')!=sha(root/'B4_SCOPE.json') or t.get('protocol_sha256')!=sha(root/'PERFORMANCE_PROTOCOL.json'):raise PermissionError('Remote owned ticket/protocol/scope binding differs')
  return a
 p=read(PROJECT/'research/autonomy/policy.json')['budget']
 if (p['cpu_job_wall_hours_max'],p['gpu_job_wall_hours_max'],p['cpu_job_wall_hours_reserved_final'],p['gpu_job_wall_hours_reserved_final'])!=(s['project_CPU_cap'],184,12,8):raise PermissionError('Exact prospective CPU activation and unchanged reserves required')
 return a
def validate_role(kind,worker,arguments,seconds,cores,interactive,index):
 if kind!='GPU' or worker!='checkpoint_watchdog.py' or type(index) is not int or not 0<=index<4 or arguments!=['B',ORDER[index]] or type(seconds) is not int or seconds!=9960 or cores!=4 or interactive is not True:raise ValueError('Only fixed B4 GPU role; CPU archival has separate bounded read-only entry')
 return True
def sources(root=ROOT):
 root=pathlib.Path(root);paths=[p for p in root.rglob('*.py') if not any(x in p.relative_to(root).parts for x in ['reports','__pycache__'])]
 for n in ['AUTHORITY.json','INPUT_SOURCES.json','NATIVE_INPUTS.json','GPU_SHARED_PROPOSAL.json','PARENT_REFERENCE.json','B4_SCOPE.json','B4_AUTHORITY.json','MODULE_SOURCE_PINS.json','baseline/ptcg_lab/public_cg/metadata.json','candidate/ptcg_lab/public_cg/metadata.json']:
  p=root/n
  if p.exists():paths.append(p)
 return {p.relative_to(root).as_posix():{'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(paths)}
def protocol_check():
 p=read(ROOT/'PERFORMANCE_PROTOCOL.json');authority()
 if p['status']!='FROZEN_BEFORE_MEASUREMENT' or p['source_files']!=sources() or p['scope_sha256']!=sha(ROOT/'B4_SCOPE.json'):raise ValueError('Frozen measurement sources/inputs changed')
 return p
def admit_case(index,variant,case):
 p=protocol_check();validate_role('GPU','checkpoint_watchdog.py',['B',variant],9960,4,True,index)
 if (ROOT/'reports/HOLD.json').exists() and read(ROOT/'reports/HOLD.json')['status']=='ACTIVE' or (ROOT/'reports/STOP_LOSS.json').exists():raise RuntimeError('Round hold or stop prevents later GPU')
 registrations=sorted((ROOT/'reports').glob('benchmark-registration-*.json'))
 if len(registrations)!=index:raise ValueError('No repeated/skipped case or fifth case')
 for i,reg in enumerate(registrations):
  old=read(reg);proof=read(ROOT/'reports'/('case-'+str(i))/'CASE_ACCEPTED.json')
  if proof['status']!='PASS' or proof['case']!=old['run_case'] or proof['protocol_sha256']!=sha(ROOT/'PERFORMANCE_PROTOCOL.json'):raise ValueError('Previous case not completely archived and accepted')
  if proof['required_completion_sha256']!=sha(ROOT/'reports'/('case-'+str(i))/'CASE_REQUIRED_COMPLETE.json'):raise ValueError('Prior immutable timer/completion changed')
 save(ROOT/'reports'/('benchmark-registration-'+str(index).zfill(2)+'.json'),{'index':index,'variant':variant,'arm':'B','run_case':case,'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'attempt':1})
 return p
def latch(root,case,reason):
 root=pathlib.Path(root);p=root/'reports/HOLD.json'
 if p.exists() and read(p)['status']=='ACTIVE':return
 issue=root/'reports'/('issue-'+str(len(list((root/'reports').glob('issue-*.json')))).zfill(3)+'.json');row={'case':case,'first_exception':reason,'status':'RECORDED_BLOCK_LATER_GPU','automatic_GPU_retry':False};save(issue,row)
 p.write_text(json.dumps({'status':'ACTIVE','case':case,'issue_file':issue.relative_to(root).as_posix(),'issue_sha256':sha(issue)},indent=2),encoding='utf-8')
