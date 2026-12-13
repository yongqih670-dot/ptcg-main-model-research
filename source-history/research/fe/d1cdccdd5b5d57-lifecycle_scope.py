"""One new full lifecycle role, never a closed-scope ticket or benchmark."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def validate_authority(value,scope_sha256,plan_sha256):
 exact={'schema':1,'status':'CONFIRMED_BY_PRIMARY_HUMAN','scope':'framework-v13-one-full-B-candidate-lifecycle','source_kind':'primary_user_message_or_reply','scope_sha256':scope_sha256,'plan_sha256':plan_sha256,'GPU_jobs_max':1,'attempts_max':1,'GPU_whole_seconds_max':10200,'GPU_runtime_seconds':9960,'CPU_total_seconds_max':7200,'CPU_prelaunch_seconds_max':3600,'CPU_closure_seconds_reserved':3600,'CPU_controlled_jobs_max':4,'project_CPU_cap':77,'science_credit':0,'performance_sample':False,'automatic_GPU_retry':False,'automatic_B4_after_pass':False}
 if not isinstance(value,dict) or any(type(value.get(k)) is not type(v) or value.get(k)!=v for k,v in exact.items()):raise PermissionError('Exact new single-case primary human authority required')
 if not isinstance(value.get('direct_user_text'),str) or not value['direct_user_text'].strip() or not value.get('source_event'):raise PermissionError('Original primary human text and source event are required')
 return True
def authority(root=ROOT):
 root=Path(root);p=root/'SINGLE_LIFECYCLE_AUTHORITY.json'
 if not p.exists():raise PermissionError('Single lifecycle has no direct primary human approval after auto-review rejection')
 scope=read(root/'LIFECYCLE_SCOPE.json');value=read(p);validate_authority(value,sha(root/'LIFECYCLE_SCOPE.json'),scope['plan_sha256']);return value
def validate_role(kind,worker,arguments,seconds,cores,interactive,lifecycle=False,archive=False):
 if kind=='GPU':
  valid=lifecycle is True and archive is False and worker=='checkpoint_watchdog.py' and arguments==['B','candidate'] and type(seconds) is int and seconds==9960 and cores==4 and interactive is True
 elif kind=='CPU':valid=not lifecycle and archive and worker=='archive_case_worker.py' and arguments==[] and type(seconds) is int and 0<seconds<=1800 and cores==1 and interactive is True
 else:valid=False
 if not valid:raise ValueError('Exact single full B/candidate or CPU original archival role required')
 return True
def sources(root=ROOT):
 root=Path(root);files=[p for p in root.rglob('*.py') if not any(x in p.relative_to(root).parts for x in ['reports','__pycache__'])]
 names=['AUTHORITY.json','INPUT_SOURCES.json','NATIVE_INPUTS.json','LIFECYCLE_SCOPE.json','GPU_SHARED_PROPOSAL.json','baseline/ptcg_lab/public_cg/metadata.json','candidate/ptcg_lab/public_cg/metadata.json']
 if (root/'SINGLE_LIFECYCLE_AUTHORITY.json').exists():names.append('SINGLE_LIFECYCLE_AUTHORITY.json')
 files.extend(root/n for n in names)
 return {p.relative_to(root).as_posix():{'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(files)}
def admit_single(root=ROOT):
 root=Path(root);authority(root)
 if (root/'reports/STOP_LOSS.json').exists():raise RuntimeError('Single lifecycle stop-loss latched; no restart')
 if (root/'reports/SINGLE_REGISTRATION.json').exists():raise RuntimeError('One lifecycle attempt already registered')
 proof=read(root/'reports/FULL_PATH_CPU_ACCEPTANCE.json')
 if proof['status']!='PASS' or not all(proof['gates'].values()):raise ValueError('Whole full-path CPU acceptance required')
 for n,h in proof['source_hashes'].items():
  if sha(root/n)!=h:raise ValueError('Accepted full-path source changed: '+n)
 protocol=read(root/'SINGLE_LIFECYCLE_PROTOCOL.json')
 if protocol['status']!='FROZEN_BEFORE_SINGLE_FULL_LIFECYCLE' or protocol['source_files']!=sources(root):raise ValueError('Exact full-lifecycle protocol/source binding required')
 return protocol
def latch(root,case,reason):
 p=Path(root)/'reports/STOP_LOSS.json'
 if p.exists():return
 with p.open('x',encoding='utf-8') as f:json.dump({'status':'STOP_LOSS_FULL_LIFECYCLE_NOT_ACCEPTED','case':case,'reason':reason,'automatic_GPU_retry':False,'automatic_B4':False,'all_old_failures_and_fees_retained':True,'science_credit':0},f,indent=2)
def validate_single_result(raw):
 from performance_legacy import validate_complete
 s=validate_complete(raw,'B','candidate')
 if s['successful_first_epoch_unique']!=8335 or s['engineering_version_only']!=111:raise ValueError('Genuine complete fixed update required, no partial-only result')
 t=raw['shared_GPU_load']
 if not t['complete'] or t['coverage']<.99 or t['maximum_gap_seconds']>5 or t['violations'] or t['external_identity']!={}:raise ValueError('Full normal monitor completion required')
 if raw['terminal']['ExecMainStatus']!='0' or raw['watchdog']['child_returncode']!=0 or raw['watchdog']['RSS_samples']<1:raise ValueError('Actual normal native/watchdog exit required')
 return s
