"""Finite read-only final support; closes archival jobs without recursive jobs."""
import argparse,ast,base64,datetime,hashlib,json,shlex,subprocess,sys,time,uuid
from pathlib import Path
from performance import ROOT,read,sha
from archive_index import existing_sources,extended
PROJECT=ROOT.parents[4];sys.path.insert(0,str(PROJECT))
from ptcg_lab.archive_compressed import verify_archive
CODE=r'''
import base64,hashlib,json,os,pathlib,resource,signal,subprocess,time
signal.alarm(1800);resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
P=json.loads(__import__('sys').stdin.readline(8*2**20));project=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');began=time.monotonic();read_bytes=0;export_bytes=0;rows=[];payloads={};inventory=[]
for root in sorted((project/'engineering').glob('framework-v10-*')):
 assert root.is_dir() and not root.is_symlink() and root.resolve()==root and root.stat().st_uid==os.getuid()
 path=root/'ticket.json';ticket=json.loads(path.read_text()) if path.exists() else None
 if ticket is not None:assert ticket['case']==root.name and ticket['science_credit']==0
 inventory.append({'case':root.name,'ticket_present':ticket is not None,'manifest_sha256':None if ticket is None else ticket['manifest_sha256']})
def identity(p):
 s=p.stat();return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_uid,s.st_mode,0]
for item in P['cases']:
 case=item['case'];assert case.startswith('framework-v10-') and '/' not in case
 root=project/'engineering'/case;assert root.resolve()==root and root.stat().st_uid==os.getuid()
 ticket=json.loads((root/'ticket.json').read_text());assert ticket['case']==case and ticket['manifest_sha256']==item['manifest_sha256']
 q=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,LoadState'],capture_output=True,text=True,timeout=5)
 terminal=dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x)
 if terminal.get('LoadState')=='not-found':
  old=json.loads((root/'result.json').read_text());assert old['terminal']['MainPID']=='0'
  group=pathlib.Path('/sys/fs/cgroup/user.slice/user-'+str(os.getuid())+'.slice/user@'+str(os.getuid())+'.service/app.slice')/ticket['unit']
  assert not group.exists() or not any(p.read_text().split() for p in group.rglob('cgroup.procs'))
  terminal.update(MainPID='0',ControlGroup='')
 assert terminal.get('MainPID')=='0' and not terminal.get('ControlGroup')
 for path in sorted(root.rglob('*')):
  assert not path.is_symlink()
  if not path.is_file():continue
  name=path.relative_to(root).as_posix();before=identity(path);work_prefix='packet/'+case+'/'
  prior=item['own_ACK_identities'].get(name[len(work_prefix):]) if name.startswith(work_prefix) else None
  if prior is not None:
   assert prior['identity']==before and prior['bytes']==before[2]
   digest=prior['sha256'];proof='unchanged_full_ACK_inode_ctime_evidence'
  else:
   small=before[2]<=8*2**20
   h=hashlib.sha256();parts=[]
   with path.open('rb') as stream:
    while block:=stream.read(64*1024):
     h.update(block)
     if small:parts.append(block)
     read_bytes+=len(block)
     target=began+read_bytes/(4*2**20)
     while True:
      delay=target-time.monotonic()
      if delay<=0:break
      time.sleep(min(.05,delay))
   assert identity(path)==before;digest=h.hexdigest();proof='fresh_full_original_hash'
   if not small:assert digest in P['known_hashes'], 'Large original not locally retained; complete its missing bytes first'
   if digest not in P['known_hashes'] and digest not in payloads:
    data=b''.join(parts);export_bytes+=len(data);assert export_bytes<=64*2**20
    payloads[digest]=base64.b64encode(data).decode()
  rows.append({'case':case,'path':name,'sha256':digest,'bytes':before[2],'proof':proof})
print(json.dumps({'complete':True,'rows':rows,'payloads':payloads,'server_case_inventory':inventory,'read_bytes':read_bytes,'export_bytes':export_bytes,'wall_seconds':time.monotonic()-began,'server_files_written':0}))
'''
def complete(probe=False):
 if (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('Final closure requires no active owned job')
 from archive_catalog import original_sources
 index=original_sources();cases=[]
 for folder in sorted((ROOT/'reports').glob('job-*')):
  if not (folder/'REQUEST.json').exists() or read(folder/'REQUEST.json')['worker']!='archive_case_worker.py':continue
  from performance import read_job_report
  raw=read_job_report(folder);summary=raw.get('summary',{})
  if raw['terminal'].get('MainPID')!='0':raise ValueError('Every archival job must be terminal before closure')
  passed=raw.get('returncode')==0 and summary.get('status')=='PASS'
  cases.append({'case':raw['ticket']['case'],'manifest_sha256':raw['ticket']['manifest_sha256'],'own_ACK_identities':summary.get('own_full_ACK_object_identities',{}) if passed else {},'original_returncode':raw.get('returncode'),'original_status':summary.get('status'),'original_failure_preserved':not passed})
 if not cases:raise ValueError('No completed archival cases')
 packet={'cases':cases,'known_hashes':list(index),'client_time':time.time()}
 suffix=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
 folder=ROOT/'reports'/('metadata-probe-'+suffix if probe else 'metadata-closure');folder.mkdir()
 bootstrap=next(node.value.value for node in ast.walk(ast.parse((ROOT/'run_job.py').read_bytes())) if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='bootstrap' for target in node.targets))
 wire_code=bootstrap+CODE
 (folder/'request.json').write_text(json.dumps(packet,indent=2),encoding='utf-8')
 (folder/'server-readonly-code.py').write_text(wire_code,encoding='utf-8')
 (folder/'source-binding.json').write_text(json.dumps({'helper_sha256':sha(Path(__file__)),'server_readonly_code_sha256':hashlib.sha256(wire_code.encode()).hexdigest(),'probe_only':probe,'science_credit':0},indent=2),encoding='utf-8')
 command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(wire_code)]
 started=time.monotonic()
 command=[sys.executable,'-B',str(ROOT/'ssh_preinitialize.py'),'--output-dir',str(folder),'--deadline',str(time.time()+1800),'--',*command]
 result=subprocess.run(command,input=json.dumps(packet)+'\n',capture_output=True,text=True,timeout=1800)
 (folder/'stderr.txt').write_text(result.stderr,encoding='utf-8')
 if result.returncode:raise RuntimeError('Read-only final metadata closure failed: '+result.stderr[-2000:])
 report=json.loads(result.stdout);objects=extended(folder/'objects');objects.mkdir()
 for digest,encoded in report.pop('payloads').items():
  data=base64.b64decode(encoded,validate=True)
  if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('Final original metadata byte checksum differs')
  path=objects/(digest+'.bin');path.write_bytes(data);index[digest]=path
 verified=set()
 for row in report['rows']:
  if row['sha256'] in verified:continue
  source=index[row['sha256']]
  if isinstance(source,dict):
   if source['ack']['bytes']!=row['bytes']:raise ValueError('Final local original size differs')
   verify_archive(source['archive_root'],source['ack'])
  elif source.stat().st_size!=row['bytes'] or sha(source)!=row['sha256']:raise ValueError('Final retained original metadata/source differs')
  verified.add(row['sha256'])
 report.update(all_archival_jobs_original_bytes_retained=True,independent_local_hashes=len(verified),whole_support_wall_seconds=time.monotonic()-started,science_credit=0,archival_job_outcomes=[{k:v for k,v in row.items() if k!='own_ACK_identities'} for row in cases],source_sha256=sha(Path(__file__)),probe_only=probe)
 target=ROOT/'reports'/('ARCHIVE_METADATA_PROBE-'+suffix+'.json' if probe else 'ARCHIVE_METADATA_CLOSURE.json')
 with target.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
 return {k:v for k,v in report.items() if k!='rows'}
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--probe',action='store_true');args=parser.parse_args()
 print(json.dumps(complete(args.probe)))
