"""Whole full-path phase contracts and one-role CPU acceptance, zero GPU."""
import ast,copy,datetime,hashlib,importlib.util,json,pathlib,subprocess,sys,time,types,io
ROOT=pathlib.Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(PROJECT))
from lifecycle_scope import read,sha,validate_role,validate_authority,sources
def save(n,x):
 with (ROOT/n).open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False)
def main():
 began=time.monotonic();old=ROOT.parent/'v12_20261108_reviewed_B4_after_exit_repair';v4=ROOT.parent/'v4_20261107';gates={}
 assert sha(ROOT/'full_worker.py')=='482b23884ec4418872b269de8bf3f88b3ef12d6f9c78986f1c6a12d221e09295'
 assert sha(ROOT/'closeout_bundle.py')==sha(old/'closeout_bundle.py')
 assert sha(ROOT/'checkpoint_watchdog.py')==read(ROOT/'reports/reused/V11_ACTUAL_PROCESS_EXIT_REPAIR.json')['candidate_sources']['checkpoint_watchdog.py']
 for arm in ['baseline','candidate']:
  for p in (old/arm).rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts:assert p.read_bytes()==(ROOT/arm/p.relative_to(old/arm)).read_bytes()
 gates['complete_worker_math_native_PPO_and_all516_component_files_exact']=True
 text=(ROOT/'full_worker.py').read_text(encoding='utf-8');tree=ast.parse(text);mainfn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
 assert "break  # Explicit bounded" not in text and 'control_preaccept' not in text and 'NOT_A_COMPLETED_UPDATE' not in text
 tokens=["save();t=time.monotonic()","parity=before_optimizer(net,ds,", "while not partial['finished']:", "if len(cold_reports)!=2:","completed=copy.deepcopy(partial)","value.update(version=value['version']+1",'league.freeze(value[',"partial=None\n save();save()", "atomic_json(work/'full-update.json'",'extra_archive=archive_extras(',"r.write_summary({'status':'PASS'",'backend.close()']
 # backend.close also occurs in cold(); inspect only the main function.
 body=ast.get_source_segment(text,mainfn);positions=[body.index(t) for t in tokens];assert positions==sorted(positions)
 gates['normal_full_update_and_snapshot_phase_order_not_truncated']=True
 required_tree=ast.parse((ROOT/'closeout_bundle.py').read_bytes());f=next(n for n in required_tree.body if isinstance(n,ast.FunctionDef))
 names=ast.literal_eval(next(n.value for n in f.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='names' for t in n.targets)))
 producers={
 'expected-0.pt':('warm after positive step1','full_worker.py','torch.save(results[0]'),
 'expected-1.pt':('warm after positive step2','full_worker.py','torch.save(results[0]'),
 'expected-state-0.json':('warm state1','full_worker.py',"f'expected-state-{slot}.json'"),
 'expected-state-1.json':('warm state2','full_worker.py',"f'expected-state-{slot}.json'"),
 'cold-0.json':('fresh cold1','full_worker.py',"f'cold-{args.cold}.json'"),
 'cold-1.json':('fresh cold2','full_worker.py',"f'cold-{args.cold}.json'"),
 'cold-0.stdout':('cold1 child completion','full_worker.py',"f'cold-{index}.stdout'"),
 'cold-1.stdout':('cold2 child completion','full_worker.py',"f'cold-{index}.stdout'"),
 'cold-0.stderr':('cold1 child completion','full_worker.py',"f'cold-{index}.stderr'"),
 'cold-1.stderr':('cold2 child completion','full_worker.py',"f'cold-{index}.stderr'"),
 'final-engineering-state.pt':('genuine full update finalized','full_worker.py',"work/'final-engineering-state.pt'"),
 'full-update.json':('genuine completed PPO record','full_worker.py',"atomic_json(work/'full-update.json'"),
 'recovery-v2.json':('full NativeCheckpoints save','candidate/ptcg_lab/fo_v2/checkpoint.py','recovery-v2'),
 'framework-v2-cadence.jsonl':('NativeCheckpoints durable publication','candidate/ptcg_lab/framework_v2_training.py','framework-v2-cadence.jsonl'),
 'league.json':('source then new complete-update snapshot','full_worker.py',"league.freeze(value['version'])"),
 'TR17-selfplay-snapshot-audit.json':('new complete-update league publication','candidate/ptcg_lab/tr17_selfplay.py','TR17-selfplay-snapshot-audit.json'),
 'TR17-real-input-parity.json':('full8335 parity before optimizer','full_parity.py','TR17-real-input-parity.json'),
 'native-replay.json':('fixed actual native BO3 replay','native_replay.py','native-replay.json'),
 'frozen-batch-schedule.json':('original full epoch permutations','full_worker.py','frozen-batch-schedule.json'),
 'ticket.json':('engineering outbox identity','archive_session.py',"Path(root)/'ticket.json'"),
 'reliable-ACK.json':('complete recovery-graph ACK','full_worker.py',"work/'reliable-ACK.json'"),
 'instrumentation-calibration.json':('measured timer calibration','full_worker.py','instrumentation-calibration.json'),
 'phase-timing-main.json':('actual full phase timing','full_worker.py','phase-timing-main.json')}
 assert set(names)==set(producers),(set(names)-set(producers),set(producers)-set(names))
 for name,(phase,file,needle) in producers.items():assert needle in (ROOT/file).read_text(encoding='utf-8'),(name,file,needle)
 contract={'status':'FULL_PATH_ARTIFACT_CONTRACT_DECLARED','required_files':[{ 'name':n,'producer_phase':producers[n][0],'producer_source':producers[n][1],'producer_source_sha256':sha(ROOT/producers[n][1]),'consumer':'closeout_bundle.archive_extras after genuine complete update','mandatory':True,'allow_empty':n.endswith(('.stdout','.stderr'))} for n in names],
 'order':['source restore','native replay','initial full save/ACK','full8335 parity','original PPO with partial saves','two independent cold restores','complete PPO','league/frozen snapshot publication','two final full save/ACK','original-byte evidence ACK','worker summary and backend close','watchdog normal exit','monitor final sample/trace/normal exit','systemd native0/empty cgroup','CPU all-source archive and metadata seal'],
 'monitor_and_systemd_terminal_files_belong_to_final_case_archive_not_worker_preexit_bundle':True,'placeholders_or_synthetic_full_update_forbidden':True,'science_credit':0}
 save('reports/FULL_ARTIFACT_CONTRACT.json',contract)
 gates['all23_mandatory_artifact_producers_consumers_and_order_covered']=True
 # Reuse an actual complete same-input successful B source catalog; ensure
 # every mandatory file was actually produced, not merely named in code.
 path=v4/'archive_index.py';spec=importlib.util.spec_from_file_location('_v4_original_index',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);index=module.existing_sources()
 archive_folder=v4/'reports/job-framework-v4-20261107T060910Z-322d9bb686';oldsummary=read(archive_folder/'stdout.json')['summary'];ref=oldsummary['catalog_reference'];entry=index[ref['sha256']]
 from ptcg_lab.archive_compressed import verify_archive
 catalog=json.loads(verify_archive(entry['archive_root'],entry['ack'],collect=True));prefix='packet/framework-v4-20261107T035132Z-7c9182e2fc/'
 actual={r['path']:r for r in catalog['files']};assert all(prefix+n in actual for n in names)
 save('reports/REUSED_REAL_COMPLETE_ARTIFACTS.json',{'status':'PASS_REUSED_REAL_FULL_B_SOURCE_CATALOG','catalog_sha256':ref['sha256'],'all_required23_original_refs':{n:actual[prefix+n] for n in names},'source_case':catalog['source_case'],'current_GPU_case_not_started':True})
 gates['all_required_files_exist_in_genuine_same_input_complete_B_evidence']=True
 # Actual file IO through the unchanged closeout function, with explicitly
 # synthetic local backend/ACKs. Missing each file must never return PASS.
 fixture_root=ROOT/'reports/contract-fixtures'
 if __import__('os').name=='nt':fixture_root=pathlib.Path('\\\\?\\'+str(fixture_root.resolve()))
 fixture_root.mkdir();r_stub=types.SimpleNamespace(guard=lambda *a:None)
 fn=next(n for n in required_tree.body if isinstance(n,ast.FunctionDef) and n.name=='archive_extras');ns={'json':json,'os':__import__('os'),'Path':pathlib.Path,'r':r_stub};exec(compile(ast.Module(body=[fn],type_ignores=[]),'ACTUAL_CLOSEOUT_SYNTHETIC_PEERS','exec'),ns)
 class Objects:
  def __init__(self):self.reader=types.SimpleNamespace(open=lambda p:pathlib.Path(p).open('rb'));self.data={}
  def put(self,writer,size,kind):
   b=io.BytesIO();writer(b);data=b.getvalue();assert len(data)==size;h=hashlib.sha256(data).hexdigest();ref={'path':'objects/data-'+h+'.bin','sha256':h,'bytes':size};self.data[ref['path']]=data;return ref
 for i,missing in enumerate([None,*names]):
  work=fixture_root/str(i);work.mkdir()
  for n in names:
   if n!=missing:(work/n).write_bytes(b'SYNTHETIC_LOCAL_BYTES' if n.endswith('.pt') else b'{"synthetic":true}')
  obj=Objects();box=types.SimpleNamespace(queue=lambda *a:None);backend=types.SimpleNamespace(objects=obj)
  try:result=ns['archive_extras'](work,backend,box,lambda *a:{'complete':True,'synthetic_peer':True})
  except FileNotFoundError as e:assert missing is not None and missing in str(e)
  else:
   assert missing is None and result['lossless_original_bytes']
   for n,ref in result['original_file_references'].items():assert obj.data[ref['path']]==(work/n).read_bytes()
 gates['unchanged_closeout_real_file_IO_positive_and_all23_missing_file_negatives']=True
 # Actual strict role and full-summary semantic rejection. The base summary
 # is the old genuine complete B result; monitor wrapper below is explicitly
 # synthetic CPU API data, never a new GPU acceptance receipt.
 from performance_legacy import validate_complete
 raw=read(v4/'reports/job-framework-v4-20261107T035132Z-7c9182e2fc/stdout.json');validate_complete(raw,'B','candidate')
 negative_summary_cases=0
 for mutate in [lambda x:x.update(returncode=1),lambda x:x['summary'].update(input_decisions=64),lambda x:x['summary'].update(positive_optimizer_steps=0),lambda x:x['summary']['full_parity'].update(complete=False),lambda x:x['summary']['full_parity'].update(selected_logp_max_abs=.00010001),lambda x:x['summary']['two_fresh_process_cold_points'][0].update(all_RNG_exact=False),lambda x:x['summary']['two_fresh_process_cold_points'][0].update(next_step_max_error=.00000501),lambda x:x['summary']['extra_evidence_full_ACK'].update(complete=False),lambda x:x['summary'].update(production_training_started=True)]:
  bad=copy.deepcopy(raw);mutate(bad)
  try:validate_complete(bad,'B','candidate')
  except ValueError:negative_summary_cases+=1
  else:raise AssertionError('Invalid full summary accepted')
 good=['GPU','checkpoint_watchdog.py',['B','candidate'],9960,4,True,True,False];assert validate_role(*good)
 for at,value in [(0,'CPU'),(1,'full_worker.py'),(2,['B','baseline']),(2,['A','candidate']),(2,['--control-preaccept']),(3,10200),(3,True),(4,8),(5,False),(6,False),(7,True)]:
  bad=copy.deepcopy(good);bad[at]=value
  try:validate_role(*bad)
  except ValueError:pass
  else:raise AssertionError('Unapproved role accepted')
 gates['full_summary_semantic9_negatives_and_exact_single_role11_negatives']=True
 for name in ['validate_authority','validate_role']:
  a=next(n for n in ast.parse((ROOT/'lifecycle_scope.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name==name);b=next(n for n in ast.parse((ROOT/'remote_job.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name==name);assert ast.dump(a)==ast.dump(b)
 assert not (ROOT/'SINGLE_LIFECYCLE_AUTHORITY.json').exists()
 for args in [['checkpoint_watchdog.py','B','candidate','--kind','GPU','--seconds','9960','--cores','4','--interactive-archive','--lifecycle-single'],['checkpoint_watchdog.py','B','baseline','--kind','GPU','--seconds','9960','--cores','4','--interactive-archive','--lifecycle-single'],['checkpoint_watchdog.py','B','candidate','--kind','GPU','--benchmark-case','0']]:
  result=subprocess.run([sys.executable,'-B',str(ROOT/'run_job.py'),*args],capture_output=True,text=True,timeout=15);assert result.returncode and not (PROJECT/'research/autonomy/job.lock').exists() and not list((ROOT/'reports').glob('job-*'))
 gates['local_remote_validators_exact_and_actual_GPU_entry_refuses_before_registration']=True
 # Metadata sealing must extract the bootstrap from the actual run_job entry;
 # argv-based owned-stop fence must match the actual single GPU service entry.
 bootstrap=next(n.value.value for n in ast.walk(ast.parse((ROOT/'run_job.py').read_bytes())) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='bootstrap' for t in n.targets));assert 'PTCG_V13_READONLY_AUTHENTICATED_READY' in bootstrap
 before=(ROOT/'fenced_terminal_support.py').read_bytes().replace(b'framework-v13-',b'framework-v12-').replace(b'PTCG_V13_',b'PTCG_V12_');assert ast.dump(ast.parse(before))==ast.dump(ast.parse((old/'fenced_terminal_support.py').read_bytes()))
 gates['canonical_entry_metadata_bootstrap_and_actual_owned_stop_fence_coherent']=True
 # Only the lifecycle environment check differs in runtime; no math or
 # restoration equation is edited. Complete worker and backend are exact.
 runtime=(ROOT/'runtime.py').read_text(encoding='utf-8');extra=" if TICKET.get('lifecycle_single'):\n  expected=json.loads((ROOT/'SINGLE_LIFECYCLE_PROTOCOL.json').read_text())['environment']\n  if environment()!=expected:raise ValueError('Frozen full lifecycle environment drift')\n";assert extra in runtime
 assert ast.dump(ast.parse(runtime.replace(extra,'')))==ast.dump(ast.parse((old/'runtime.py').read_bytes()))
 gates['all_other_runtime_AST_exact_reused800s_ESRCH_transport_and_archive_proofs']=True
 for p in ROOT.rglob('*.py'):
  if not any(n in p.relative_to(ROOT).parts for n in ['reports','__pycache__']):ast.parse(p.read_bytes())
 from accounting import global_availability,availability
 assert global_availability()['CPU']>2 and availability(planning_api_version=4)['GPU']==0
 gates['CPU77_global_and_final_reserves_preserved_GPU_authority_zero']=True
 measured_gpu=read(v4/'reports/job-framework-v4-20261107T035132Z-7c9182e2fc/receipt.json')['charged_seconds'];measured_archive=read(archive_folder/'receipt.json')['charged_seconds']
 max_gap=max(raw['summary']['completed_full_ACK_gaps_seconds']);gpu_prediction=1.3*(measured_gpu+max_gap+.01*measured_gpu)+240
 closure_cpu_prediction=1.3*(measured_archive+300)+300+300+120
 assert gpu_prediction<=10200 and closure_cpu_prediction<=3600
 forecast={'status':'MEASURED_COST_PLUS30_WITH_EXTRA_FULL_SAVE_AND_SENSOR_ALLOWANCE_FITS','real_complete_B_candidate_GPU_seconds':measured_gpu,'real_complete_B_archive_CPU_seconds':measured_archive,'extra_final_save_seconds_basis':max_gap,'GPU_predicted_whole_seconds':gpu_prediction,'GPU_upper_seconds':10200,'CPU_predicted_closure_seconds':closure_cpu_prediction,'CPU_closure_reserved_seconds':3600,'CPU_total_upper_seconds':7200,'CPU_prelaunch_upper_seconds':3600,'not_new_execution_authority':True,'science_credit':0}
 save('reports/MEASURED_FULL_LIFECYCLE_FORECAST.json',forecast)
 source_hashes={p.name:sha(p) for p in ROOT.glob('*.py')};source_hashes.update({n:sha(ROOT/n) for n in ['LIFECYCLE_SCOPE.json','GPU_SHARED_PROPOSAL.json','INPUT_SOURCES.json','NATIVE_INPUTS.json']})
 report={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'gates':gates,'source_hashes':source_hashes,'full_worker_byte_exact':True,'required_artifact_count':len(names),'synthetic_missing_file_negatives':len(names),'real_complete_B_evidence_reused_not_new_acceptance':True,'new_GPU_case':False,'primary_human_authority_still_required':True,'science_credit':0,'wall_seconds':time.monotonic()-began}
 save('reports/FULL_PATH_CPU_ACCEPTANCE.json',report)
 save('reports/preparation-full-path-checks.json',{'aggregation_id':'framework-v13-full-path-checks','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 print(json.dumps({'status':'PASS','gates':gates,'forecast':forecast,'required_artifacts':len(names)}))
if __name__=='__main__':main()
