"""Append measured local controller preparation costs, separate from child time."""
from pathlib import Path
import time
import uuid
from .io import atomic_json, read_json, sha256, utcnow


def charge_controller_overhead(root, config, started, execution_gross_seconds, run=None):
    from .pb2_scope import AUTH, CONTROLLER, phase_name
    from .pb2_server_agent import MEASURED_STORAGE_AUTHORITIES
    if config.get('forward_phase') != 'PB2' or config.get('PB2_authorization') not in (AUTH,*MEASURED_STORAGE_AUTHORITIES):
        return
    root = Path(root)
    state = read_json(root/'research/autonomy/state.json')
    stage=phase_name(config)
    expected=read_json(root/state['forward_phases'][stage]['activation']['path'])['sole_controller_chat'] if stage in ('DM2','DM3') else CONTROLLER
    if state['controller_thread_id'] != expected:
        raise ValueError('Preparation accounting cannot cross controller ownership')
    # An exceptional in-flight result still needs the original reconciler.
    # Do not invent a complete charge or close its preserved active identity.
    if state.get('active_job'):
        return
    gross = time.monotonic()-started
    overhead = max(0., gross-execution_gross_seconds)
    fallback={'AC1':'AC1-A-coverage-20261122','DM2':'DM2-D1-top10-ppo-20261210',
              'DM3':'DM3-top100-bc-and-league-ppo-20261210'}.get(stage,'PB2-public-replay-20261109')
    folder = Path(run) if run else root/'research/autonomy/activations'/fallback/'controller-prelaunch'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/('controller-preparation-CPU.json' if run else uuid.uuid4().hex+'.json')
    if path.exists():
        raise ValueError('Controller preparation charge is append-only and cannot repeat')
    atomic_json(path, {'at': utcnow(), 'run_id': Path(run).name if run else None,
        'total_controller_elapsed_seconds': gross, 'child_gross_seconds_already_excluded': execution_gross_seconds,
        'CPU_seconds': overhead, 'verified_shared_wait_exemption': 0,
        'basis': 'Measured controller gross minus full child gross, including any child proven waiting; child execution already separately charged. Covers initial/final capacity scans, snapshot, staging and local bookkeeping.',
        'GPU_or_scientific_credit': 0})
    ref = {'path': path.relative_to(root).as_posix(), 'sha256': sha256(path), 'CPU_seconds': overhead}
    state['budget_used']['cpu_job_wall_hours'] += overhead/3600
    phase = state['forward_phases'][stage]
    phase['CPU_seconds_charged'] = (state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
    phase.setdefault('support_CPU_receipts', []).append(ref)
    state['updated_at'] = utcnow()
    atomic_json(root/'research/autonomy/state.json', state)
    latest = read_json(root/'research/autonomy/latest-continuation.json')
    latest.update(at=utcnow(), budget_snapshot=state['budget_used'], active_run_id=state['active_run_id'],
                  active_cost_not_finalized=False, active_job_identity=None)
    latest.setdefault(stage, {})['latest_controller_preparation_CPU'] = ref
    atomic_json(root/'research/autonomy/latest-continuation.json', latest)
