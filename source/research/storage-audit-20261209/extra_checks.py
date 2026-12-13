import os,json,collections,ctypes
from pathlib import Path
R=Path(r'D:/project'); O=Path(__file__).parent
s=json.loads((O/'summary.json').read_text()); extra=[];errors=[]
def scan(p):
 try:
  for e in os.scandir(p):
   if e.is_dir(follow_symlinks=False):scan(e.path)
   elif e.is_file(follow_symlinks=False):extra.append({'path':e.path,'size':e.stat().st_size})
 except OSError as ex:errors.append(str(ex))
for p,err in s['errors']:scan('\\\\?\\'+p)
result={'long_path_files':len(extra),'long_path_bytes':sum(f['size'] for f in extra),'errors':errors,'files':extra}
(O/'long-path-supplement.json').write_text(json.dumps(result,indent=2))
print({k:v for k,v in result.items() if k!='files'})
# Inspect existing compressed backup members for raw/packed sizes, no extraction.
import zipfile
base=R/'research/autonomy/backups/local-evaluations-20261207'
vol=[]
for p in (base/'volumes').glob('*.zip'):
 with zipfile.ZipFile(p) as z:
  es=z.infolist(); vol.append({'name':p.name,'bytes':p.stat().st_size,'uncompressed_bytes':sum(e.file_size for e in es),'files':len(es)})
(O/'backup-volume-sizes.json').write_text(json.dumps(vol,indent=2))
print('BACKUP',len(vol),sum(v['bytes'] for v in vol)/2**30,sum(v['uncompressed_bytes'] for v in vol)/2**30)
