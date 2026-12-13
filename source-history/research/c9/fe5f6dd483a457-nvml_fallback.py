"""Read-only typed fallback for missing pmon fields; never imputes zero."""
import ctypes as C,subprocess,time
GPU_UUID='GPU-00000000-0000-0000-0000-12b9377cbe7e'
class Unobserved(RuntimeError):
    """No numeric sample for this interval; this is never a numeric zero."""
class Sample(C.Structure):
    _fields_=[('pid',C.c_uint),('timeStamp',C.c_ulonglong),('smUtil',C.c_uint),('memUtil',C.c_uint),('encUtil',C.c_uint),('decUtil',C.c_uint)]

class NVMLReadOnly:
    def __init__(self):
        if C.sizeof(Sample)!=32:raise RuntimeError('Unexpected NVML sample ABI')
        self.lib=C.CDLL('libnvidia-ml.so.1');self.handle=C.c_void_p();self.initialized=False
        self.lib.nvmlInit_v2.restype=C.c_int
        if self.lib.nvmlInit_v2()!=0:raise RuntimeError('Read-only NVML initialization failed')
        self.initialized=True;fn=self.lib.nvmlDeviceGetHandleByUUID;fn.argtypes=[C.c_char_p,C.POINTER(C.c_void_p)];fn.restype=C.c_int
        if fn(GPU_UUID.encode(),C.byref(self.handle))!=0:raise RuntimeError('Frozen GPU4 UUID unavailable')
        self.fn=self.lib.nvmlDeviceGetProcessUtilization;self.fn.argtypes=[C.c_void_p,C.POINTER(Sample),C.POINTER(C.c_uint),C.c_ulonglong];self.fn.restype=C.c_int
    def close(self):
        if self.initialized:self.lib.nvmlShutdown();self.initialized=False
    def fresh(self,pid,start_unix,end_unix):
        start_us=int(start_unix*1e6);deadline=time.monotonic()+1.;events=[]
        while True:
            count=C.c_uint(0);code=self.fn(self.handle,None,C.byref(count),start_us);event={'size_returncode':code,'count':count.value};events.append(event)
            if code==3:raise RuntimeError('NVML process utilization unsupported; fail closed')
            if code==7 and 0<count.value<=4096:
                buffer=(Sample*count.value)();code=self.fn(self.handle,buffer,C.byref(count),start_us);event['read_returncode']=code
                if code==0:
                    samples=[{'pid':int(x.pid),'timestamp_us':int(x.timeStamp),'SM':int(x.smUtil),'memory':int(x.memUtil)} for x in list(buffer)[:count.value] if x.pid==int(pid) and start_us<x.timeStamp<=int(time.time()*1e6)]
                    if samples:
                        if any(not 0<=x[k]<=100 for x in samples for k in ('SM','memory')):raise ValueError('Invalid typed NVML utilization')
                        # The event is time-bound and auditable. Prefer the maximum
                        # fresh value, rather than understating an unavailable average.
                        if any(x['timestamp_us']>int(end_unix*1e6) for x in samples):
                            samples=[x for x in samples if x['timestamp_us']<=int(end_unix*1e6)]
                        if samples:return {'samples':samples,'events':events,'interval_start_us':start_us,'interval_end_us':int(end_unix*1e6)}
            elif code not in (6,7):raise RuntimeError('NVML query failed: '+str(code))
            if time.monotonic()>=deadline:raise Unobserved('No trustworthy numeric NVML sample in the missing observation interval')
            time.sleep(.05)
    def framebuffer(self,pid):
        q=subprocess.run(['nvidia-smi','-i','4','--query-compute-apps=pid,gpu_uuid,used_memory','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=2)
        matches=[]
        for line in q.stdout.splitlines():
            fields=[x.strip() for x in line.split(',')]
            if len(fields)==3 and fields[0]==str(pid) and fields[1]==GPU_UUID:matches.append(int(fields[2]))
        if len(matches)!=1 or matches[0]<0:raise RuntimeError('Fresh exact-PID GPU memory unavailable')
        return matches[0]

def recover_row(raw,start_unix,end_unix,backend):
    fields=raw.split()
    if len(fields)<12 or fields[0]!='5' or not fields[1].isdigit():raise ValueError('Wrong GPU/PID or malformed pmon row')
    positions={'SM':3,'memory':4,'framebuffer_MiB':9};missing=[key for key,index in positions.items() if fields[index] in ('-','N/A')]
    if not missing:raise ValueError('Only explicit missing telemetry tokens permit typed fallback')
    numeric={}
    for key,index in positions.items():
        if key not in missing:numeric[key]=int(fields[index])
    if any(not 0<=numeric[k]<=100 for k in ('SM','memory') if k in numeric) or numeric.get('framebuffer_MiB',0)<0:raise ValueError('Corrupt numeric data cannot be masked by fallback')
    typed=backend.fresh(int(fields[1]),start_unix,end_unix) if any(k in missing for k in ('SM','memory')) else None
    if typed is not None:
        valid=[x for x in typed['samples'] if x['pid']==int(fields[1]) and int(start_unix*1e6)<x['timestamp_us']<=int(end_unix*1e6)]
        if not valid:raise ValueError('Fallback data does not belong to this exact interval and PID')
        for key in ('SM','memory'):
            if key in missing:numeric[key]=max(x[key] for x in valid)
    fb=None
    if 'framebuffer_MiB' in missing:fb=backend.framebuffer(int(fields[1]));numeric['framebuffer_MiB']=fb
    return {'pid':int(fields[1]),**numeric,'fallback':{'missing_fields':missing,'typed':typed,'framebuffer_MiB_query':fb,'interval_start_unix':start_unix,'interval_end_unix':end_unix,'raw_pmon':raw.rstrip()}}

def audit_recovery(row):
    evidence=row.get('fallback')
    if evidence is None:return
    fields=evidence['raw_pmon'].split();pid=int(fields[1]);start=evidence['interval_start_unix'];end=evidence['interval_end_unix']
    if fields[0]!='5' or pid!=row['pid'] or not 0<end-start<=5:raise ValueError('Fallback interval/identity differs')
    positions={'SM':3,'memory':4,'framebuffer_MiB':9};missing=[k for k,i in positions.items() if fields[i] in ('-','N/A')]
    if missing!=evidence['missing_fields']:raise ValueError('Missing-field audit mismatch')
    for key,index in positions.items():
        if key not in missing:
            if row[key]!=int(fields[index]):raise ValueError('Known numeric pmon value changed')
        elif key=='framebuffer_MiB':
            if not isinstance(evidence['framebuffer_MiB_query'],int) or row[key]!=evidence['framebuffer_MiB_query']:raise ValueError('GPU memory fallback audit mismatch')
        else:
            samples=evidence['typed']['samples'];valid=[x for x in samples if x['pid']==pid and int(start*1e6)<x['timestamp_us']<=int(end*1e6)]
            if not valid or row[key]!=max(x[key] for x in valid) or any(not 0<=x[key]<=100 for x in valid):raise ValueError('Typed missing-field audit mismatch')
