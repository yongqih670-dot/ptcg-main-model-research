"""One bounded review of the connected lifecycle, including real child IO."""
import ast,copy,datetime,hashlib,json,pathlib,subprocess,sys,time,xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[4]))
from performance import read,sha,save_new,PROJECT
def main():
 began=time.monotonic();checks=[];gates={};folder=ROOT/'reports/integrated-chain';folder.mkdir()
 prior=ROOT/'reports/before-user-execution-boundaries'
 # Both the long path and short GPU cut use identical actual checkpoint,
 # archive, cold reconstruction and optimizer operations.
 original=ast.parse((ROOT/'full_worker.py').read_bytes());preview=ast.parse((ROOT/'control_preaccept_worker.py').read_bytes())
 def fn(tree,name):return next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
 for n in ['backend_for','step','captured','read_work_inputs','cold']:
  assert ast.dump(fn(original,n))==ast.dump(fn(preview,n)),n
 for n in ['recovery_reserve','mark_reliable','publish','archive_keepalive','save','safe']:
  def inner(t):return next(x for x in fn(t,'main').body if isinstance(x,ast.FunctionDef) and x.name==n)
  assert ast.dump(inner(original))==ast.dump(inner(preview)),n
 assert (ROOT/'full_worker.py').read_bytes()==(prior/'full_worker.py').read_bytes()
 assert (ROOT/'archive_session.py').read_bytes()==(prior/'archive_session.py').read_bytes()
 # Remove the sole preview dispatch: every RSS/clock/kill/terminal statement
 # and normal full-worker invocation must remain exactly CPU accepted.
 def without_preview(node):
  if isinstance(node,ast.If) and ast.unparse(node.test)=="sys.argv[1:] == ['--control-preaccept']":return node.orelse
  for field,value in ast.iter_fields(node):
   if isinstance(value,list):
    new=[]
    for item in value:
     if isinstance(item,ast.AST):
      item=without_preview(item);new.extend(item if isinstance(item,list) else [item])
     else:new.append(item)
    setattr(node,field,new)
   elif isinstance(value,ast.AST):setattr(node,field,without_preview(value))
  return node
 assert ast.dump(without_preview(ast.parse((ROOT/'checkpoint_watchdog.py').read_bytes())))==ast.dump(ast.parse((prior/'checkpoint_watchdog.py').read_bytes()))
 gates['long_path_math_PPO_save_cold_watchdog_unchanged']=True
 # Real prior Linux kernel-exit and whole full-size archive acceptance,
 # source-bound here rather than represented by a synthetic new PASS.
 exit_proof=read(ROOT/'reports/reused/V11_ACTUAL_PROCESS_EXIT_REPAIR.json')
 assert exit_proof['actual_kernel_ESRCH_reproduced'] and exit_proof['new_real_ESRCH_statm_cases']==20 and exit_proof['actual_churn_processes']>=3000
 for n in ['full_worker.py','idle_gpu_sensor.py','process_exit_guard.py']:assert sha(ROOT/n)==exit_proof['candidate_sources'][n]
 tail=read(ROOT/'reports/reused/V9_CPU_TAIL_ACCEPTANCE.json');assert tail['status'].startswith('PASS')
 gates['real_process_exit_and_full_size_save_archive_evidence_reused']=True
 # Re-run the actual current XML interpreter over authentic historical XML,
 # then sequentially corrupt/miss the inventory, birth and free-memory fields.
 v8=ROOT.parent/'v8_20261108_idle_GPU4';actual=read(max((v8/'reports').glob('ACTUAL_IDLE_XML-*.json')))
 empty=actual['result']['idle_GPU4_snapshots'][0]['raw'];foreign=actual['result']['GPU5_foreign_raw']
 from idle_gpu_sensor import interpret
 from shared_gpu_policy import GPU,validate_foreign_sample
 assert interpret(empty)['foreign_process_count']==0
 def fail(raw,mutate,expected=None):
  item=copy.deepcopy(raw);mutate(item)
  try:interpret(item,'ptcg-integration-owned.service',expected)
  except (ValueError,RuntimeError,MemoryError,ET.ParseError,TypeError):return
  raise AssertionError('Unknown monitor state accepted')
 def xml(item,mutate):
  doc=ET.fromstring(item['xml']);mutate(doc);item['xml']=ET.tostring(doc,encoding='unicode')
 fail(empty,lambda d:xml(d,lambda x:x.find('gpu').remove(x.find('gpu/processes'))))
 fail(empty,lambda d:xml(d,lambda x:setattr(x.find('gpu/processes'),'text','N/A')))
 fail(empty,lambda d:xml(d,lambda x:setattr(x.find('gpu/fb_memory_usage/free'),'text','N/A')))
 fail(foreign,lambda d:d.update(identities={}),{**GPU,'index':5,'uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e'})
 sample=interpret(empty)
 for delta in [5.001,-.001]:
  try:validate_foreign_sample(sample,sample['observed_unix']+delta)
  except RuntimeError:pass
  else:raise AssertionError('Nonfresh monitoring admitted')
 gates['monitor_missing_inventory_identity_and_staleness_fail_closed']=True
 # Current real SSH preinitialize wrapper: retry only before delivery, then
 # retain the original failure and never deliver a second job packet.
 oldtree=ast.parse((v8/'reports/check_preinitialize_transport_v3.py').read_bytes())
 fake=ast.literal_eval(next(n.value for n in oldtree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='FAKE' for t in n.targets))).replace('PTCG_V8_', 'PTCG_V12_')
 peer=folder/'peer.py';peer.write_text(fake,encoding='utf-8')
 packet={'client_time':time.time()-30,'case':'CPU-lifecycle-combination','manifest_sha256':'e'*64,'payload':'x'*(2*2**20)}
 ack=('a'*(1024*1024)+'\n').encode();data=(json.dumps(packet)+'\n').encode()+ack
 for mode,expected in [('block-twice',3),('fail-after-delivery',1),('always-block',3),('bad-marker',1)]:
  out=folder/mode;out.mkdir();cmd=[sys.executable,'-B',str(ROOT/'ssh_preinitialize.py'),'--output-dir',str(out),'--deadline',str(time.time()+40),'--',sys.executable,'-B',str(peer),str(out),mode]
  result=subprocess.run(cmd,input=data,capture_output=True,timeout=45)
  (out/'client.stdout').write_bytes(result.stdout);(out/'client.stderr').write_bytes(result.stderr)
  events=[read(p) for p in sorted(out.glob('SSH_PREINITIALIZE-*.json'))];assert len(events)==expected
  if mode=='block-twice':
   assert result.returncode==0 and len(list(out.glob('delivered-*')))==1
   assert json.loads(result.stdout)['ACK_sha256']==hashlib.sha256(ack).hexdigest()
  elif mode=='fail-after-delivery':assert result.returncode==255 and len(list(out.glob('delivered-*')))==1
  else:assert result.returncode and not list(out.glob('delivered-*'))
 gates['actual_subprocess_disconnect_retry_and_bidirectional_ACK_relay']=True
 # A child ends while archive_pending is in flight. Preserve exact native
 # failure and exit identity; never turn normal wrapper exit into PASS.
 from archive_controller import exchange
 for native_code in [1,0]:
  out=folder/('terminal-'+str(native_code));out.mkdir()
  native={'returncode':native_code,'stderr':'INTEGRATED_NATIVE_TERMINAL','terminal':{'MainPID':'0','ControlGroup':''}}
  child="import json,sys\nsys.stdin.readline()\nprint(json.dumps({'event':'archive_begin','run_id':'CPU-chain-terminal','epoch':1}),flush=True)\nsys.stdin.readline()\nprint(json.dumps({'event':'final','report':"+repr(native)+"}),flush=True)\n"
  try:exchange([sys.executable,'-B','-c',child],{'worker':'CPU-chain','case':'CPU-chain-terminal','wire_fixture_no_cache':True},out,PROJECT,20)
  except RuntimeError:pass
  else:raise AssertionError('Premature terminal event accepted as completed archive')
  assert read(out/'terminal-report.json')==native
 gates['premature_success_and_failure_during_archive_preserve_native_terminal']=True
 # Prove the budget/latch on a separate tiny scratch root, never opening a
 # real launch lock or allocating a GPU. The actual entry point below must
 # also reject the absent whole-chain/GPU preaccept before registration.
 from execution_boundaries import latch_failure,admit_GPU
 scratch=folder/'latch-fixture';(scratch/'reports').mkdir(parents=True)
 latch_failure(scratch,'CPU-negative-fixture','expected synthetic negative control')
 for is_preview in [True,False]:
  try:admit_GPU(scratch,is_preview)
  except RuntimeError as e:assert 'Stop-loss' in str(e)
  else:raise AssertionError('Latched controller allowed more GPU work')
 result=subprocess.run([sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py','B','baseline','--kind','GPU','--seconds','9060','--cores','4','--interactive-archive','--benchmark-case','0'],capture_output=True,text=True,timeout=15)
 assert result.returncode and not (PROJECT/'research/autonomy/job.lock').exists() and not list((ROOT/'reports').glob('benchmark-registration-*'))
 gates['persistent_stop_loss_and_long_GPU_admission_before_preaccept']=True
 boundary=read(ROOT/'USER_EXECUTION_BOUNDARIES.json');assert boundary['GPU_preaccept_whole_seconds_max']+4*boundary['B_whole_seconds_max_voluntarily_reduced']==40800
 gates['GPU_preview_plus_four_worst_case_bounds_fit_original_total']=True
 # Source and actual receipt bindings before freezing or any GPU ticket.
 original_proof=read(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json')
 source_hashes={p.name:sha(p) for p in ROOT.glob('*.py')}
 source_hashes['USER_EXECUTION_BOUNDARIES.json']=sha(ROOT/'USER_EXECUTION_BOUNDARIES.json')
 proof={**original_proof,'accepted_control_source_sha256':{**original_proof['accepted_control_source_sha256'],**source_hashes},'new_GPU_authority_missing_and_proven_rejected':False,'direct_approval_and_three_execution_boundaries_adopted':True,'long_full_worker_exact_and_preview_original_ops_AST_exact':True}
 save_new(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v2.json',proof)
 tests=read(ROOT/'reports/NEW_SCOPE_REGRESSIONS.json');tests.update(source_hashes=proof['accepted_control_source_sha256'],central_lifecycle_gates=gates)
 save_new(ROOT/'reports/NEW_SCOPE_REGRESSIONS_BEFORE_BOUNDARIES.json',read(ROOT/'reports/NEW_SCOPE_REGRESSIONS.json'))
 (ROOT/'reports/NEW_SCOPE_REGRESSIONS.json').write_text(json.dumps(tests,indent=2),encoding='utf-8')
 old=read(ROOT/'reports/ADOPTED_SUCCESS_PATH_ACCEPTANCE.json');save_new(ROOT/'reports/ADOPTED_SUCCESS_PATH_ACCEPTANCE_BEFORE_BOUNDARIES.json',old)
 old.update(launcher_sha256=sha(ROOT/'run_job.py'),direct_boundaries_adopted=True)
 (ROOT/'reports/ADOPTED_SUCCESS_PATH_ACCEPTANCE.json').write_text(json.dumps(old,indent=2),encoding='utf-8')
 result={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'gates':gates,'source_hashes':source_hashes,'evidence_reuse':original_proof['actual_CPU_evidence_sha256'],'actual_child_IO_retested':True,'GPU_work':False,'GPU_preaccept_still_required':True,'science_credit':0,'wall_seconds':time.monotonic()-began}
 save_new(ROOT/'reports/INTEGRATED_CONTROL_CHAIN_ACCEPTANCE.json',result)
 save_new(ROOT/'reports/preparation-integrated-control-chain.json',{'aggregation_id':'framework-v12-integrated-control-chain','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 print(json.dumps({'status':'PASS','gates':gates,'wall_seconds':result['wall_seconds']}))
if __name__=='__main__':main()
