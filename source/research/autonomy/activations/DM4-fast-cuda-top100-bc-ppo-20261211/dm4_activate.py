"""Bind DM4's forward authority to the sealed DM3 endpoint and online update."""
import shutil
from pathlib import Path
import sys

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[3]
AUTONOMY = ROOT / 'research/autonomy'
DM3 = STAGE.parent / 'DM3-top100-bc-and-league-ppo-20261210'
sys.path.insert(0, str(DM3))

from dm3_common import OWNER, exclusive, idle, load, ref, save, utcnow, verify
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

PARENT_SHA = 'f93a56de7d558841bb2d744b266f72a62c0923c207aa854f622c21ec22dd2508'
PARENT_RUN = '20261211T023248Z_dm3-ppo-science-07_dd78f6'
PROTECTED_RESERVES = {'gpu_hours': 8, 'cpu_hours': 12, 'raw': 6, 'physical_GiB': 20}
RAW_LIMITS = {'engineering': 6, 'training': 8, 'evaluation': 10}
WEIGHTS = {'latest_self': .15, 'history_self': .10, '888f4a92d894': .07, '5f11d3b72fed': .14,
           'e6107fa610f3': .04, '6237e143a5c3': .12, 'deffb774eab7': .12, '27d93fec501f': .07,
           '43e36f74babd': .05, '6d5d118c8d17': .03, 'a70ee44f2826': .06, 'cabd798b2c01': .03,
           'd72a3e26a900': .02}


def activate():
    state = idle()
    phases = state['forward_phases']
    if 'DM4' in phases or phases['DM3']['status'] != 'archived' or state['current_phase'] != 'DM3_ARCHIVED':
        raise ValueError('Activate DM4 once from the archived DM3 controller')
    validate_no_unreconciled_remote(ROOT, state)
    task0 = STAGE / 'TASK0_COMPLETE.json'
    online = load(task0)
    for key in ('submission_receipt', 'before_snapshot', 'after_snapshot'):
        verify(online[key])
    if online['status'] != 'complete' or online['active_submission_ids'][1] != 59647359:
        raise ValueError('Finish the authorized Kaggle seat update before DM4')
    phase3 = phases['DM3']
    arm = phase3['arms']['D']
    seal = load(verify(arm['latest_state_seal']))
    audited = load(verify(seal['full_CPU_archive_proof']))
    if (arm['latest_scientific_source'] != PARENT_RUN or arm['actual_effective_unique'] != 164010
            or not arm['training_finished'] or seal['latest_point']['cursor']['version'] != 20
            or audited['latest_pending_decisions'] or not audited['all_full_original_hashes_verified']
            or not audited['two_recovery_points_retained'] or not audited['latest_GPU_restore_verified']
            or ref(verify(arm['exported_endpoint']['model']))['sha256'] != PARENT_SHA):
        raise ValueError('The exact sealed v20 parent does not match the direct user instruction')
    for entry in (phase3['closure'], arm['latest_archive_catalog'], phase3['split'], phase3['holdout'],
                  phase3['frozen_PPO_opponents'], phase3['opponent_policy_bindings']):
        verify(entry)
    original_opponents = load(verify(phase3['opponent_policy_bindings']))['opponents_by_exact_prefix']
    heldout = set(load(verify(phase3['holdout']))['heldout_exact_deck_sha256'])
    opponents = [{**original_opponents[prefix], 'weight': WEIGHTS[prefix]}
                 for prefix in WEIGHTS if prefix not in ('latest_self', 'history_self')]
    if (len(heldout) != 6 or len(opponents) != 11 or sum(round(v * 100) for v in WEIGHTS.values()) != 100
            or heldout & {row['exact_deck_sha256'] for row in opponents}):
        raise ValueError('Frozen eleven-opponent league or six holdouts differ')
    policy_path = AUTONOMY / 'policy.json'
    policy = load(policy_path)
    budget = policy['budget']
    if (budget['gpu_job_wall_hours_reserved_final'], budget['cpu_job_wall_hours_reserved_final'],
            policy['stopping']['new_raw_research_runs_reserved_final'], budget['disk_free_gib_min']) != (8,12,6,20):
        raise ValueError('The final reserves differ')
    free = shutil.disk_usage(ROOT).free
    if free < 20 * 2**30:
        raise OSError('Insufficient protected local free storage')
    timing = ROOT / 'runs' / PARENT_RUN / 'remote-results/phase-timing-train.json'
    closure = load(verify(phase3['closure']))
    required = [ROOT / 'AGENTS.md', AUTONOMY / 'CURRENT_GOAL.md', policy_path, AUTONOMY / 'state.json',
                AUTONOMY / 'latest-continuation.json', verify(closure['report']), timing]
    backups = STAGE / 'before_activation'
    backups.mkdir(exist_ok=False)
    for path in required:
        raw = path.read_bytes()
        with (backups / path.name).open('xb') as stream:
            stream.write(raw)
        if ref(backups / path.name)['sha256'] != ref(path)['sha256']:
            raise ValueError('An original activation source changed while copying')
    authority_path = AUTONOMY / 'authorizations' / (STAGE.name + '.json')
    save(authority_path, {'at': utcnow(), 'stage': STAGE.name, 'controller_chat': OWNER,
        'direct_instruction': ref(STAGE/'DIRECT_USER_INSTRUCTION.txt'), 'task_0': ref(task0),
        'parent_run': PARENT_RUN, 'parent_endpoint': arm['exported_endpoint'], 'parent_state': arm['latest_state_seal'],
        'parent_archive': arm['latest_archive_catalog'], 'parent_timing': ref(timing), 'limits_GPUh_CPUh': [24,24],
        'raw_limits': RAW_LIMITS, 'raw_total': 24, 'engineering_GPU_seconds': 5400, 'engineering_target_BO3_per_hour': 250,
        'engineering_hard_stop_BO3_per_hour': 150, 'engineering_required_measured_seconds': 900,
        'reserves': PROTECTED_RESERVES, 'measured_forecast_margin': .30, 'prospective_local_GiB_cap_limit': 440,
        'prospective_local_GiB_warning': 420, 'allowed_GPU_order': [6,7,4,5], 'server_CPUs': 4, 'server_RAM_GiB': 48,
        'checkpoint_max_seconds':800,'checkpoint_trigger_seconds':740,'Kaggle_DM4_uploads_allowed':0})
    authority = ref(authority_path)
    protocol_path = STAGE / 'FROZEN_PROTOCOL.json'
    save(protocol_path, {'authority': authority, 'parent': arm['exported_endpoint'], 'original_split': phase3['split'],
         'heldout_exact_sha256':sorted(heldout), 'fixed_opponents': opponents,
         'self_weights': {k: WEIGHTS[k] for k in ('latest_self','history_self')},
         'PPO_first_epoch_unique_target': 700000, 'PPO_complete_BO3_target': 3000,
         'BC_passes': 2, 'BC_select_pass_one_if_pass_two_validation_NLL_increases': True,
         'BC_vs_DM3_BO3': 200, 'minimum_BC_win_rate': .4, 'A_B_C_BO3': [1920,1440,800],
         'DM3_evaluation_schedule':ref(DM3/'FROZEN_EVALUATION_SCHEDULE.json'),
         'PPO_settings':load(verify(phase3['protocol']))['inherited_PPO_settings'], 'pure_models': True})
    historical = load(verify(phase3['activation']))['protected_files']
    legacy_sources = {p.relative_to(ROOT).as_posix():ref(p) for p in sorted((ROOT/'ptcg_lab').glob('*.py'))
                      if not p.name.startswith('dm4_')}
    activation = STAGE / 'ACTIVATION.json'
    save(activation, {'at':utcnow(),'authority':authority,'prior_DM3_closure':phase3['closure'],
         'previous_controller_record':state['controller_handoff_receipt'],'controller_chat':OWNER,
         'protected_original_files':{**historical,**legacy_sources},'original_input_snapshots':[ref(p) for p in backups.iterdir()],
         'local_free_bytes':free, 'reserves':PROTECTED_RESERVES})
    state['controller_handoff_receipt'] = ref(activation)
    phases['DM4'] = {'status':'engineering_preparation', 'authority':authority,'activation':ref(activation),
        'baseline_budget_used':state['budget_used'].copy(),'protocol':ref(protocol_path), 'task_0':ref(task0),
        'raw_limits':RAW_LIMITS,'total_raw_max':24,'CPU_hours_max':24,'GPU_hours_max':24,
        'engineering_GPU_seconds_max':5400,'engineering_run_ids':[],'training_run_ids':[],'evaluation_run_ids':[],
        'scientific_training_admitted':False,'upload_allowed':False}
    state.update(current_phase='DM4_ENGINEERING_PREPARATION',updated_at=utcnow(),
                 next_action='Build the isolated DM4 CUDA, sampler and checkpoint engineering case.')
    policy['forward_authorizations']['DM4'] = authority
    policy['updated_at'] = state['updated_at']
    latest_path = AUTONOMY/'latest-continuation.json'
    latest = load(latest_path)
    latest.update(at=state['updated_at'],current_phase=state['current_phase'],next_action=state['next_action'],DM4=phases['DM4'])
    save(policy_path,policy)
    save(latest_path,latest)
    save(AUTONOMY/'state.json',state)
    print(ref(activation),flush=True)


if __name__ == '__main__':
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        activate()
