"""Unactivated forward draft: stop only this failed engineering unit, then bill.

This module must enter a new source-frozen revision and pass actual CPU terminal
acceptance before use. It does not resume or replace any frozen benchmark case.
"""
import datetime,json,shlex,subprocess,time

CODE=r'''
import datetime,hashlib,json,os,pathlib,resource,signal,subprocess,sys,time
resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));signal.alarm(25)
p=json.loads(sys.stdin.readline(64*1024));case=p['case']
assert case.startswith('framework-v10-') and '/' not in case and '..' not in case
project=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert project.resolve()==project and project.stat().st_uid==os.getuid() and not project.stat().st_mode&0o077
assert json.loads((project/'.ptcg-owner.json').read_text())=={'root':str(project),'uid':os.getuid(),'project_id':p['project_id']}
root=project/'engineering'/case
assert root.resolve()==root and root.stat().st_uid==os.getuid()
ticket_path=root/'ticket.json';ticket_bytes=ticket_path.read_bytes();ticket=json.loads(ticket_bytes)
assert ticket['case']==case and ticket['manifest_sha256']==p['manifest_sha256']
assert ticket['project_id']==p['project_id'] and ticket['science_credit']==0
assert '/' not in p['worker'] and p['worker'].endswith('.py')
manifest=json.loads((root/'source-manifest.json').read_text())
assert hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()==p['manifest_sha256']
workers=[r for r in manifest if r['path']==p['worker']];assert len(workers)==1
worker=root/'packet'/p['worker'];assert worker.resolve()==worker
assert worker.stat().st_size==workers[0]['bytes'] and hashlib.sha256(worker.read_bytes()).hexdigest()==workers[0]['sha256']
unit='ptcg-framework-v10-'+p['suffix']+'.service';assert ticket['unit']==unit
def query():
 s=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,ControlGroup,InvocationID,Result,ExecMainStatus,LoadState'],capture_output=True,text=True,check=True,timeout=3)
 return dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
def members(group):
 if not group:return []
 path=pathlib.Path('/sys/fs/cgroup')/group.lstrip('/')
 assert path.resolve()==path
 return sorted({int(x) for f in path.rglob('cgroup.procs') for x in f.read_text().split()}) if path.exists() else []
before=query();group=before.get('ControlGroup','');stop_requested=False
if before.get('MainPID')!='0':
 pid=int(before['MainPID']);assert pid>1 and before.get('InvocationID')
 expected='/user.slice/user-'+str(os.getuid())+'.slice/user@'+str(os.getuid())+'.service/app.slice/'+unit
 assert group==expected and pid in members(group)
 proc=pathlib.Path('/proc')/str(pid);assert proc.stat().st_uid==os.getuid()
 command=[x.decode() for x in (proc/'cmdline').read_bytes().split(b'\0') if x]
 def owned_command(argv,packet,worker,arguments,gpu_index,python):
  if gpu_index is None:return str(packet/worker) in argv
  return type(gpu_index) is int and gpu_index==4 and argv==[str(python),'-I','-B',str(packet/'shared_gpu_entry.py'),worker,*arguments]
 assert owned_command(command,root/'packet',p['worker'],ticket['arguments'],ticket['GPU_index'],project/'.venv/bin/python')
 if ticket['GPU_index'] is not None:
  entries=[row for row in manifest if row['path']=='shared_gpu_entry.py'];assert len(entries)==1
  entry=root/'packet/shared_gpu_entry.py';assert entry.resolve()==entry and not entry.is_symlink()
  assert entry.stat().st_size==entries[0]['bytes'] and hashlib.sha256(entry.read_bytes()).hexdigest()==entries[0]['sha256']
 start_ticks=(proc/'stat').read_text().rsplit(')',1)[1].split()[19]
 # Recheck immediately before the only remote mutation.
 again=query();assert all(again[k]==before[k] for k in ['MainPID','ControlGroup','InvocationID'])
 assert (proc/'stat').read_text().rsplit(')',1)[1].split()[19]==start_ticks
 assert ticket_path.read_bytes()==ticket_bytes
 subprocess.run(['systemctl','--user','stop',unit],capture_output=True,text=True,check=True,timeout=10);stop_requested=True
deadline=time.monotonic()+8
while True:
 after=query()
 # systemd may publish MainPID0 before the last cgroup entry disappears.
 if after.get('MainPID')=='0' and not members(group) and not members(after.get('ControlGroup','')):break
 assert time.monotonic()<deadline, 'Owned stop not terminal; retain original lock'
 time.sleep(.1)
print(json.dumps({'case':case,'manifest_sha256':p['manifest_sha256'],'before':before,'after':after,'terminal_proven':True,'empty_owned_cgroup':True,'stop_requested':stop_requested,'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'server_scientific_files_written':0}))
'''

def finish_failed_exchange(packet,out,*,run=subprocess.run):
    """Return a positive proof only; caller retains lock on every other outcome."""
    command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022',
             '-o','IdentitiesOnly=yes','-o','BatchMode=yes',
             '-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5',
             'project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
    result=run(command,input=json.dumps({k:packet[k] for k in ['case','suffix','worker','manifest_sha256','project_id']})+'\n',capture_output=True,text=True,timeout=30)
    (out/'failed-exchange-terminal.stderr').write_text(result.stderr,encoding='utf-8')
    if result.returncode:raise RuntimeError('Failed exchange terminal proof unavailable; retain exact lock')
    proof=json.loads(result.stdout)
    if proof.get('case')!=packet['case'] or proof.get('manifest_sha256')!=packet['manifest_sha256'] or proof.get('terminal_proven') is not True or proof.get('empty_owned_cgroup') is not True:
        raise ValueError('Failed exchange terminal proof identity or completeness differs')
    with (out/'failed-exchange-terminal.json').open('x',encoding='utf-8') as stream:
        json.dump(proof,stream,indent=2)
    return proof
