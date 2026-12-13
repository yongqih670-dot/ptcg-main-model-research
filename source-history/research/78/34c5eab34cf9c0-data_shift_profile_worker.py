"""Zero-update actual-file profile of a still-unadopted wire proposal."""
import argparse,base64,hashlib,importlib.util,json,os,resource,subprocess,sys,time,zlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
p=argparse.ArgumentParser();p.add_argument('cases',nargs='+');args=p.parse_args()
if not 1<=len(args.cases)<=2 or len(set(args.cases))!=len(args.cases):raise ValueError('One or two independent terminal cases required')
r.bind('candidate');r.live();r.guard(180)
if r.TICKET['kind']!='CPU':raise ValueError('Opaque archive proposal is CPU-only, zero-update')
from ptcg_lab.fo_v2.durable import identity,safe
from ptcg_lab.fo_v2.io_budget import ReadEnvelope
spec=importlib.util.spec_from_file_location('opaque_shift_proposal',r.ROOT/'proposals/shift_codec.py');codec=importlib.util.module_from_spec(spec);spec.loader.exec_module(codec)
last_guard=0
def guard():
 global last_guard
 if time.monotonic()-last_guard>2:r.guard(90);last_guard=time.monotonic()
 if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024>2*2**30:raise MemoryError('CPU byte-profile2GiB actual RSS limit')
reader=ReadEnvelope(4*2**20,stop=guard);profiles=[];source_identities=[];started=time.monotonic()
def load(path,reference):
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid() or not 16*2**20<=reference['bytes']<=128*2**20:raise ValueError('Only private complete-state16..128MiB files allowed')
 before=identity(path);h=hashlib.sha256();parts=[]
 with reader.open(path) as stream:
  while data:=stream.read(2**20):parts.append(data);h.update(data)
 if before[2]!=reference['bytes'] or h.hexdigest()!=reference['sha256'] or identity(path)!=before:raise ValueError('Original complete file changed or failed full independent hash')
 source_identities.append((path,before));return b''.join(parts)
for case in args.cases:
 if not case.startswith('framework-v4-') or '/' in case or '\\' in case or case==r.TICKET['case']:raise ValueError('Only another owned engineering case may be profiled')
 root=r.PROJECT/'engineering'/case
 if root.is_symlink() or root.resolve()!=root or root.stat().st_uid!=os.getuid():raise ValueError('Source case identity differs')
 ticket=json.loads((root/'ticket.json').read_text());result=json.loads((root/'result.json').read_text())
 if ticket['case']!=case or ticket['project_id']!=r.TICKET['project_id'] or ticket['science_credit']!=0 or result['terminal']['MainPID']!='0':raise ValueError('Original case terminal identity absent')
 props=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,LoadState'],capture_output=True,text=True,timeout=5)
 terminal=dict(x.split('=',1) for x in props.stdout.splitlines() if '=' in x)
 if terminal.get('LoadState')=='not-found':
  own=Path('/sys/fs/cgroup')/Path(Path('/proc/self/cgroup').read_text().strip().split('::')[-1]).relative_to('/');old_group=own.parent/ticket['unit']
  if old_group.exists() and any(x.read_text().split() for x in old_group.rglob('cgroup.procs')):raise ValueError('Old source cgroup still populated')
 elif terminal.get('MainPID')!='0' or terminal.get('ControlGroup'):raise ValueError('Never profile a live engineering case')
 work=root/'packet'/case;index=json.loads((work/'recovery-v2.json').read_text());point=index['points'][-1]
 manifest=json.loads((work/'extra-evidence-manifest.json').read_text())
 if manifest['run_id']!=case:raise ValueError('Actual source artifact manifest differs')
 base_ref=point['model']['object'];safe(work,base_ref['path']);bases=[{'name':base_ref['path'],'data':load(work/base_ref['path'],base_ref),'sha256':base_ref['sha256']}]
 league=json.loads((work/'league.json').read_text())['snapshots']
 if len(league)<2:raise ValueError('Actual historical/final opponent snapshots required')
 for entry in league[-3:-1]:
  safe(work,entry['path']);ref={'sha256':entry['sha256'],'bytes':(work/entry['path']).stat().st_size};bases.append({'name':entry['path'],'data':load(work/entry['path'],ref),'sha256':ref['sha256']})
 latest=league[-1];safe(work,latest['path']);targets=[(latest['path'],{'sha256':latest['sha256'],'bytes':(work/latest['path']).stat().st_size})]
 targets.extend((name,manifest['files'][name]) for name in ('expected-0.pt','expected-1.pt','final-engineering-state.pt'))
 for name,ref in targets:
  target=load(work/name,ref)
  eligible=[(abs(len(x['data'])-len(target)),-number,x) for number,x in enumerate(bases) if abs(len(x['data'])-len(target))<=codec.RADIUS]
  if not eligible:raise ValueError('Real same-architecture artifact has no bounded similar-size base')
  base=min(eligible,key=lambda x:(x[0],x[1]))[2];normal=wire=delta_chunks=window_bytes=0;reconstructed=hashlib.sha256();began=time.monotonic()
  for offset in range(0,len(target),codec.MAX_CHUNK):
   guard();raw=target[offset:offset+codec.MAX_CHUNK];ordinary=zlib.compress(raw,1);normal+=len(ordinary)
   lo=max(0,offset-codec.RADIUS);hi=min(len(base['data']),offset+len(raw)+codec.RADIUS);window=base['data'][lo:hi];window_bytes+=len(window)
   packed,offsets=codec.encode(raw,window,lo,offset,len(base['data']))
   if len(packed)+512<len(ordinary):
    frame=codec.frame(raw,packed,offsets,offset,len(base['data']),base['sha256']);decoded=codec.reconstruct(frame,base['data'],base['sha256']);actual=zlib.decompress(base64.b64decode(decoded['base64'],validate=True));wire+=len(packed)+512;delta_chunks+=1
   else:actual=zlib.decompress(ordinary);wire+=len(ordinary)
   if actual!=raw:raise ValueError('Actual artifact original chunk reconstruction not byte-exact')
   reconstructed.update(actual)
  if reconstructed.hexdigest()!=ref['sha256']:raise ValueError('Complete actual original artifact SHA differs')
  profiles.append({'case':case,'target':name,'original_bytes':len(target),'sha256':ref['sha256'],'base':base['name'],'base_bytes':len(base['data']),'original_zlib_bytes':normal,'proposed_wire_bytes_including512B_each_frame':wire,'delta_chunks':delta_chunks,'base_window_bytes':window_bytes,'additional_server_window_read_seconds_at4MiB':window_bytes/(4*2**20),'actual_CPU_profile_seconds':time.monotonic()-began,'full_original_SHA_exact':True})
  bases.append({'name':name,'data':target,'sha256':ref['sha256']})
 del bases,target
for path,before in source_identities:
 if identity(path)!=before:raise ValueError('An original source changed during proposal profile')
r.write_summary({'status':'PASS','scope':'PROPOSAL_ONLY_OPAQUE_BYTE_PROFILE_NOT_FORMAL_BENCHMARK','proposal_source_sha256':r.sha(r.ROOT/'proposals/shift_codec.py'),'profiles':profiles,'actual_original_read_bytes':reader.total,'actual_profile_wall_seconds':time.monotonic()-started,'peak_process_RSS_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,'all_original_sources_unchanged':True,'proposal_adopted':False,'positive_optimizer_steps':0,'science_credit':0})
