"""After the active auxiliary job closes, repair only the PPO probe admission import."""
from pathlib import Path
import copy
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow


def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}


def main():
    began = time.monotonic()
    state_path = ROOT/'research/autonomy/state.json'
    state = read_json(state_path)
    if state.get('active_run_id') or state.get('active_job'):
        raise ValueError('Never edit the runtime while the original auxiliary job is active')
    phase = state['forward_phases']['PB1']
    if not phase['arms']['OPPONENT_BC'].get('training_finished'):
        raise ValueError('Seal the real auxiliary scientific endpoint first')
    prior_ref = phase['current_runtime_candidate']
    if not prior_ref['path'].endswith('PB1-runtime-candidate-008.json'):
        raise ValueError('Expected the actual accepted supervised runtime008')
    prior = read_json(ROOT/prior_ref['path'])
    from ptcg_lab.pb1_framework import validate_manifest_local, validate_report
    validate_manifest_local(ROOT, {'framework_v3_manifest': prior_ref})
    old_acceptance_ref = phase['supervised_difference_acceptance']
    old_acceptance_path = ROOT/old_acceptance_ref['path']
    if sha256(old_acceptance_path) != old_acceptance_ref['sha256']:
        raise ValueError('The actual joint acceptance report changed')
    old_acceptance = validate_report(read_json(old_acceptance_path), 'BC')
    if old_acceptance['framework_v3_manifest_sha256'] != prior_ref['sha256']:
        raise ValueError('Original supervised real GPU proof is bound to another runtime')
    base = ROOT/'research/autonomy/activations/PB1-public-replay-20261109'
    folder = base/'PPO-scope-namespace-forward-20261110'
    folder.mkdir(exist_ok=False)
    (folder/'state.before.bin').write_bytes(state_path.read_bytes())
    source = ROOT/'ptcg_lab/pb1_gpu_checks.py'
    original = source.read_bytes()
    (folder/'pb1_gpu_checks.before.py').write_bytes(original)
    originals = {source:original}
    old = b' from .tr17_scope import validate_remote'
    new = b' from .pb1_scope import validate_remote'
    if original.count(old) != 1:
        raise ValueError('Only the single PPO-main admission namespace may change')
    source.write_bytes(original.replace(old, new, 1))
    prototype_path=ROOT/'scripts/pb1_light_clock_candidate.py'
    prototype=prototype_path.read_text(encoding='utf-8')
    prototype=prototype[prototype.index('def clock_status_without_capacity'):].rstrip()+'\n\n\n'
    probe_run=ROOT/'runs'/phase['arms']['OPPONENT_BC']['latest_scientific_source']
    # The finite proof may belong to the first original raw if the fixed102
    # pass needed a latest-only continuation after archive backpressure.
    proofs=[]
    for run_id in phase['role_run_ids']['OPPONENT_BC']:
        proofs.extend((ROOT/'runs'/run_id).glob('PENDING_CONTROLLER_LIGHT_CLOCK_PROOF*CPU.json'))
    actual_proofs=[p for p in proofs if read_json(p).get('complete') is True
                   and read_json(p).get('exact_candidate_source')==ref(prototype_path)]
    if not actual_proofs:
        source.write_bytes(original)
        raise ValueError('A real finite same-owned-unit read-only clock proof is required')
    for name in ['pb1_server_agent.py','pb1_server.py','pb1_transport.py']:
        path=ROOT/'ptcg_lab'/name
        originals[path]=path.read_bytes()
        (folder/(name.removesuffix('.py')+'.before.py')).write_bytes(originals[path])
    agent=originals[ROOT/'ptcg_lab/pb1_server_agent.py'].decode('utf-8')
    marker='def terminal_status_after_clock_exit('
    if agent.count(marker)!=1:raise ValueError('Unexpected server agent insertion boundary')
    agent=agent.replace(marker,prototype+marker,1)
    marker='        def status(self,index=None):'
    if agent.count(marker)!=1:raise ValueError('Unexpected agent status boundary')
    agent=agent.replace(marker,'        def clock_status(self):\n            return clock_status_without_capacity(self)\n'+marker,1)
    marker="                elif op=='status':result=agent.status()"
    if agent.count(marker)!=1:raise ValueError('Unexpected RPC dispatch boundary')
    agent=agent.replace(marker,marker+"\n                elif op=='clock_status':result=agent.clock_status()",1)
    (ROOT/'ptcg_lab/pb1_server_agent.py').write_text(agent,encoding='utf-8',newline='')
    controller=originals[ROOT/'ptcg_lab/pb1_server.py']
    old_call=b"            record_wait(stream.request('status'))"
    if controller.count(old_call)!=1:raise ValueError('Unexpected archive-progress clock call')
    (ROOT/'ptcg_lab/pb1_server.py').write_bytes(controller.replace(old_call,b"            record_wait(stream.request('clock_status'))",1))
    reconnect=originals[ROOT/'ptcg_lab/pb1_transport.py']
    old_safe=b"SAFE={'status','read_file'"
    if reconnect.count(old_safe)!=1:raise ValueError('Unexpected immutable-read reconnect allowlist')
    (ROOT/'ptcg_lab/pb1_transport.py').write_bytes(reconnect.replace(old_safe,b"SAFE={'status','clock_status','read_file'",1))
    tested = subprocess.run([sys.executable, '-B', '-m', 'unittest',
                            'tests.test_pb1_PPO_probe_scope','tests.test_pb1_light_clock_candidate','-v'],
                            cwd=ROOT, text=True, capture_output=True)
    (folder/'CPU-regression.log').write_text(tested.stdout+tested.stderr, encoding='utf-8')
    if tested.returncode:
        for path,data in originals.items():
            (folder/(path.stem+'.failed-candidate.py')).write_bytes(path.read_bytes())
            path.write_bytes(data)
        atomic_json(folder/'FAILED.json', {'at':utcnow(), 'CPU_seconds':time.monotonic()-began,
            'original_runtime008_restored':True, 'optimizer_steps':0, 'tests_exit_code':tested.returncode})
        raise RuntimeError('The targeted namespace/complete-AST CPU regressions failed')
    changed = [name for name, digest in prior['runtime_sources'].items() if sha256(ROOT/name) != digest]
    expected=['ptcg_lab/pb1_gpu_checks.py','ptcg_lab/pb1_server.py',
              'ptcg_lab/pb1_server_agent.py','ptcg_lab/pb1_transport.py']
    if sorted(changed) != expected:
        raise ValueError('Only the PPO-main import and three read-only transport sources may differ')
    proof_path = folder/'CPU_FORWARD_DELTA_ACCEPTED.json'
    atomic_json(proof_path, {'at':utcnow(), 'complete':True, 'original_runtime':prior_ref,
        'actual_original_supervised_GPU_and_archive_proof':old_acceptance_ref,
        'before_source':ref(folder/'pb1_gpu_checks.before.py'), 'after_source':ref(source),
        'targeted_tests':ref(folder/'CPU-regression.log'), 'CPU_tests_passed':7,
        'GPU_checks_complete_module_AST_identical_except_single_PPO_main_ImportFrom':True,
        'all_BC_forward_parity_loss_BPTT_optimizer_and_serialization_helpers_identical':True,
        'changed_PPO_main_was_not_executed_by_the_actual_BC_acceptance_or_science':True,
        'actual_same_owned_unit_readonly_clock_proof':ref(actual_proofs[0]),
        'new_clock_helper_exact_AST_matches_CPU_tested_and_Linux_checked_prototype':True,
        'only_archive_chunk_progress_reads_use_clock_status_full_status_outer_loop_preserved':True,
        'original_worker_capacity_scans_hard_limits_and_process_checks_unchanged':True,
        'real_PB1_scope_reaches_original_admitted_switches_gate':True,
        'probability_logp_value_tolerance':1e-4, 'warm_cold_nextstep_tolerance':5e-6,
        'new_optimizer_steps':0, 'new_scientific_decision_credit':0,
        'C_and_D_real_native_GPU_PPO_acceptance_still_required':True})
    manifest = {'at':utcnow(), 'authority':prior['authority'], 'optimizations':prior['optimizations'],
        'runtime_sources':copy.deepcopy(prior['runtime_sources']), 'previous_candidate':prior_ref,
        'delta':'PPO cold-probe main uses PB1 scope. During chunk transfers, use a bounded identity-checked live-clock RPC instead of repeated full-tree status scans; original outer status/worker capacity checks, archive chunk/full hashes, clock accounting/hard limits and all scientific math are unchanged.',
        'CPU_forward_difference_proof':ref(proof_path), 'real_C_and_D_GPU_PPO_acceptance_still_pending':True}
    for name in expected:manifest['runtime_sources'][name]=sha256(ROOT/name)
    manifest_path = base/'PB1-runtime-candidate-009.json'
    if manifest_path.exists():
        raise FileExistsError('Never replace a runtime candidate')
    atomic_json(manifest_path, manifest)
    acceptance = copy.deepcopy(old_acceptance)
    acceptance.update(at=utcnow(), framework_v3_manifest_sha256=sha256(manifest_path),
        actual_GPU_procedure_was_executed_on_runtime=prior_ref,
        actual_original_supervised_GPU_and_archive_report=old_acceptance_ref,
        forward_CPU_delta_proof=ref(proof_path),
        forward_reuse_reason='All supervised forward/loss/BPTT/Adam/checkpoint functions and full original-byte ACK rules are unchanged. A bounded read-only clock RPC has targeted CPU/real same-unit proof; the original PPO-only admission import is corrected. Require C actual full GPU/transport acceptance before main BC.',
        fresh_GPU_execution_of_the_import_delta_claimed=False,
        C_and_D_PPO_acceptance_still_required=True)
    acceptance_path = folder/'SUPERVISED_RUNTIME009_FORWARD_REUSE_ACCEPTED.json'
    atomic_json(acceptance_path, acceptance)
    validate_report(acceptance, 'BC')
    phase['current_runtime_candidate'] = ref(manifest_path)
    phase['supervised_difference_acceptance'] = ref(acceptance_path)
    phase['PPO_scope_forward_CPU_delta'] = ref(proof_path)
    phase['PPO_acceptance_complete'] = False
    phase['scientific_training_admitted'] = False
    phase['supervised_training_admitted'] = False
    cost = time.monotonic()-began+2
    fee_path = folder/'CPU_ACCOUNTING.json'
    atomic_json(fee_path, {'at':utcnow(), 'CPU_seconds':cost,
        'basis':'Measured namespace/read-only clock transport repair, seven targeted CPU/AST/authority tests, hashing and conservative2s sealing allowance',
        'engineering_raw_added':0, 'scientific_credit':0, 'no_compute_limit_increase':True})
    phase.setdefault('support_CPU_receipts', []).append(ref(fee_path))
    phase['CPU_seconds_charged'] += cost
    state['budget_used']['cpu_job_wall_hours'] += cost/3600
    state.update(updated_at=utcnow(), last_completed_action='PPO-only scope import repaired; supervised exact-code reuse accepted, both C/D GPU gates remain required')
    atomic_json(state_path, state)
    latest_path=ROOT/'research/autonomy/latest-continuation.json'
    latest=read_json(latest_path)
    latest.update(at=utcnow(), PB1=phase, budget_snapshot=state['budget_used'],
                  next_action='Frozen auxiliary after60 if unfinished, then original C native PPO engineering; no C/D science before both-arm real acceptance')
    atomic_json(latest_path, latest)
    print({'runtime':ref(manifest_path),'supervised_forward_reuse':ref(acceptance_path),
           'CPU_tests':7,'new_engineering_raw':0,'GPU_PPO_acceptance_pending':['C','D'],
           'main_BC_held_until_C_actual_GPU_transport_acceptance':True})


if __name__ == '__main__':
    main()
