import ctypes,json,os
from maintain import HERE,path,digest,save
K=ctypes.WinDLL('kernel32',use_last_error=True)
K.CreateFileW.argtypes=[ctypes.c_wchar_p,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_void_p,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_void_p]
K.CreateFileW.restype=ctypes.c_void_p
K.CloseHandle.argtypes=[ctypes.c_void_p]
plan=json.loads((HERE/'PLAN.json').read_text(encoding='utf8')); excluded=[]
for b in plan['batches']:
    receipt=HERE/f'batch-{b["id"]:04d}.json'
    if receipt.exists() and json.loads(receipt.read_text(encoding='utf8'))['status']=='complete':continue
    for x in b['items']:
        p=path(x['path']);h=K.CreateFileW(str(p),0x10000,7,None,3,0x80,None)
        if h==ctypes.c_void_p(-1).value:
            err=ctypes.get_last_error()
            if err!=5:raise ctypes.WinError(err)
            excluded.append({**x,'sha256':digest(p),'reason':'Existing Windows ACL denies DELETE/rename access; preserve ACL and original without modification.'})
        else:K.CloseHandle(h)
save(HERE/'PROTECTED_EXCLUSIONS.json',{'items':excluded,'bytes':sum(x['size'] for x in excluded),'permissions_changed':False})
print(json.dumps({'excluded':len(excluded),'bytes':sum(x['size'] for x in excluded),'paths':[x['path'] for x in excluded]},indent=2))
