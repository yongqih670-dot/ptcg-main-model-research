"""Final bounded negative delivery. No source repair, new test or successor."""
import datetime,difflib,hashlib,json,os,sys,time
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,value):
 with Path(p).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
def binding(p):return {'path':str(p),'sha256':sha(p)}

def main():
 reg=read(ROOT/'TASK_REGISTER.json');old=ROOT.parent/'v23_20261109_local_repair_continuation'
 assert sha(PROJECT/'research/autonomy/policy.json')==reg['policy_sha256']
 assert sha(PROJECT/'research/autonomy/state.json')==reg['state_sha256']
 assert not (PROJECT/'research/autonomy/job.lock').exists()
 assert not (ROOT/'SOURCE_FREEZE.json').exists()
 assert (ROOT/'reports/FORMAL_START.json').exists()
 formal=read(ROOT/'reports/formal/SUITE_RESULT.json');dev1=read(ROOT/'reports/development-1/SUITE_RESULT.json');dev2=read(ROOT/'reports/development-2/SUITE_RESULT.json')
 assert formal['status']=='FAIL' and dev1['status']=='FAIL' and dev2['status']=='PASS'
 assert len(list((ROOT/'reports').glob('DEVELOPMENT_BATCH_*_START.json')))==2
 normal=read(ROOT/'reports/development-2/normal/RESULT.json');receipt=read(ROOT/'reports/development-2/normal/MANDATORY_ARCHIVE_COMPLETE.json');timer=read(ROOT/'reports/development-2/normal/CPU_REQUIRED_COMPLETE.json')
 assert normal['status']=='PASS_CPU_ORIGINAL_ARCHIVE_EXIT' and normal['normal_native_exit']==0
 assert receipt['early_completion_rejected'] and receipt['actual_after_file_delay_seconds']>=.15
 assert timer['end_monotonic_ns']>=timer['archive_durable_monotonic_ns']
 for proof in [normal['entry'],normal['peer_entry']]:
  assert proof['cwd']==str(PROJECT) and proof['CUDA_VISIBLE_DEVICES']=='' and not proof['PYTHONPATH_present']
  assert proof['entry_sha256']==sha(ROOT/'round_controller.py')
  for value in proof['modules'].values():assert sha(Path(value['file']))==value['sha256']
 assert all(not p['alive'] for p in normal['session_report']['owned_process_terminal_proof'])
 current=psutil.Process();excluded={p.pid for p in current.parents()}|{current.pid};active=[]
 for process in psutil.process_iter(['pid','name','cmdline']):
  try:
   if process.pid not in excluded and any(ROOT.name in x for x in process.info['cmdline'] or []) and (process.info['name'] or '').lower().startswith(('python','ssh')):active.append({'PID':process.pid,'created':process.create_time()})
  except (psutil.NoSuchProcess,psutil.AccessDenied):pass
 assert not active,active
 save(ROOT/'reports/preparation-final-sealing.json',{'aggregation_id':'v24-final-sealing','kind':'CPU','charged_seconds':120,'method':'Once-only conservative source/diff/actual-entry evidence, terminal, old-cost/state integrity and final bounded delivery sealing allowance; no source repair or further acceptance'})
 components=[];total=0
 for p in sorted((ROOT/'reports').glob('preparation-*.json')):
  v=read(p);total+=v['charged_seconds'];components.append({**binding(p),'aggregation_id':v['aggregation_id'],'kind':'CPU','seconds':v['charged_seconds']})
 assert total<=reg['CPU_total_seconds_max'] and total-120<=reg['CPU_repair_and_verification_max']
 assert reg['old9480_CPU_already_consumed']+total<=9480
 elapsed=time.monotonic()-reg['start_monotonic'];assert elapsed<3600
 filemap={p.relative_to(ROOT).as_posix():sha(p) for p in ROOT.rglob('*.py') if 'reports' not in p.relative_to(ROOT).parts and '__pycache__' not in p.parts}
 unchanged={name:sha(ROOT/name)==sha(old/name) for name in ['full_worker.py','real_inputs.py','native_replay.py','full_parity.py','cold_points.py','window_sensor.py','monitor_session.py','bounded_diagnostics.py','coverage_guard.py','live_observation.py','range_sink.py','round_scope.py']}
 assert all(unchanged.values())
 changed=[]
 for name in ['round_controller.py','case_evidence.py','serial_case_archive.py','session.py']:
  before=(old/name).read_text(encoding='utf-8');after=(ROOT/name).read_text(encoding='utf-8')
  diff=''.join(difflib.unified_diff(before.splitlines(keepends=True),after.splitlines(keepends=True),fromfile='v23/'+name,tofile='v24/'+name))
  target=ROOT/'reports'/('DELIVERED_DIFF_'+name+'.patch');target.write_text(diff,encoding='utf-8');changed.append(binding(target))
 source_proof={'status':'REAL_OFFICIAL_ENTRY_PROVED_IN_DEVELOPMENT_FORMAL_REJECTED_UNFROZEN','source_snapshot_role':'POST_FAILURE_SEAL_NOT_A_RETROACTIVE_FORMAL_SOURCE_FREEZE','source_files_sha256':filemap,'actual_official_parent_entry':normal['entry'],'actual_official_reader_entry':normal['peer_entry'],'actual_source_manifest_and_ACK_inputs':binding(ROOT/'CPU_INPUTS.json'),'original_verifier_called':'bounded_cpu_client.verify_original (unmodified V15/V23 body)','source_and_received_full_SHA_development':True,'real_subprocess_IO_write_normal_exit':binding(ROOT/'reports/development-2/normal/MANDATORY_ARCHIVE_COMPLETE.json'),'actual_common_timer_proof':binding(ROOT/'reports/development-2/normal/CPU_REQUIRED_COMPLETE.json'),'minimal_delivered_diffs':changed,'unchanged_math_native_inputs_monitor_and_range_sink':unchanged,'formal_source_freeze_present':False,'no_test_PROJECT_PYTHONPATH_or_sys_modules_injection_into_official_process':True,'all_new_entry_processes_CPU_only':True}
 save(ROOT/'SOURCE_AND_ENTRY_PROOF.json',source_proof)
 oldcost=read(old/'reports/FINAL_COST_LEDGER.json')
 ledger={'status':'SEALED_FINAL_BOUNDED_CPU_TASK_NOT_READY','parent_cost_sha256':reg['parent_cost_sha256'],'components':components,'this_revision_seconds':{'CPU':total,'GPU':0},'cumulative_pending_hours':{'CPU':oldcost['cumulative_pending_hours']['CPU']+total/3600,'GPU':oldcost['cumulative_pending_hours']['GPU']},'same_approved9480_CPU_consumed_seconds':reg['old9480_CPU_already_consumed']+total,'same_approved9480_CPU_remaining_seconds':reg['old9480_remaining_before']-total,'old_counters_fees_attempts_not_reset':True,'policy_cap_and_final_reserves_unchanged':True}
 save(ROOT/'reports/FINAL_COST_LEDGER.json',ledger)
 terminal={'status':'TERMINAL_NO_ACTIVE_OWNED_CHILDREN','CPU_charged_seconds':total,'CPU_task_max_seconds':reg['CPU_total_seconds_max'],'CPU_repair_and_verification_seconds':total-120,'CPU_repair_and_verification_max':reg['CPU_repair_and_verification_max'],'CPU_final_sealing_charged_seconds':120,'CPU_final_sealing_reserved_seconds':600,'formal_attempts':1,'formal_seconds':read(ROOT/'reports/preparation-formal.json')['charged_seconds'],'formal_max_seconds':600,'development_batches':2,'delivery_start_UTC':reg['start_UTC'],'delivery_end_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'delivery_elapsed_seconds':elapsed,'repair_stop_seconds':3000,'delivery_deadline_seconds':3600,'new_GPU_jobs':0,'new_SSH_connections':0,'new_scientific_updates':0,'new_B_or_replacement_cases':0,'owned_processes_remaining':active,'job_lock_absent':True,'real_native_CPU_entry_exit':normal['normal_native_exit'],'real_peer_process_birth_and_terminal_proof':normal['session_report']['owned_process_terminal_proof'],'cost_ledger':binding(ROOT/'reports/FINAL_COST_LEDGER.json'),'old_v23_cost_sha256_unchanged':sha(old/'reports/FINAL_COST_LEDGER.json')==reg['parent_cost_sha256'],'old_9480_not_reset':True,'policy_and_science_state_unchanged':True,'no_successor_task':True}
 save(ROOT/'COST_AND_TERMINAL.json',terminal)
 requirements=[
  {'requirement':'Official entry bootstraps real project dependency paths; module file/SHA','status':'PASS_DEVELOPMENT_NOT_FORMALLY_ACCEPTED','evidence':binding(ROOT/'SOURCE_AND_ENTRY_PROOF.json')},
  {'requirement':'Original verify_original full-SHA on real manifest/ACK original and received bytes','status':'PASS_DEVELOPMENT_NOT_FORMALLY_ACCEPTED','evidence':binding(ROOT/'reports/development-2/normal/MANDATORY_ARCHIVE_COMPLETE.json')},
  {'requirement':'Actual local subprocess request/response/original consumption/write/native0/reap','status':'PASS_DEVELOPMENT_NOT_FORMALLY_ACCEPTED','evidence':binding(ROOT/'reports/development-2/normal/RESULT.json')},
  {'requirement':'Missing file, wrong SHA/ACK identity, missing terminal reject success','status':'PASS_DEVELOPMENT_NOT_FORMALLY_ACCEPTED','evidence':binding(ROOT/'reports/development-2/SUITE_RESULT.json')},
  {'requirement':'Primary error preserved with synthetic cleanup error','status':'PASS_DEVELOPMENT_NOT_FORMALLY_ACCEPTED','evidence':binding(ROOT/'reports/development-2/primary_and_cleanup/RESULT.json')},
  {'requirement':'Mandatory archive and terminal/close precede end-to-end closure','status':'PASS_DEVELOPMENT_NOT_FORMALLY_ACCEPTED','evidence':binding(ROOT/'reports/development-2/normal/CPU_REQUIRED_COMPLETE.json')},
  {'requirement':'Frozen source before single formal acceptance','status':'FAIL','evidence':binding(ROOT/'reports/formal/SUITE_RESULT.json')},
  {'requirement':'Formal orchestrator rejects missing freeze before consuming attempt','status':'FAIL','evidence':binding(ROOT/'reports/FORMAL_START.json')},
  {'requirement':'GPU/PPO/cold/15pct/activation in this task','status':'NOT_VERIFIED_OUTSIDE_CPU_SCOPE','evidence_reuse_only':'V13/V15/V18/V20 and V23 remain unchanged within their recorded scopes'}]
 result={'status':'NOT_READY_FINAL_BOUNDED_DELIVERY','conclusion':'当前框架不具备正式启用条件','completed_UTC':terminal['delivery_end_UTC'],'revision':str(ROOT),'requirements':requirements,'formal_outcome':'FAIL_NO_SECOND_ATTEMPT','cause':'Source-freeze metadata generation had a syntax error before executing; orchestration nevertheless started the sole formal attempt. The official entry rejected missing SOURCE_FREEZE.json. No formal source freeze was backfilled and no second acceptance was run.','development_outcomes':[{'batch':1,'status':dev1['status'],'cause':'Windows audited command-line type blocked valid local reader'},{'batch':2,'status':dev2['status'],'all_intended_positive_and_negative_paths_reached':True}],'actual_delivered_code':['Official controller bootstrap and explicit CPU-only mode','Shared original verifier binding, timing and cleanup primitives','Actual owned local process subtree reaping','Real retained manifest/ACK/original consumption and result receipts'],'remaining_defects':['Formal delivery orchestration does not validate source-freeze creation before admitting/consuming its one formal attempt','A valid frozen formal end-to-end CPU acceptance has not been obtained'],'no_more_repairs_or_acceptance_this_task':True,'new_GPU_SSH_science_B4':0,'old_failures_originals_and_fees_unchanged':True,'formal_enablement':False,'B4_15pct_gate':'UNMEASURED','source_and_entry_proof':binding(ROOT/'SOURCE_AND_ENTRY_PROOF.json'),'cost_and_terminal':binding(ROOT/'COST_AND_TERMINAL.json'),'no_active_job':True,'no_automatic_successor_or_new_approval_request':True}
 save(ROOT/'RESULT.json',result)
 latest=ROOT.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json';save(ROOT/'reports/PREVIOUS_LATEST.json',read(latest));latest.write_text(json.dumps({**result,'cost_file':str(ROOT/'reports/FINAL_COST_LEDGER.json'),'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'cumulative_pending_hours':ledger['cumulative_pending_hours'],'delivery_elapsed_seconds':elapsed,'CPU_seconds':total},ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'status':result['status'],'CPU_seconds':total,'formal_attempts':1,'development_batches':2,'delivery_elapsed_seconds':elapsed,'GPU':0,'SSH':0,'no_active_job':True}))
if __name__=='__main__':main()
