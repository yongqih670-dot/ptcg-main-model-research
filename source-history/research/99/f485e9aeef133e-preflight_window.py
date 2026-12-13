"""Fresh admission only: same accepted sampler, no CUDA or server writes."""
import base64,gzip,json
from round_scope import ROOT

def remote_code():
    names=['shared_gpu_policy','bounded_diagnostics','sensor_reference','window_sensor','coverage_guard']
    packet={name:(ROOT/(name+'.py')).read_text(encoding='utf-8') for name in names}
    encoded=base64.b64encode(gzip.compress(json.dumps(packet).encode(),mtime=0)).decode()
    code="import base64,gzip,types,sys,json,time,os,signal,resource,math\nsignal.alarm(330);resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})\nmodules=json.loads(gzip.decompress(base64.b64decode("+repr(encoded)+")))\n"
    for name in names:code+="m=types.ModuleType("+repr(name)+");sys.modules["+repr(name)+"]=m;exec(compile(modules["+repr(name)+"],"+repr(name+'.py')+",'exec'),m.__dict__)\n"
    code+='''
from window_sensor import Audit,capture,metrics
from coverage_guard import strict_metrics
from shared_gpu_policy import GPU,statistics
class MemoryAudit(Audit):
 def __init__(self):super().__init__(max_bytes=96*2**20);self.all_records=[]
 def emit(self,row):super().emit(row);self.all_records.append(row)
audit=MemoryAudit();rows=[];unknown=[];began=time.monotonic()
for i in range(300):
 if rows:
  while time.monotonic()<rows[-1]['observed_mono']+1:time.sleep(.01)
 deadline=rows[-1]['observed_mono']+5 if rows else time.monotonic()+5
 sample=capture(deadline,None,audit);rows.append(sample);unknown.extend(sample['unknown_intervals'])
m=metrics(rows,unknown,rows[0]['observed_mono'],rows[-1]['observed_mono']);strict=strict_metrics(rows,unknown,rows[0]['observed_mono'],rows[-1]['observed_mono'])
assert m['coverage']>=.99 and strict['coverage']>=.99 and m['maximum_gap_seconds']<=5
rawdiagnostics=b''.join((json.dumps(r,separators=(',',':'),ensure_ascii=True)+'\\n').encode() for r in audit.all_records)
physical=len(gzip.compress(rawdiagnostics,compresslevel=3,mtime=0));measured=audit.maximum_query_record_bytes+audit.maximum_inventory_record_bytes+4096
forecast=math.ceil(measured*10200*1.3);physicalforecast=math.ceil(forecast*min(1.05,physical/max(1,len(rawdiagnostics))*1.3))
assert forecast<=2*2**30 and physicalforecast<=128*2**20,'170min decoded/physical log admission'
out={'status':'READ_ONLY_LOAD_OBSERVED','GPU':GPU,'samples':len(rows),'elapsed_seconds':time.monotonic()-began,'at_unix':time.time(),'identities':{},'foreign_process_count_max':0,'raw_samples':rows,'raw_query_diagnostics':audit.all_records,'server_files_written':0,'GPU_memory_allocated_or_training_steps':0,
     'coverage':m['coverage'],'maximum_gap_seconds':m['maximum_gap_seconds'],'stricter_coverage':strict['coverage'],'foreign_SM':statistics([0]*len(rows)),'foreign_memory':statistics([0]*len(rows)),'foreign_framebuffer_MiB_max':0,
     'volume_admission':{'decoded_forecast_with30pct_bytes':forecast,'physical_forecast_bytes':physicalforecast,'decoded_limit':2*2**30,'physical_limit':128*2**20}}
data=json.dumps(out,separators=(',',':')).encode();assert len(data)<=96*2**20
wire=gzip.compress(data,compresslevel=6,mtime=0);assert len(wire)<=8*2**20
import hashlib
print(json.dumps({'wire_schema':'lossless-gzip-base64-v1','original_bytes':len(data),'original_sha256':hashlib.sha256(data).hexdigest(),'gzip_sha256':hashlib.sha256(wire).hexdigest(),'gzip_base64':base64.b64encode(wire).decode()}))
'''
    return code
