"""Exactly300 complete read-only idle GPU4 process inventories."""
import base64,datetime,gzip,hashlib,json,pathlib,shlex,subprocess,time,uuid
from shared_gpu_policy import GPU,LIMITS,require_authorization,validate_preflight
ROOT=pathlib.Path(__file__).resolve().parent

def remote_code():
 code="import base64,types,sys,json,time,os,signal,resource,gzip,hashlib\nsignal.alarm(330);resource.setrlimit(resource.RLIMIT_AS,(256*2**20,256*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})\n"
 for name in ('shared_gpu_policy.py','idle_gpu_sensor.py'):
  module=name.removesuffix('.py');data=base64.b64encode((ROOT/name).read_bytes()).decode()
  code+=f"m=types.ModuleType({module!r});sys.modules[{module!r}]=m;exec(compile(base64.b64decode({data!r}),{name!r},'exec'),m.__dict__)\n"
 code+="from idle_gpu_sensor import capture,interpret\nfrom shared_gpu_policy import GPU,trace_metrics\nrows=[];raw=[];began=time.monotonic()\nfor i in range(300):\n item=capture();sample=interpret(item);rows.append(sample);raw.append(item);time.sleep(max(0,began+i+1-time.monotonic()))\nmetrics=trace_metrics(rows,rows[0]['observed_unix'],rows[-1]['observed_unix'])\nout={'status':'READ_ONLY_LOAD_OBSERVED','GPU':GPU,'samples':len(rows),'elapsed_seconds':time.monotonic()-began,'at_unix':time.time(),'identities':{},'foreign_process_count_max':max(x['foreign_process_count'] for x in rows),'raw_samples':rows,'raw_XML_inventories':raw,'server_files_written':0,'GPU_memory_allocated_or_training_steps':0,**metrics}\ndata=json.dumps(out,separators=(',',':')).encode();assert len(data)<=96*2**20\nwire=gzip.compress(data,compresslevel=6,mtime=0);assert len(wire)<=8*2**20\nprint(json.dumps({'wire_schema':'lossless-gzip-base64-v1','original_bytes':len(data),'original_sha256':hashlib.sha256(data).hexdigest(),'gzip_sha256':hashlib.sha256(wire).hexdigest(),'gzip_base64':base64.b64encode(wire).decode()}))\n"
 return code

def inspect():
 proposal=require_authorization(ROOT);began=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
 try:
  if proposal['observed_basis']['external_processes']!={}:raise ValueError('No shared foreign process admitted')
  code=remote_code();cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
  if len(subprocess.list2cmdline(cmd))>=30000:raise ValueError('Bounded Windows source command too long')
  prefix=ROOT/'reports'/('GPU4_IDLE_WIRE-'+stamp)
  try:result=subprocess.run(cmd,capture_output=True,timeout=335)
  except subprocess.TimeoutExpired as error:
   prefix.with_suffix('.stdout.partial').write_bytes(error.stdout or b'');prefix.with_suffix('.stderr.partial').write_bytes(error.stderr or b'')
   raise RuntimeError('Finite335s preflight failed; partial wire retained and no GPU case admitted') from None
  prefix.with_suffix('.stdout.json').write_bytes(result.stdout);prefix.with_suffix('.stderr.txt').write_bytes(result.stderr)
  if result.returncode:raise RuntimeError(result.stderr.decode(errors='replace')[-2500:])
  envelope=json.loads(result.stdout)
  if envelope['wire_schema']!='lossless-gzip-base64-v1' or not 0<envelope['original_bytes']<=96*2**20:raise ValueError('Bounded lossless wire metadata differs')
  wire=base64.b64decode(envelope['gzip_base64'],validate=True)
  if len(wire)>8*2**20 or hashlib.sha256(wire).hexdigest()!=envelope['gzip_sha256']:raise ValueError('Lossless wire SHA differs')
  data=gzip.decompress(wire)
  if len(data)!=envelope['original_bytes'] or hashlib.sha256(data).hexdigest()!=envelope['original_sha256']:raise ValueError('Original complete XML response bytes differ')
  row=json.loads(data);row['lossless_wire']={k:v for k,v in envelope.items() if k!='gzip_base64'};row['lossless_wire']['gzip_bytes']=len(wire)
  immutable='GPU4_IDLE_INVENTORY-'+stamp+'.json'
  with (ROOT/'reports'/immutable).open('x',encoding='utf-8') as handle:json.dump(row,handle,indent=2)
  validate_preflight(row);row['immutable_receipt']=immutable
  (ROOT/'reports/FRESH_SHARED_LOAD.json').write_text(json.dumps(row,indent=2),encoding='utf-8')
  print(json.dumps({k:v for k,v in row.items() if k not in ('raw_samples','raw_XML_inventories')}),flush=True);return row
 finally:
  with (ROOT/'reports'/('preparation-GPU4-idle-'+stamp+'.json')).open('x',encoding='utf-8') as handle:json.dump({'aggregation_id':'framework-v13-GPU4-idle-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual read-only complete idle GPU4 inventory window; no CUDA or foreign process changes.','science_credit':0},handle,indent=2)
if __name__=='__main__':inspect()
