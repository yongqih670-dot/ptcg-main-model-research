"""Register only the failed first CUDA check, with an uninterrupted control."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.execute_TR13 import register_config,DEST
ROOT=Path(__file__).resolve().parents[1];state=read_json(ROOT/'research/autonomy/state.json')
assert not state.get('active_job') and not state.get('active_run_id')
failed='20261030T060652Z_tr13-volume-segment-001_13b8ae';run=ROOT/'runs'/failed
attempt=read_json(run/'attempts.json')[-1];assert attempt['status']=='failed'
log=(run/'remote-results/payload.log').read_text()
assert 'Real GPU interrupted PPO differs from continuous original PPO' in log
cfg=read_json(run/'config.json')
cfg.update(hypothesis_id='TR13_REMAINING_CUDA',engineering_only=True,parent_acceptance_only=False,
    no_training_updates=True,GPU_cursor_difference_required=False,GPU_cursor_repair_only=True,
    training_wall_seconds=5400,primary_change='Only diagnose remaining CUDA cursor equality; exact saved-state restore plus unchanged PPO uninterrupted-repeat numerical control.',
    success_criteria='Exact restored parameters/optimizer/RNG/input/cursor; discrete path exact; CUDA tensor differences bounded by repeatability with5e-6 absolute cap. No scientific data or updates.')
path=register_config(cfg,'tr13-remaining-CUDA-cursor')
candidate=read_json(DEST/'reuse-candidate.json')
candidate['pending_necessary_item']='Remaining actual CUDA cut restore and uninterrupted-repeat numerical control.'
candidate['reused_checks'][-1]='Exact full-state cut restoration and unchanged PPO arithmetic within measured CUDA repeatability after the remaining check passes.'
atomic_json(DEST/'reuse-candidate.json',candidate)
atomic_json(DEST/'first-CUDA-bitwise-failure-diagnosis.json',{'at':utcnow(),'failed_run':failed,'attempt_preserved':attempt,
    'payload_log':{'path':(run/'remote-results/payload.log').relative_to(ROOT).as_posix(),'sha256':sha256(run/'remote-results/payload.log')},
    'known_failure':'Digest of future GPU PPO output differed after cold resume. Component diagnostics were absent from the initial test.',
    'scientific_driver_not_entered':True,'new_scientific_decisions':0,'scientific_latest_full_state_unchanged':state['forward_phases']['TR13']['latest_full_state_source'],
    'nondeterministic_CUDA_arithmetic_is_a_hypothesis_not_yet_a_result':True,
    'bounded_remedy':'Run only the remaining disposable check with exact cut restore, component diagnostics and an uninterrupted-repeat control; keep unchanged PPO/native numeric/strength gates. Do not repeat accepted suites.',
    'registered_config':{'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}})
print(path.relative_to(ROOT).as_posix())
