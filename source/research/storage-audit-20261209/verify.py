import json,hashlib,collections,os,zlib,zipfile,time
from pathlib import Path
R=Path(r'D:/project'); O=Path(__file__).parent
groups=json.loads((O/'duplicate-candidates.json').read_text()); verified=[]; read=0; last=0
for group in groups:
 hashes=collections.defaultdict(list)
 for f in group:
  h=hashlib.sha256(); p=Path('\\\\?\\'+str(R/f['path']))
  with open(p,'rb') as stream:
   while chunk:=stream.read(4*1024*1024):h.update(chunk)
  if p.stat().st_size!=f['size']:raise RuntimeError('changed file '+str(p))
  hashes[h.hexdigest()].append(f['path']); read+=f['size']
 for h,paths in hashes.items():
  if len(paths)>1: verified.append({'sha256':h,'size':group[0]['size'],'copies':len(paths),'redundant_bytes':group[0]['size']*(len(paths)-1),'paths':paths})
 (O/'verified-duplicates.partial.json').write_text(json.dumps(verified,indent=2),encoding='utf-8')
 if read-last>10*2**30:
  print('hashed_GiB',round(read/2**30,1),'verified_redundant_GiB',round(sum(v['redundant_bytes'] for v in verified)/2**30,2),flush=True);last=read
verified.sort(key=lambda v:v['redundant_bytes'],reverse=True)
(O/'verified-duplicates.json').write_text(json.dumps(verified,indent=2),encoding='utf-8')
print('DONE',len(verified),sum(v['redundant_bytes'] for v in verified)/2**30,flush=True)
# Compression probes, whole files up to 64MiB; no original modification.
fs=json.loads((O/'inventory.json').read_text()); probes=[]
for ext in ['.pt','.gz','.json','.jsonl','.zip','.npz']:
 candidates=[f for f in fs if f['path'].endswith(ext) and 1024**2<=f['size']<=64*1024**2 and not f['path'].startswith('.')]
 chosen=sorted(candidates,key=lambda f:f['size'],reverse=True)
 for f in chosen[::max(1,len(chosen)//4)][:4]:
  content=(R/f['path']).read_bytes(); start=time.monotonic(); compressed=zlib.compress(content,6)
  probes.append({'path':f['path'],'bytes':len(content),'compressed_bytes':len(compressed),'ratio':round(len(compressed)/len(content),4),'seconds':round(time.monotonic()-start,2)})
(O/'compression-probes.json').write_text(json.dumps(probes,indent=2),encoding='utf-8')
print('PROBES',json.dumps(probes),flush=True)
