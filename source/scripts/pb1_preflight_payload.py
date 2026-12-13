"""Read-only registered config/input gates and full-data metadata wire profile."""
from pathlib import Path
import argparse
import base64
import hashlib
import json
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pb1_scope import validate_stage
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.pb1_server import input_objects, trial_source_files
from ptcg_lab.pb1_server_agent import pack_initialization, unpack_initialization
from ptcg_lab.pb1_framework import manifest_fields


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--proposal-only', action='store_true',
        help='Profile a registered candidate while preserving a confirmed exhausted raw gate; never admits a job')
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError('Prelaunch evidence is immutable')
    state = read_json(ROOT/'research/autonomy/state.json')
    policy = read_json(ROOT/'research/autonomy/policy.json')
    config = read_json(args.config)
    original_raw_admitted = True
    try:
        validate_stage(ROOT, config, policy, state, False, False)
    except ValueError as error:
        if not args.proposal_only or 'raw allowance exhausted' not in str(error):
            raise
        original_raw_admitted = False
    validate_shared_server_job(ROOT, config, state)
    objects, mapping, training, _ = input_objects(ROOT, ROOT, config)
    fork = config['PB1_fork_input']
    objects[fork['sha256']] = ROOT/fork['path']
    mapping.append({'path': 'inputs/PB1-fork.pt', 'sha256': fork['sha256'], 'bytes': fork['bytes']})
    manifest = {'schema_version': 1, 'mode': 'derived_scientific', 'new_diagnostic_identity': 'PB1',
        'files': [{'file': key+'.blob', 'sha256': key, 'bytes': path.stat().st_size, 'expanded_bytes': 0}
                  for key, path in objects.items()], 'file_map': mapping, 'training_config': training,
        'PB1_arm': config['PB1_arm'], 'PB1_fork_input': fork,
        'server_resource_profile': config['server_resource_profile'],
        'active_clock_scope': {'spec': config['active_clock'], 'profile_only_not_ticket': True},
        'TR13_runtime_scope': {'authorization': config['PB1_authorization'], 'absolute_unique_target': 0,
            'CPU_quota_cores': 4, 'memory_max_bytes': 48*2**30, 'execution_limit_seconds': 1800,
            'maximum_reliable_commit_gap_seconds': 800, 'commit_reserve_seconds': 60,
            'learning_role': config['PB1_learning_role'], 'engineering_only': True,
            'total_new_server_growth_ceiling_bytes': 12*2**30, 'reserved_future_growth_bytes': 2*2**30,
            'frozen_input_manifest_sha256': config['PB1_frozen_input_manifest']['sha256']},
        **manifest_fields(ROOT, config)}
    raw = json.dumps(manifest, ensure_ascii=False, separators=(',', ':')).encode()
    files = trial_source_files(ROOT, ROOT, config)
    payload = {name: {'base64': base64.b64encode(data).decode(), 'sha256': hashlib.sha256(data).hexdigest()}
               for name, data in files.items()}
    initial = {'mode': 'derived_scientific', 'project_id': config['project_id'],
        'run_id': 'PB1-prelaunch-fixture-only', 'files': payload,
        'manifest_sha256': hashlib.sha256(raw).hexdigest(), 'manifest_base64': base64.b64encode(raw).decode()}
    packed = pack_initialization(initial)
    if unpack_initialization(packed) != initial:
        raise ValueError('Original source/manifest initialization bytes changed')
    wire = len(json.dumps({'operation': 'initialize', 'parameters': packed}, separators=(',', ':')).encode())
    # The exact launch adds tiny clock/identity/wrapper fields. Reserve64KiB
    # beyond this full input-map/source profile; request() enforces1MiB again.
    if wire+65536 >= 1024**2:
        raise ValueError('Full-data initialization plus64KiB closing headroom exceeds original1MiB wire bound: '+str(wire))
    atomic_json(args.output, {'at': utcnow(), 'complete': True,
        'config': {'path': args.config.as_posix(), 'sha256': sha256(args.config)},
        'role': config['PB1_learning_role'], 'registered_source_input_and_resource_gates_pass': True,
        'proposal_only': args.proposal_only, 'original_raw_admission_gate_passed': original_raw_admitted,
        'preflight_script_sha256': sha256(__file__),
        'full_original_manifest_bytes_profile': len(raw), 'compressed_initialization_wire_bytes_profile': wire,
        'wire_bound1MiB_and64KiB_extra_profile_headroom_verified': True,
        'exact_original_manifest_and_source_metadata_roundtrip': True,
        'unique_input_objects': len(objects), 'unique_input_bytes': sum(p.stat().st_size for p in objects.values()),
        'no_remote_write_GPU_launch_or_updates': True})
    print(read_json(args.output))


if __name__ == '__main__':
    main()
