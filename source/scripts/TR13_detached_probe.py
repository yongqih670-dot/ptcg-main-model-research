"""Finite OS-lifetime probe only; no training, network or recurring work."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import time
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,utcnow
root=Path(__file__).resolve().parents[1]
path=root/'research/autonomy/activations/TR13-volume-100000-20261030/disconnect-recovery/detached-probe.json'
k=ctypes.WinDLL('kernel32',use_last_error=True);k.GetCurrentProcess.restype=wintypes.HANDLE
k.IsProcessInJob.argtypes=[wintypes.HANDLE,wintypes.HANDLE,ctypes.POINTER(wintypes.BOOL)];flag=wintypes.BOOL()
if not k.IsProcessInJob(k.GetCurrentProcess(),None,ctypes.byref(flag)):raise ctypes.WinError(ctypes.get_last_error())
parent=psutil.Process().parent();k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];k.OpenProcess.restype=wintypes.HANDLE
handle=k.OpenProcess(0x0400,False,parent.pid);parent_flag=wintypes.BOOL()
if not handle or not k.IsProcessInJob(handle,None,ctypes.byref(parent_flag)):raise ctypes.WinError(ctypes.get_last_error())
k.CloseHandle.argtypes=[wintypes.HANDLE];k.CloseHandle(handle)
row={'at':utcnow(),'pid':psutil.Process().pid,'created':psutil.Process().create_time(),'is_in_any_job':bool(flag.value),
 'launcher_pid':parent.pid,'launcher_in_any_job':bool(parent_flag.value),'project_python_prefix':sys.prefix,
 'ancestors':[{'pid':p.pid,'name':p.name()} for p in psutil.Process().parents()],'complete':False}
atomic_json(path,row);time.sleep(15);row.update(at=utcnow(),complete=True);atomic_json(path,row)
