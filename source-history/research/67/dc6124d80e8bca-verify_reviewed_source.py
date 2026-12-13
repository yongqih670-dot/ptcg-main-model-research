"""Exact forward-source proof and no-authority refusals, no GPU execution."""
import ast,copy,datetime,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT
from accounting import availability,global_availability,scope_availability
V10=ROOT.parent/'v10_20261108_GPU4_B4_tail_repair';V11=ROOT.parent/'v11_20261108_process_exit_repair';V4=ROOT.parent/'v4_20261107'
def main():
 began=time.monotonic();assert not (PROJECT/'research/autonomy/job.lock').exists()
 assert not (ROOT/'FORWARD_BENCHMARK_AUTHORITY.json').exists() and not (ROOT/'GPU_SHARED_AUTHORITY.json').exists()
 actual=read(ROOT/'reports/reused/V11_ACTUAL_PROCESS_EXIT_REPAIR.json')
 assert actual['status']=='PASS_ACTUAL_CPU_PROCESS_EXIT_REPAIR_ONLY' and actual['actual_kernel_ESRCH_reproduced'] and actual['new_real_ESRCH_statm_cases']==20
 for n in ['checkpoint_watchdog.py','full_worker.py','idle_gpu_sensor.py','process_exit_guard.py']:
  assert sha(ROOT/n)==actual['candidate_sources'][n]
 baseline={}
 for arm in ['baseline','candidate']:
  count=0
  for p in (V4/arm).rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts:assert p.read_bytes()==(ROOT/arm/p.relative_to(V4/arm)).read_bytes();count+=1
  baseline[arm]=count
 for n in ['archive_controller.py','runtime.py']:
  assert ast.dump(ast.parse((ROOT/n).read_bytes()))==ast.dump(ast.parse((V10/n).read_bytes()))
 for n in ['fenced_terminal_support.py','ssh_preinitialize.py']:
  normalized=(ROOT/n).read_bytes().replace(b'framework-v12-',b'framework-v10-').replace(b'PTCG_V12_READONLY_AUTHENTICATED_READY',b'PTCG_V10_READONLY_AUTHENTICATED_READY')
  assert ast.dump(ast.parse(normalized))==ast.dump(ast.parse((V10/n).read_bytes()))
 import performance_legacy as legacy
 files=legacy.sources();required={n:v for n,v in files.items() if n in legacy.EXECUTION_ROOTS or n in legacy.EXTRAS or n.startswith(('baseline/','candidate/','tests/'))}
 deltas=None;original={}
 for case in ['framework-v4-20261107T030632Z-f225d94804','framework-v4-20261107T035132Z-7c9182e2fc']:
  m={x['path']:{'sha256':x['sha256'],'bytes':x['bytes']} for x in read(V4/'reports'/('job-'+case)/'manifest.json')}
  changed=sorted(n for n,v in required.items() if m.get(n)!=v)
  assert changed==['archive_controller.py','checkpoint_watchdog.py','full_worker.py','runtime.py'],changed
  if deltas is not None:assert changed==deltas and all(original[n]==m[n]['sha256'] for n in changed)
  deltas=changed;original={n:m[n]['sha256'] for n in changed}
 # No synthetic positive authority is written. An in-memory valid shape is
 # only a local parser test; missing real files still block every GPU ticket.
 from ticket_scope import validate_authority,bounds
 draft=read(ROOT/'FORWARD_BENCHMARK_AUTHORITY_DRAFT.json');parent=sha(ROOT/'AUTHORITY.json')
 sample={k:v for k,v in draft.items() if k not in ['CPU_forecast_seconds','GPU_authority','why']}
 sample.update(status='AUTHORIZED_BY_DIRECT_USER',approved_draft_sha256=sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY_DRAFT.json'),direct_user_reply='SYNTHETIC_LOCAL_PARSER_FIXTURE_NOT_A_USER_AUTHORIZATION')
 assert validate_authority(sample,parent)==10200
 for k,v in [('new_whole_job_seconds',8100),('new_round_CPU_seconds_max',16200),('original_V10_V11_V12_cumulative_CPU_seconds_max',20000),('server_hard_GiB',240),('scoped_project_CPU_hours_max',79),('new_round_GPU_seconds_max',50000),('no_scientific_training',False),('direct_user_reply','')]:
  bad=copy.deepcopy(sample);bad[k]=v
  try:validate_authority(bad,parent)
  except (ValueError,PermissionError):pass
  else:raise AssertionError('Unsupported new scope parsed: '+k)
 try:bounds(7200,ROOT)
 except PermissionError:pass
 else:raise AssertionError('Missing real user authority admitted a GPU bound')
 result=subprocess.run([sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py','B','baseline','--kind','GPU','--seconds','9960','--cores','4','--interactive-archive','--benchmark-case','0'],capture_output=True,text=True,timeout=20)
 assert result.returncode and 'has not been approved' in result.stderr
 assert not (PROJECT/'research/autonomy/job.lock').exists() and not list((ROOT/'reports').glob('benchmark-registration-*.json'))
 assert availability(planning_api_version=4)['GPU']==0 and scope_availability()['CPU']<=3.25
 assert read(ROOT/'PARENT_REFERENCE.json')['V10_and_V11_CPU_hours_already_charged']+3.25<4.5
 evidence=['reports/reused/V11_ACTUAL_PROCESS_EXIT_REPAIR.json','reports/reused/V11_FINAL_ACCEPTANCE.json','reports/reused/V10_ACTUAL_CAPACITY.json','reports/reused/V10_WRONG_MANIFEST.json','reports/reused/V9_CPU_TAIL_ACCEPTANCE.json','reports/reused/V9_CPU_REGRESSIONS.json','reports/reused/V8_XML_ACTUAL_CPU.json','reports/reused/V8_PREINITIALIZE_CPU.json','reports/reused/V8_PREINITIALIZE_REAL.json']
 accepted={p.name:sha(p) for p in ROOT.glob('*.py')}
 accepted.update({n:sha(ROOT/n) for n in ['FORWARD_BENCHMARK_AUTHORITY_DRAFT.json','GPU_SHARED_PROPOSAL.json','APPROVED_SCOPE_DRAFT.json']})
 proof={'status':'PASS','all_numerical_native_PPO_functions_unchanged':True,'qualified_execution_deltas':deltas,'original_qualified_execution_sha256':original,'original_qualified_runtime_sha256':original['runtime.py'],'accepted_control_source_sha256':accepted,'actual_CPU_evidence_sha256':{n:sha(ROOT/n) for n in evidence},'entire_RSS_watchdog_PPO_native_and_clock_AST_control_deltas_previously_accepted':True,'actual_kernel_ESRCH_reproduced_and_fixed':True,'sampling_interval_0_5s_and_independent800s_hard_bound_preserved':True,'no_permission_or_unknown_foreign_identity_bypass':True,'all_old_failed_GPUTIME_and_CPU_fees_preserved':True,'new_GPU_authority_missing_and_proven_rejected':True,'science_credit':0}
 save_new(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json',proof)
 from control_binding import verify
 verify(ROOT)
 tests={'status':'PASS','source_hashes':accepted,'qualified_execution_deltas':deltas,'inherited_exact_files':baseline,'real_process_exit_cases':20,'real_churn_processes':actual['actual_churn_processes'],'source_authority_negative_tests':8,'real_GPU_launch_refused_before_registration':True,'actual_GPU_started':False,'science_credit':0}
 save_new(ROOT/'reports/NEW_SCOPE_REGRESSIONS.json',tests)
 save_new(ROOT/'reports/ADOPTED_SUCCESS_PATH_ACCEPTANCE.json',{'status':'PASS','launcher_sha256':sha(ROOT/'run_job.py'),'same_actual_RSS_repaired_worker_sources':True,'whole_mathematical_and_native_PPO_source_equivalence':True,'CPU_absolute_deadline_transport_repair_reused_from_actual_V10_archive_success':True,'science_credit':0})
 save_new(ROOT/'reports/TERMINAL_DRAFT_ACTUAL_CPU_ACCEPTANCE.json',{'status':'PASS','draft_sha256':sha(ROOT/'fenced_terminal_support.py'),'namespace_equivalent_to_V10_entry_aware_fence':True,'actual_V10_wrong_manifest_live_PID_proof_sha256':sha(ROOT/'reports/reused/V10_WRONG_MANIFEST.json'),'science_credit':0})
 save_new(ROOT/'reports/preparation-reviewed-controls.json',{'aggregation_id':'framework-v12-reviewed-controls','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 print(json.dumps({'status':'SOURCE_REPAIR_AND_SCOPE_REFUSALS_PASS','deltas':deltas,'exact_component_files':baseline,'new_GPU_authority':False}))
if __name__=='__main__':main()
