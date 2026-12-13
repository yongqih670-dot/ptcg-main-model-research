"""CPU-only mode of the official entry, sharing production archive primitives."""
import argparse,base64,copy,gzip,hashlib,json,os,subprocess,sys,time,uuid
from pathlib import Path
import psutil
from cpu_scope import ROOT,PROJECT,read,sha,save,guard,verify_freeze
from control_originals import verify_catalog_original
from control_lifecycle import record_required_end,cleanup_call
from bounded_cpu_client import verify_original
from range_sink import RangeSink
from session import Session,SessionError
from session_server import serve

AUTHORIZED_COMMANDS=set()
SCENARIOS=('normal','missing_file','bad_sha','bad_ACK_identity','missing_terminal','primary_and_cleanup')
INNER="from cpu_control_entry import source_request\nsource_request()\n"

def entry_proof():
 import bounded_cpu_client,control_originals,control_lifecycle,range_sink,session,owned_processes
 import ptcg_lab.archive_compressed,ptcg_lab.archive_outbox
 modules=[bounded_cpu_client,control_originals,control_lifecycle,range_sink,session,owned_processes,ptcg_lab.archive_compressed,ptcg_lab.archive_outbox]
 return {'pid':os.getpid(),'create_time':psutil.Process().create_time(),'account':psutil.Process().username(),'executable':sys.executable,'argv':sys.argv,'cwd':str(Path.cwd()),'CUDA_VISIBLE_DEVICES':os.environ.get('CUDA_VISIBLE_DEVICES'),'PYTHONPATH_present':bool(os.environ.get('PYTHONPATH')),'sys_path':sys.path,'entry_file':str(ROOT/'round_controller.py'),'entry_sha256':sha(ROOT/'round_controller.py'),'modules':{m.__name__:{'file':str(Path(m.__file__).resolve()),'sha256':sha(Path(m.__file__).resolve())} for m in modules},'domain':'CPU_CONTROL_ONLY_REAL_LOCAL_PROCESS_NO_GPU_OR_SSH'}

def stage_guard(stage):
 guard()
 if stage=='formal':
  if not (ROOT/'reports/FORMAL_START.json').exists():raise PermissionError('No registered formal attempt')
  verify_freeze()
 else:
  if (ROOT/'SOURCE_FREEZE.json').exists():raise PermissionError('Development ended at source freeze')
  if not list((ROOT/'reports').glob('DEVELOPMENT_BATCH_*_START.json')):raise PermissionError('No development batch')

def capability_audit(event,args):
 if event in ('socket.connect','socket.bind','socket.getaddrinfo'):raise PermissionError('CPU_ONLY_CAPABILITY: network forbidden')
 if event=='subprocess.Popen':
  argv=args[1]
  encoded=argv if isinstance(argv,str) else subprocess.list2cmdline(argv)
  if encoded not in AUTHORIZED_COMMANDS or args[0] is not None and Path(args[0]).resolve()!=Path(sys.executable).resolve():raise PermissionError('CPU_ONLY_CAPABILITY: only exact owned official CPU reader command allowed')

def verify_bundle(bundle,scenario):
 m=bundle['manifest'];o=bundle['original'];manifest_proof=verify_catalog_original(m['proof'],m['reference'],m['expected_ACK'])
 verify_original({'kind':'exact_retained_original_file','source':m['materialized']},m['reference']['sha256'])
 manifest=json.loads(Path(m['materialized']).read_bytes());ref=manifest['point']['tail']
 if manifest['run_id']!=bundle['actual_source_case'] or ref!=o['reference']:raise ValueError('Actual checkpoint manifest/reference binding differs')
 proof=copy.deepcopy(o['proof'])
 if scenario=='bad_ACK_identity':proof['ACK']['run_id']='synthetic-negative-wrong-run'
 verified=verify_catalog_original(proof,ref,o['expected_ACK'])
 path=Path(o['materialized'])
 if scenario=='missing_file':path=ROOT/'reports/definitely-missing-original.bin'
 verify_original({'kind':'exact_retained_original_file','source':str(path)},ref['sha256'])
 return path,manifest_proof,verified

def source_request():
 request=json.loads(sys.stdin.readline(2**20));params=read(Path(os.environ['PTCG_CPU_READER_PARAMS']))
 stage_guard(params['stage'])
 if request['source']!=params['source'] or request['action']!='export_original':raise ValueError('Bound CPU source/action mismatch')
 bundle=read(ROOT/'CPU_INPUTS.json');scenario=params['scenario'];identity={'pid':os.getpid(),'start_ticks':str(psutil.Process().create_time())}
 def emit(event,**kw):print(json.dumps({'event':event,**kw},separators=(',',':')),flush=True)
 emit('READY',nonce=request['nonce'],uid=psutil.Process().username(),cores=1,CUDA_VISIBLE_DEVICES=os.environ.get('CUDA_VISIBLE_DEVICES'),server_files_written=0,**identity)
 emit('ENTRY_PROOF',proof=entry_proof())
 path,manifest_check,original_check=verify_bundle(bundle,scenario)
 emit('VERIFIED_SOURCE',manifest=manifest_check,original=original_check,actual_manifest_sha256=bundle['manifest']['reference']['sha256'])
 ref=bundle['original']['reference'];stat=path.stat();row={'path':'real-retained-original.bin','bytes':ref['bytes'],'identity':[stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns,stat.st_uid,stat.st_mode],'sha256':ref['sha256'],'full_server_hash_verified':True,'missing_original_exported':True,'source_is_local_CPU_reader':True}
 emit('FILE',**row);h=hashlib.sha256();offset=0
 with path.open('rb') as source:
  while block:=source.read(2**20):
   guard();h.update(block);encoded=gzip.compress(block,compresslevel=3,mtime=0)
   digest=hashlib.sha256(block).hexdigest()
   if scenario in ('bad_sha','primary_and_cleanup'):digest='0'*64
   emit('DATA',sha256=ref['sha256'],offset=offset,codec='gzip',raw_chunk_bytes=len(block),raw_chunk_sha256=digest,gzip_chunk_sha256=hashlib.sha256(encoded).hexdigest(),data=base64.b64encode(encoded).decode());offset+=len(block)
 if offset!=ref['bytes'] or h.hexdigest()!=ref['sha256']:raise ValueError('Source full-byte original SHA differs')
 emit('FILE_END',sha256=ref['sha256'],bytes=ref['bytes'])
 if scenario=='missing_terminal':os._exit(0) # Explicit negative fixture: native0 without protocol terminal.
 time.sleep(.2) # Explicit CPU-only timing fixture, no fabricated GPU duration.
 emit('TERMINAL',nonce=request['nonce'],exitcode=0,server_files_written=0,original_sha256=h.hexdigest(),**identity)

def reader(params_path):
 params_path=Path(params_path).resolve()
 if not params_path.is_relative_to(ROOT/'reports') or params_path.is_symlink():raise ValueError('Owned CPU reader parameters')
 params=read(params_path);stage_guard(params['stage'])
 if params['scenario'] not in SCENARIOS or params['source']['inputs_sha256']!=sha(ROOT/'CPU_INPUTS.json'):raise ValueError('Frozen CPU source/scenario mismatch')
 os.environ['PTCG_CPU_READER_PARAMS']=str(params_path)
 identity={'uid':psutil.Process().username(),'pid':os.getpid(),'start_ticks':str(psutil.Process().create_time())}
 serve(INNER,params,identity)

def run_check(scenario,folder,stage):
 stage_guard(stage);folder=Path(folder).resolve()
 if not folder.is_relative_to(ROOT/'reports') or folder.exists():raise ValueError('New owned CPU result directory required')
 folder.mkdir();start_ns=time.monotonic_ns();before=entry_proof();save(folder/'ENTRY.json',before)
 bundle=read(ROOT/'CPU_INPUTS.json');source={'actual_source_case':bundle['actual_source_case'],'inputs_sha256':sha(ROOT/'CPU_INPUTS.json')}
 params={'session_id':uuid.uuid4().hex,'inner_source_sha256':hashlib.sha256(INNER.encode()).hexdigest(),'source':source,'deadline_unix':time.time()+25,'requests_max':3,'stage':stage,'scenario':scenario}
 params_path=folder/'READER_PARAMS.json';save(params_path,params)
 session=None;sink=RangeSink({},folder/'objects',set());primary=None;secondary=[];events=[];early_rejected=False;file_ended=None;terminal_at=None;peer=None;marker=None;verification=None;native=None
 try:
  command=[sys.executable,'-B',str(ROOT/'round_controller.py'),'--cpu-control-serve','--params',str(params_path)]
  AUTHORIZED_COMMANDS.add(subprocess.list2cmdline(command))
  session=Session(command,params,folder/'session',25,5,expected_uid=psutil.Process().username(),transport_kind='LOCAL_CPU_CHILD')
  hello=session.report['hello'];actual=psutil.Process(hello['pid'])
  if actual.username()!=hello['uid'] or str(actual.create_time())!=hello['start_ticks'] or session.child.pid not in {actual.pid,*[p.pid for p in actual.parents()]}:raise ValueError('Actual local peer birth/account/ancestry mismatch')
  def consume(row):
   nonlocal early_rejected,file_ended,terminal_at,peer,verification
   guard();event=row['event'];events.append({'event':event,'at_monotonic_ns':time.monotonic_ns()})
   if event=='READY':
    if row['CUDA_VISIBLE_DEVICES']!='' or row['server_files_written']!=0:raise ValueError('CPU-only reader role')
   elif event=='ENTRY_PROOF':peer=row['proof']
   elif event=='VERIFIED_SOURCE':verification=row
   elif event=='FILE':sink.header({k:v for k,v in row.items() if k!='event'})
   elif event=='DATA':return {**{k:v for k,v in row.items() if k!='data'},**sink.data(row)}
   elif event=='FILE_END':
    sink.finish(row);file_ended=time.monotonic_ns()
    try:record_required_end(folder/'FORBIDDEN_EARLY_COMPLETION.json',start_ns,{'originals_verified':True,'archive_durable':True,'application_terminal':False,'session_closed':False,'terminal_proven':False,'cleanup_complete':False,'native_exit':None},{'domain':'CPU_NEGATIVE_TIMING_BOUNDARY_ONLY'})
    except ValueError:early_rejected=True
    else:raise ValueError('Timer incorrectly closed before mandatory terminal/close')
   elif event=='TERMINAL':terminal_at=time.monotonic_ns()
   else:raise ValueError('Unexpected CPU original response: '+event)
   return row
  request={'action':'export_original','source':source,'nonce':uuid.uuid4().hex,'deadline_unix':params['deadline_unix']}
  session.request(request,folder/'request',consume,15)
  if sink.current is not None or verification is None or peer is None:raise ValueError('Incomplete original consumption/provenance')
  session.close(folder/'session-close');native=session.report['returncode']
  cleanup_call(secondary,'sink_close',sink.close_partial)
  if secondary:raise RuntimeError('Cleanup failed before completion')
  verify_catalog_original(bundle['manifest']['proof'],bundle['manifest']['reference'],bundle['manifest']['expected_ACK'])
  received=sink.index[bundle['original']['reference']['sha256']]
  verify_catalog_original(received,bundle['original']['reference'])
  receipt={'domain':'CPU_CONTROL_ONLY','status':'PASS','native_exit':native,'application_terminal':session.report['requests'][0]['TERMINAL'],'session_terminal':session.report['session_terminal'],'peer':peer,'original':bundle['original']['reference'],'full_original_source_and_received_verification':True,'early_completion_rejected':early_rejected,'file_ended_monotonic_ns':file_ended,'terminal_monotonic_ns':terminal_at,'actual_after_file_delay_seconds':(terminal_at-file_ended)/1e9,'session_report':session.report}
  save(folder/'MANDATORY_ARCHIVE_COMPLETE.json',receipt);durable_at=time.monotonic_ns()
  marker=record_required_end(folder/'CPU_REQUIRED_COMPLETE.json',start_ns,dict(originals_verified=True,archive_durable=True,application_terminal=True,session_closed=True,terminal_proven=session.report['reaped'],cleanup_complete=True,native_exit=native),{'domain':'CPU_CONTROL_ONLY_NOT_GPU_PPO','status':'CPU_REQUIRED_COMPLETION_DURABLE','archive_receipt_sha256':sha(folder/'MANDATORY_ARCHIVE_COMPLETE.json'),'archive_durable_monotonic_ns':durable_at})
  if not early_rejected or terminal_at-file_ended<.15*1e9 or marker['end_monotonic_ns']<durable_at:raise ValueError('Actual required-archive timing boundary failed')
 except BaseException as error:primary=error
 finally:
  if session is not None and not session.finished:
   try:session.fail(primary or RuntimeError('Unfinished CPU session'))
   except SessionError as error:
    if primary is None:primary=error
  cleanup_call(secondary,'sink_close',sink.close_partial)
  if scenario=='primary_and_cleanup':
   def synthetic_cleanup_error():raise RuntimeError('Explicit synthetic cleanup failure')
   cleanup_call(secondary,'synthetic_cleanup_fixture',synthetic_cleanup_error)
  if session is not None:native=session.report['returncode']
  if primary is None and secondary:primary=RuntimeError('Cleanup failed: '+str(secondary))
 result={'status':'PASS_CPU_ORIGINAL_ARCHIVE_EXIT' if primary is None else 'REJECTED','domain':'CPU_CONTROL_ONLY','scenario':scenario,'synthetic_negative_fixture':scenario!='normal','primary_error':None if primary is None else {'type':type(primary).__name__,'error':str(primary)},'secondary_errors':secondary,'entry':before,'peer_entry':peer,'events':events,'normal_native_exit':native,'session_report':None if session is None else session.report,'early_completion_rejected':early_rejected,'file_ended_monotonic_ns':file_ended,'terminal_monotonic_ns':terminal_at,'completion_marker_written':(folder/'CPU_REQUIRED_COMPLETE.json').exists(),'source_and_received_full_SHA':primary is None,'GPU_jobs':0,'SSH_connections':0,'scientific_updates':0}
 save(folder/'RESULT.json',result);print(json.dumps({'status':result['status'],'scenario':scenario,'GPU':0,'SSH':0}))
 return 0 if primary is None else 2

def dispatch(argv):
 parser=argparse.ArgumentParser();role=parser.add_mutually_exclusive_group(required=True);role.add_argument('--cpu-control-check',action='store_true');role.add_argument('--cpu-control-serve',action='store_true');parser.add_argument('--scenario',choices=SCENARIOS);parser.add_argument('--output');parser.add_argument('--stage',choices=['development','formal'],default='formal');parser.add_argument('--params')
 args=parser.parse_args(argv);sys.addaudithook(capability_audit)
 if args.cpu_control_serve:
  if not args.params:raise ValueError('CPU reader parameters required')
  reader(args.params);return
 if not args.scenario or not args.output:raise ValueError('Explicit CPU scenario/output required')
 raise SystemExit(run_check(args.scenario,args.output,args.stage))
