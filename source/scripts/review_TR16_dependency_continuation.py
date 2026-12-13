"""Concrete minimal one-raw proposal after full dependency-path acceptance."""
from pathlib import Path
from datetime import datetime
import base64,hashlib,json,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.server_trial_agent import pack_initialization,unpack_initialization
D=e.DEST/'confirmed-revision-20261103/dependency-repair'
s=e.idle_state();p=s['forward_phases']['TR16'];assert len(p['training_run_ids'])==4 and p['raw_limits']['training_run_ids']==10
assert read_json(D/'FULL_CPU_PREPARE_ACCEPTED.json')['complete']
proof=read_json(R/p['latest_full_state_audit']['path']);cfg=e.make_training(5,proof)
manifest=read_json(R/'runs'/p['latest_full_state_source']/'remote-training-manifest.json');manifest.update({k:v for k,v in cfg.items() if k in manifest})
manifest['TR16_transport_reconnect']=cfg['TR16_transport_reconnect'];manifest['framework_v3_manifest_base64']=base64.b64encode((R/cfg['framework_v3_manifest']['path']).read_bytes()).decode();manifest['framework_v3_manifest_sha256']=cfg['framework_v3_manifest']['sha256']
files=trial_source_files(R,R,cfg);wrapper=b'from ptcg_lab.server_trial_worker import main\nmain()\n';files.update({'training_check.py':wrapper,'training_worker.py':wrapper})
payload={n:{'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest()} for n,raw in files.items()}
request={'mode':'derived_scientific','project_id':cfg['project_id'],'run_id':'20261103T000000Z_tr16-s005_000000','TR13_authorized_training_seconds':28800,
 'unit':'ptcg-hybrid-trial-000000-103.service','lease_epoch':103,'deadline_unix':time.time()+86400-20,'files':payload,
 'agent_sha256':sha256(R/'ptcg_lab/server_trial_agent.py'),'manifest_sha256':hashlib.sha256(json.dumps(manifest,separators=(',',':')).encode()).hexdigest(),
 'manifest_base64':base64.b64encode(json.dumps(manifest,separators=(',',':')).encode()).decode(),'gpu_index':cfg['gpu_index'],'gpu_uuid':cfg['gpu_uuid']}
packed=pack_initialization(request);assert unpack_initialization(packed)==request
wire=len(json.dumps(dict(packed,sequence=3,operation='initialize'),separators=(',',':')).encode())+1;assert wire<2**20
start=datetime.fromisoformat(read_json(R/p['zero_start_repair_authority']['path'])['at']).timestamp()
already=read_json(e.DEST/'confirmed-revision-20261103/zero-start/EXTRA_RAW_ACTIVATION_CPU.json')['CPU_seconds']
already+=read_json(e.DEST/'confirmed-revision-20261103/zero-start/IDENTITY_CONTROL_SUPPORT_CPU.json')['CPU_seconds']
for pid in [35368,3844]:already+=read_json(e.DEST/f'confirmed-revision-20261103/executor-CPU-accounting-{pid}.json')['CPU_job_seconds']
already+=read_json(R/'runs/20261103T051601Z_tr16-s004_6c279c/attempts.json')[0]['seconds']
for path in [D/'FULL_CPU_PREPARE_SUPPORT_ACCOUNTING.json',D/'CPU_PREPARE_COMPLETION_ACCOUNTING.json']:already+=read_json(path)['CPU_support_seconds']
extra=max(0,time.time()-start-already);cost=D/'PREPARATION_CPU_ACCOUNTING.json';assert not cost.exists();atomic_json(cost,{'at':utcnow(),'CPU_seconds':extra,
 'method':'current authorized turn preparation wall minus all already charged activation/controller/GPU/CPU-support intervals','excluded_already_charged_seconds':already})
s['budget_used']['cpu_job_wall_hours']+=extra/3600;p['dependency_preparation_CPU']=e.reference(cost)
review={'at':utcnow(),'ready':True,'latest_v68_actual_unique':520633,'pending_preserved':6430,'TR16_additional_unique':113481,
 'last_failed_run':'20261103T051601Z_tr16-s004_6c279c','failure':'Missing delayed-import dependency introduced by controller packaging; no new scientific updates',
 'failed_attempt_GPU_seconds':54.25,'failed_raw_count_preserved':True,'full_CPU_prepare':p['full_CPU_prepare'],'runtime_difference':p['dependency_and_transport_difference'],
 'initialization_wire_bytes':wire,'unchanged_frame_limit_bytes':2**20,'decoded_original_sources_exact':True,
 'remaining_train_raw':6,'remaining_train_net_hours':48,'point_estimate_remaining_hours':50.96672319396635,
 'minimal_proposal':{'TR16_training_raw_max':11,'project_research_raw_max':75,'GPU_project_hours_unchanged':139,'CPU_project_hours_unchanged':60,
  'GPU_stage_hours_unchanged':70,'CPU_stage_hours_unchanged':13,'engineering_raw_unchanged':5,'all_final_reserves_unchanged':True,'attempts_per_raw':1},
 'next_configuration':cfg,'next_launch_authorization_pending':True}
atomic_json(D/'CONTINUATION_READY_REVIEW.json',review)
p.update(dependency_continuation_review=e.reference(D/'CONTINUATION_READY_REVIEW.json'),next_segment_admission='one_additional_training_raw_confirmation_required')
s.update(status='awaiting_single_training_raw_confirmation',updated_at=utcnow(),current_phase='TR16_FULL_CPU_RECOVERY_ACCEPTED_AWAITING_ONE_RAW',
 next_action='Full dependency/metadata transport and latest v68 CPU prepare accepted. Raw004 failed/54.25GPU seconds preserved. Minimal direct confirmation needed: train10->11/projectresearchraw74->75 only, no compute/storage/engineering increase. Then exact latest GPU/RNG inline and segments005..011 to fixed1007152.')
atomic_json(R/'research/autonomy/state.json',s);c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=p,budget_snapshot=s['budget_used'],active_run_id=None,remote_job=s['remote_job']);atomic_json(R/'research/autonomy/latest-continuation.json',c)
with (R/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:
 f.write('\n\nTR16 raw004 failed before sampling/update because removing continuous_mainline also removed a function-local path-normalization import used by tr16_source.prepare. Preserve raw/54.25GPU seconds and original logs. Both original helper modules are fully restored byte-for-byte. Source-map transport now uses bounded lossless zlib JSON (decoded<=1MiB, exact SHA/length, original per-file checks and1MiB request frame unchanged);22 metadata/reconnect tests passed. Import-only package scope is explicitly retracted. CPU support completed the actual full v68 staging/configuration/private-environment/native bindings with1CPU,CUDA hidden,0updates,6430pending;113 prior full-hash same-inode copies were reused and all remaining state checks completed. Original timed diagnostic and costs retained,total1754.515CPU support seconds. No production PPO/native/model serialization change. Minimal pending supplement: train10->11/projectresearchraw74->75 only, original compute/final reserves/storage/engineering unchanged. Latest source v68/520633 remains, exact GPU/RNG still required inline. Review: activations/TR16-volume-600000-20261102/confirmed-revision-20261103/dependency-repair/CONTINUATION_READY_REVIEW.json.\n')
print(json.dumps({k:review[k] for k in ['ready','initialization_wire_bytes','remaining_train_raw','remaining_train_net_hours','point_estimate_remaining_hours','minimal_proposal']}))
