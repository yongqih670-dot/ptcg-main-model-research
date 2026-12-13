"""Exercise forward CPU client with real local children, never SSH/GPU."""
import importlib.util,json,pathlib,sys,time,hashlib,threading,subprocess
R=pathlib.Path(__file__).resolve().parents[1];D=R/'reports/remaining-CPU-draft';sys.path.insert(0,str(D));sys.path.insert(0,str(R.parents[4]))
spec=importlib.util.spec_from_file_location('forward_cpu_client',D/'client.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
from archive_protocol import digest
base=R.parents[4]/'research/fo_cpu_fixtures_v14'/str(time.time_ns());base.mkdir(parents=True);script=base/'local_child.py'
script.write_text('''import base64,json,os,sys,time
P=json.loads(sys.stdin.readline());mode=sys.argv[1];reference=json.load(open(sys.argv[2],encoding='utf-8'))
def emit(event,**k):print(json.dumps(dict(event=event,**k)),flush=True)
emit('READY',pid=os.getpid(),start_ticks='local-fixture',nonce=P['nonce'],uid=1005,cores=1,CUDA_VISIBLE_DEVICES='',server_files_written=0)
if mode=='native-failure':sys.exit(19)
if mode=='disconnect':os._exit(255)
if mode=='timeout':time.sleep(2)
if mode=='truncated-wire':sys.stdout.write('{');sys.stdout.flush();sys.exit(0)
if P['action']=='census' and mode!='early-success':
 for case,row in reference['inventories'].items():emit('CENSUS',case=case,manifest_sha256=row['manifest_sha256'],rows=row['rows'])
if P['action']=='shard':
 import hashlib
 data=b'exact-local-original';h=hashlib.sha256(data).hexdigest();row=dict(P['rows'][0],sha256=h,full_server_hash_verified=True,missing_original_exported=True);emit('FILE',**row)
 emit('DATA',sha256=h,offset=1 if mode=='primary-plus-cleanup-failure' else 0,data=base64.b64encode(data[:3] if mode=='truncated-original' else data).decode())
 emit('FILE_END',sha256=h,bytes=len(data));emit('SHARD_COMPLETE',case=P['source']['case'],shard_id=P['shard_id'],request_rows_sha256=P['request_rows_sha256'],rows=[row],read_bytes=2*len(data))
if mode!='missing-terminal':emit('TERMINAL',pid=os.getpid(),start_ticks='local-fixture',nonce='wrong' if mode=='wrong-terminal' else P['nonce'],exitcode=0,server_files_written=0)
''',encoding='utf-8')
reference=R/'reports/cpu-job-000/result.json';actual=json.loads(reference.read_text());sources=[{'case':k,'manifest_sha256':v['manifest_sha256']} for k,v in actual['inventories'].items()]
original_popen=m.subprocess.Popen;original_timer=threading.Timer;m.threading=threading;original_sink=m.Sink;started=time.monotonic();checks=[]

def run(mode,action='census',success=False):
 folder=base/mode;folder.mkdir();(folder/'reports').mkdir();(folder/'server_readonly.py').write_bytes((D/'server_readonly.py').read_bytes());m.ROOT=folder
 phase=object.__new__(m.Phase);phase.sequence=0;phase.id='local-CPU-negative-'+mode;phase.terminal=True;phase.specs=sources;phase.index={};phase.verified=set();phase.jobs=[];phase.local_guard=lambda:None;phase.remaining=lambda:10000
 request={'action':action}
 if action=='shard':
  n=len(b'exact-local-original');rows=[{'path':'packet/original.bin','bytes':n,'identity':[1,2,n,4,5,1005,33152]}];request.update(source=sources[0],shard_id=0,rows=rows,request_rows_sha256=digest(rows),work_bytes_upper=2*n+64*2**10,known_hashes=[])
 def local_popen(command,**kwargs):return original_popen([sys.executable,'-B',str(script),mode,str(reference)],**kwargs)
 m.subprocess.Popen=local_popen
 if mode=='timeout':m.threading.Timer=lambda interval,callback:original_timer(.15,callback)
 if mode=='primary-plus-cleanup-failure':
  class BadClose(original_sink):
   def close_partial(self):super().close_partial();raise OSError('injected secondary close fault')
  m.Sink=BadClose
 caught=None
 try:result=phase.rpc(request)
 except BaseException as error:caught=error
 finally:m.subprocess.Popen=original_popen;m.threading.Timer=original_timer;m.Sink=original_sink
 if success:
  if caught:raise caught
  assert result['status']=='PASS' and result['native_exitcode']==0 and phase.terminal
 else:
  assert caught is not None and not (folder/'reports/cpu-job-000/result.json').exists()
  if mode=='primary-plus-cleanup-failure':
   assert type(caught) is ValueError;cleanup=json.loads((folder/'reports/cpu-job-000/CLEANUP_FAILURE.json').read_text());assert cleanup['primary_error_retained']
 checks.append({'mode':mode,'local_real_child_status':'PASS_NORMAL' if success else 'PASS_REJECTED','actual_error_type':None if caught is None else type(caught).__name__,'terminal_proven':phase.terminal})

run('normal-real-census-replay',success=True)
run('normal-missing-original-export','shard',True)
for mode in ['native-failure','disconnect','timeout','truncated-wire','missing-terminal','early-success','wrong-terminal']:run(mode)
run('truncated-original','shard');run('primary-plus-cleanup-failure','shard')
for action in ['GPU','benchmark','train']:
 folder=base/('forbidden-'+action);folder.mkdir();(folder/'reports').mkdir();m.ROOT=folder;phase=object.__new__(m.Phase);phase.local_guard=lambda:None;phase.sequence=0
 try:phase.rpc({'action':action})
 except ValueError:pass
 else:raise AssertionError('Forbidden nonCPU role admitted')
 assert phase.sequence==0;checks.append({'mode':'reject-'+action+'-before-any-subprocess','status':'PASS'})
empty=original_sink({},base/'empty-cleanup',set());empty.close_partial();empty.close_partial();checks.append({'mode':'no-FILE cleanup twice','status':'PASS'})
report={'status':'PASS_FORWARD_LOCAL_CONTROL_CHAIN_DIFFERENCE_CHECKS','checks':checks,'count':len(checks),'actual_local_child_processes':11,'fixture_root':str(base),'wall_seconds':time.monotonic()-started,'real_server_shard_acceptance':False,'real_census_used_only_as_local_protocol_replay':True,'all_fixtures_and_expected_failures_retained':True,'no_SSH_or_GPU':True,'draft_client_sha256':hashlib.sha256((D/'client.py').read_bytes()).hexdigest(),'covered_by_existing_final120second_CPU_audit_allowance':True}
(D/'LOCAL_CONTROL_CHAIN_ACCEPTANCE.json').open('x',encoding='utf-8').write(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='checks'}))
