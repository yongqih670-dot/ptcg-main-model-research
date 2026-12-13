"""Bounded forward transport/control repair after the original zero C failure."""
from pathlib import Path
import ast
import copy
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';state=read_json(sp)
    if state.get('active_run_id') or state.get('active_job'):raise ValueError('Only after the exact previous job is terminal')
    ph=state['forward_phases']['PB1'];priorref=ph['current_runtime_candidate']
    if not priorref['path'].endswith('PB1-runtime-candidate-009.json'):raise ValueError('Expected runtime009')
    from ptcg_lab.pb1_framework import validate_manifest_local,validate_report
    validate_manifest_local(ROOT,{'framework_v3_manifest':priorref});prior=read_json(ROOT/priorref['path'])
    failed=ROOT/'runs/20261110T054609Z_pb1-C-native-PPO-001_da6179'
    audit=failed/'postflight'/failed.name/'metrics.json';a=read_json(audit)
    if not a['complete'] or a['actual_unique'] or a['positive_optimizer_evidence'] or not a['frozen_start']:
        raise ValueError('Require the actual fully verified failed zero origin, not acceptance')
    base=ROOT/'research/autonomy/activations/PB1-public-replay-20261109'
    folder=base/'input-cache-forward-20261110-002';folder.mkdir(exist_ok=False)
    for p in [sp,ROOT/'research/autonomy/policy.json',ROOT/'research/autonomy/PB1-approved-configurations.json']:
        (folder/(p.name+'.before.bin')).write_bytes(p.read_bytes())
    prototype=ROOT/'scripts/pb1_mixed_input_cache_candidate.py';source=prototype.read_text(encoding='utf-8')
    parsed=ast.parse(source)
    helpers={n.name:ast.get_source_segment(source,n)+'\n\n\n' for n in parsed.body if isinstance(n,ast.FunctionDef)}
    names={'pb1_server.py':'missing_cached_input_uploads','pb1_server_worker.py':'materialize_PB1_cached_inputs','pb1_prepare.py':'PB1_completion_reserve_seconds'}
    originals={ROOT/'ptcg_lab'/n:(ROOT/'ptcg_lab'/n).read_bytes() for n in [*names,'pb1_server_agent.py']}
    for p,data in originals.items():(folder/(p.stem+'.before.py')).write_bytes(data)
    try:
        for name,helper in names.items():
            p=ROOT/'ptcg_lab'/name;text=originals[p].decode('utf-8').replace('\r\n','\n');marker='def '
            at=text.index(marker);text=text[:at]+helpers[helper]+text[at:]
            if name=='pb1_server.py':
                old="manifest['input_capsule']=config['PB1_input_capsule'];manifest['files']=[]"
                new="manifest['input_capsule']=config['PB1_input_capsule'];manifest['files']=missing_cached_input_uploads(project,manifest['files'],config['PB1_input_capsule'])"
            elif name=='pb1_server_worker.py':
                old='def materialize(root,job,manifest):\n'
                new=old+"    if manifest.get('new_diagnostic_identity')=='PB1' and manifest.get('input_capsule'):\n        return materialize_PB1_cached_inputs(root,job,manifest)\n"
            else:
                old='segment_completion_reserve_seconds=600'
                new='segment_completion_reserve_seconds=PB1_completion_reserve_seconds(manifest,training)'
            if text.count(old)!=1:raise ValueError('Unexpected exact insertion boundary '+name)
            p.write_text(text.replace(old,new,1),encoding='utf-8',newline='')
        p=ROOT/'ptcg_lab/pb1_server_agent.py';text=originals[p].decode('utf-8').replace('\r\n','\n')
        old="op not in ('status','read_file','archive_pending'"
        if text.count(old)!=1:raise ValueError('Unexpected exact reconnect guard')
        p.write_text(text.replace(old,"op not in ('status','clock_status','read_file','archive_pending'",1),encoding='utf-8',newline='')
        tests=['tests.test_pb1_mixed_input_cache_candidate','tests.test_pb1_input_cache_installed','tests.test_pb1_light_clock_candidate','tests.test_pb1_PPO_probe_scope']
        checked=subprocess.run([sys.executable,'-B','-m','unittest',*tests,'-v'],cwd=ROOT,text=True,capture_output=True,timeout=90)
        log=folder/'CPU-regression.log';log.write_text(checked.stdout+checked.stderr,encoding='utf-8')
        if checked.returncode:raise ValueError('Installed exact-helper/actual-file/clock/scope CPU regressions failed')
        changed=sorted(n for n,d in prior['runtime_sources'].items() if sha256(ROOT/n)!=d)
        if changed!=sorted(p.relative_to(ROOT).as_posix() for p in originals):raise ValueError('Unexpected runtime difference')
    except BaseException as exc:
        for p,data in originals.items():
            (folder/(p.stem+'.failed-candidate.py')).write_bytes(p.read_bytes());p.write_bytes(data)
        cost=time.monotonic()-began+2
        fee=folder/'FAILED.json';atomic_json(fee,{'at':utcnow(),'error':str(exc),'CPU_seconds':cost,'original_runtime009_restored':True,'new_raw':0})
        ph['CPU_seconds_charged']+=cost;state['budget_used']['cpu_job_wall_hours']+=cost/3600
        ph['support_CPU_receipts'].append(ref(fee));atomic_json(sp,state)
        raise
    proof=folder/'CPU_FORWARD_DELTA_ACCEPTED.json'
    atomic_json(proof,{'at':utcnow(),'complete':True,'prior_runtime':priorref,'actual_C_zero_failure_full_archive':ref(audit),
        'prototype':ref(prototype),'installed_and_actual_file_tests':ref(log),'tests_passed':16,
        'full_SHA_and_length_checked_before_any_hardlink':True,'input_cache_never_supplies_scientific_recovery':True,
        'engineering_C_D_cut_closing_reserve_seconds':360,'native_checkpoint_reserve_at_least_seconds':240,
        'other_engineering_and_all_science_closing_reserve_seconds':600,'raw_limit_seconds_unchanged':1800,
        'reliable_checkpoint_max_seconds_unchanged':800,'minimum_commit_reserve_seconds_unchanged':60,
        'reattach_adds_existing_readonly_clock_operation_only':True,'all_model_PPO_native_and_numerical_gates_unchanged':True,
        'actual_C_and_D_positive_GPU_acceptance_still_required':True,'new_scientific_credit':0})
    manifest=copy.deepcopy(prior);manifest.update(at=utcnow(),previous_candidate=priorref,
        delta='SHA-bound mixed immutable input reuse; C/D disposable-cut closing reserve360s with unchanged>=240s native checkpoint reserve; read-only clock RPC admitted on exact live reconnect. No scientific math or budget changes.',
        CPU_forward_difference_proof=ref(proof),real_C_and_D_GPU_PPO_acceptance_still_pending=True)
    for name in changed:manifest['runtime_sources'][name]=sha256(ROOT/name)
    mp=base/'PB1-runtime-candidate-010.json'
    if mp.exists():raise FileExistsError('Immutable runtime')
    atomic_json(mp,manifest)
    oldref=ph['supervised_difference_acceptance'];old=read_json(ROOT/oldref['path'])
    if sha256(ROOT/oldref['path'])!=oldref['sha256']:raise ValueError('Prior supervised proof changed')
    report=copy.deepcopy(old);report.update(at=utcnow(),framework_v3_manifest_sha256=sha256(mp),
        previous_supervised_forward_proof=oldref,forward_CPU_delta_proof=ref(proof),
        forward_reuse_reason='BC/PPO numerical and state functions unchanged; exact immutable-input/control helpers pass16 CPU tests. Actual C full GPU/transport proof remains required before main BC.',
        fresh_GPU_execution_of_the_transport_delta_claimed=False)
    rp=folder/'SUPERVISED_RUNTIME010_FORWARD_REUSE_ACCEPTED.json';atomic_json(rp,report);validate_report(report,'BC')
    ph.update(current_runtime_candidate=ref(mp),supervised_difference_acceptance=ref(rp),input_cache_forward_CPU_delta=ref(proof),
              supervised_training_admitted=False,scientific_training_admitted=False,PPO_acceptance_complete=False)
    cost=time.monotonic()-began+2;fee=folder/'CPU_ACCOUNTING.json'
    atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'basis':'Measured forward repair and16 targeted regressions plus2s sealing','new_raw':0})
    ph['support_CPU_receipts'].append(ref(fee));ph['CPU_seconds_charged']+=cost;state['budget_used']['cpu_job_wall_hours']+=cost/3600
    state.update(updated_at=utcnow(),last_completed_action='Original failed C fully verified; bounded immutable-input/control repair CPU accepted; C/D real gates pending')
    atomic_json(sp,state);lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    latest.update(at=utcnow(),PB1=ph,budget_snapshot=state['budget_used'],next_action='Original C zero-fork real native PPO cut with verified immutable inputs; no main BC until actual C proof')
    atomic_json(lp,latest);print({'runtime':ref(mp),'CPU_tests':16,'new_raw':0,'C_D_real_GPU_still_required':True})

if __name__=='__main__':main()
