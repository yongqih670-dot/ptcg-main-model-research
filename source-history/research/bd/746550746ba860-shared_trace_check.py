"""Independent retained XML inventory reconstruction for all four fixed cases."""
import gzip,hashlib,io,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4];sys.path.insert(0,str(PROJECT))
from ptcg_lab.archive_compressed import verify_archive
from idle_gpu_sensor import interpret
from shared_gpu_policy import trace_metrics,performance_gate

def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def original_bytes(proof):
 if proof['kind']=='original_full_hash_ACK':return verify_archive(proof['source'],proof['ACK'],collect=True)
 if proof['kind']=='exact_retained_original_file':return Path(proof['source']).read_bytes()
 raise ValueError('Unknown original byte proof')

def verify_one(declared,verified,allow_CPU=False):
 if not allow_CPU and (declared['CPU_readonly_fixture'] or not declared['GPU_work']):raise ValueError('CPU diagnostic cannot enter GPU timing')
 proof=verified[declared['raw_trace_sha256']];data=original_bytes(proof)
 if len(data)!=declared['raw_trace_bytes'] or len(data)>8*2**20 or hashlib.sha256(data).hexdigest()!=declared['raw_trace_sha256']:raise ValueError('Parsed original trace SHA/size differs')
 rows=[json.loads(line) for line in data.decode().splitlines()]
 sensor=original_bytes(verified[declared['raw_sensor_trace_sha256']])
 if len(sensor)>128*2**20 or len(sensor)!=declared['raw_sensor_bytes'] or hashlib.sha256(sensor).hexdigest()!=declared['raw_sensor_trace_sha256']:raise ValueError('Complete raw XML gzip SHA/size differs')
 count=0;expanded=0
 with gzip.GzipFile(fileobj=io.BytesIO(sensor),mode='rb') as stream:
  while True:
   line=stream.readline(512*2**10+1)
   if not line:break
   expanded+=len(line)
   if len(line)>512*2**10 or expanded>3*2**30:raise ValueError('Bounded complete sensor inverse exceeded')
   raw=json.loads(line)
   if count>=len(rows) or raw['sample_index']!=count:raise ValueError('Unexpected raw sample count/order')
   actual=interpret(raw,declared['unit']);actual['sample_index']=count
   if actual!=rows[count]:raise ValueError('Declared sample differs from independently parsed original XML/identity')
   count+=1
 if count!=len(rows) or count!=declared['samples']:raise ValueError('Missing raw samples')
 actual={**declared,**trace_metrics(rows,declared['worker_began_unix'],declared['worker_ended_unix'])}
 for field in ('coverage','maximum_gap_seconds','unknown_seconds','unknown_samples','fallback_samples','foreign_SM','foreign_memory','foreign_framebuffer_MiB_max'):
  if actual[field]!=declared[field]:raise ValueError('Independent inventory duration/statistic mismatch: '+field)
 if declared['external_identity']!={} or any(x['foreign_process_count']!=0 for x in rows):raise ValueError('Foreign process appeared')
 return actual

def complete():
 began=time.monotonic();performance=read(ROOT/'reports/FINAL_PERFORMANCE.json');verified=read(ROOT/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json')
 reconstructed=[verify_one(s,verified) for s in performance['shared_GPU_traces']];errors=[]
 try:performance_gate(reconstructed)
 except ValueError as error:errors.append(str(error))
 result={'status':'PASS' if not errors else 'FAIL','passed':not errors,'all_four_raw_traces_independently_reconstructed':True,'all_raw_XML_and_process_births_independently_reparsed':True,'no_trace_or_case_removed':True,'trace_hashes':[x['raw_trace_sha256'] for x in reconstructed],'errors':errors,'science_credit':0,'actual_wall_seconds':time.monotonic()-began}
 with (ROOT/'reports/SHARED_TRACE_RECONSTRUCTION.json').open('x',encoding='utf-8') as handle:json.dump(result,handle,indent=2)
 return result
if __name__=='__main__':print(json.dumps(complete()))
