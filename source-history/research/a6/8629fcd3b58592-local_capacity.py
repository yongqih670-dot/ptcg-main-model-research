import ctypes,os,pathlib,shutil
from common import P
def local_capacity():
    size=0
    scan=pathlib.Path('\\\\?\\'+str(P)) if os.name=='nt' else P
    for directory,dirs,files in os.walk(scan,followlinks=False):
        for name in files:size+=(pathlib.Path(directory)/name).lstat().st_size
    class M(ctypes.Structure):
        _fields_=[('dwLength',ctypes.c_ulong),('dwMemoryLoad',ctypes.c_ulong)]+[(s,ctypes.c_ulonglong) for s in ['ullTotalPhys','ullAvailPhys','ullTotalPageFile','ullAvailPageFile','ullTotalVirtual','ullAvailVirtual','ullAvailExtendedVirtual']]
    m=M();m.dwLength=ctypes.sizeof(m);assert ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    row={'logical_bytes':size,'physical_free_bytes':shutil.disk_usage(P).free,'available_RAM_bytes':m.ullAvailPhys}
    assert size+96*2**20<240*2**30 and row['physical_free_bytes']-96*2**20>=20*2**30
    assert m.ullAvailPhys>=8*2**30
    return row
