"""Measured quota review after an immutable zero-update startup failure."""
from pathlib import Path
from datetime import datetime
import base64,hashlib,json,math,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
D=e.DEST/'confirmed-revision-20261103';F=D/'zero-start'
s=e.idle_state();p=s['forward_phases']['TR16'];assert len(p['training_run_ids'])==3 and p['raw_limits']['training_run_ids']==9
q=read_json(R/p['latest_full_state_audit']['path']);cfg=e.make_training(4,q)
manifest=read_json(R/'runs'/p['latest_full_state_source']/'remote-training-manifest.json');manifest.update({k:v for k,v in cfg.items() if k in manifest});manifest['TR16_transport_reconnect']=cfg['TR16_transport_reconnect']
manifest['framework_v3_manifest_base64']=base64.b64encode((R/cfg['framework_v3_manifest']['path']).read_bytes()).decode();manifest['framework_v3_manifest_sha256']=cfg['framework_v3_manifest']['sha256']
files=trial_source_files(R,R,cfg);wrapper=b'from ptcg_lab.server_trial_worker import main\nmain()\n';files.update({'training_check.py':wrapper,'training_worker.py':wrapper})
payload={n:{'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest()} for n,raw in files.items()}
wire=len(json.dumps(payload,separators=(',',':')).encode())+len(base64.b64encode(json.dumps(manifest,separators=(',',':')).encode()))+4096;assert wire<2**20
original=read_json(D/'FINAL_LAUNCH_PREPARATION_CPU_POSTED.json');began=datetime.fromisoformat(original['at']).timestamp()
coordinator=read_json(D/'executor-CPU-accounting-12436.json')['CPU_job_seconds']
attempt=read_json(R/'runs/20261103T045209Z_tr16-s003_7bd118/attempts.json')[0]
support=read_json(F/'CPU_TERMINAL_SUPPORT.json')['CPU_support_seconds']
extra=max(0,time.time()-began-coordinator-attempt['seconds']-support)
cost=F/'PREPARATION_CPU_ACCOUNTING.json';assert not cost.exists();atomic_json(cost,{'at':utcnow(),'CPU_seconds':extra,'method':'preparation since prior launch posting minus charged controller/GPU-attempt/CPU-support intervals',
 'excluded_controller_CPU_seconds':coordinator,'excluded_GPU_attempt_gross_seconds':attempt['seconds'],'excluded_CPU_terminal_support_seconds':support})
s['budget_used']['cpu_job_wall_hours']+=extra/3600;p['clock240_preparation_CPU']=e.reference(cost)
last=read_json(D/'preflight/before-segment-003.json')['forecast'];predicted=last['predicted_remaining_train_GPU_hours'];slots=9-len(p['training_run_ids'])
review={'at':utcnow(),'failed_run_id':'20261103T045209Z_tr16-s003_7bd118','zero_science_verified':True,'source_latest_unique':520633,'pending_preserved':6430,
 'remaining_effective_unique':486519,'original_failed_attempt_GPU_seconds':attempt['seconds'],'failure_raw_counter_preserved':True,
 'clock240_difference':p['clock240_difference'],'local_clock_tests_passed':26,'actual_CPU_signed192_and240_initialization_passed':True,
 'remaining_training_raw':slots,'remaining_training_net_hours':slots*8,'estimated_remaining_train_hours':predicted,
 'point_estimate_training_raw_needed':math.ceil(predicted/8),'raw_time_gap_hours':predicted-slots*8,
 'GPU_stage_remaining_hours':70-(s['budget_used']['gpu_job_wall_hours']-p['baseline_budget_used']['gpu_job_wall_hours']),
 'CPU_stage_remaining_hours':13-(s['budget_used']['cpu_job_wall_hours']-p['baseline_budget_used']['cpu_job_wall_hours']),
 'candidate':{'requires_direct_confirmation':True,'TR16_training_raw_max':10,'project_research_raw_max':74,'TR16_engineering_raw_max':5,
  'GPU_project_max_unchanged':139,'GPU_stage_max_unchanged':70,'CPU_stage_max_unchanged':13,'CPU_project_max_unchanged':60,
  'segment_net_seconds_max_unchanged':28800,'new_attempt_retry_allowance':0,'fixed_target_unchanged':1007152,'final_reserves_unchanged':True},
 'ready_next_configuration':cfg,'estimated_control_wire_bytes':wire,'new_service_started':False,'next_raw_launched':False}
atomic_json(F/'STARTUP_REPAIR_READY.json',review)
p.update(next_segment_admission='additional_training_raw_confirmation_required_after_zero_update_startup_failure',zero_start_repair_review=e.reference(F/'STARTUP_REPAIR_READY.json'))
s.update(updated_at=utcnow(),status='awaiting_single_training_raw_confirmation',current_phase='TR16_CLOCK240_FIXED_AWAITING_SINGLE_TRAINING_RAW',next_action='Clock240 adapter is proven on actual CPU and26 tests. Raw003 failed before READY with zero science, count/22.532GPU seconds preserved. Remaining6raw48h versus50.97h point estimate; one additional training raw9->10 and project researchraw73->74 needs direct confirmation, no compute/capacity/engineering increase. Latest v68 only, then fixed1007152 and frozen evaluation.')
atomic_json(R/'research/autonomy/state.json',s);c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=p,budget_snapshot=s['budget_used'],active_run_id=None,remote_job=s['remote_job']);atomic_json(R/'research/autonomy/latest-continuation.json',c)
with (R/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:
 f.write('\n\nTR16 raw003 failed before READY because the clock metadata publisher still required192GiB while its correctly signed ticket used240GiB. Exact failed kernel identity is terminal/empty; no payload config, recovery checkpoint, series or scientific update was created. Preserve raw/count/22.532GPU seconds. Only that exact-capacity adapter now accepts signed192/240;26 clock tests and actual isolated CPU ServiceClock publication for both profiles pass, stale/net/hard/free/metadata limits unchanged, all PPO/native/environment bytes unchanged. Latest science remains v68/520633/pending6430. Remaining6trainraw/48h is below50.97h measured point forecast; concrete pending request is trainraw9->10 and projectresearchraw73->74 only, no compute/storage/engineering increase. Next controller is prepared but unlaunched pending direct confirmation. Receipts: activations/TR16-volume-600000-20261102/confirmed-revision-20261103/zero-start/.\n')
print(json.dumps({k:review[k] for k in ['zero_science_verified','remaining_training_raw','remaining_training_net_hours','estimated_remaining_train_hours','raw_time_gap_hours','estimated_control_wire_bytes','GPU_stage_remaining_hours','CPU_stage_remaining_hours','candidate']}))
