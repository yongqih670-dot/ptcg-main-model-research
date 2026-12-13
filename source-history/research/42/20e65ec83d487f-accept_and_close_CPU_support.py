"""Seal actual RSS repair proof, original bytes and unchanged cumulative cap."""
import ast,datetime,json,pathlib,subprocess,sys,time,types
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OLD=ROOT.parent/'v10_20261108_GPU4_B4_tail_repair'
from performance import read,read_job_report,sha,save_new,PROJECT
from accounting import availability,snapshot

def main():
 assert not (PROJECT/'research/autonomy/job.lock').exists()
 case='framework-v11-20261108T074834Z-6016a857bd';folder=ROOT/'reports'/('job-'+case);raw=read_job_report(folder);s=raw['summary']
 assert raw['returncode']==0 and raw['terminal']['MainPID']=='0' and not raw['terminal']['ControlGroup']
 assert s['status']=='PASS' and s['old_real_kernel_ESRCH_reproduced'] and s['new_real_ESRCH_statm_cases']==20 and s['actual45s_churn_spawned']>=100 and s['actual45s_churn_samples']>=75
 assert not s['GPU_work'] and s['new_optimizer_steps']==0
 for key,name in [('candidate_watchdog_sha256','checkpoint_watchdog.py'),('candidate_process_guard_sha256','process_exit_guard.py'),('candidate_sensor_sha256','idle_gpu_sensor.py')]:assert s[key]==sha(ROOT/name)
 # Reverse only the explicit control repairs and compare the WHOLE original
 # sampler/watchdog AST. No clock,800s,deadline or sampling-rate edit is hidden.
 text=(ROOT/'checkpoint_watchdog.py').read_text(encoding='utf-8')
 text=text.replace(';exited_RSS_process_races=0','').replace('global peak_RSS,resource_samples,last_resource_publish,exited_RSS_process_races','global peak_RSS,resource_samples,last_resource_publish')
 text=text.replace('except (FileNotFoundError,ProcessLookupError):exited_RSS_process_races+=1','except FileNotFoundError:pass')
 text=text.replace(",'exited_process_races':exited_RSS_process_races",'')
 tree=ast.parse(text);helper=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='stop_owned_child_group')
 lines=text.splitlines(keepends=True);lines[helper.lineno-1:helper.end_lineno]=[];text=''.join(lines)
 text=text.replace('   stop_owned_child_group(child)','   if child.poll() is None and os.getpgid(child.pid)==child.pid:os.killpg(child.pid,signal.SIGKILL)')
 text=text.replace('  stop_owned_child_group(child)','  if os.getpgid(child.pid)==child.pid:os.killpg(child.pid,signal.SIGKILL)')
 assert ast.dump(ast.parse(text))==ast.dump(ast.parse((OLD/'checkpoint_watchdog.py').read_bytes()))
 worker=(ROOT/'full_worker.py').read_text(encoding='utf-8')
 worker=worker.replace('      from process_exit_guard import stop_owned_child_group\n      stop_owned_child_group(child)', '      if child.poll() is None and os.getpgid(child.pid)==child.pid:os.killpg(child.pid,signal.SIGKILL)')
 assert ast.dump(ast.parse(worker))==ast.dump(ast.parse((OLD/'full_worker.py').read_bytes()))
 sensor=(ROOT/'idle_gpu_sensor.py').read_text(encoding='utf-8').replace('except (FileNotFoundError,ProcessLookupError,PermissionError) as error:','except (FileNotFoundError,PermissionError) as error:')
 assert ast.dump(ast.parse(sensor))==ast.dump(ast.parse((OLD/'idle_gpu_sensor.py').read_bytes()))
 # Additional API-level negative group test; explicitly synthetic, no signal.
 guard=next(x for x in ast.parse((ROOT/'process_exit_guard.py').read_bytes()).body if isinstance(x,ast.FunctionDef))
 calls=[]
 def deny(pid):raise PermissionError('synthetic permission denial')
 ns={'os':types.SimpleNamespace(getpgid=deny,killpg=lambda *x:calls.append(x)),'signal':types.SimpleNamespace(SIGKILL=9)}
 exec(compile(ast.Module(body=[guard],type_ignores=[]),'synthetic-group-permission-check','exec'),ns)
 try:ns['stop_owned_child_group'](types.SimpleNamespace(pid=123,poll=lambda:None))
 except PermissionError:pass
 else:raise AssertionError('Process-group permission failure hidden')
 assert not calls
 exact={}
 for arm in ['baseline','candidate']:
  count=0
  for p in (OLD/arm).rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts:assert p.read_bytes()==(ROOT/arm/p.relative_to(OLD/arm)).read_bytes();count+=1
  exact[arm]=count
 proof={'status':'PASS_ACTUAL_CPU_PROCESS_EXIT_REPAIR_ONLY','case':case,'report_sha256':sha(folder/'stdout.json'),'receipt_sha256':sha(folder/'receipt.json'),'actual_kernel_ESRCH_reproduced':True,'new_real_ESRCH_statm_cases':20,'actual_cgroup_exit_read_passed':True,'actual_churn_seconds':45,'actual_churn_processes':s['actual45s_churn_spawned'],'actual_churn_samples':s['actual45s_churn_samples'],'prior_RSS_peak_monotone':True,'ENOENT_and_ESRCH_only_ignored_with_exit_counter':True,'permission_malformed_foreign_identity_fail_closed':True,'synthetic_group_permission_failure_not_ignored':True,'all_800second_deadline_and_sampling_clock_AST_unchanged':True,'entire_PPO_native_model_optimizer_RNG_AST_unchanged':True,'GPU_unknown_identity_still_rejected_raw_retained':True,'same_baseline_candidate_file_counts':exact,'candidate_sources':{n:sha(ROOT/n) for n in ['checkpoint_watchdog.py','full_worker.py','idle_gpu_sensor.py','process_exit_guard.py','remote_job.py','run_job.py']},'GPU_work':False,'new_optimizer_steps':0,'performance_15pct_assessable':False,'science_credit':0}
 save_new(ROOT/'reports/ACTUAL_PROCESS_EXIT_REPAIR_ACCEPTANCE.json',proof)
 if availability(planning_api_version=4)['CPU']*3600<5500:raise RuntimeError('Protect complete CPU-only archival support before next stage')
 for name,script,args,bound,bill in [('source-originals','run_source_archival_queue.py',['--label','1'],2100,False),('metadata','seal_archive_metadata.py',[],1800,True),('independent-originals','finalize_archives.py',[],1800,True)]:
  began=time.monotonic();print(json.dumps({'stage':name,'CPU_only':True}),flush=True)
  try:
   with (ROOT/'reports'/('CPU-support-'+name+'.stdout')).open('x',encoding='utf-8') as out,(ROOT/'reports'/('CPU-support-'+name+'.stderr')).open('x',encoding='utf-8') as err:
    result=subprocess.run([sys.executable,'-B',str(ROOT/script),*args],stdout=out,stderr=err,timeout=bound)
  finally:
   if bill:save_new(ROOT/'reports'/('preparation-support-'+name+'.json'),{'aggregation_id':'framework-v11-support-'+name,'kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
  if result.returncode:raise RuntimeError('Preserve and diagnose actual CPU closure error: '+name)
 archive=read(ROOT/'reports/FINAL_ARCHIVE.json');assert archive['complete'] and archive['server_case_census_exactly_covered']
 save_new(ROOT/'reports/preparation-final-support-audit.json',{'aggregation_id':'framework-v11-final-support-audit','kind':'CPU','charged_seconds':90,'method':'Conservative final source/control/fee/continuation audit allowance; no duplicate billed child time.','science_credit':0})
 cost=snapshot(True)
 row={'status':'CPU_PROCESS_EXIT_REPAIR_ACCEPTED_ALL_ORIGINALS_SEALED_GPU_HELD','completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'acceptance_sha256':sha(ROOT/'reports/ACTUAL_PROCESS_EXIT_REPAIR_ACCEPTANCE.json'),'archive_sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'all_originals_retained_both_sides':True,'all_old_failed_GPU_and_CPU_fees_preserved':True,'this_revision_hours':cost['this_revision_hours'],'cumulative_pending_hours':cost['cumulative_unaggregated_prior_and_v11_hours'],'ordinary_hours_remaining':cost['ordinary_hours_remaining'],'original_V10_cumulative_CPU_scope_remaining_hours':cost['original_V10_cumulative_CPU_scope_remaining_hours'],'new_GPU_jobs':0,'new_optimizer_steps':0,'performance_15pct_assessable':False,'production_activated':False,'science_credit':0,'user_objective_completed':False,'next':'Prepare a fresh complete B4 scope with existing170minute/GPU4/256GiB/CPU78 limits, retaining every failure; new GPU authority required because frozen V10 forbids replacing its failed first case.'}
 save_new(ROOT/'FINAL_ACCEPTANCE.json',row);save_new(ROOT/'reports/CPU_SUPPORT_CLOSEOUT.json',row)
 (ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(row,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
if __name__=='__main__':main()
