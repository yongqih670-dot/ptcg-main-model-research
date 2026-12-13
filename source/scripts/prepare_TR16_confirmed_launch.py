"""Latest-parent/envelope/source review before the single finite launch."""
from pathlib import Path
from datetime import datetime
import base64,hashlib,json,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.tr16_acceptance_reuse import validate_local
D=e.DEST/'confirmed-revision-20261103'
s=e.idle_state();p=s['forward_phases']['TR16'];validate_local(R,p['acceptance_reuse'])
assert read_json(D/'CPU_TRANSPORT_ACCEPTED.json')['complete'] and len(p['engineering_run_ids'])==5 and len(p['training_run_ids'])==2
assert p['raw_limits']=={'training_run_ids':9,'evaluation_run_ids':3,'engineering_run_ids':5}
assert not p.get('transport_difference_pending')
q=read_json(R/p['latest_full_state_audit']['path']);assert sha256(R/p['latest_full_state_audit']['path'])==p['latest_full_state_audit']['sha256']
c=e.make_training(3,q);assert c['source_v2']['point']['cursor']['version']==68 and c['require_exact_restored_GPU_state']
m=read_json(R/'runs'/p['latest_full_state_source']/'remote-training-manifest.json');m.update({k:v for k,v in c.items() if k in m})
m['TR16_transport_reconnect']=c['TR16_transport_reconnect'];m['framework_v3_manifest_base64']=base64.b64encode((R/c['framework_v3_manifest']['path']).read_bytes()).decode();m['framework_v3_manifest_sha256']=c['framework_v3_manifest']['sha256']
files=trial_source_files(R,R,c);wrapper=b'from ptcg_lab.server_trial_worker import main\nmain()\n';files.update({'training_check.py':wrapper,'training_worker.py':wrapper})
payload={n:{'base64':base64.b64encode(v).decode(),'sha256':hashlib.sha256(v).hexdigest()} for n,v in files.items()}
estimate=len(json.dumps(payload,separators=(',',':')).encode())+len(base64.b64encode(json.dumps(m,separators=(',',':')).encode()))+4096
assert estimate<2**20
atomic_json(D/'FIRST_CONTINUATION_REVIEW.json',{'at':utcnow(),'source_run_id':c['source_run_id'],'source_generation':27,'version':68,'actual_unique':520633,'pending':6430,
 'configuration':c,'estimated_first_wire_upper_bytes':estimate,'wire_limit':2**20,'exact_GPU_restore_required':True,'full_recovery_source_hash_bound':True})
start=datetime.fromisoformat(read_json(R/p['CPU_repair_authority']['path'])['at']).timestamp()
accepted=read_json(D/'CPU_TRANSPORT_ACCEPTED.json');a=read_json(R/'runs'/accepted['run_id']/'attempts.json')
excluded=sum(v['seconds'] for v in a)+read_json(D/'CPU_ACCEPTANCE_REPAIR_COORDINATOR_ACCOUNTING.json')['CPU_seconds']
seconds=max(0,time.time()-start-excluded);cost=D/'FINAL_LAUNCH_PREPARATION_CPU_POSTED.json';assert not cost.exists()
atomic_json(cost,{'at':utcnow(),'CPU_seconds':seconds,'method':'current authorized turn preparation wall minus already charged CPU repair raw/coordinator','excluded_CPU_case_and_coordinator_seconds':excluded,'started_unix':start})
s['budget_used']['cpu_job_wall_hours']+=seconds/3600;p['final_launch_preparation_CPU']=e.reference(cost)
s.update(status='active',updated_at=utcnow(),current_phase='TR16_v68_scientific_launch_ready',next_action='Launch reviewed finite sole controller; fresh forecast then exact CUDA/model/optimizer/all-RNG restoration from v68 before new samples/updates. Continue only segments003..009 to fixed1007152 and frozen endpoint evaluation.')
atomic_json(R/'research/autonomy/state.json',s)
latest=read_json(R/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=p,budget_snapshot=s['budget_used'],active_run_id=None)
atomic_json(R/'research/autonomy/latest-continuation.json',latest)
names=[f.relative_to(R).as_posix() for f in (R/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts]
names+=['scripts/execute_TR16.py','scripts/run_experiment.py','scripts/TR16_confirmed_executor.py','scripts/TR16_confirmed_entry.py','scripts/TR16_confirmed_preflight.py','scripts/TR16_finite_executor.py','scripts/launch_TR16_confirmed.py',
 'research/autonomy/preparations/TR16-volume-600000-20261102/admission.py']
atomic_json(e.DEST/'executor-source-manifest.json',{'at':utcnow(),'purpose':'Directly confirmed latest-v68 continuation, train003..009 maximum then fixed endpoint evaluation; no retries/extra raw','files':{n:sha256(R/n) for n in sorted(set(names))}})
atomic_json(D/'FINITE_LAUNCH_READY.json',{'at':utcnow(),'complete':True,'source_manifest':e.reference(e.DEST/'executor-source-manifest.json'),
 'CPU_acceptance':e.reference(D/'CPU_TRANSPORT_ACCEPTED.json'),'latest_v68_full_proof':p['latest_full_state_audit'],'remaining_training_raw':7,'estimated_wire_bytes':estimate,
 'GPU_budget_unchanged':139,'TR16_GPU_hours':70,'TR16_CPU_hours':13,'CPU_budget_remaining':13-(s['budget_used']['cpu_job_wall_hours']-p['baseline_budget_used']['cpu_job_wall_hours']),
 'sole_controller_original_Goal_stays_paused':True})
with (R/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:
 f.write('\n\nTR16 CPU repair raw005 completed with actual three-channel response-loss recovery, same kernel invocation and original-byte ACK, invalid manifest/identity/deadline/stale-token rejection, actual180.759119s disconnect-owned-stop and positive original manager stop proof. Zero science/GPU. Signed240GiB storage/native gates passed; unchanged PPO/native/environment evidence reused and latest-v68 exact CUDA/RNG remains inline. Packaging drops only two unreachable legacy workers; all retained bytes unchanged and exact isolated imports passed,1MiB frame bound preserved. Finite sole controller prepared for segments003..009 maximum then frozen endpoint evaluation. Receipts: activations/TR16-volume-600000-20261102/confirmed-revision-20261103/.\n')
print(json.dumps({'ready':True,'latest_version':68,'pending':6430,'remaining_training_raw':7,'estimated_wire_bytes':estimate,'source_files':len(files),'CPU_preparation_seconds':seconds}))
