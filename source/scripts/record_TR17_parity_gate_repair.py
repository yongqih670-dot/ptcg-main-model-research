"""Bind the frozen three-metric contract and preserve the actual zero-update tail."""
import sys,io,json,re,time
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.tr17_gpu_checks import validate_parity_metrics
import torch
started=time.monotonic();base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
run=root/'runs/20261104T132953Z_tr17-b-native-cut-005_985dd3'
text=(run/'remote-results/payload.log').read_text(encoding='utf-8')
match=re.search(r'parity exceeds1e-4: (\{[^\n]+\})',text)
if not match:raise ValueError('Expected original measured parity diagnostic missing')
measured=json.loads(match.group(1));validate_parity_metrics(measured)
index=read_json(run/'remote-results/recovery-v2.json');point=index['points'][-1]
acks={read_json(p)['object']:read_json(p) for p in (run/'online-archive'/run.name/'acks').glob('*.json')}
def load(ref):
 ack=acks[ref['path']]
 if (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Source complete original-byte ACK differs')
 return torch.load(io.BytesIO(verify_archive(run/'online-archive',ack,collect=True)),map_location='cpu',weights_only=False)
value={**load(point['model']['object']),**load(point['tail'])};mapping=value.pop('v2_reference_map');expected=value.pop('state_semantic_sha256')
if semantic_digest(value)!=expected or value.get('partial_ppo') is not None or value['optimizer']['state'] or value['unique_PPO_trained_decisions']!=839120:
 raise ValueError('Expected latest complete zero-update B state differs')
rows=[]
for record in value['archive_state']['live_expected']:rows.extend(load(mapping[record['trajectory_path']])['decisions'])
if len(rows)!=662:raise ValueError('All662 committed complete on-policy decisions must be preserved')
from ptcg_lab.tr17_policy_extensions import complete_sequences
complete_sequences(rows)
receipt={'at':utcnow(),'complete':True,'failed_run_id':run.name,'root_cause':'Acceptance implementation added an unselected log-probability absolute-error gate beyond the frozen probability/selected-logp/value metrics.',
 'frozen_contract':{'path':'research/proposals/TR17_full_scheme_AB_20261104/PLAN.md','sha256':sha256(root/'research/proposals/TR17_full_scheme_AB_20261104/PLAN.md'),
  'section':'4.3','metrics':['all_action_probability_max_abs','selected_logp_max_abs','value_max_abs'],'GPU_tolerance_before_and_after':1e-4},
 'actual_measured_metrics':measured,'all_three_frozen_metrics_within_tolerance':True,
 'unselected_full_logp_error_retained_as_diagnostic':True,'finite_normalized_full_distribution_and_exact_legal_support_still_required':True,
 'model_optimizer_training_settings_reward_seed_and_dataset_not_changed':True,
 'latest_point_generation':point['generation'],'pending_decisions':662,'complete_games_preserved':True,
 'optimizer_steps_executed':0,'scientific_credit':0,'failed_attempt_preserved':read_json(run/'attempts.json'),
 'targeted_regression_frozen_metrics_and_rejections_passed':True,'actual_replay_and_CUDA_PPO_still_pending':True,
 'CPU_preparation_charged_seconds':time.monotonic()-started}
path=base/'FROZEN_PARITY_GATE_REPAIR.json';atomic_json(path,receipt)
state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
phase['engineering_failures'].append({'run_id':run.name,'root_cause':'extra_unselected_logp_acceptance_gate','scientific_credit':0,
 'counted_GPU_seconds':read_json(run/'attempts.json')[0]['seconds']})
phase['arms']['B']['latest_engineering_source']=run.name
phase['B_parity_gate_repair']={'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
state['budget_used']['cpu_job_wall_hours']+=receipt['CPU_preparation_charged_seconds']/3600
atomic_json(root/'research/autonomy/state.json',state)
print({'latest_B_pending':len(rows),'new_optimizer_steps':0,'fixed_GPU_metric_tolerance':1e-4,'original_failure_and_cost_retained':True})
