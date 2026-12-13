"""Bounded direct-NVML capability/timebase probe; no GPU allocations."""
import datetime,json,pathlib,shlex,subprocess,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
CODE=r'''
import ctypes as C,json,os,resource,signal,time
signal.alarm(40);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
lib=C.CDLL('libnvidia-ml.so.1');handle=C.c_void_p();events=[];identity_before={'uid':os.stat('/proc/3218655').st_uid,'start_ticks':int(open('/proc/3218655/stat').read().split(') ',1)[1].split()[19])}
class Sample(C.Structure):
 _fields_=[('pid',C.c_uint),('timeStamp',C.c_ulonglong),('smUtil',C.c_uint),('memUtil',C.c_uint),('encUtil',C.c_uint),('decUtil',C.c_uint)]
lib.nvmlInit_v2.restype=C.c_int;assert lib.nvmlInit_v2()==0
lib.nvmlDeviceGetHandleByUUID.argtypes=[C.c_char_p,C.POINTER(C.c_void_p)];lib.nvmlDeviceGetHandleByUUID.restype=C.c_int
assert lib.nvmlDeviceGetHandleByUUID(b'GPU-00000000-0000-0000-0000-12b9377cbe7e',C.byref(handle))==0
fn=lib.nvmlDeviceGetProcessUtilization;fn.argtypes=[C.c_void_p,C.POINTER(Sample),C.POINTER(C.c_uint),C.c_ulonglong];fn.restype=C.c_int
last=int((time.time()-2)*1e6)
try:
 for index in range(5):
  count=C.c_uint(0);code=fn(handle,None,C.byref(count),last);event={'index':index,'observed_unix':time.time(),'size_query_returncode':code,'count':count.value,'lastSeenTimeStamp':last}
  if code==7 and 0<count.value<4096:
   buffer=(Sample*count.value)();filled=fn(handle,buffer,C.byref(count),last);event['read_returncode']=filled
   if filled==0:
    values=[{'pid':s.pid,'timestamp_us':s.timeStamp,'SM':s.smUtil,'memory':s.memUtil,'age_seconds':time.time()-s.timeStamp/1e6} for s in list(buffer)[:count.value] if s.pid and last<s.timeStamp<=int(time.time()*1e6)];event['all_fresh_process_samples']=values;event['raw_returned_structs']=[{'pid':int(s.pid),'timestamp_us':int(s.timeStamp),'SM':int(s.smUtil),'memory':int(s.memUtil)} for s in list(buffer)[:count.value]]
    if count.value:last=max(s.timeStamp for s in list(buffer)[:count.value])
  events.append(event);time.sleep(1)
finally:lib.nvmlShutdown()
print(json.dumps({'sample_struct_bytes':C.sizeof(Sample),'events':events,'identity_before':identity_before,'identity_after':{'uid':os.stat('/proc/3218655').st_uid,'start_ticks':int(open('/proc/3218655/stat').read().split(') ',1)[1].split()[19])},'server_files_written':0,'GPU_allocations_or_training':0}))
'''
def main():
    began=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
    try:
        q=subprocess.run(cmd,capture_output=True,text=True,timeout=45);row={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'returncode':q.returncode,'stderr':q.stderr[-2000:],'result':json.loads(q.stdout) if q.returncode==0 else None}
        (ROOT/'reports'/('NVML_RAW_TABLE_READONLY-'+stamp+'.json')).write_text(json.dumps(row,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
        if q.returncode:raise RuntimeError('Read-only capability probe failed')
    finally:
        (ROOT/'reports'/('preparation-nvml-raw-table-readonly-'+stamp+'.json')).write_text(json.dumps({'aggregation_id':'framework-v7-nvml-raw-table-readonly-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual finite direct NVML read-only capability/timebase check, no GPU allocation, training, server file or system change.','science_credit':0},indent=2),encoding='utf-8')
if __name__=='__main__':main()
