"""Bounded handover after the original S0 closes, under the same chat."""
import sys
import time
from pathlib import Path
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow


def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}


def main():
    program = Path(sys.argv[1]).resolve()
    assert program.is_relative_to(ROOT)
    config = read_json(program)
    folder = program.parent
    old = config['handover_from']
    state_path = ROOT / 'research/autonomy/state.json'
    identity = {'pid': psutil.Process().pid, 'created': psutil.Process().create_time(),
                'at': utcnow(), 'status': 'waiting_for_original_S0_normal_close',
                'program': ref(program), 'previous_executor': old}
    atomic_json(folder / 'HANDOVER_WAITING.json', identity)
    try:
        assert read_json(state_path)['controller_thread_id'] == config['controller_thread_id']
        process = psutil.Process(old['pid'])
        assert abs(process.create_time() - old['created']) < .001
        while process.is_running():
            assert abs(process.create_time() - old['created']) < .001
            assert time.time() < config['handover_wait_deadline_unix']
            try:
                process.wait(timeout=10)
            except psutil.TimeoutExpired:
                continue
            break
        state = read_json(state_path)
        phase = state['forward_phases']['HS1']
        assert state['controller_thread_id'] == config['controller_thread_id']
        assert not state['active_run_id'] and not state.get('active_job')
        assert not (ROOT / 'research/autonomy/job.lock').exists()
        assert phase['search_finite_sequence'] == old
        stopped = ROOT / config['handover_stop_receipt']
        stop = read_json(stopped)
        assert stop['type'] == 'AssertionError' and stop['reason'] == 'Frozen search source changed'
        assert set(phase['search_completed']) == {'S0'}
        sealed = phase['search_completed']['S0']
        for key in ('metrics', 'series'):
            assert sha256(ROOT / sealed[key]['path']) == sealed[key]['sha256']
        metrics = read_json(ROOT / sealed['metrics']['path'])
        assert metrics['complete'] and metrics['candidate_id'] == 'S0' and metrics['series_returned'] == 410
        assert all(metrics['summary'][k] == 0 for k in ('errors', 'invalid_actions', 'internal_random_fallbacks', 'timeouts'))
        for binding in config['sources']:
            assert sha256(ROOT / binding['path']) == binding['sha256']
        proof = folder / 'HANDOVER_ACCEPTED.json'
        atomic_json(proof, {'at': utcnow(), 'previous_executor': old,
                    'old_wrapper_stop': ref(stopped), 'completed_original_S0': sealed,
                    'old_job_lock_released': True, 'only_S1_and_S2_remain': True,
                    'original_deadline_preserved': config['deadline_unix'] == old['deadline_unix'],
                    'same_controller': config['controller_thread_id']})
        phase.setdefault('search_finite_sequence_history', []).append(
            {'identity': old, 'stop_receipt': ref(stopped), 'handover': ref(proof)})
        phase['search_finite_sequence'] = None
        atomic_json(state_path, state)
        import hs1_search_sequence
        hs1_search_sequence.main()
    except BaseException as exc:
        atomic_json(folder / 'HANDOVER_STOPPED.json', {
            'at': utcnow(), 'type': type(exc).__name__, 'reason': str(exc)[:1200],
            'no_failed_game_or_original_run_replaced': True})
        raise


if __name__ == '__main__':
    main()
