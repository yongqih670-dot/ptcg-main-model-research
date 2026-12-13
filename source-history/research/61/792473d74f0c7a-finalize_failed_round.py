"""Read-only cause/frame/original census audit and append-only fee closure."""
import datetime,hashlib,json,pathlib,shlex,subprocess,sys,time
R=pathlib.Path(__file__).resolve().parents[1];PROJECT=R.parents[4];sys.path.insert(0,str(R));sys.path.insert(0,str(PROJECT))
from round_scope import read,sha,save,protocol_check
from accounting import snapshot
from shared_trace_check import verify_one
CODE=r'''
import json,os,pathlib,resource,signal,subprocess,sys
signal.alarm(25);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
P=json.loads(sys.stdin.readline(65536));project=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert project.resolve()==project and project.stat().st_uid==os.getuid()==1005
assert json.loads((project/'.ptcg-owner.json').read_text())=={'root':str(project),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
roots=sorted((project/'engineering').glob('framework-v16-*'));assert [p.name for p in roots]==P['cases'];out=[]
for root in roots:
 assert not root.is_symlink() and root.resolve()==root and root.stat().st_uid==os.getuid()
 ticket=json.loads((root/'ticket.json').read_text());assert ticket['case']==root.name and ticket['manifest_sha256']==P['manifest_sha256']
 q=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,LoadState'],capture_output=True,text=True,timeout=5);t=dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x)
 group=pathlib.Path('/sys/fs/cgroup/user.slice/user-1005.slice/research@example.invalid/app.slice')/ticket['unit'];assert not group.exists() or not any(p.read_text().split() for p in group.rglob('cgroup.procs'))
 original=json.loads((root/'result.json').read_text());assert original['terminal']['MainPID']=='0' and not original['terminal']['ControlGroup'] and original['terminal']['ExecMainStatus']=='1'
 if t.get('LoadState')!='not-found':assert t.get('MainPID')=='0' and not t.get('ControlGroup')
 rows=[]
 for p in sorted(root.rglob('*')):
  assert not p.is_symlink()
  if p.is_file():rows.append({'path':p.relative_to(root).as_posix(),'bytes':p.stat().st_size})
 out.append({'case':root.name,'manifest_sha256':ticket['manifest_sha256'],'native_exitcode':original['terminal']['ExecMainStatus'],'empty_owned_cgroup':True,'files':rows})
print(json.dumps({'status':'PASS_EXACT_STOPPED_NAMESPACE_CENSUS','cases':out,'server_files_written':0}))
'''

def main():
 began=time.monotonic();protocol=protocol_check();reg=read(R/'reports/benchmark-registration-00.json');folder=R/'reports'/('job-'+reg['run_case']);raw=read(folder/'stdout.json');fee=read(folder/'receipt.json');case=R/'reports/case-0';catalog=read(case/'COMPLETE_ORIGINAL_CATALOG.json');proofs=read(case/'VERIFIED_ORIGINALS.json')
 if not (R/'reports/STOP_LOSS.json').exists() or len(list((R/'reports').glob('benchmark-registration-*.json')))!=1 or (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('Only terminal stopped original round may close')
 trace=verify_one(raw['shared_GPU_load'],proofs)
 if trace['complete'] or trace['coverage']!=0 or not trace['violations']:raise ValueError('Original monitor failure must not become a pass')
 save(R/'reports/FAILED_MONITOR_TRACE_RECONSTRUCTION.json',{'status':'ORIGINAL516_FRAMES_VERIFIED_CASE_MONITOR_STILL_FAILED','samples':trace['samples'],'complete':trace['complete'],'coverage':trace['coverage'],'maximum_observed_valid_sample_gap_seconds':trace['maximum_gap_seconds'],'violations':trace['violations'],'raw_trace_sha256':trace['raw_trace_sha256'],'raw_sensor_trace_sha256':trace['raw_sensor_trace_sha256'],'full_original_XML_frames_independently_reparsed':True,'no_missing_inventory_imputed_as_zero':True,'no_current_query_substituted_for_original_timeout':True})
 packet={'cases':[reg['run_case']],'manifest_sha256':raw['ticket']['manifest_sha256']};command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)];result=subprocess.run(command,input=json.dumps(packet)+'\n',capture_output=True,text=True,timeout=30);save(R/'reports/FAILED_NAMESPACE_CENSUS_RAW.json',{'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'server_code_sha256':hashlib.sha256(CODE.encode()).hexdigest(),'cost':'included in already booked final120second audit'})
 if result.returncode:raise RuntimeError('Final read-only namespace/terminal census failed')
 server=json.loads(result.stdout);current=server['cases'][0]['files']
 if {x['path']:x['bytes'] for x in current}!={x['path']:x['bytes'] for x in catalog['files']}:raise ValueError('Original file census changed after full archival')
 save(R/'reports/FAILED_NAMESPACE_CENSUS.json',server)
 names={x['path'] for x in catalog['files']};prefix='packet/'+reg['run_case']+'/';artifacts={n:prefix+n in names for n in ['TR17-real-input-parity.json','native-replay.json','reliable-ACK.json','recovery-v2.json','full-update.json','cold-0.json','cold-1.json','TR17-selfplay-snapshot-audit.json']}
 source_row=next(x for x in catalog['files'] if x['path']=='packet/full_worker.py')
 if source_row['sha256']!='482b23884ec4418872b269de8bf3f88b3ef12d6f9c78986f1c6a12d221e09295':raise ValueError('Actual full worker changed')
 state=read(PROJECT/'research/autonomy/state.json');prior=read(R/'PARENT_REFERENCE.json')
 if state['budget_used']!=prior['science_budget_used']:raise ValueError('Science ledger changed')
 for path,digest in prior['evidence'].items():
  if sha(PROJECT/path)!=digest:raise ValueError('Historical source/result/fee changed')
 causes={'failure_class':'C_MONITOR_FAILURE_INVALID_STOP_LATER_GPU','original_first_error':trace['violations'][0],'secondary_control_errors':['GPU wrapper rejected missing complete terminal summary','Controller validate_complete rejected absent complete PASS'],'native_exitcode':raw['terminal']['ExecMainStatus'],'MainPID':0,'owned_cgroup_empty':True,'saved_full_monitor_frames':trace['samples'],'timeout_attempt_full_frame_available':False,'timeout_attempt_partial_stdout_capture_not_available_in_saved_evidence':True,'underlying_nvidia_driver_or_host_reason':'UNCONFIRMED; no attribution to other users or a driver fault','new_optimizer_positive_steps_observed':0,'preoptimizer_and_update_artifact_presence':artifacts,'no_first_complete_ACK':read(folder/'archive-receipt.json')['complete_full_hash_ACKs']==0,'scientific_credit':0,'this_is_not_a_report_only_failure':True,'measurement_code_not_patched_after_freeze':True,'no_replacement_round':True}
 save(R/'reports/CONSOLIDATED_FAILURE_REVIEW.json',causes)
 archive={'status':'COMPLETE_ALL_AVAILABLE_ORIGINAL_BYTES_RETAINED','original_case':reg['run_case'],'server_namespace_case_count':len(server['cases']),'source_files':len(catalog['files']),'source_logical_bytes':sum(x['bytes'] for x in catalog['files']),'all_original_server_files_freshly_hashed':catalog['all_original_server_bytes_freshly_hashed'],'all_local_original_bytes_independently_verified':catalog['all_exact_local_original_bytes_verified'],'original_server_files_retained':True,'exact_final_namespace_and_file_census':True,'catalog_sha256':sha(case/'COMPLETE_ORIGINAL_CATALOG.json'),'local_original_proofs_sha256':sha(case/'VERIFIED_ORIGINALS.json'),'CPU_archival_jobs':read(case/'FIXED_SHARD_PLAN.json')['fixed_CPU_jobs'],'all_original_faults_and_native1_preserved':True,'no_empty_ACK_placeholder_or_synthetic_update':True,'science_credit':0};save(R/'reports/FINAL_ARCHIVE.json',archive)
 cost=snapshot(True)
 final={'status':'B4_INVALID_FIRST_BASELINE_MONITOR_FAILURE_NO_RETRY_ALL_ORIGINALS_AND_FEES_SEALED','completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'case':reg['run_case'],'registered_GPU_cases':1,'valid_B_performance_cases':0,'B_cases_never_registered_or_started':3,'original_GPU_seconds':fee['charged_seconds'],'this_revision_seconds':cost['this_revision_seconds'],'cumulative_pending_hours':cost['cumulative_pending_hours'],'CPU_round_seconds_cap':5160,'GPU_round_seconds_cap':40800,'original_project_CPU_cap_activated_hours':77.08333333333333,'no_active_job':True,'passed':['Direct authority and forward-only CPU activation','Inherited V13 full candidate GPU and V15 original-archive evidence remain passed','All current60 local control checks and original source bindings','Fresh owned capacity/free-memory/GPU4 identity and300idle inventories','Monitor fail-closed termination; actual native1/PID0/empty cgroup preserved','Complete failed-case CPU originals, independent full raw-frame replay and exact final namespace census','All old fees and actual failed attempt retained once'],'failed':['Required live GPU inventory query exceeded original2second timeout; whole-case monitor incomplete'],'not_completed_or_not_measured':['Full8335 parity/update/two cold points/snapshot and reliable new checkpoint path in THIS baseline case','Remaining three B cases','B15pct performance gate','Formal activation'],'new_case_artifact_presence':artifacts,'formal_enablement':False,'scientific_training_started':False,'original_science_state_and_paused_Goal_unchanged':True,'all_old_A_four_and_old_failed_rounds_results_fees_retained':True,'no_GPU_retry_or_fifth_case_or_new_round':True,'unused_authorized_scope_is_not_authority_for_another_round':True,'protocol_sha256':sha(R/'PERFORMANCE_PROTOCOL.json'),'archive_sha256':sha(R/'reports/FINAL_ARCHIVE.json'),'failure_review_sha256':sha(R/'reports/CONSOLIDATED_FAILURE_REVIEW.json'),'cost_ledger_sha256':sha(R/'reports/FINAL_COST_LEDGER.json'),'next':'Scope closed. Deliver passed/failed/unmeasured conclusion; no automated measurement or new round. A future monitor-latency repair/acceptance is a separate explicit decision.','science_credit':0,'final_audit_seconds':time.monotonic()-began}
 save(R/'FINAL_ACCEPTANCE.json',final);(R/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps({**final,'revision':str(R)},indent=2),encoding='utf-8');(R.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json').write_text(json.dumps({**final,'revision':str(R)},indent=2),encoding='utf-8');print(json.dumps(final))
if __name__=='__main__':main()
