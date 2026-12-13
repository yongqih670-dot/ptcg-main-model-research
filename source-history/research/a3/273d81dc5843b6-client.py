"""One foreground read-only CPU phase, exact-byte sink, bounded SSH jobs."""
import base64,datetime,hashlib,json,os,pathlib,re,shlex,subprocess,sys,time,uuid
import psutil
from archive_protocol import digest,validate_rows
ROOT=pathlib.Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
PARENT=ROOT.parent/'v13_20261108_full_B_lifecycle'
COST_PARENT=ROOT.parent/'v14_20261108_bounded_archive_cpu_plan'
SSH=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1']
def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
 h=hashlib.sha256()
 with pathlib.Path(p).open('rb') as f:
  while b:=f.read(2**20):h.update(b)
 return h.hexdigest()
def save(p,x):
 with pathlib.Path(p).open('x',encoding='utf-8') as f:json.dump(x,f,indent=2)
def verify_original(proof,expected_hash):
 if proof['kind']=='original_full_hash_ACK':
  if proof['ACK']['sha256']!=expected_hash:raise ValueError('Original ACK/hash index mismatch')
  from ptcg_lab.archive_compressed import verify_archive
  verify_archive(proof['source'],proof['ACK'])
 elif proof['kind']=='exact_retained_original_file':
  p=pathlib.Path(proof['source'])
  if p.is_symlink() or not p.is_file() or sha(p)!=expected_hash:raise ValueError('Retained original changed')
 else:raise ValueError('Unknown exact original proof')
def proof_size(p):return p['ACK']['bytes'] if p['kind']=='original_full_hash_ACK' else pathlib.Path(p['source']).stat().st_size

class Sink:
 def __init__(self,index,folder,verified):
  self.index=index;self.folder=folder;self.verified=verified;self.current=None;self.exported=0;self.rows=[];self.stream=None;folder.mkdir(exist_ok=True)
 def header(self,row):
  if self.current is not None:raise ValueError('Unfinished original before next file')
  validate_rows([row],True);self.current=row;self.hasher=hashlib.sha256();self.offset=0;self.stream=None;self.target=None
  if row['missing_original_exported']:
   self.target=self.folder/(row['sha256']+'.bin');self.partial=self.folder/(row['sha256']+'.partial')
   if not self.target.exists():self.stream=self.partial.open('xb')
  elif row['sha256'] not in self.index or proof_size(self.index[row['sha256']])!=row['bytes']:raise ValueError('Unresolved original cannot be marked reused')
 def data(self,row):
  c=self.current
  if c is None or not c['missing_original_exported'] or row['sha256']!=c['sha256'] or row['offset']!=self.offset:raise ValueError('Unbound/gapped/reordered exact bytes')
  data=base64.b64decode(row['data'],validate=True)
  if not 0<len(data)<=2**20 or self.offset+len(data)>c['bytes']:raise ValueError('Byte envelope exceeded')
  self.hasher.update(data);self.offset+=len(data)
  if self.stream:self.stream.write(data)
  return {'chunk_bytes':len(data),'chunk_sha256':hashlib.sha256(data).hexdigest()}
 def finish(self,row):
  c=self.current
  if c is None or row['sha256']!=c['sha256'] or row['bytes']!=c['bytes']:raise ValueError('Original end binding differs')
  if c['missing_original_exported']:
   if self.offset!=c['bytes'] or self.hasher.hexdigest()!=c['sha256']:raise ValueError('Truncated/changed missing original')
   if self.stream:self.stream.flush();os.fsync(self.stream.fileno());self.stream.close();self.stream=None;self.partial.rename(self.target)
   if self.target.is_symlink() or self.target.stat().st_size!=c['bytes'] or sha(self.target)!=c['sha256']:raise ValueError('Local durable original SHA differs')
   self.index[c['sha256']]={'kind':'exact_retained_original_file','source':str(self.target),'sha256':c['sha256']};self.verified.add(c['sha256']);self.exported+=c['bytes']
  elif c['sha256'] not in self.verified:
   verify_original(self.index[c['sha256']],c['sha256']);self.verified.add(c['sha256'])
  self.rows.append(c);self.current=None
 def close_partial(self):
  stream=self.stream;self.stream=None
  if stream:stream.close()

class Phase:
 def __init__(self,index,source_specs):
  if (ROOT/'reports/EXECUTION_START.json').exists():raise RuntimeError('No phase restart or second attempt')
  self.start=time.monotonic();self.start_unix=time.time();self.id='framework-v15-CPU-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8];self.jobs=[];self.index=index;self.verified=set();self.specs=source_specs;self.sequence=0;self.terminal=True
  self.lock=PROJECT/'research/autonomy/job.lock';state=read(PROJECT/'research/autonomy/state.json')
  if state.get('active_job') or state.get('active_run_id'):raise RuntimeError('Scientific task active')
  self.owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'case':self.id,'kind':'CPU_readonly_bounded_original_archival','science_credit':0}
  save(self.lock,self.owner);save(ROOT/'reports/EXECUTION_START.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'phase_id':self.id,'phase_CPU_max_seconds':2700,'preparation_allowance_seconds':60,'final_audit_allowance_seconds':120,'controlled_CPU_job_whole_seconds_max':600,'original_CPU_job_whole_seconds_max':1800,'new_GPU_jobs':0,'server_files_written':0,'attempts_max':1,'authority_sha256':sha(ROOT/'AUTHORITY.json')})
 def remaining(self):
  base=read(COST_PARENT/'reports/FINAL_COST_LEDGER.json');policy=read(PROJECT/'research/autonomy/policy.json')['budget'];state=read(PROJECT/'research/autonomy/state.json')
  if policy['cpu_job_wall_hours_max']!=77 or policy['cpu_job_wall_hours_reserved_final']!=12:raise ValueError('Original cumulative CPU/reserve changed')
  if state['budget_used']!=read(PARENT/'PARENT_REFERENCE.json')['scientific_budget_used_at_parent_seal']:raise ValueError('Science ledger changed')
  elapsed=time.monotonic()-self.start+180
  return min(2700-elapsed,base['ordinary_hours_remaining']['CPU']*3600-elapsed)
 def local_guard(self):
  if psutil.virtual_memory().available<8*2**30 or psutil.disk_usage(str(PROJECT)).free<20*2**30:raise RuntimeError('Local original reserve')
  if self.remaining()<0:raise TimeoutError('Phase/ordinary protected CPU budget')
 def rpc(self,request):
  self.local_guard()
  if request.get('action') not in ('census','shard'):raise ValueError('CPU census/shard role only')
  if request['action']=='shard':
   validate_rows(request['rows'])
   if request['source'] not in self.specs or request['request_rows_sha256']!=digest(request['rows']) or type(request['shard_id']) is not int or request['shard_id']<0:raise ValueError('Exact fixed source/shard binding required')
   if not 0<request['work_bytes_upper']<=2**30 or sum(2*r['bytes']+64*2**10 for r in request['rows'])>request['work_bytes_upper'] or len(request['rows'])>1000:raise ValueError('Fixed shard read envelope')
   if len(request['known_hashes'])>50000 or any(not re.fullmatch('[0-9a-f]{64}',h) for h in request['known_hashes']):raise ValueError('Exact retained hash envelope')
  if self.sequence>=15 or self.remaining()<660:raise RuntimeError('No next bounded CPU job plus final support reserve')
  number=self.sequence;self.sequence+=1;folder=ROOT/'reports'/('cpu-job-'+str(number).zfill(3));folder.mkdir();nonce=uuid.uuid4().hex;start=time.monotonic();request.update(nonce=nonce,deadline_unix=time.time()+590,sources=self.specs if request['action']=='census' else None)
  save(folder/'request.json',request)
  code="exec(__import__('base64').b64decode("+repr(base64.b64encode((ROOT/'server_readonly.py').read_bytes()).decode())+"))"
  command=[*SSH,'/usr/bin/python3','-I','-B','-c',shlex.quote(code)];save(folder/'command.json',command)
  import threading
  ready=None;terminal=None;completed=None;inventories={};sink=Sink(self.index,ROOT/'reports/objects',self.verified);process=None;error=None;timeout_fired=False
  def hard_stop():
   nonlocal timeout_fired
   timeout_fired=True
   if process is not None and process.poll() is None:process.kill()
  timer=threading.Timer(600,hard_stop);timer.daemon=True
  try:
   with (folder/'stderr.txt').open('x',encoding='utf-8') as err,(folder/'wire-control-and-chunk-hashes.jsonl').open('x',encoding='utf-8') as wire:
    process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True,encoding='utf-8',bufsize=1);self.terminal=False;timer.start();process.stdin.write(json.dumps(request,separators=(',',':'))+'\n');process.stdin.close()
    while True:
     line=process.stdout.readline(3*2**20)
     if not line:break
     if len(line)>2*2**20 or not line.endswith('\n'):raise ValueError('Unbounded/truncated response line')
     row=json.loads(line);event=row['event']
     if event=='READY':
      if ready or row['nonce']!=nonce or row['uid']!=1005 or row['cores']!=1 or row['CUDA_VISIBLE_DEVICES']!='' or row['server_files_written']!=0:raise ValueError('CPU-only identity/role mismatch')
      ready=row;save(folder/'remote-identity.json',row)
     elif ready is None:raise ValueError('CPU identity missing before data')
     elif event=='CENSUS':
      if row['case'] in inventories:raise ValueError('Repeated census')
      validate_rows(row['rows']);inventories[row['case']]=row
     elif event=='FILE':sink.header({k:v for k,v in row.items() if k!='event'})
     elif event=='DATA':
      metadata=sink.data(row);row={k:v for k,v in row.items() if k!='data'};row.update(metadata)
     elif event=='FILE_END':sink.finish(row)
     elif event=='SHARD_COMPLETE':
      if completed or row['rows']!=sink.rows:raise ValueError('Original byte stream and summary differ')
      completed={k:v for k,v in row.items() if k!='event'};completed['all_exact_local_bytes_verified']=True
     elif event=='TERMINAL':
      if terminal or row['nonce']!=nonce or row['exitcode']!=0 or row['server_files_written']!=0 or (row['pid'],row['start_ticks'])!=(ready['pid'],ready['start_ticks']):raise ValueError('Terminal CPU identity/result mismatch')
      terminal=row
     else:raise ValueError('Unexpected CPU response')
     wire.write(json.dumps(row)+'\n');wire.flush();self.local_guard()
    rc=process.wait(timeout=10)
    if rc or timeout_fired or time.monotonic()-start>600 or terminal is None or sink.current is not None:raise RuntimeError('Actual CPU normal exit/full original stream missing')
    self.terminal=True
    if request['action']=='shard' and (completed is None or completed['case']!=request['source']['case'] or completed['shard_id']!=request['shard_id']):raise ValueError('Bounded shard result missing')
    if request['action']=='census' and set(inventories)!={x['case'] for x in self.specs}:raise ValueError('Exact source census omitted')
    result={'status':'PASS','kind':'CPU','aggregation_id':self.id+'-job-'+str(number),'whole_seconds':time.monotonic()-start,'whole_seconds_max':600,'included_in_phase_cost_once':True,'terminal_proven':True,'remote_identity':ready,'native_exitcode':rc,'server_files_written':0,'new_exact_exported_bytes':sink.exported,'inventories':inventories,'shard':completed,'science_credit':0}
    save(folder/'result.json',result);self.jobs.append(result);return result
  except BaseException as exc:
   error=exc
   if process and process.poll() is None:process.kill();process.wait(timeout=10)
   save(folder/'FAILURE.json',{'status':'STOP_LOSS_NO_AUTOMATIC_RETRY','type':type(exc).__name__,'error':str(exc),'terminal_proven':self.terminal,'remote_identity':ready,'whole_seconds':time.monotonic()-start,'all_partial_bytes_and_fees_retained':True,'science_credit':0});raise
  finally:
   timer.cancel()
   try:sink.close_partial()
   except BaseException as cleanup:
    save(folder/'CLEANUP_FAILURE.json',{'type':type(cleanup).__name__,'error':str(cleanup),'primary_error_retained':error is not None,'science_credit':0})
    if error is None:raise
 def seal(self,status):
  elapsed=time.monotonic()-self.start;charged=elapsed+180;base=read(COST_PARENT/'reports/FINAL_COST_LEDGER.json');own={'CPU':charged/3600,'GPU':0};pending={k:base['cumulative_unaggregated_prior_and_v14_hours'][k]+own[k] for k in own};ordinary={k:base['ordinary_hours_remaining'][k]-own[k] for k in own}
  receipt={'status':status,'aggregation_id':self.id,'kind':'CPU','charged_seconds':charged,'actual_foreground_phase_wall_seconds':elapsed,'preparation_upper_allowance_seconds':60,'final_audit_upper_allowance_seconds':120,'CPU_child_job_times_already_in_phase_wall_no_double_charge':True,'jobs_started':self.sequence,'jobs_passed':len(self.jobs),'terminal_proven':self.terminal,'new_GPU_hours':0,'science_credit':0}
  save(ROOT/'reports/PHASE_COST_RECEIPT.json',receipt)
  cost={'status':'SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'parent_cost_sha256':sha(COST_PARENT/'reports/FINAL_COST_LEDGER.json'),'parent_cumulative_hours_unchanged':base['cumulative_unaggregated_prior_and_v14_hours'],'this_revision_hours':own,'cumulative_unaggregated_prior_and_v15_hours':pending,'ordinary_hours_remaining':ordinary,'CPU_project_cap_unchanged':77,'CPU_final_reserve_unchanged':12,'CPU_phase_seconds_max':2700,'CPU_phase_receipt_sha256':sha(ROOT/'reports/PHASE_COST_RECEIPT.json'),'all_previous_results_failures_fees_retained_once':True,'science_global_ledger_unchanged':True,'science_credit':0}
  if charged>2700 or min(ordinary.values())<0:cost['status']='BOUND_VIOLATION_RETAIN_ORIGINAL_FEE_STOP'
  save(ROOT/'reports/FINAL_COST_LEDGER.json',cost)
  if self.terminal:
   if read(self.lock)!=self.owner:raise ValueError('Owned controller lock identity changed')
   self.lock.unlink()
  return cost
