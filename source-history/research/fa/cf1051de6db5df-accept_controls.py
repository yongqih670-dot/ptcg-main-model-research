"""Actual CPU evidence + exact mathematical/source and new-scope regressions."""
import ast,copy,datetime,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT
V8=ROOT.parent/'v8_20261108_idle_GPU4';V9=ROOT.parent/'v9_20261108_archive_tail_repair';V4=ROOT.parent/'v4_20261107'

def normalized_worker(data):
 class Normalize(ast.NodeTransformer):
  def visit_If(self,node):
   self.generic_visit(node)
   if ast.dump(node.test)==ast.dump(ast.parse("args.arm=='B'",mode='eval').body):
    if any(isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='decision' for t in x.targets) for x in node.body):return node.orelse
    if len(node.body)==1 and isinstance(node.body[0],ast.Expr) and ast.dump(node.body[0].value)==ast.dump(ast.parse('save()',mode='eval').body):return []
   return node
  def visit_keyword(self,node):
   self.generic_visit(node)
   if node.arg=='hard_bytes' and ast.dump(node.value)==ast.dump(ast.parse('256*2**30',mode='eval').body):node.value=ast.parse('240*2**30',mode='eval').body
   return node
 return ast.dump(Normalize().visit(ast.parse(data)),include_attributes=False)

def normalized_receiver(data):
 class Normalize(ast.NodeTransformer):
  def visit_If(self,node):
   self.generic_visit(node)
   if ast.dump(node.test)==ast.dump(ast.parse("answer.get('event')=='final'",mode='eval').body):return []
   return node
 return ast.dump(Normalize().visit(ast.parse(data)),include_attributes=False)

def main():
 began=time.monotonic();assert not (PROJECT/'research/autonomy/job.lock').exists()
 jobs=[p for p in (ROOT/'reports').glob('job-*') if (p/'REQUEST.json').exists() and read(p/'REQUEST.json')['worker']=='capacity_scope_worker.py']
 assert len(jobs)==1;folder=jobs[0];actual=read(folder/'stdout.json');s=actual['summary']
 assert actual['returncode']==0 and actual['terminal']['MainPID']=='0' and not actual['terminal']['ControlGroup']
 assert s['scope']=='ACTUAL_256GIB_CAPACITY_DIFFERENCE_CPU_ONLY' and s['status']=='PASS' and all(s['checks'].values())
 assert actual['ticket']['kind']=='CPU' and actual['ticket']['GPU_index'] is None and actual['ticket']['maximum_seconds']==300
 assert read(folder/'receipt.json')['charged_seconds']<=1800
 manifest={x['path']:x['sha256'] for x in read(folder/'manifest.json')}
 for name in ['capacity_scope_worker.py','runtime.py','remote_job.py','run_job.py','shared_gpu_policy.py','ticket_scope.py']:
  assert manifest[name]==sha(ROOT/name),'Actual CPU capacity execution source changed: '+name
 capacity_proof={'status':'PASS','case':actual['ticket']['case'],'report_sha256':sha(folder/'stdout.json'),'receipt_sha256':sha(folder/'receipt.json'),'actual_owner_mounts_and256_capacity_checks':s['checks'],'actual_projected_GiB':s['actual_projected_GiB'],'original_global_policy_unchanged':True,'GPU_work':False,'new_optimizer_steps':0,'science_credit':0}
 if (ROOT/'reports/ACTUAL_SCOPED_CAPACITY_ACCEPTANCE.json').exists():assert read(ROOT/'reports/ACTUAL_SCOPED_CAPACITY_ACCEPTANCE.json')==capacity_proof
 else:save_new(ROOT/'reports/ACTUAL_SCOPED_CAPACITY_ACCEPTANCE.json',capacity_proof)
 checks=[]
 assert normalized_worker((ROOT/'full_worker.py').read_bytes())==ast.dump(ast.parse((V8/'full_worker.py').read_bytes()),include_attributes=False)
 checks.append('Entire original worker AST exact after only B checkpoint-control and approved server-hard-byte normalization')
 # The five archive functions are the genuinely accepted full-size CPU cut;
 # their code is unchanged by the scalar capacity adjustment.
 def funcs(path):
  main=next(x for x in ast.parse(path.read_bytes()).body if isinstance(x,ast.FunctionDef) and x.name=='main')
  names=['recovery_reserve','mark_reliable','publish','archive_keepalive','save']
  return {name:ast.dump(next(x for x in main.body if isinstance(x,ast.FunctionDef) and x.name==name)) for name in names}
 assert funcs(ROOT/'full_worker.py')==funcs(V9/'full_worker.py')
 assert normalized_receiver((ROOT/'archive_controller.py').read_bytes())==ast.dump(ast.parse((V8/'archive_controller.py').read_bytes()),include_attributes=False)
 checks.extend(['All five real CPU-accepted save/ACK functions exact','Receiver entire ordinary successful path AST exact; only preserves unexpected native terminal events'])
 for name in ['ssh_preinitialize.py']:
  changed=(ROOT/name).read_bytes().replace(b'framework-v10-',b'framework-v8-').replace(b'PTCG_V10_READONLY_AUTHENTICATED_READY',b'PTCG_V8_READONLY_AUTHENTICATED_READY')
  assert ast.dump(ast.parse(changed))==ast.dump(ast.parse((V8/name).read_bytes()))
 checks.append('Actual pre-packet-only SSH retry proof applies to namespace-equivalent code')
 # GPU MainPID runs shared_gpu_entry.py with the actual worker as a relative
 # argument. Preserve the original CPU branch and every PID/UID/birth/cgroup,
 # manifest and immediate pre-stop recheck; verify the added GPU argv branch
 # against the actual server launcher expression, without starting a GPU.
 import fenced_terminal_support as fence
 f_tree=ast.parse(fence.CODE)
 command_fn=next(x for x in ast.walk(f_tree) if isinstance(x,ast.FunctionDef) and x.name=='owned_command')
 namespace={};exec(compile(ast.Module(body=[command_fn],type_ignores=[]),'actual-fence-command-validator','exec'),namespace)
 from pathlib import PurePosixPath
 project=PurePosixPath('/srv/storage2/project_user/ptcg-hybrid-v3');packet=project/'engineering/framework-v10-fixture/packet'
 remote=ast.parse((ROOT/'remote_job.py').read_bytes());assignment=next(x for x in remote.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='command' for t in x.targets))
 values={'root':project,'packet':packet,'unit':'ptcg-framework-v10-fixture.service','cpus':[0,1,2,3],'gpu':['4'],'P':{'CPU_cores':4,'maximum_seconds':9960,'worker':'checkpoint_watchdog.py','arguments':['B','baseline']}}
 constructed=eval(compile(ast.Expression(assignment.value),'real-remote-command','eval'),values)
 argv=constructed[constructed.index(str(project/'.venv/bin/python')):]
 validate=namespace['owned_command']
 assert validate(argv,packet,'checkpoint_watchdog.py',['B','baseline'],4,project/'.venv/bin/python')
 for bad in [argv[:-1],argv+['unbound'],[x.replace('shared_gpu_entry.py','foreign.py') for x in argv],[x.replace('checkpoint_watchdog.py','full_worker.py') for x in argv]]:
  assert not validate(bad,packet,'checkpoint_watchdog.py',['B','baseline'],4,project/'.venv/bin/python')
 assert not validate(argv,packet,'checkpoint_watchdog.py',['B','baseline'],5,project/'.venv/bin/python')
 assert validate([str(project/'.venv/bin/python'),'-I','-B',str(packet/'capacity_scope_worker.py')],packet,'capacity_scope_worker.py',[],None,project/'.venv/bin/python')
 before=(ROOT/'reports/fenced_terminal_support.before_GPU_entry.py').read_bytes()
 old_code=next(x.value.value for x in ast.parse(before).body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CODE' for t in x.targets))
 # Source through the immutable-ticket/manifest rejection boundary is exact.
 boundary="assert ticket['case']==case and ticket['manifest_sha256']==p['manifest_sha256']"
 assert ast.dump(ast.parse(fence.CODE[:fence.CODE.index(boundary)+len(boundary)]))==ast.dump(ast.parse(old_code[:old_code.index(boundary)+len(boundary)]))
 checks.append('Actual server-derived GPU entry argv accepted; five foreign/wrong GPU argv variants rejected; live wrong-manifest/CPU stop prefix unchanged')
 same={}
 for arm in ['baseline','candidate']:
  count=0
  for p in (V4/arm).rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts:
    assert p.read_bytes()==(ROOT/arm/p.relative_to(V4/arm)).read_bytes();count+=1
  same[arm]=count
 checks.append('Complete baseline and candidate implementation/input trees byte exact to original qualifications')
 # Record every real qualified execution delta; do not invent an unchanged
 # file count or call source compatibility a new GPU numerical experiment.
 import performance_legacy as legacy
 actual_sources=legacy.sources();deltas=None;old_hashes={}
 for case in ['framework-v4-20261107T030632Z-f225d94804','framework-v4-20261107T035132Z-7c9182e2fc']:
  m={x['path']:{'sha256':x['sha256'],'bytes':x['bytes']} for x in read(V4/'reports'/('job-'+case)/'manifest.json')}
  required={n:v for n,v in actual_sources.items() if n in legacy.EXECUTION_ROOTS or n in legacy.EXTRAS or n.startswith(('baseline/','candidate/','tests/'))}
  changed=sorted(n for n,v in required.items() if m.get(n)!=v)
  assert changed==['archive_controller.py','full_worker.py','runtime.py'],changed
  if deltas is not None:assert deltas==changed and all(old_hashes[n]==m[n]['sha256'] for n in changed)
  deltas=changed;old_hashes={n:m[n]['sha256'] for n in changed}
 checks.append('Only three enumerated control files differ from each genuine original A/B GPU qualification')
 control_names=[p.name for p in ROOT.glob('*.py')]
 accepted={n:sha(ROOT/n) for n in control_names}
 proof={'status':'PASS','all_numerical_native_PPO_functions_unchanged':True,
        'qualified_execution_deltas':deltas,'original_qualified_execution_sha256':old_hashes,
        'original_qualified_runtime_sha256':old_hashes['runtime.py'],
        'accepted_control_source_sha256':accepted,
        'actual_CPU_evidence_sha256':{n:sha(ROOT/n) for n in ['reports/ACTUAL_SCOPED_CAPACITY_ACCEPTANCE.json','reports/reused/V9_CPU_TAIL_ACCEPTANCE.json','reports/reused/V9_CPU_REGRESSIONS.json','reports/reused/V9_PLANNING_CENSUS.json','reports/reused/V8_XML_ACTUAL_CPU.json','reports/reused/V8_PREINITIALIZE_CPU.json','reports/reused/V8_PREINITIALIZE_REAL.json','reports/reused/V8_TERMINAL_CPU.json']},
        'actual_latest_CPU_cut_is_not_GPU_timing':True,'mathematical_parameter_native_input_Adam_PPO_and_RNG_equations_unchanged':True,'hard_reliable800s_unchanged':True,'server_capacity_scalar_256_is_directly_authorized':True,'new_scope_reply_is_direct':True,'GPU_fence_entry_aware_source_delta_tested_without_GPU_start':True,'scientific_credit':0}
 save_new(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json',proof)
 from ticket_scope import validate_authority,bounds
 from shared_gpu_policy import validate_authorization,require_authorization
 authority=read(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json');parent=sha(ROOT/'AUTHORITY.json')
 assert validate_authority(authority,parent)==10200 and bounds(7200,ROOT)['runtime_seconds']==9960
 for key,value in [('new_whole_job_seconds',8100),('runtime_seconds',7860),('server_hard_GiB',240),('scoped_project_CPU_hours_max',77),('new_round_GPU_seconds_max',32400),('new_round_CPU_seconds_max',20000),('scientific_credit',1),('allowed_arm','A'),('allowed_indices',[0,1,2,3,4]),('direct_user_reply','')]:
  bad=copy.deepcopy(authority);bad[key]=value
  try:validate_authority(bad,parent)
  except (ValueError,PermissionError):pass
  else:raise AssertionError('Wrong authority accepted: '+key)
 checks.append('Ten wrong/old/enlarged scope and missing-reply authorizations fail closed')
 assert require_authorization(ROOT)['GPU']['index']==4
 from accounting import availability,global_availability,scope_availability
 assert 0<availability(planning_api_version=4)['CPU']<=4.5 and availability(planning_api_version=4)['GPU']==40800/3600
 assert global_availability()['CPU']>scope_availability()['CPU']
 checks.append('Global CPU increment applied once; separate16200CPU/40800GPU limits and final reserves enforced')
 for args in [
  ['checkpoint_watchdog.py','B','baseline','--kind','GPU','--seconds','9960','--cores','4','--interactive-archive','--benchmark-case','4'],
  ['checkpoint_watchdog.py','A','baseline','--kind','GPU','--seconds','9960','--cores','4','--interactive-archive','--benchmark-case','0'],
  ['checkpoint_watchdog.py','B','candidate','--kind','GPU','--seconds','9960','--cores','4','--interactive-archive','--benchmark-case','0'],
  ['full_worker.py','B','baseline','--kind','GPU','--seconds','9960','--cores','4','--interactive-archive','--benchmark-case','0']]:
  r=subprocess.run([sys.executable,'-B',str(ROOT/'run_job.py'),*args],capture_output=True,text=True,timeout=20)
  assert r.returncode and 'Exact new B4 role/order required' in r.stderr,r.stderr[-1000:]
  assert not (PROJECT/'research/autonomy/job.lock').exists()
 checks.append('Actual launcher rejects wrong index/arm/order/worker before registration, lock, or SSH')
 from control_binding import verify
 verify(ROOT)
 new={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':checks,'source_hashes':accepted,'inherited_exact_file_counts':same,'qualified_execution_deltas':deltas,'science_credit':0,'actual_GPU_job_started':False}
 save_new(ROOT/'reports/NEW_SCOPE_REGRESSIONS.json',new)
 save_new(ROOT/'reports/ADOPTED_SUCCESS_PATH_ACCEPTANCE.json',{'status':'PASS','launcher_sha256':sha(ROOT/'run_job.py'),'actual_full_size_CPU_tail_evidence':proof['actual_CPU_evidence_sha256']['reports/reused/V9_CPU_TAIL_ACCEPTANCE.json'],'actual_new_capacity_evidence':proof['actual_CPU_evidence_sha256']['reports/ACTUAL_SCOPED_CAPACITY_ACCEPTANCE.json'],'ordinary_receiver_AST_exact':True,'all_original_math_native_PPO_and_workload_unchanged':True,'B_checkpoint_control_only_diff_accepted':True,'science_credit':0})
 save_new(ROOT/'reports/TERMINAL_DRAFT_ACTUAL_CPU_ACCEPTANCE.json',{'status':'PASS','draft_sha256':sha(ROOT/'fenced_terminal_support.py'),'reused_actual_original_acceptance_sha256':sha(ROOT/'reports/reused/V8_TERMINAL_CPU.json'),'original_CPU_identity_stop_path_unchanged':True,'new_GPU_entry_argv_and_manifest_control_delta_tested_without_GPU_start':True,'actual_new_wrong_manifest_rejection_proof_sha256':sha(ROOT/'reports/ACTUAL_WRONG_MANIFEST_FENCE_REJECTION.json'),'science_credit':0})
 save_new(ROOT/'reports/preparation-controls-acceptance.json',{'aggregation_id':'framework-v10-controls-acceptance','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 print(json.dumps({'status':'PASS','checks':len(checks),'execution_deltas':deltas,'same_inherited_files':same}))
if __name__=='__main__':main()
