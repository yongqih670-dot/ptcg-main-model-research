"""Read-only proof for a connection failure before any remote case existed."""
import datetime,hashlib,json,re,shlex,subprocess,time
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4];started=time.monotonic()
owner=json.loads((PROJECT/'research/autonomy/job.lock').read_text());case=owner['case']
if not re.fullmatch(r'framework-v4-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{10}',case):raise ValueError('Not an own finite case')
try:alive=psutil.Process(owner['pid']).create_time()==owner['created']
except psutil.NoSuchProcess:alive=False
if alive:raise ValueError('Original local launcher still alive')
folder=ROOT/'reports'/('job-'+case);request=json.loads((folder/'REQUEST.json').read_text());suffix=request['suffix']
if suffix!=case[-10:] or request['case']!=case:raise ValueError('Original request identity differs')
code='''
import json,os,pathlib,re,subprocess,sys
case,suffix=sys.argv[1:]
assert re.fullmatch(r'framework-v4-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{10}',case) and suffix==case[-10:]
parent=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering');root=parent/case
assert parent.resolve()==parent and parent.stat().st_uid==os.getuid()
assert not root.is_symlink() and not root.exists(), 'Remote case exists; use full terminal reconciler instead'
unit='ptcg-framework-v4-'+suffix+'.service'
s=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,LoadState,ControlGroup,InvocationID'],capture_output=True,text=True,timeout=5)
p=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
assert p.get('LoadState')=='not-found' and p.get('MainPID')=='0' and not p.get('ControlGroup') and not p.get('InvocationID'), 'Remote unit identity not proven absent'
current=pathlib.Path('/sys/fs/cgroup')/pathlib.Path(pathlib.Path('/proc/self/cgroup').read_text().strip().split('::')[-1]).relative_to('/')
group=current.parent/unit
if group.exists():assert not any(x.read_text().split() for x in group.rglob('cgroup.procs'))
print(json.dumps({'case':case,'unit':unit,'remote_case_absent':True,'remote_unit_absent':True,'exact_cgroup_empty_or_absent':True,'terminal_properties':p,'server_files_written':0}))
'''
command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code),case,suffix]
number=1
while (folder/f'absence-reconciliation-{number:03d}').exists():number+=1
out=folder/f'absence-reconciliation-{number:03d}';out.mkdir()
try:
 result=subprocess.run(command,capture_output=True,text=True,timeout=30);(out/'stdout.json').write_text(result.stdout);(out/'stderr.txt').write_text(result.stderr)
 if result.returncode:raise RuntimeError('Original remote absence not proven: '+result.stderr[-2000:])
 proof=json.loads(result.stdout)
 if proof['case']!=case or not all(proof[x] for x in ('remote_case_absent','remote_unit_absent','exact_cgroup_empty_or_absent')):raise ValueError('Incomplete absence proof')
 row={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'FAILED_CONNECTION_BEFORE_REMOTE_CASE_CREATION','complete':True,'terminal_proven_by_absence':True,'original_local_launcher_dead':True,'original_owner':owner,'original_request_sha256':hashlib.sha256((folder/'REQUEST.json').read_bytes()).hexdigest(),'proof':proof,'original_receipt_unchanged':True,'science_credit':0}
 with (out/'receipt.json').open('x') as f:json.dump(row,f,indent=2)
 with (folder/'case-outcome.json').open('x') as f:json.dump(row,f,indent=2)
 if json.loads((PROJECT/'research/autonomy/job.lock').read_text())!=owner:raise ValueError('Owned lock changed during proof')
 (PROJECT/'research/autonomy/job.lock').unlink();print(json.dumps({'case':case,'terminal_proven_by_absence':True,'only_exact_owned_lock_released':True,'original_failed_cost_unchanged':True}))
finally:
 stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
 with (ROOT/'reports'/('preparation-absence-reconciliation-'+stamp+'-'+suffix+'.json')).open('x') as f:json.dump({'aggregation_id':'framework-v4-absence-reconciliation-'+stamp+'-'+suffix,'kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Actual bounded read-only absent-case/unit/cgroup proof and own dead-launcher lock reconciliation; no old receipt rewrite.','science_credit':0},f,indent=2)
