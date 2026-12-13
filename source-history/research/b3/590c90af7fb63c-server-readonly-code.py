import os,pathlib,json; q=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3'); assert q.resolve()==q and q.stat().st_uid==os.getuid() and not q.stat().st_mode&0o077; assert json.loads((q/'.ptcg-owner.json').read_text())=={'root':str(q),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}; print('PTCG_V11_READONLY_AUTHENTICATED_READY',flush=True); 
import base64,hashlib,json,os,pathlib,resource,signal,subprocess,time
signal.alarm(1800);resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
P=json.loads(__import__('sys').stdin.readline(8*2**20));project=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');began=time.monotonic();read_bytes=0;export_bytes=0;rows=[];payloads={};inventory=[]
for root in sorted((project/'engineering').glob('framework-v11-*')):
 assert root.is_dir() and not root.is_symlink() and root.resolve()==root and root.stat().st_uid==os.getuid()
 path=root/'ticket.json';ticket=json.loads(path.read_text()) if path.exists() else None
 if ticket is not None:assert ticket['case']==root.name and ticket['science_credit']==0
 inventory.append({'case':root.name,'ticket_present':ticket is not None,'manifest_sha256':None if ticket is None else ticket['manifest_sha256']})
def identity(p):
 s=p.stat();return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_uid,s.st_mode,0]
for item in P['cases']:
 case=item['case'];assert case.startswith('framework-v11-') and '/' not in case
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
