"""Adopt the primary user's three prospective boundaries before any new job."""
import ast,datetime,json,pathlib,hashlib,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(name,value):
 with (ROOT/name).open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,ensure_ascii=False)
def change(name,pairs):
 p=ROOT/name;source=p.read_text(encoding='utf-8')
 for a,b in pairs:
  assert a in source,(name,a[:80]);source=source.replace(a,b)
 ast.parse(source);p.write_text(source,encoding='utf-8')
def main():
 started=time.monotonic()
 assert not (ROOT/'PERFORMANCE_PROTOCOL.json').exists()
 assert not list((ROOT/'reports').glob('job-*'))
 backup=ROOT/'reports/before-user-execution-boundaries';backup.mkdir()
 for p in ROOT.glob('*.py'):(backup/p.name).write_bytes(p.read_bytes())
 reply='允许重新冻结完整四案（推荐）'
 boundary={'schema':1,'status':'DIRECT_USER_REQUIRED_EXECUTION_BOUNDARIES','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'original_approval_question_item_id':'["request_user_input_async","call_3b024b142183442fb49165c3d24409e3",0]',
 'original_approval_reply':reply,
 'direct_followup':'集中检查整条控制链；正式长测前先通过一次有时限的真实 GPU 全流程预验收，覆盖计算、保存、冷恢复和退出，已有证据继续复用；当前已批准这一轮若再因控制程序故障中止，就不自动追加下一轮完整四案，先集中复盘，并交付哪些通过、哪些未通过；避免无限重开、无限增加费用。',
 'GPU_total_seconds_max_unchanged':40800,'GPU_preaccept_whole_seconds_max':3600,'GPU_preaccept_runtime_seconds':3360,'GPU_preaccept_attempts_max':1,
 'B_whole_seconds_max_voluntarily_reduced':9300,'B_runtime_seconds':9060,'B_order':['baseline','candidate','candidate','baseline'],
 'budget_partition':'3600 + 4*9300 =40800; startup and terminal margins included; no extension or replacement.',
 'CPU_total_seconds_max_unchanged':11700,'previous_V10_V11_V12_CPU_total_max':16200,
 'any_unexpected_new_control_failure_stops_remaining_GPU_work':True,'automatic_new_round_after_failure':False,'all_previous_results_and_costs_retained':True,'science_credit':0}
 put('USER_EXECUTION_BOUNDARIES.json',boundary)
 for name,func,var in [('ticket_scope.py','validate_authority','required'),('shared_gpu_policy.py','validate_authorization','exact')]:
  tree=ast.parse((ROOT/name).read_text(encoding='utf-8'));node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==func)
  assign=next(n for n in node.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==var for t in n.targets));value=ast.literal_eval(assign.value)
  value.update(direct_user_reply=reply,question_item_id=boundary['original_approval_question_item_id'],recorded_at=boundary['at'])
  if name=='ticket_scope.py':value['parent_authority_sha256']=sha(ROOT/'AUTHORITY.json')
  put('FORWARD_BENCHMARK_AUTHORITY.json' if name=='ticket_scope.py' else 'GPU_SHARED_AUTHORITY.json',value)
 # The actual long worker's mathematical/PPO code is unchanged. The short
 # acceptance copy executes the same save/cold/ACK functions and only two
 # positive original minibatches; it never claims a complete PPO update.
 source=(ROOT/'full_worker.py').read_text(encoding='utf-8')
 source=source.replace("parity=before_optimizer(net,ds,features.b.STOP,work,value['version'])", "from ptcg_lab.tr17_policy_extensions import complete_sequences\n fixture=[ds[i] for i in complete_sequences(ds)[0]]\n parity=before_optimizer(net,fixture,features.b.STOP,work,value['version'])")
 source=source.replace("if args.arm=='B':audit_bptt(net,ds,features,work)","if args.arm=='B':audit_bptt(net,fixture,features,work)")
 source=source.replace("    timing.base('original_full_PPO_transaction')", "    break  # Explicit bounded control-chain acceptance; partial state preserved.")
 head=source[:source.index(" if len(cold_reports)!=2:")]
 tail=''' if len(cold_reports)!=2 or partial['positive_optimizer_steps']!=2:raise ValueError('Both genuine partial-state cold points required')
 save();save()
 torch.save({'model':cpu(net.state_dict()),'optimizer':cpu(opt.state_dict()),'rng':cpu(core.rng_state()),'partial_ppo':partial,'completed_partial':None,'source_semantic_sha256':source_digest},work/'final-engineering-state.pt')
 atomic_json(work/'full-update.json',{'status':'NOT_A_COMPLETED_UPDATE','control_preaccept_only':True,'positive_engineering_steps':2,'science_credit':0})
 atomic_json(work/'instrumentation-calibration.json',CALIBRATION)
 atomic_json(work/'phase-timing-main.json',timing._timer.report())
 from closeout_bundle import archive_extras
 extra=archive_extras(work,backend,outbox,drain,keepalive=archive_keepalive)
 if time.monotonic()-checkpoints[-1]['ACK_completed_monotonic']>800:raise RuntimeError('Final preaccept ACK exceeded800s')
 r.write_summary({'status':'PASS','control_preaccept_only':True,'is_performance_sample':False,'arm':args.arm,'variant':args.variant,'full_production_architecture':meta,'original_input_decisions':len(ds),'parity_fixture_decisions':len(fixture),'subset_parity':parity,'full_parity_evidence_reused_not_remeasured':True,'positive_optimizer_steps':2,'completed_PPO_updates':0,'partial_cursor_preserved':True,'two_fresh_process_cold_points':cold_reports,'warm_repeats':warm_reports,'checkpoints':checkpoints,'actual_network_ACK_cycles':network,'reliable_full_graph_ACK_events':reliable_events,'extra_evidence_full_ACK':extra,'worker_wall_seconds':time.monotonic()-began,'GPU_max_bytes':torch.cuda.max_memory_allocated(),'final_state_sha256':sha256(work/'final-engineering-state.pt'),'original_source_untouched':True,'production_training_started':False})
 backend.close()

'''
 source=head+tail+source[source.index('modules={name:'):]
 ast.parse(source);(ROOT/'control_preaccept_worker.py').write_text(source,encoding='utf-8')
 change('checkpoint_watchdog.py',[("else:command=[sys.executable,'-I','-B',str(r.ROOT/'full_worker.py'),*sys.argv[1:]]", "elif sys.argv[1:]==['--control-preaccept']:\n if r.TICKET.get('control_preaccept') is not True:raise ValueError('Bounded preaccept ticket required')\n command=[sys.executable,'-I','-B',str(r.ROOT/'control_preaccept_worker.py'),'B','candidate']\nelse:command=[sys.executable,'-I','-B',str(r.ROOT/'full_worker.py'),*sys.argv[1:]]")])
 change('run_job.py',[
 ("p.add_argument('--archive-case');", "p.add_argument('--archive-case');p.add_argument('--control-preaccept',action='store_true');"),
 (" if a.qualification:\n", " if a.control_preaccept:\n  if a.arguments:raise ValueError('No extra preaccept arguments')\n  a.arguments=['--control-preaccept']\n if a.kind=='GPU':\n  from execution_boundaries import admit_GPU\n  admit_GPU(ROOT,a.control_preaccept)\n if a.qualification:\n"),
 ("if a.kind=='GPU' and (a.benchmark_case is None or a.qualification):", "if a.kind=='GPU' and not a.control_preaccept and (a.benchmark_case is None or a.qualification):"),
 ("if a.kind=='GPU' and (type(a.benchmark_case)","if a.kind=='GPU' and not a.control_preaccept and (type(a.benchmark_case)"),
 (" requested=a.seconds+(240 if a.benchmark_case is not None else 0)"," requested=a.seconds+(240 if a.kind=='GPU' else 0)"),
 (" start=time.monotonic();case_started_unix=time.time();terminal=False;launched=False", " start=time.monotonic();case_started_unix=time.time();terminal=False;launched=False;succeeded=False\n if a.control_preaccept:\n  if a.kind!='GPU' or a.worker!='checkpoint_watchdog.py' or a.arguments!=['--control-preaccept'] or a.seconds!=3360 or a.cores!=4 or not a.interactive_archive or a.benchmark_case is not None:raise ValueError('Exact bounded real GPU preaccept role required')\n  from performance import save_new\n  save_new(ROOT/'reports/PREACCEPT_REGISTRATION.json',{'run_case':case,'maximum_whole_seconds':3600,'attempt':1,'science_credit':0})"),
 ("extras=['AUTHORITY.json','FORWARD_BENCHMARK_AUTHORITY.json']", "extras=['AUTHORITY.json','FORWARD_BENCHMARK_AUTHORITY.json','USER_EXECUTION_BOUNDARIES.json']"),
 ("  if a.kind=='CPU':\n   packet.update", "  if a.control_preaccept:packet.update(control_preaccept=True,case_started_unix=case_started_unix,end_to_end_deadline_unix=case_started_unix+3600)\n  if a.kind=='CPU':\n   packet.update"),
 ("if protocol is not None else packet['CPU_whole_deadline_unix']", "if a.kind=='GPU' else packet['CPU_whole_deadline_unix']"),
 ("if protocol is not None else max(1,packet['CPU_whole_deadline_unix']", "if a.kind=='GPU' else max(1,packet['CPU_whole_deadline_unix']"),
 ("  if summary.get('status')!='PASS':raise RuntimeError('Terminal wrapper without completed PASS evidence; preserve outcome')", "  if summary.get('status')!='PASS':raise RuntimeError('Terminal wrapper without completed PASS evidence; preserve outcome')\n  succeeded=True"),
 (" finally:\n  if launched", " finally:\n  if a.kind=='GPU' and not succeeded:\n   from execution_boundaries import latch_failure\n   latch_failure(ROOT,case,'Unexpected GPU/control execution failure; no further automatic GPU jobs or new round')\n  if launched")])
 change('remote_job.py',[
 ("(P['kind']=='GPU' and P.get('benchmark_case') is None)","(P['kind']=='GPU' and P.get('benchmark_case') is None and not P.get('control_preaccept'))"),
 ("if P.get('benchmark_case') is not None:\n if type", "if P.get('control_preaccept'):\n boundary,_=shared_bound_json('USER_EXECUTION_BOUNDARIES.json')\n if boundary['GPU_preaccept_attempts_max']!=1 or boundary['GPU_total_seconds_max_unchanged']!=40800 or P['kind']!='GPU' or P['worker']!='checkpoint_watchdog.py' or P['arguments']!=['--control-preaccept'] or P['maximum_seconds']!=3360 or P['CPU_cores']!=4 or not P['interactive_archive'] or P.get('benchmark_case') is not None or P['end_to_end_deadline_unix']!=P['case_started_unix']+3600:raise ValueError('Exact bounded real GPU preaccept required')\n signal.alarm(max(1,int(P['end_to_end_deadline_unix']-time.time())))\nif P.get('benchmark_case') is not None:\n if type"),
 ("ticket.update(project_root=", "if P.get('control_preaccept'):ticket['control_preaccept']=True\nticket.update(project_root="),
 ("if P.get('benchmark_case') is not None and time.time()-P['case_started_unix']>210", "if (P.get('benchmark_case') is not None or P.get('control_preaccept')) and time.time()-P['case_started_unix']>210")])
 change('performance_legacy.py',[("('GPU_SHARED_PROPOSAL.json','GPU_SHARED_AUTHORITY.json')", "('GPU_SHARED_PROPOSAL.json','GPU_SHARED_AUTHORITY.json','USER_EXECUTION_BOUNDARIES.json')")])
 change('performance.py',[
 (" require_authorization(ROOT)\n from control_binding", " require_authorization(ROOT)\n from execution_boundaries import require_preaccept\n require_preaccept(ROOT)\n from control_binding"),
 ("bounded_case_seconds=9960,end_to_end_upper_seconds=10200", "bounded_case_seconds=9060,end_to_end_upper_seconds=9300"),
 ("'forecast_new_GPU_seconds':40800", "'forecast_new_GPU_seconds':37200,'preaccept_GPU_seconds_max':3600,'all_new_GPU_seconds_max':40800"),
 ("remaining['GPU']<40800/3600", "remaining['GPU']<37200/3600")])
 change('admission.py',[("remaining*10200/3600", "remaining*9300/3600")])
 change('run_B_four.py',[
 ("['--kind'", "['--kind'"), # no-op shape is intentionally asserted below
 ("'--seconds','9960'", "'--seconds','9060'"),
 ("timeout=10260", "timeout=9360")])
 put('reports/EXECUTION_BOUNDARIES_ADOPTED.json',{'status':'ADOPTED_BEFORE_ANY_NEW_JOB','boundary_sha256':sha(ROOT/'USER_EXECUTION_BOUNDARIES.json'),'short_preaccept_is_not_a_performance_sample':True,'GPU_upper_seconds':3600+4*9300,'original_GPU_upper_seconds':40800,'old_failures_and_costs_preserved':True,'scientific_runtime_untouched':True})
 put('reports/preparation-boundary-adoption.json',{'aggregation_id':'framework-v12-primary-boundary-adoption','kind':'CPU','charged_seconds':time.monotonic()-started,'science_credit':0})
 print('USER_BOUNDARIES_ADOPTED_NO_JOBS_STARTED')
if __name__=='__main__':main()
