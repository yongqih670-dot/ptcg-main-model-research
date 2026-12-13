"""Bounded read-only service/journal evidence after a local controller exits."""
import argparse,json,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);a=ap.parse_args()
p=Path(__file__).resolve().parents[1];r=(p/'runs'/a.run).resolve()
if r.parent!=p/'runs':raise ValueError('Read-only probe source escaped project')
c=read_json(r/'config.json');l=read_json(r/'remote-job.json')
params={'lease':l,'manifest_sha256':sha256(r/'remote-training-manifest.json'),
    'module_sha256':read_json(r/'remote-source.json')['ptcg_lab/systemd_job.py']}
code='P='+repr(params)+r'''
import pathlib,os,json,sys,hashlib,time,subprocess
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');l=P['lease'];job=root/'jobs'/l['run_id']
for path in [root,root/'jobs',job,job/'control/ptcg_lab/systemd_job.py']:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid():raise ValueError('Read-only source owner/path differs')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256']:raise ValueError('Manifest differs')
if hashlib.sha256((job/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()!=P['module_sha256']:raise ValueError('Controller source differs')
if json.loads((job/'identity.json').read_text())!=l['identity']:raise ValueError('Original invocation differs')
sys.path.insert(0,str(job/'control'))
from ptcg_lab import systemd_job
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(l['unit'])
terminal=props.get('LoadState')!='not-found' and systemd_job.terminal(props) and systemd_job.identity(props,boot)==l['identity']
files={}
for name in ['failure.json','progress.json','checkpoint-commits/index.json','league.json','training-updates.json','inflight.json','payload-config.json','trial-metrics.json','resources.json']:
 path=job/name
 if path.exists():
  if path.is_symlink() or path.stat().st_uid!=os.getuid() or path.stat().st_size>8*1024*1024:raise ValueError('Metadata ownership/envelope differs')
  raw=path.read_bytes();files[name]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'data':json.loads(raw)}
j=subprocess.run(['journalctl','--user','-u',l['unit'],'-n','20','--no-pager','-o','json'],capture_output=True,text=True,timeout=12,env=systemd_job.user_manager_environment())
if len(j.stdout)>256*1024 or len(j.stderr)>4096:raise ValueError('Bounded own-unit journal exceeded')
journal=[json.loads(line) for line in j.stdout.splitlines() if line.startswith('{')]
process=[]
res=files.get('resources.json',{}).get('data',{})
if res.get('child_pid'):
 stat=pathlib.Path('/proc')/str(res['child_pid'])/'stat'
 observed={'pid':res['child_pid'],'original_start_ticks':res.get('child_start_ticks'),'exists':stat.exists()}
 if stat.exists():observed['current_start_ticks']=stat.read_text().rsplit(')',1)[1].split()[19]
 process.append(observed)
exit_us=int(props.get('ExecMainExitTimestampMonotonic','0'));now=time.time()
payload_tail=None
log=job/'logs/payload.log'
if log.exists():
 if log.is_symlink() or log.stat().st_uid!=os.getuid():raise ValueError('Own payload log identity differs')
 with log.open('rb') as stream:
  stream.seek(max(0,log.stat().st_size-16384));tail=stream.read(16384)
 payload_tail={'tail_bytes':len(tail),'tail_sha256':hashlib.sha256(tail).hexdigest(),'text':tail.decode(errors='replace'),'full_log_hash_not_claimed':True}
print(json.dumps({'service_properties':props,'host_boot_id':boot,'server_unix':now,'terminal_same_invocation':terminal,
 'exit_unix_from_actual_monotonic':now-(time.monotonic()-exit_us/1e6) if terminal and exit_us else None,
 'journal':journal,'journal_returncode':j.returncode,'journal_stderr':j.stderr,'known_own_process_observations':process,'files':files,'payload_tail':payload_tail}))
'''
result=subprocess.run(ssh_command(c),input=code,capture_output=True,text=True,encoding='utf-8',timeout=35)
if result.returncode:raise RuntimeError('Read-only original invocation probe failed: '+result.stderr[-500:])
actual=json.loads(result.stdout);out=r/'controller-failure-observations';out.mkdir(exist_ok=True)
now=utcnow();dest=out/(now.replace(':','').replace('.','')+'.json')
atomic_json(dest,{'at':now,'read_only':True,'run_id':r.name,**actual})
keys=['MESSAGE_ID','MESSAGE','INVOCATION_ID','USER_INVOCATION_ID','_SYSTEMD_INVOCATION_ID','USER_UNIT','UNIT','_BOOT_ID','__MONOTONIC_TIMESTAMP','__REALTIME_TIMESTAMP','RESULT','EXIT_CODE','EXIT_STATUS']
print({'evidence':str(dest),'properties':actual['service_properties'],'terminal_same_invocation':actual['terminal_same_invocation'],
    'progress':actual['files'].get('progress.json',{}).get('data'),
    'recovery_points':[(x['generation'],x['cursor'],len(x['pending'])) for x in actual['files']['checkpoint-commits/index.json']['data']['commits']],
    'journal_returncode':actual['journal_returncode'],'journal_stderr':actual['journal_stderr'],
    'journal':[{k:row[k] for k in keys if k in row} for row in actual['journal']]})
