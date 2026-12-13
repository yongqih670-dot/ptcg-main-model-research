import pathlib,sys,json,subprocess,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,check_sources,PROJECT
from accounting import availability,snapshot
assert not (PROJECT/'research/autonomy/job.lock').exists()
check_sources(read(ROOT/'PERFORMANCE_PROTOCOL.json'))
assert read(ROOT/'reports/VERIFIED_FRAMEWORK_PROGRESS-source-archive-1.json')['remaining']==0
assert not (ROOT/'reports/ARCHIVE_METADATA_CLOSURE.json').exists()
for label,script,bound in [('metadata-after-maxstartups','recover_metadata_after_maxstartups.py',1850),('independent-originals-after-maxstartups','finalize_after_maxstartups.py',1850)]:
 if availability(planning_api_version=4)['CPU']*3600<bound+120:raise RuntimeError('Protect bounded CPU stage/final reserves')
 began=time.monotonic()
 print(json.dumps({'closeout_stage':label,'CPU_only':True}),flush=True)
 try:
  with (ROOT/'reports'/('invalid-close-'+label+'.stdout')).open('x') as out,(ROOT/'reports'/('invalid-close-'+label+'.stderr')).open('x') as err:
   result=subprocess.run([sys.executable,'-B',str(ROOT/'reports'/script)],stdout=out,stderr=err,timeout=bound)
 finally:save_new(ROOT/'reports'/('preparation-invalid-close-'+label+'.json'),{'aggregation_id':'framework-v7-invalid-close-'+label,'kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0,'method':'Bounded read-only original support after explicit SSH MaxStartups root-cause review or independent byte reconstruction. Original SSH255 failure and fee retained.'})
 if result.returncode:raise RuntimeError('Retain failed bounded recovery; do not replace automatically: '+label)
archive=read(ROOT/'reports/FINAL_ARCHIVE.json');assert archive['complete'] and archive['server_case_census_exactly_covered']
save_new(ROOT/'reports/METADATA_INITIALIZATION_RECOVERY.json',{'status':'PASS','original_failed_directory':'reports/metadata-closure','successful_directory':'reports/metadata-closure-after-maxstartups','original_failure':'SSH255 Connection closed before server response','original_failed_attempt_and_fee_unchanged':True,'objects_for_independent_verification':'reports/metadata-closure-after-maxstartups/objects','CPU_only':True,'new_GPU_measurements':0})
save_new(ROOT/'reports/preparation-invalid-close-final-audit.json',{'aggregation_id':'framework-v7-invalid-close-final-audit','kind':'CPU','charged_seconds':60,'method':'Conservative60second final local fee/source/terminal audit and wrapper administration, no GPU or scientific work.','science_credit':0})
costs=snapshot(True)
row={'status':'INVALID_SHARED_TELEMETRY_ROUND_FULLY_ARCHIVED_NOT_QUALIFIED','user_objective_completed':False,'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'invalidation_sha256':sha(ROOT/'reports/FROZEN_PROTOCOL_INVALIDATION.json'),'all_originals_retained_both_sides':True,'archive_sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'this_revision_hours':costs['this_revision_hours'],'cumulative_pending_hours':costs['cumulative_unaggregated_prior_and_v7_hours'],'ordinary_hours_remaining':costs['ordinary_hours_remaining'],'registered_failed_B':1,'unissued_B':3,'new_GPU_retries_or_replacement_measurements':0,'old_V4_invalid_V5_unissued_V6_invalid_closed_unchanged':True,'all_nine_source_flags_default_OFF':True,'production_activated':False,'scientific_training_started':False,'science_credit':0,'next':'Inactive complete-native-frame repair with CPU checks/real driver read-only evidence; actual owned CUDA coexistence remains unaccepted. No additional GPU work under failed frozen V7 scope.'}
save_new(ROOT/'reports/INVALID_ROUND_CLOSEOUT.json',row);save_new(ROOT/'FINAL_ACCEPTANCE.json',row)
(ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(row,indent=2));print(json.dumps(row),flush=True)
