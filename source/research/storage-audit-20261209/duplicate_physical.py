import json,os,ctypes,collections
from pathlib import Path
R=Path(r'D:/project'); O=Path(__file__).parent
gs=json.loads((O/'verified-duplicates.json').read_text())
api=ctypes.WinDLL('kernel32',use_last_error=True).GetCompressedFileSizeW
api.argtypes=[ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_ulong)];api.restype=ctypes.c_ulong
total=0; ext=collections.Counter(); existing_links=0
for g in gs:
 seen={};alloc=[]
 for p in g['paths']:
  path='\\\\?\\'+str(R/p); st=os.stat(path); key=(st.st_dev,st.st_ino)
  if key in seen:existing_links+=1;continue
  seen[key]=True
  high=ctypes.c_ulong(); low=api(path,ctypes.byref(high))
  if low==0xffffffff and ctypes.get_last_error():raise ctypes.WinError(ctypes.get_last_error())
  alloc.append((high.value<<32)|low)
 g['distinct_file_ids']=len(seen)
 g['potential_allocated_saving_bytes']=sum(alloc)-min(alloc)
 total+=g['potential_allocated_saving_bytes'];ext[Path(g['paths'][0]).suffix]+=g['potential_allocated_saving_bytes']
(O/'verified-duplicates.json').write_text(json.dumps(gs,indent=2),encoding='utf-8')
out={'groups':len(gs),'logical_redundant_GiB':sum(g['redundant_bytes'] for g in gs)/2**30,'potential_allocated_saving_GiB':total/2**30,'existing_same_file_id_aliases':existing_links,'by_extension_GiB':{k:v/2**30 for k,v in ext.items()},'note':'Capacity opportunity only; paths/references/retention must be preserved before releasing any copies.'}
(O/'dedup-summary.json').write_text(json.dumps(out,indent=2)); print(json.dumps(out,indent=2))
print('TOP',json.dumps([{k:g[k] for k in ['copies','redundant_bytes','sha256']}|{'example':g['paths'][0]} for g in gs[:12]],indent=2))
