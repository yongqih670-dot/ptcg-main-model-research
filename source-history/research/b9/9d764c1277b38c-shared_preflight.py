"""Fixed read-only300sample preflight using the exact tested fallback helpers."""
import ast,datetime,json,pathlib,shlex,subprocess,time,uuid
from shared_gpu_policy import GPU,LIMITS,require_authorization,validate_preflight
ROOT=pathlib.Path(__file__).resolve().parent
SAMPLER=r'''
import json,os,pathlib,resource,signal,subprocess,time
signal.alarm(325);resource.setrlimit(resource.RLIMIT_AS,(256*2**20,256*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
expected=json.loads(__import__('sys').stdin.readline(65536));project=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert project.resolve()==project and project.stat().st_uid==os.getuid()
assert json.loads((project/'.ptcg-owner.json').read_text())=={'root':str(project),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
cmd=['nvidia-smi','-i','5','--query-gpu=index,uuid,name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu,clocks.sm','--format=csv,noheader,nounits']
before=subprocess.run(cmd,capture_output=True,text=True,check=True,timeout=5).stdout.strip()
assert before.startswith('5, '+GPU['uuid']+', '+GPU['name']+', '+GPU['driver']+', '+str(GPU['total_MiB'])+',')
q=subprocess.Popen(['nvidia-smi','pmon','-i','5','-s','um','-c','310','-d','1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
rows=[];warmup=[];raw_records=[];identities={};backend=None;began=time.monotonic();error=None;latest_valid=None
try:
 for line in q.stdout:
  if line.startswith('#') or not line.strip():continue
  now=time.time();raw_records.append({'observed_unix':now,'raw':line.rstrip()});parts=line.split()
  if len(parts)<12 or parts[0]!='5' or not parts[1].isdigit():raise ValueError('Malformed raw telemetry')
  proc=pathlib.Path('/proc')/parts[1];identity={'uid':proc.stat().st_uid,'start_ticks':int((proc/'stat').read_text().rsplit(')',1)[1].split()[19])}
  if parts[1] not in expected or identity!=expected[parts[1]]:raise RuntimeError('Observed external process birth/UID changed')
  identities[parts[1]]=identity;extra=None
  try:row=parse_pmon(line)
  except ValueError:
   if backend is None:backend=NVMLReadOnly()
   try:row=recover_row(line,rows[-1]['observed_unix'] if rows else now-1.2,now,backend);extra=row.get('fallback')
   except Unobserved as missing:
    if not parts[9].isdigit():raise RuntimeError('Required GPU memory unavailable')
    row={'pid':int(parts[1]),'SM':None,'memory':None,'framebuffer_MiB':int(parts[9]),'supported':False,'missing_reason':str(missing)}
  row.update(observed_unix=now,raw=line.rstrip(),identity=identity)
  row.setdefault('supported',True)
  if extra:row['fallback']=extra
  if row['supported']:latest_valid=now
  if latest_valid is None:
   warmup.append(row)
   if time.monotonic()-began>5:raise RuntimeError('No valid initial sample within5seconds')
   continue
  if now-latest_valid>5:raise RuntimeError('Latest valid metric stale>5seconds')
  rows.append(row)
  if len(rows)>=300 and row['supported']:break
 if len(rows)<300:raise RuntimeError('Fixed full preflight observation incomplete')
except BaseException as caught:error={'type':type(caught).__name__,'error':str(caught)}
finally:
 if q.poll() is None:q.terminate()
 q.wait(timeout=5)
 if backend is not None:backend.close()
after=subprocess.run(cmd,capture_output=True,text=True,check=True,timeout=5).stdout.strip()
out={'status':'READ_ONLY_LOAD_OBSERVED' if error is None else 'READ_ONLY_LOAD_REJECTED','at_unix':time.time(),'elapsed_seconds':time.monotonic()-began,'device_before':before,'device_after':after,'identities':identities,'samples':len(rows),'raw_samples':rows,'warmup_rows':warmup,'all_raw_rows_before_parse':raw_records,'error':error,'server_files_written':0,'GPU_memory_allocated_or_training_steps':0,'own_finite_pmon_stopped_after_window':True}
if rows and error is None:
 metrics=trace_metrics(rows,rows[0]['observed_unix'],rows[-1]['observed_unix']);valid=[r for r in rows if r['supported']]
 out.update(coverage=metrics['coverage'],maximum_valid_gap_seconds=metrics['maximum_gap_seconds'],unknown_seconds=metrics['unknown_seconds'],unknown_samples=metrics['unknown_samples'],fallback_samples=metrics['fallback_samples'],conservative_foreign_SM=metrics['foreign_SM'],conservative_foreign_memory=metrics['foreign_memory'],sm_percent=statistics([r['SM'] for r in valid]),memory_percent=statistics([r['memory'] for r in valid]),framebuffer_MiB=statistics([r['framebuffer_MiB'] for r in rows]),metric_semantics='sm_percent/memory_percent describe observed numeric values; conservative_* include each unrecovered interval as100pct and also control admission. No missing value becomes zero.')
print(json.dumps(out))
'''
def remote_code():
    tree=ast.parse((ROOT/'shared_gpu_policy.py').read_text(encoding='utf-8'))
    selected=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('parse_pmon','statistics','trace_metrics')]
    return 'import math\nGPU='+repr(GPU)+'\nLIMITS='+repr(LIMITS)+'\n'+'\n'.join(ast.unparse(n) for n in selected)+'\n'+(ROOT/'nvml_fallback.py').read_text(encoding='utf-8')+'\n'+SAMPLER
def inspect():
    proposal=require_authorization(ROOT);began=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
    try:
        code=remote_code();cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
        if len(subprocess.list2cmdline(cmd))>=30000:raise ValueError('Bounded Windows SSH command too long')
        result=subprocess.run(cmd,input=json.dumps(proposal['observed_basis']['external_processes'])+'\n',capture_output=True,text=True,timeout=335)
        if result.returncode:raise RuntimeError(result.stderr[-2500:])
        row=json.loads(result.stdout);immutable='GPU5_EXTERNAL_LOAD-'+stamp+'.json'
        with (ROOT/'reports'/immutable).open('x',encoding='utf-8') as f:json.dump(row,f,indent=2)
        validate_preflight(row)
        if row['identities']!=proposal['observed_basis']['external_processes'] or row['coverage']<.99 or row['maximum_valid_gap_seconds']>5:raise ValueError('External identity/coverage/freshness admission failed')
        if row['conservative_foreign_SM']['median']>5 or row['conservative_foreign_SM']['p95']>20 or row['conservative_foreign_memory']['p95']>10:raise ValueError('Conservative unknown-inclusive load admission failed')
        row['immutable_receipt']=immutable
        (ROOT/'reports/FRESH_SHARED_LOAD.json').write_text(json.dumps(row,indent=2),encoding='utf-8')
        print(json.dumps({k:v for k,v in row.items() if k not in ('raw_samples','warmup_rows','all_raw_rows_before_parse')}),flush=True)
        return row
    finally:
        receipt={'aggregation_id':'framework-v7-GPU5-load-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual finite CPU-only read-only preflight; every raw missing row and conservative unknown interval retained, no GPU allocation or wait exemption.','science_credit':0}
        with (ROOT/'reports'/('preparation-GPU5-load-'+stamp+'.json')).open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2)
if __name__=='__main__':inspect()
