"""Historical A eligibility only; never revives the invalid V4 eight-case run.

The user must explicitly approve a NEW protocol before these four observations
can be reused with four new B cases. This report is not formal qualification.
"""
import ast,datetime,hashlib,json,statistics,sys,time
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,check_sources,validate_complete,check_actual_environment

def normalized_launcher(path):
 tree=ast.parse(path.read_text(encoding='utf-8'))
 main=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='main')
 guards=[];clocks=[];timeouts=[];cleanups=[]
 for node in ast.walk(main):
  if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='start' for t in node.targets):clocks.append(node.lineno)
  if isinstance(node,ast.If) and 'psutil.virtual_memory().available' in ast.unparse(node.test):guards.append(node)
  if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='timeout' for t in node.targets):timeouts.append(node)
  if isinstance(node,ast.If) and ast.unparse(node.test)=='launched and (not terminal)':cleanups.append(node)
 assert len(guards)==len(clocks)==len(timeouts)==1 and guards[0].lineno<clocks[0]
 assert len(cleanups) in (0,1)
 if cleanups:
  assert 'finish_failed_exchange(packet, out)' in ast.unparse(cleanups[0])
  assert 'if a.benchmark_case is not None else 8' in ast.unparse(guards[0])
  assert ast.unparse(timeouts[0].value)=="max(1, packet['end_to_end_deadline_unix'] - time.time() - 30) if protocol is not None else a.seconds + 90"
 else:
  assert ast.unparse(timeouts[0].value)=="max(1, packet['end_to_end_deadline_unix'] - time.time()) if protocol is not None else a.seconds + 90"
 class Normalize(ast.NodeTransformer):
  def visit_If(self,node):
   if node is guards[0] or node in cleanups:return None
   return self.generic_visit(node)
  def visit_Assign(self,node):
   if node is timeouts[0]:node.value=ast.Constant(value='ONLY_BOUNDED_TIMEOUT_30SECOND_RESERVE_DIFFERS')
   return self.generic_visit(node)
 tree=Normalize().visit(tree)
 return ast.dump(tree,include_attributes=False),{'admission_guard_before_timed_start':True,'new_failed_terminal_branch_only':bool(cleanups),'timeout_reserve_delta_seconds':30 if cleanups else 0}

def main():
 if (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('Full-state CPU audit must run after the serial source queue is terminal')
 if psutil.virtual_memory().available<8*2**30:raise MemoryError('Original local8GiB reserve')
 began=time.monotonic();protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol)
 invalid=read(ROOT/'reports/FROZEN_PROTOCOL_INVALIDATION.json');assert invalid['failed_index']==4 and invalid['unissued_indices']==[5,6,7]
 old,old_meta=normalized_launcher(ROOT/'run_job.py');new,new_meta=normalized_launcher(ROOT/'reports/next-revision-draft/run_job.py')
 if old!=new:raise ValueError('Successful timed launcher execution has additional unproved changes')
 # The only changed timeout feeds the receive deadline. Old A completions
 # must finish far before either bound; no polling branch is changed.
 receiver=ast.parse((ROOT/'archive_controller.py').read_text(encoding='utf-8'))
 exchange=next(x for x in receiver.body if isinstance(x,ast.FunctionDef) and x.name=='exchange')
 loads=[x for x in ast.walk(exchange) if isinstance(x,ast.Name) and x.id=='timeout' and isinstance(x.ctx,ast.Load)]
 assert len(loads)==1
 rows=[]
 for registration in sorted((ROOT/'reports').glob('benchmark-registration-*.json')):
  reg=read(registration)
  if reg['arm']!='A':continue
  folder=ROOT/'reports'/('job-'+reg['run_case']);raw=read(folder/'stdout.json');s=validate_complete(raw,'A',reg['variant']);fee=read(folder/'receipt.json')
  check_actual_environment(s,protocol)
  assert raw['terminal']['MainPID']=='0' and fee['terminal_proven'] is True
  assert fee['charged_seconds']+60<8100-30
  cache=read(folder/'archive-receipt.json');expected=protocol['initial_archive_cache_by_arm']['A']
  assert cache['initial_cache_policy']==expected['policy'] and cache['initial_cache_hashes']==expected['hashes']
  rows.append({'arm':'A','variant':reg['variant'],'logical_index':reg['index'],'run_case':reg['run_case'],
               'end_to_end_seconds':fee['charged_seconds'],'RSS_bytes':raw['watchdog']['peak_owned_process_RSS_bytes']+raw['local_controller_process_RSS_upper_bound_bytes'],
               'cold_seconds':sum(x['wall_seconds'] for x in s['two_fresh_process_cold_points']),'retained_bytes':s['retained_logical_bytes'],
               'report_sha256':sha(folder/'stdout.json'),'receipt_sha256':sha(folder/'receipt.json')})
 assert [x['logical_index'] for x in rows]==[0,1,2,3]
 metrics={variant:{key:statistics.median(x[key] for x in rows if x['variant']==variant) for key in ['end_to_end_seconds','RSS_bytes','cold_seconds','retained_bytes']} for variant in ['baseline','candidate']}
 base=metrics['baseline'];candidate=metrics['candidate']
 gates={'A_regression_5pct':candidate['end_to_end_seconds']<=base['end_to_end_seconds']*1.05,
        'A_RSS':candidate['RSS_bytes']<=base['RSS_bytes']*1.10+128*2**20,
        'A_cold':candidate['cold_seconds']<=base['cold_seconds']*1.10+5,
        'A_retention':candidate['retained_bytes']<=base['retained_bytes']*1.05+2**20}
 # Reuse the ORIGINAL state comparison algorithm, specializing its arm loop
 # to A. No B rows are fabricated and every actual original ACK is rehashed.
 code=(ROOT/'final_state_check.py').read_text(encoding='utf-8');assert code.count("for arm in ('A','B'):")==1
 specialized=code.replace("for arm in ('A','B'):","for arm in ('A',):")
 namespace={'__name__':'_historical_A_only_audit'};exec(compile(specialized,str(ROOT/'final_state_check.py')+'[A-only]','exec'),namespace)
 comparison=namespace['compare'](protocol,rows);gates.update(comparison['gates'])
 result={'status':'HISTORICAL_A_ELIGIBLE_PENDING_EXPLICIT_NEW_PROTOCOL' if all(gates.values()) else 'HISTORICAL_A_REUSE_REJECTED',
         'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'passed':all(gates.values()),'old_eight_case_protocol_still_invalid':True,
         'old_B_failure_retained_and_not_used_as_a_timing_observation':True,'formal_activation_allowed':False,'new_B_cases_authorized':False,
         'explicit_new_protocol_authority_required':True,'all_four_original_A_cases_included_no_selection':True,
         'rows':rows,'gates':gates,'medians':metrics,'A_regression':candidate['end_to_end_seconds']/base['end_to_end_seconds']-1,
         'full_original_final_state_comparison':comparison,'original_comparison_source_sha256':sha(ROOT/'final_state_check.py'),
         'comparison_specialization':'Only original for-arm tuple changed A/B to A. All other original code exact.',
         'successful_launcher_AST_identical_after_exactly_three_proven_safety_changes':True,
         'old_launcher_normalization':old_meta,'new_launcher_normalization':new_meta,
         'proof_scope':'11GiB admission is before timed start; terminal support is unreachable in these proven PASS paths;30s earlier receive deadline is never reached by any old A case. Original GPU/native/model/PPO/receiver math and original input source bytes remain unchanged.',
         'passing_path_AST_sha256':hashlib.sha256(old.encode()).hexdigest(),
         'source_hashes':{'original_launcher':sha(ROOT/'run_job.py'),'unactivated_draft_launcher':sha(ROOT/'reports/next-revision-draft/run_job.py'),'unchanged_receiver':sha(ROOT/'archive_controller.py'),'accepted_cleanup_helper':sha(ROOT/'reports/next-revision-draft/fenced_terminal_support.py')},
         'execution_and_input_source_set_still_bound_to_original_protocol':True,'frozen_protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),
         'period_difference_must_be_disclosed_in_any_new_protocol':True,'actual_wall_seconds':time.monotonic()-began,'science_credit':0}
 save_new(ROOT/'reports/HISTORICAL_A_REUSE_ELIGIBILITY.json',result)
 print(json.dumps({k:v for k,v in result.items() if k in ['status','passed','A_regression','actual_wall_seconds','formal_activation_allowed','new_B_cases_authorized']}))
if __name__=='__main__':main()
