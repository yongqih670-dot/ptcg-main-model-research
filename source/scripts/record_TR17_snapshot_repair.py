"""Latest committed-state check and the isolated reference-verifier repair receipt."""
import sys,time,io,json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.fo_v2.durable import canonical
from ptcg_lab.tensor_io import load_torch
import torch
began=time.monotonic();base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
run=root/'runs/20261104T124351Z_tr17-a-native-cut-002_e525b8'
index=read_json(run/'remote-results/recovery-v2.json');acks={read_json(p)['object']:read_json(p) for p in (run/'online-archive'/run.name/'acks').glob('*.json')}
cache={}
def payload(ref):
 ack=acks[ref['path']]
 if (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Original-byte ACK differs')
 if ref['sha256'] not in cache:cache[ref['sha256']]=verify_archive(run/'online-archive',ack,collect=True)
 return cache[ref['sha256']]
checks=[]
for point in index['points']:
 body={k:v for k,v in point.items() if k not in ('manifest','commit_id')}
 if hashlib.sha256(canonical(body)).hexdigest()!=point['commit_id']:raise ValueError('Committed point digest differs')
 for ref in [point['manifest'],*point['references']]:payload(ref)
 value={**torch.load(io.BytesIO(payload(point['model']['object'])),map_location='cpu',weights_only=False),
  **torch.load(io.BytesIO(payload(point['tail'])),map_location='cpu',weights_only=False)}
 mapping=value.pop('v2_reference_map');expected=value.pop('state_semantic_sha256')
 if semantic_digest(value)!=expected:raise ValueError('Original positive committed state differs')
 if value['unique_PPO_trained_decisions']!=839120 or value['partial_ppo']['positive_optimizer_steps']!=1:
  raise ValueError('Expected exactly one committed engineering optimizer step, zero science')
 rows=[]
 for record in value['archive_state']['live_expected']:
  rows.extend(torch.load(io.BytesIO(payload(mapping[record['trajectory_path']])),map_location='cpu',weights_only=False)['decisions'])
 from ptcg_lab.tr17_transaction import validate
 validate(value['partial_ppo'],len(rows),2,decisions=rows)
 checks.append({'generation':point['generation'],'state_semantic_sha256':expected,'version':value['version'],
  'actual_unique':value['unique_PPO_trained_decisions'],'pending_decisions':len(rows),'positive_optimizer_steps':1,
  'partial_epoch':value['partial_ppo']['epoch'],'partial_offset':value['partial_ppo']['offset']})
receipt={'at':utcnow(),'complete':True,'root_cause':'Torch optimizer.load_state_dict may alias CPU Adam step tensors; temporary reference replays mutated the retained snapshot and changed later repeats.',
 'fix':'Deep-copy the entire retained optimizer state at every temporary load and final restoration; original snapshot never borrowed by an executing optimizer.',
 'CPU_regression':{'test':'tests/test_tr17_optimizer_snapshot.py','sha256':sha256(root/'tests/test_tr17_optimizer_snapshot.py'),
  'tests_run':1,'passed':True,'proof_scope':'Real CPU Adam steps/moments and RNG survive three disposable repeat/reference executions without mutation; no CUDA claim'},
 'failed_run_id':run.name,'failed_attempts_preserved':read_json(run/'attempts.json'),'latest_two_original_committed_points_locally_verified':checks,
 'committed_first_positive_state_precedes_failed_reference_probe':True,'all_required_full_original_archive_ACKs_verified':True,
 'scientific_decision_credit':0,'resume_only_latest_positive_engineering_state':True,
 'actual_fresh_CUDA_repeat_and_cold_next_step_still_pending':True,'seconds':time.monotonic()-began}
atomic_json(base/'OPTIMIZER_SNAPSHOT_REPAIR_AND_LATEST_STATE.json',receipt)
state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
phase['engineering_failures'].append({'run_id':run.name,'root_cause':'reference_optimizer_CPU_step_alias','scientific_credit':0,
 'counted_GPU_seconds':read_json(run/'attempts.json')[0]['seconds']})
phase['optimizer_snapshot_repair']={'path':(base/'OPTIMIZER_SNAPSHOT_REPAIR_AND_LATEST_STATE.json').relative_to(root).as_posix(),
 'sha256':sha256(base/'OPTIMIZER_SNAPSHOT_REPAIR_AND_LATEST_STATE.json')}
state['budget_used']['cpu_job_wall_hours']+=receipt['seconds']/3600
receipt['preparation_CPU_charged_seconds']=receipt['seconds']
atomic_json(base/'OPTIMIZER_SNAPSHOT_REPAIR_AND_LATEST_STATE.json',receipt)
phase['optimizer_snapshot_repair']['sha256']=sha256(base/'OPTIMIZER_SNAPSHOT_REPAIR_AND_LATEST_STATE.json')
atomic_json(root/'research/autonomy/state.json',state)
print({'committed_state_valid':True,'points':checks,'CPU_preparation_seconds_charged':receipt['seconds']})
