"""Exactly300 complete read-only idle GPU4 process inventories."""
import base64,datetime,gzip,hashlib,json,pathlib,shlex,subprocess,time,uuid
from shared_gpu_policy import GPU,LIMITS,require_authorization,validate_preflight
ROOT=pathlib.Path(__file__).resolve().parent

from preflight_window import remote_code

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
  with (ROOT/'reports'/('preparation-GPU4-idle-'+stamp+'.json')).open('x',encoding='utf-8') as handle:json.dump({'aggregation_id':'framework-v23-GPU4-idle-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual read-only complete idle GPU4 inventory window; no CUDA or foreign process changes.','science_credit':0},handle,indent=2)
if __name__=='__main__':inspect()
