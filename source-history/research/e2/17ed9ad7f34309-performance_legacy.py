"""Immutable eight-case freeze, exact source checks and descriptive gates."""
import argparse,ast,datetime,hashlib,json,math,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ORDER=[{'arm':arm,'variant':variant,'case':i+1} for arm in ('A','B') for i,variant in enumerate(('baseline','candidate','candidate','baseline'))]
EXTRAS=['INPUT_SOURCES.json','NATIVE_INPUTS.json','AUTHORITY.json','baseline/ptcg_lab/public_cg/metadata.json','candidate/ptcg_lab/public_cg/metadata.json']
EXECUTION_ROOTS={'full_worker.py','checkpoint_watchdog.py','runtime.py','real_inputs.py','native_replay.py','full_parity.py','cold_points.py','closeout_bundle.py','instrumentation.py','archive_session.py','archive_alignment.py','archive_controller.py','archive_index.py','delta_receiver.py','linux_checks_worker.py'}
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def read_job_report(folder):
 for name in ('stdout.json','terminal-report.json'):
  path=Path(folder)/name
  if not path.exists():continue
  try:value=read(path)
  except (ValueError,UnicodeDecodeError):continue
  if isinstance(value,dict) and 'ticket' in value and 'terminal' in value:return value
 raise ValueError('No original or explicitly reconciled terminal report')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save_new(path,value):
 with Path(path).open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,ensure_ascii=False)
def sources():
 files=[p for p in ROOT.rglob('*.py') if not any(x in p.relative_to(ROOT).parts for x in ('reports','__pycache__'))]
 files.extend(ROOT/name for name in EXTRAS)
 from ticket_scope import AUTHORITY_FILE
 if (ROOT/AUTHORITY_FILE).exists():files.append(ROOT/AUTHORITY_FILE)
 for name in ('GPU_SHARED_PROPOSAL.json','GPU_SHARED_AUTHORITY.json'):
  if (ROOT/name).exists():files.append(ROOT/name)
 return {p.relative_to(ROOT).as_posix():{'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(files)}

def a_native_fixture_AST(source):
 class AOnly(ast.NodeTransformer):
  def visit_If(self,node):
   self.generic_visit(node);test=node.test
   if isinstance(test,ast.Compare) and isinstance(test.left,ast.Name) and test.left.id=='arm' and len(test.ops)==1 and isinstance(test.ops[0],ast.Eq) and len(test.comparators)==1 and isinstance(test.comparators[0],ast.Constant) and test.comparators[0].value=='B':return node.orelse
   return node
 return ast.dump(AOnly().visit(ast.parse(source)),include_attributes=False)

def a_native_fixture_delta(folder,old,new):
 certificate_path=ROOT/'reports/B-native-fixture-repair/ACCEPTANCE.json';certificate=read(certificate_path)
 before=ROOT/'reports/B-native-fixture-repair/native_replay.before.py';after=ROOT/'native_replay.py'
 if old['sha256']!=sha(before) or new['sha256']!=sha(after) or certificate['old_source_sha256']!=sha(before) or certificate['new_source_sha256']!=sha(after):raise ValueError('B-only fixture delta source binding differs')
 normalized=[a_native_fixture_AST(path.read_bytes()) for path in (before,after)]
 if normalized[0]!=normalized[1] or hashlib.sha256(normalized[0].encode()).hexdigest()!=certificate['A_specialized_AST_sha256']:raise ValueError('Unchanged A execution branch not structurally exact')
 original=read(Path(folder)/'stdout.json')
 if original['summary']['arm']!='A' or original['summary']['variant']!='candidate':raise ValueError('Only unaffected A candidate qualification may reuse this delta')
 cpu_folder=ROOT/'reports'/('job-'+certificate['actual_CPU_case']);cpu=read(cpu_folder/'stdout.json');s=cpu.get('summary',{})
 if sha(cpu_folder/'stdout.json')!=certificate['actual_CPU_report_sha256'] or cpu['returncode']!=0 or cpu['terminal']['MainPID']!='0' or s.get('status')!='PASS' or s.get('arm')!='B' or s.get('original_full_input_decisions')!=8335 or s.get('original_complete_BO3')!=44 or s.get('positive_optimizer_steps')!=0 or s.get('science_credit')!=0 or s.get('native_replay_source_sha256')!=new['sha256']:raise ValueError('Actual zero-update full B native difference acceptance absent')
 if cpu['ticket']['kind']!='CPU' or cpu['ticket']['CPU_affinity']!=[0,1,2,3] or s['environment']['torch_threads']!=2 or s['environment']['torch_interop_threads']!=1:raise ValueError('Actual CPU difference changed the frozen native thread environment')
 native=s['native']
 if not native['all_actions_features_trajectories_sampler_RNG_exact'] or len(native['BO3'])!=2 or not all(x['complete_BO3'] for x in native['BO3']) or not native['full_model_synthetic_overflow']['one_global_STOP']:raise ValueError('Actual complete native/recurrent overflow acceptance incomplete')
 return {'certificate_sha256':sha(certificate_path),'old_native_replay_sha256':old['sha256'],'new_native_replay_sha256':new['sha256'],'A_specialized_AST_sha256':certificate['A_specialized_AST_sha256'],'actual_zero_update_B_CPU_case':certificate['actual_CPU_case'],'scope':'Only explicitly arm==B synthetic overflow branches changed; A AST exactly identical after removing those unreachable branches. All other execution/input bytes exact.'}

def qualification_binding(folder):
 actual=sources();manifest={row['path']:{'bytes':row['bytes'],'sha256':row['sha256']} for row in read(Path(folder)/'manifest.json')}
 required={name:value for name,value in actual.items() if name in EXECUTION_ROOTS or name in EXTRAS or name.startswith(('baseline/','candidate/','tests/'))}
 changed=[name for name,value in required.items() if manifest.get(name)!=value];delta=None
 if changed==['native_replay.py']:delta=a_native_fixture_delta(folder,manifest['native_replay.py'],required['native_replay.py'])
 elif changed==['runtime.py']:
  from control_binding import verify
  proof=verify(ROOT)
  if manifest['runtime.py']['sha256']!=proof['original_qualified_runtime_sha256'] or required['runtime.py']['sha256']!=proof['accepted_control_source_sha256']['runtime.py']:raise ValueError('Only exact CPU-accepted resource guard delta may reuse numerical qualification')
  delta={'control_only_resource_guard_delta':True,'certificate_sha256':sha(ROOT/proof.get('certificate_file','reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json')),'all_numerical_native_PPO_functions_unchanged':True,'all_original_numerical_recovery_gates_retained':True}
 elif changed:raise ValueError('Qualified execution/input bytes drifted; complete a new qualification before freeze')
 return {'exact_execution_and_input_files':len(required)-len(changed),'manifest_sha256':sha(Path(folder)/'manifest.json'),'A_unaffected_branch_delta':None if changed==['runtime.py'] else delta,'control_only_source_delta':delta if changed==['runtime.py'] else None,'new_shared_monitor_executes_in_bounded_worker':changed==['runtime.py'],'observation_and_reporting_helpers_do_not_execute_in_the_qualified_worker':changed!=['runtime.py']}
def validate_complete(report,arm,variant):
 s=report.get('summary',{})
 if report.get('returncode')!=0 or report.get('terminal',{}).get('MainPID')!='0' or s.get('status')!='PASS':raise ValueError('Complete terminal PASS required')
 if s.get('arm')!=arm or s.get('variant')!=variant or s.get('science_credit')!=0:raise ValueError('Arm/variant/science role differs')
 expected={'A':6957,'B':8335}[arm]
 if s.get('input_decisions')!=expected or s.get('input_complete_BO3')!={'A':38,'B':44}[arm] or s.get('positive_optimizer_steps',0)<2:raise ValueError('Original full workload/positive partial points missing')
 parity=s['full_parity']
 if parity.get('real_decisions')!=expected or parity.get('complete') is not True or any(parity[k]>1e-4 for k in ('all_action_probability_max_abs','selected_logp_max_abs','value_max_abs')):raise ValueError('Frozen full parity failed')
 cold=s['two_fresh_process_cold_points']
 if len(cold)!=2 or len({p['fresh_process_pid'] for p in cold})!=2 or any(p['status']!='PASS' or p['full_state_exact'] is not True or p['all_RNG_exact'] is not True or p['next_step_max_error']>5e-6 for p in cold):raise ValueError('Independent two-point cold proof missing')
 if len(s['warm_repeats'])!=2 or any(p['maximum_error']>5e-6 for p in s['warm_repeats']):raise ValueError('Uninterrupted next-step repeat failed')
 if any(gap>800 for gap in s['completed_full_ACK_gaps_seconds']):raise ValueError('Reliable completed-ACK gap failed')
 if not s['extra_evidence_full_ACK']['complete'] or not s['native_replay']['all_actions_features_trajectories_sampler_RNG_exact']:raise ValueError('Actual complete native/retention/ACK proof missing')
 if not s['native_replay']['full_model_synthetic_overflow']['one_global_STOP']:raise ValueError('Full-size overflow fixture missing')
 if s.get('production_training_started') is not False or s.get('all_original_data_retained') is not True:raise ValueError('Original science boundary or retention differs')
 return s
def check_sources(protocol):
 if protocol.get('status')!='FROZEN_BEFORE_MEASUREMENT' or protocol.get('order')!=ORDER:raise ValueError('Exact premeasurement protocol required')
 actual=sources()
 if actual!=protocol['source_files']:raise ValueError('Frozen implementation/input drift; do not run another measurement')
def gate_metrics(rows):
 groups={(a,v):[r for r in rows if r['arm']==a and r['variant']==v] for a in ('A','B') for v in ('baseline','candidate')}
 if any(len(v)!=2 for v in groups.values()):raise ValueError('Exactly8 frozen descriptive cases required')
 med=lambda a,v,k:statistics.median(r[k] for r in groups[a,v])
 values={a:{v:{k:med(a,v,k) for k in ('end_to_end_seconds','RSS_bytes','cold_seconds','retained_bytes')} for v in ('baseline','candidate')} for a in ('A','B')}
 a,b=values['A'],values['B']
 gates={'B_end_to_end_15pct':b['candidate']['end_to_end_seconds']<=b['baseline']['end_to_end_seconds']*.85,
        'A_regression_5pct':a['candidate']['end_to_end_seconds']<=a['baseline']['end_to_end_seconds']*1.05}
 for arm in ('A','B'):
  base,candidate=values[arm]['baseline'],values[arm]['candidate']
  gates[arm+'_RSS']=candidate['RSS_bytes']<=base['RSS_bytes']*1.10+128*2**20
  gates[arm+'_cold']=candidate['cold_seconds']<=base['cold_seconds']*1.10+5
  gates[arm+'_retention']=candidate['retained_bytes']<=base['retained_bytes']*1.05+2**20
 return {'passed':all(gates.values()),'gates':gates,'medians':values,'B_reduction':1-b['candidate']['end_to_end_seconds']/b['baseline']['end_to_end_seconds'],
         'A_regression':a['candidate']['end_to_end_seconds']/a['baseline']['end_to_end_seconds']-1,'no_significance_claim_or_extra_samples':True}
def freeze(a_case,b_case):
 if (ROOT/'PERFORMANCE_PROTOCOL.json').exists():raise ValueError('Never overwrite a frozen protocol')
 project=ROOT.parents[4];policy=read(project/'research/autonomy/policy.json');default_policy_seconds=int(policy['execution']['job_wall_hours_max']*3600)
 from ticket_scope import bounds
 ticket_bounds=bounds(default_policy_seconds,ROOT);benchmark_ceiling=ticket_bounds['runtime_seconds']
 archive_proof=read(ROOT/'reports/FULL_CASE_ARCHIVE_ACCEPTANCE.json')
 archive_folder=ROOT/'reports'/('job-'+archive_proof['archive_case']);archive_job=read_job_report(archive_folder);archive_summary=archive_job.get('summary',{})
 if archive_proof.get('status')!='PASS' or archive_proof.get('catalog_required_original_paths_verified') is not True or archive_proof.get('all_catalog_entries_fresh_server_hash_verified') is not True or sha(archive_folder/'stdout.json')!=archive_proof['report_sha256'] or archive_job['returncode']!=0 or archive_job['terminal']['MainPID']!='0' or archive_summary.get('status')!='PASS' or archive_summary.get('archived_source_case')!='framework-v4-20261106T205135Z-615d0cac82' or archive_summary.get('all_original_bytes',0)<2*2**30 or not archive_summary.get('actual_full_ACK',{}).get('complete') or not archive_summary.get('source_retained'):raise ValueError('Actual full-size failed B original-case archive acceptance required before freeze')
 inputs=read(ROOT/'INPUT_SOURCES.json');qualified={};forecast={};frozen_environment=None;initial_caches={}
 for arm,case in [('A',a_case),('B',b_case)]:
  folder=ROOT/'reports'/('job-'+case);report=read(folder/'stdout.json');s=validate_complete(report,arm,'candidate');receipt=read(folder/'receipt.json')
  if s.get('qualification_only') is not True:raise ValueError('Measured qualification reference required')
  archive_receipt=read(folder/'archive-receipt.json')
  if archive_receipt.get('initial_cache_policy')!='FROZEN_ORIGINAL_INPUT_GRAPHS_ONLY_NO_PRIOR_OUTPUTS':raise ValueError('Qualification must exclude all prior generated outputs from initial cache')
  initial_caches[arm]={'policy':archive_receipt['initial_cache_policy'],'hashes':archive_receipt['initial_cache_hashes'],'qualification_archive_receipt_sha256':sha(folder/'archive-receipt.json')}
  if report['ticket']['GPU_index']!=6 or report['ticket']['CPU_affinity']!=[0,1,2,3]:raise ValueError('Fixed GPU6/4CPU qualification required')
  if frozen_environment is None:frozen_environment=s['environment']
  elif frozen_environment!=s['environment']:raise ValueError('A/B qualification software/hardware differs')
  # Baseline also performs its original extra fresh-source graph scan, source
  # write and independent canonical outbox hash. Their exact byte cost is
  # bounded at the unchanged4MiB/s envelope; add30pct to measured total.
  graph={ref['path']:ref for point in inputs[arm]['index']['points'] for ref in [point['model']['object'],point['tail'],*point['references'],*([point['manifest']] if 'manifest' in point else [])]}
  graph_bytes=sum(ref['bytes'] for ref in graph.values());promoted=s['immutable_object_writer_stats'].get('promotion_bytes_avoided',0)
  estimate=math.ceil(1.3*(receipt['charged_seconds']+(graph_bytes+2*promoted)/(4*2**20)))
  if estimate>benchmark_ceiling:raise ValueError('Measured+30pct plus240s startup/terminal reserve cannot fit original whole-job policy; no freeze')
  qualified[arm]={'case':case,'report_sha256':sha(folder/'stdout.json'),'receipt_sha256':sha(folder/'receipt.json'),'retained_bytes':s['retained_logical_bytes'],'source_binding':qualification_binding(folder),
                  'expected_actual_batch_sizes':s['actual_batch_sizes'],'expected_positive_optimizer_steps':s['positive_optimizer_steps'],'expected_successful_first_epoch_unique':s['successful_first_epoch_unique']}
  # Byte savings can exceed30pct: a shorter candidate run must not shorten
  # the baseline ticket. Every new case gets the SAME existing whole-job
  # ceiling, fixed prospectively before measurement; actual fees stay actual.
  forecast[arm]={'bounded_case_seconds':benchmark_ceiling,'end_to_end_upper_seconds':benchmark_ceiling+240,'measured_plus30pct_estimate_seconds':estimate,'measured_candidate_seconds':receipt['charged_seconds'],'baseline_extra_graph_bytes':graph_bytes,'baseline_extra_promotion_bytes':2*promoted,'factor':1.3,'ticket_basis':'Same original policy or exact direct-user forward exception for both variants, including240s startup/terminal reserve; never extended after launch.'}
 protocol={'schema':1,'status':'FROZEN_BEFORE_MEASUREMENT','frozen_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'order':ORDER,'science_credit':0,
           'source_files':sources(),'qualification':qualified,'full_size_original_case_archive_acceptance':archive_proof,'initial_archive_cache_by_arm':initial_caches,'environment':frozen_environment,'cost_forecast':forecast,'forecast8_GPU_seconds':sum(4*x['end_to_end_upper_seconds'] for x in forecast.values()),
           'new_ticket_policy':{'source':'research/autonomy/policy.json execution.job_wall_hours_max with exact direct-user exception only if present','policy_sha256':sha(project/'research/autonomy/policy.json'),'original_default_whole_job_seconds':default_policy_seconds,'effective_whole_job_seconds':ticket_bounds['whole_seconds'],'scope_exception':ticket_bounds['authority'],'new_benchmark_runtime_ceiling_seconds':benchmark_ceiling,'startup_and_terminal_reserve_seconds':240,'maximum_admission_seconds':210,'minimum_terminal_margin_seconds':30,'qualification_5400s_tickets_unchanged':True,'original_bound_receipt_sha256':sha(ROOT/'NEW_BENCHMARK_TICKET_BOUNDS_240.json'),'bound_receipt_sha256':sha(ROOT/ticket_bounds['authority']['path']) if ticket_bounds['authority'] else sha(ROOT/'NEW_BENCHMARK_TICKET_BOUNDS_240.json')},
           'forecast_server_new_retained_bytes':math.ceil(1.3*sum(4*x['retained_bytes'] for x in qualified.values())),
           'primary_metric':'Complete local wrapper admission/preparation + fixed public native transcript replay + original full PPO + all reliable full-hash ACKs + both independent cold points + original-byte retention.',
           'native_scope':'Actual native engine A/B qualified separately; same frozen public native transcripts replayed in every timed case. Native has no exposed seed; no paired fresh-native-seed claim.',
           'gates':{'B_reduction_min':.15,'A_regression_max':.05,'RSS':'base*1.10+128MiB','cold':'base*1.10+5s','retention':'base*1.05+1MiB','parity':1e-4,'CUDA_next_step':5e-6,'full_final_state_difference':5e-6,'reliable_gap':800,'minimum_reserve':240,'identical_actual_batch_schedule_and_successful_unique_coverage':True},
           'rules':['One GPU6 and4CPU serial, Torch2 threads, FP32/noAMP, no shared-environment changes.','All8 cases and failures retained. Failed/conflicted cases invalidate this protocol; no replacement samples.','No engineering checkpoint becomes a scientific parent.','Only original controller may integrate the released forward capsule after every gate passes.']}
 from accounting import availability
 remaining=availability(planning_api_version=4)
 if remaining['GPU']*3600<protocol['forecast8_GPU_seconds'] or remaining['CPU']<1:raise ValueError('Ordinary compute plus final closure reserve insufficient')
 protocol['ordinary_budget_hours_before_freeze']=remaining;protocol['final_reserves_preserved']={'GPU_hours':8,'CPU_hours':12,'research_raw':6}
 for arm in ('A','B'):
  case=qualified[arm]['case'];folder=ROOT/'reports'/('job-'+case);job=read(folder/'stdout.json');admission=read(folder/'local-capacity-admission.json');new=qualified[arm]['retained_bytes']+protocol['forecast_server_new_retained_bytes']+128*2**20
  if sum(job['ticket']['initial_capacity_bytes'].values())+new>240*2**30 or job['ticket']['physical_free_bytes']-new<20*2**30 or admission['actual_logical_bytes']+new>240*2**30 or admission['actual_free_bytes']-new<20*2**30:raise ValueError('Conservative frozen8 local/server retention forecast exceeds capacity/free reserve')
 save_new(ROOT/'PERFORMANCE_PROTOCOL.json',protocol);return protocol
def registrations():return sorted((ROOT/'reports').glob('benchmark-registration-*.json'))
def check_actual_environment(summary,protocol):
 if summary['environment']!=protocol['environment']:raise ValueError('Actual environment drift; every frozen case including the last must match')

def admit_case(index,arm,variant,folder):
 protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol)
 if not 0<=index<8 or protocol['order'][index]['arm']!=arm or protocol['order'][index]['variant']!=variant:raise ValueError('Frozen case identity/order differs')
 previous=registrations()
 if len(previous)!=index:raise ValueError('No repeated/skipped frozen logical case allowed')
 for path in previous:
  registration=read(path);result=ROOT/'reports'/('job-'+registration['run_case'])/'stdout.json'
  if not result.exists():raise ValueError('Prior case not terminal')
  complete=validate_complete(read(result),registration['arm'],registration['variant'])
  check_actual_environment(complete,protocol)
 request={'index':index,'arm':arm,'variant':variant,'run_case':folder.name.removeprefix('job-'),'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'registered_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 save_new(ROOT/'reports'/f'benchmark-registration-{index:02d}.json',request)
 return protocol
def report():
 protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol);rows=[]
 if len(registrations())!=8:raise ValueError('Eight immutable registrations required')
 for path in registrations():
  reg=read(path);folder=ROOT/'reports'/('job-'+reg['run_case']);raw=read(folder/'stdout.json');s=validate_complete(raw,reg['arm'],reg['variant']);receipt=read(folder/'receipt.json')
  check_actual_environment(s,protocol)
  watchdog=raw['watchdog']
  archive_receipt=read(folder/'archive-receipt.json');expected_cache=protocol['initial_archive_cache_by_arm'][reg['arm']]
  if archive_receipt.get('initial_cache_policy')!=expected_cache['policy'] or archive_receipt.get('initial_cache_hashes')!=expected_cache['hashes']:raise ValueError('Identical frozen initial archive cache required in every repetition')
  if watchdog['child_returncode']!=0 or watchdog['RSS_samples']<1:raise ValueError('Actual independent process RSS sampling missing')
  rows.append({'arm':reg['arm'],'variant':reg['variant'],'logical_index':reg['index'],'run_case':reg['run_case'],'end_to_end_seconds':receipt['charged_seconds'],
               'RSS_bytes':watchdog['peak_owned_process_RSS_bytes']+raw['local_controller_process_RSS_upper_bound_bytes'],'cold_seconds':sum(p['wall_seconds'] for p in s['two_fresh_process_cold_points']),
               'retained_bytes':s['retained_logical_bytes'],'report_sha256':sha(folder/'stdout.json'),'receipt_sha256':sha(folder/'receipt.json')})
 metrics=gate_metrics(rows)
 metrics['gates']['identical_frozen_initial_archive_cache']=True
 from final_state_check import compare
 correctness=compare(protocol,rows)
 metrics['gates'].update(correctness['gates']);metrics['passed']=all(metrics['gates'].values())
 result={'status':'PERFORMANCE_PASS' if metrics['passed'] else 'PERFORMANCE_FAIL','rows':rows,**metrics,'complete_state_and_workload_comparison':correctness,'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'science_credit':0}
 save_new(ROOT/'reports/FINAL_PERFORMANCE.json',result);return result
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('action',choices=['freeze','report']);parser.add_argument('--A');parser.add_argument('--B');args=parser.parse_args()
 print(json.dumps(freeze(args.A,args.B) if args.action=='freeze' else report()))
