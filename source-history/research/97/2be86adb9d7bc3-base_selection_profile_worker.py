"""CPU proposal only: genuine ACKed models, complete original byte proofs."""
import argparse,base64,hashlib,importlib.util,json,os,resource,subprocess,sys,time,zlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
p=argparse.ArgumentParser();p.add_argument('cases',nargs='+');a=p.parse_args()
if not 1<=len(a.cases)<=2 or len(set(a.cases))!=len(a.cases):raise ValueError('One or two terminal engineering cases required')
r.bind('candidate');r.live();r.guard(180)
if r.TICKET['kind']!='CPU':raise ValueError('Only zero-update CPU original-byte proposal allowed')
from ptcg_lab.fo_v2.durable import identity,safe
from ptcg_lab.fo_v2.io_budget import ReadEnvelope
from ptcg_lab.archive_ack import validate_ack
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result
selector=module('byte_base_proposal',r.ROOT/'proposals/base_selector.py');codec=module('byte_shift_proposal',r.ROOT/'proposals/shift_codec.py')
last=0
def guard():
 global last
 if time.monotonic()-last>2:r.guard(90);last=time.monotonic()
 if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024>2*2**30:raise MemoryError('Actual byte-profile2GiB RSS cap')
reader=ReadEnvelope(4*2**20,stop=guard);verified={};profiles=[];began=time.monotonic()
def verify(path,ref):
 if path in verified:
  if identity(path)!=verified[path]:raise ValueError('Previously full-hashed original changed')
  return
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid() or not 16*2**20<=ref['bytes']<=128*2**20:raise ValueError('Only private complete16..128MiB immutable states allowed')
 before=identity(path);h=hashlib.sha256()
 with reader.open(path) as src:
  while data:=src.read(2**20):h.update(data)
 if before!=identity(path) or before[2]!=ref['bytes'] or h.hexdigest()!=ref['sha256']:raise ValueError('Independent complete original SHA differs')
 verified[path]=before
def read(path,offset,size):
 if identity(path)!=verified[path]:raise ValueError('Frozen original identity differs before probe')
 with reader.open(path) as src:src.seek(offset);data=src.read(size)
 if len(data)!=size or identity(path)!=verified[path]:raise ValueError('Frozen original identity differs after probe')
 return data
for case in a.cases:
 if not case.startswith('framework-v4-') or '/' in case or '\\' in case or case==r.TICKET['case']:raise ValueError('Only another own completed case may be profiled')
 root=r.PROJECT/'engineering'/case
 if root.is_symlink() or root.resolve()!=root or root.stat().st_uid!=os.getuid():raise ValueError('Original root ownership differs')
 ticket=json.loads((root/'ticket.json').read_text());result=json.loads((root/'result.json').read_text())
 if ticket['case']!=case or ticket['science_credit']!=0 or ticket['project_id']!=r.TICKET['project_id'] or result['terminal']['MainPID']!='0':raise ValueError('Original terminal proof absent')
 props=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,LoadState'],capture_output=True,text=True,timeout=5)
 terminal=dict(x.split('=',1) for x in props.stdout.splitlines() if '=' in x)
 if terminal.get('MainPID')!='0' or terminal.get('ControlGroup'):raise ValueError('Never read a live original case')
 group=Path('/sys/fs/cgroup/user.slice')/('user-'+str(os.getuid())+'.slice')/('user@'+str(os.getuid())+'.service')/'app.slice'/ticket['unit']
 if group.exists() and any(x.read_text().split() for x in group.rglob('cgroup.procs')):raise ValueError('Original owned cgroup not empty')
 work=root/'packet'/case;models=[];sequence=0
 for path in sorted((work/'archive-outbox').glob('[0-9]'*8+'.json')):
  row=json.loads(path.read_text());sequence=max(sequence,row['sequence']+1)
  if not row['object'].startswith('objects/model-'):continue
  ack_path=work/'archive-acks'/f"{row['sequence']:08d}.json"
  if not ack_path.exists():continue
  validate_ack(json.loads(ack_path.read_text()),case,1,row['object'],row['sha256'],row['bytes'],row['sequence'])
  safe(work,row['object']);verify(work/row['object'],row);models.append(dict(row,path=row['object'],actual_prior_full_ACK=True))
 if len(models)<3:raise ValueError('Actual earlier/full-final ACKed model alternatives required')
 league=json.loads((work/'league.json').read_text())['snapshots'];manifest=json.loads((work/'extra-evidence-manifest.json').read_text())
 if manifest['run_id']!=case or manifest['schema']!=1:raise ValueError('Original completed file manifest identity differs')
 earlier=[]
 for row in league[-3:-1]:
  safe(work,row['path']);ref={'object':row['path'],'path':row['path'],'sha256':row['sha256'],'bytes':(work/row['path']).stat().st_size,'sequence':sequence};sequence+=1;verify(work/row['path'],ref);earlier.append(ref)
 newest=league[-1];targets=[(newest['path'],{'sha256':newest['sha256'],'bytes':(work/newest['path']).stat().st_size})]
 targets.extend((name,manifest['files'][name]) for name in ('expected-0.pt','expected-1.pt','final-engineering-state.pt'))
 for name,ref in targets:
  safe(work,name);verify(work/name,ref);target=read(work/name,0,ref['bytes']);eligible=[row for row in [*models,*earlier] if abs(row['bytes']-ref['bytes'])<=codec.RADIUS]
  old=min(eligible,key=lambda x:(abs(x['bytes']-ref['bytes']),-x['sequence']));probe_started=time.monotonic();before=reader.total
  chosen,scores=selector.choose(eligible,ref['bytes'],lambda offset,size:target[offset:offset+size],lambda row,offset,size:read(work/row['path'],offset,size),codec.encode,codec.RADIUS)
  probe_seconds=time.monotonic()-probe_started;probe_bytes=reader.total-before;normal=0;compared=[]
  for label,base in [('size_recency',old),('eight_opaque_probes',chosen)]:
   base_bytes=read(work/base['path'],0,base['bytes']);wire=0;shifted=0;h=hashlib.sha256();started=time.monotonic();plain_total=0
   for offset in range(0,len(target),codec.MAX_CHUNK):
    guard();raw=target[offset:offset+codec.MAX_CHUNK];ordinary=zlib.compress(raw,1);plain_total+=len(ordinary);lo=max(0,offset-codec.RADIUS);hi=min(len(base_bytes),offset+len(raw)+codec.RADIUS)
    packed,offsets=codec.encode(raw,base_bytes[lo:hi],lo,offset,len(base_bytes))
    if len(packed)+1024<len(ordinary):
     frame=codec.frame(raw,packed,offsets,offset,len(base_bytes),base['sha256']);decoded=codec.reconstruct(frame,base_bytes,base['sha256']);actual=zlib.decompress(base64.b64decode(decoded['base64'],validate=True));wire+=len(packed)+1024;shifted+=1
    else:actual=zlib.decompress(ordinary);wire+=len(ordinary)
    if actual!=raw:raise ValueError('Complete original chunk differs')
    h.update(actual)
   if h.hexdigest()!=ref['sha256']:raise ValueError('Complete original SHA not preserved')
   compared.append({'method':label,'base':base['path'],'base_sha256':base['sha256'],'original_zlib_bytes':plain_total,'wire_bytes_including1024B_frame_overhead':wire,'shifted_chunks':shifted,'full_original_SHA_exact':True,'actual_CPU_encode_verify_seconds':time.monotonic()-started})
   del base_bytes
  profiles.append({'case':case,'target':name,'raw_bytes':ref['bytes'],'sha256':ref['sha256'],'probe_bytes':probe_bytes,'probe_seconds':probe_seconds,'probe_scores':scores,'comparison':compared})
  earlier.append({'object':name,'path':name,'sha256':ref['sha256'],'bytes':ref['bytes'],'sequence':sequence,'within_profile_previous_target_full_reconstruction_verified':True});sequence+=1;del target
for path,before in verified.items():
 if identity(path)!=before:raise ValueError('An original source changed')
old=sum(x['comparison'][0]['wire_bytes_including1024B_frame_overhead'] for x in profiles);new=sum(x['comparison'][1]['wire_bytes_including1024B_frame_overhead'] for x in profiles)
if new>=old:raise ValueError('Proposed base probes have no actual original-byte benefit')
r.write_summary({'status':'PASS','scope':'PROPOSAL_ONLY_NO_ADOPTION_OR_NETWORK_CLAIM','all_original_targets_full_SHA_exact':True,'all_original_sources_unchanged':True,'original_models_bound_to_actual_prior_full_ACKs':True,'later_profile_targets_added_only_after_complete_byte_reconstruction':True,'profiles':profiles,'old_wire_bytes':old,'new_wire_bytes':new,'source_read_bytes':reader.total,'actual_wall_seconds':time.monotonic()-began,'peak_RSS_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,'positive_optimizer_steps':0,'science_credit':0})
