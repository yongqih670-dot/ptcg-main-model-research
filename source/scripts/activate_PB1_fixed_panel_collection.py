"""Reuse the actual C GPU proof after a terminal-only collection correction."""
from pathlib import Path
import ast,copy,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';state=read_json(sp);ph=state['forward_phases']['PB1']
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Only after the exact C raw is terminal')
    priorref=ph['current_runtime_candidate']
    if not priorref['path'].endswith('PB1-runtime-candidate-010.json'):raise ValueError('Expected exact runtime010')
    from ptcg_lab.pb1_framework import validate_manifest_local,validate_report
    validate_manifest_local(ROOT,{'framework_v3_manifest':priorref});prior=read_json(ROOT/priorref['path'])
    cref=ph['PPO_arm_difference_acceptance']['C'];c=read_json(ROOT/cref['path'])
    if sha256(ROOT/cref['path'])!=cref['sha256'] or c['framework_v3_manifest_sha256']!=priorref['sha256']:raise ValueError('Actual C source proof changed')
    validate_report(c,'C')
    base=ROOT/'research/autonomy/activations/PB1-public-replay-20261109';folder=base/'fixed-panel-terminal-collection-forward-20261110';folder.mkdir(exist_ok=False)
    (folder/'state.before.bin').write_bytes(sp.read_bytes());p=ROOT/'ptcg_lab/pb1_server.py';original=p.read_bytes()
    (folder/'pb1_server.before.py').write_bytes(original)
    prototype=ROOT/'scripts/pb1_fixed_panel_collection_candidate.py';source=prototype.read_text(encoding='utf-8')
    helper=ast.get_source_segment(source,next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)))+'\n\n\n'
    text=original.decode('utf-8');at=text.index('def ');text=text[:at]+helper+text[at:]
    old="                            archive_small(name,name,maximum=4*2**20,optional=name.startswith(('PB1-frozen','PB1-new-GPU')))"
    if text.count(old)!=1:raise ValueError('Reviewed terminal-only collection boundary changed')
    text=text.replace(old,"                            if skip_PB1_inapplicable_selfplay_report(manifest,name):continue\n"+old,1)
    p.write_text(text,encoding='utf-8',newline='')
    checked=subprocess.run([sys.executable,'-B','-m','unittest','tests.test_pb1_fixed_panel_collection','-v'],cwd=ROOT,text=True,capture_output=True,timeout=45)
    log=folder/'CPU-regression.log';log.write_text(checked.stdout+checked.stderr,encoding='utf-8')
    cost=time.monotonic()-began+10
    fee=folder/'CPU_ACCOUNTING.json';atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,
        'measured_forward_fix_and_three_actual_file_AST_scope_tests_plus2s_sealing':cost-8,
        'prior_inert_main_D_pilot_preparation_and_syntax_checks_conservative_seconds':8,'new_raw':0})
    ph['CPU_seconds_charged']+=cost;ph['support_CPU_receipts'].append(ref(fee));state['budget_used']['cpu_job_wall_hours']+=cost/3600
    if checked.returncode:
        (folder/'failed-candidate.py').write_bytes(p.read_bytes());p.write_bytes(original);atomic_json(sp,state)
        raise ValueError('Terminal-only actual-file and full-module AST tests failed; runtime010 restored')
    changed=[n for n,d in prior['runtime_sources'].items() if sha256(ROOT/n)!=d]
    if changed!=['ptcg_lab/pb1_server.py']:raise ValueError('Only the terminal report collection client may change')
    proof=folder/'TERMINAL_COLLECTION_CPU_DELTA_ACCEPTED.json';atomic_json(proof,{'at':utcnow(),'complete':True,
        'actual_GPU_C_report':cref,'actual_original_failure_and_same_raw_completion':c['actual_CPU_archive_proof'],
        'prototype':ref(prototype),'tests':ref(log),'tests_passed':3,
        'complete_client_module_AST_identical_except_one_selector_and_one_terminal_continue':True,
        'every_real_numerical_BPTT_cold_checkpoint_and_input_proof_still_required':True,
        'obsolete_selfplay_report_not_generated_by_fixed_policy_deck_panel':True,
        'all_GPU_worker_sources_and_numerical_functions_exact':True,'new_GPU_execution_claimed':False,'new_raw':0})
    manifest=copy.deepcopy(prior);manifest.update(at=utcnow(),previous_candidate=priorref,
        delta='Terminal client omits only the inapplicable legacy selfplay report for a verified PB1 fixed policy/deck panel. Actual C GPU/BPTT/cold proof reused unchanged; every applicable report remains required.',
        CPU_forward_difference_proof=ref(proof),real_C_and_D_GPU_PPO_acceptance_still_pending=['D'])
    manifest['runtime_sources']['ptcg_lab/pb1_server.py']=sha256(p);mp=base/'PB1-runtime-candidate-011.json'
    if mp.exists():raise FileExistsError('Immutable runtime')
    atomic_json(mp,manifest)
    forward=copy.deepcopy(c);forward.update(at=utcnow(),framework_v3_manifest_sha256=sha256(mp),
        actual_GPU_procedure_was_executed_on_runtime=priorref,actual_original_GPU_acceptance=cref,
        terminal_only_CPU_forward_delta=ref(proof),fresh_GPU_execution_of_terminal_client_delta_claimed=False)
    cp=folder/'C_RUNTIME011_FORWARD_REUSE_ACCEPTED.json';atomic_json(cp,forward);validate_report(forward,'C')
    bref=ph['supervised_difference_acceptance'];bc=read_json(ROOT/bref['path'])
    if sha256(ROOT/bref['path'])!=bref['sha256']:raise ValueError('Actual supervised forward proof changed')
    bc.update(at=utcnow(),framework_v3_manifest_sha256=sha256(mp),prior_forward_supervised_reuse=bref,
        actual_current_runtime_C_GPU_transport_acceptance=ref(cp),terminal_only_CPU_forward_delta=ref(proof),
        fresh_GPU_execution_of_terminal_client_delta_claimed=False)
    bp=folder/'SUPERVISED_RUNTIME011_FORWARD_REUSE_ACCEPTED.json';atomic_json(bp,bc);validate_report(bc,'BC')
    ph.update(current_runtime_candidate=ref(mp),supervised_difference_acceptance=ref(bp),supervised_training_admitted=True,
        scientific_training_admitted=False,PPO_acceptance_complete=False)
    ph['PPO_arm_difference_acceptance']['C']=ref(cp)
    state.update(updated_at=utcnow(),last_completed_action='C actual acceptance retained; terminal-only fixed-panel collection correction CPU accepted; main BC admitted, D/PPO held')
    atomic_json(sp,state);lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    latest.update(at=utcnow(),PB1=ph,budget_snapshot=state['budget_used'],
        next_action='Measured main protocol/before panel and original main BC within existing caps; raw12-only user question pending for future D engineering')
    atomic_json(lp,latest);print({'runtime':ref(mp),'C_original_GPU_reused':cref,'CPU_tests':3,'new_raw':0,'D_real_GPU_still_required':True})
if __name__=='__main__':main()
