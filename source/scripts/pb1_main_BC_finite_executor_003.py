"""Latest-only BC471 -> fixed480/panel -> fixed960/panel; two existing slots."""
from pathlib import Path
import os, subprocess, sys, time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob


def main():
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB1']
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Previous original source must be fully terminal')
    arm=ph['arms']['BC'];seal=read_json(ROOT/arm['latest_state_seal']['path'])
    if (not arm['positive_optimizer_state_exists'] or arm.get('training_finished')
            or seal['actual_complete_training_BO3']!=471 or seal['actual_optimizer_steps']!=413
            or sha256(ROOT/arm['latest_state_seal']['path'])!=arm['latest_state_seal']['sha256']):
        raise ValueError('Only the actual sealed471/413 latest original BC source')
    if ph['raw_limits']['training']-len(ph['training_run_ids'])<2:raise ValueError('Both already authorized BC slots required')
    cp=ROOT/'configs/pb1-main-bc-science-003.json';c=read_json(cp)
    if c.get('PB1_fork_input') or c['source_run_id']!=arm['latest_scientific_source']:
        raise ValueError('Original positive state must never restart from zero')
    capacity=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/BC471-resume-20261111/CAPACITY_MAIN003.json'
    admission=read_json(capacity)
    if not admission['can_start'] or admission['source_config']['sha256']!=sha256(cp) or time.time()-admission['at_server_unix']>300:
        raise ValueError('Fresh actual same-config admission required before registration')
    proto=ph['main_science_protocol'];protocol=read_json(ROOT/proto['path'])
    if sha256(ROOT/proto['path'])!=proto['sha256'] or protocol['BC_stop_points']['BC']!=[480,960]:raise ValueError('Frozen endpoints changed')
    folder=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/main-BC-finite-executor-003';folder.mkdir(exist_ok=False)
    scripts=['scripts/run_experiment.py','scripts/prepare_PB1_main_stage.py','scripts/prepare_PB1_auxiliary_stage.py',
        'scripts/prepare_PB1_supervised_continuation.py','scripts/seal_PB1_supervised_endpoint.py','scripts/pb1_evaluate.py',
        'scripts/pb1_capacity_preflight.py','scripts/pb1_main_BC_finite_executor_003.py']
    pinned={**read_json(ROOT/ph['current_runtime_candidate']['path'])['runtime_sources'],
        **{p:sha256(ROOT/p) for p in scripts},proto['path']:proto['sha256']}
    python=str(ROOT/'.venv/Scripts/python.exe');limit=time.time()+24*3600;steps=[]
    atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'PID':os.getpid(),'deadline_unix':limit,'source_hashes':pinned,
        'scope':'Only latest original471 ->480/pilot200 ->960/final200; no C/D science or new engineering',
        'maximum_new_training_raws':2,'requested_per_training_raw_seconds':28740,
        'unchanged_original_maximum_seconds':28800,'no_automatic_retry_budget_or_quota_amendment':True,
        'initial_actual_admission':{'path':capacity.relative_to(ROOT).as_posix(),'sha256':sha256(capacity)}})
    def execute(args,maximum,admin=False):
        if any(sha256(ROOT/p)!=h for p,h in pinned.items()):raise ValueError('Pinned executed source changed')
        state=read_json(sp)
        if state.get('active_run_id') or state.get('active_job'):raise ValueError('Only one active original job')
        if time.time()+60>limit:raise TimeoutError('Finite stage safety window')
        began=time.monotonic();job=KillOnCloseJob()
        try:
            child=subprocess.Popen([python,'-B',*args],cwd=ROOT);job.assign(child.pid)
            code=child.wait(timeout=min(maximum,limit-time.time()))
        finally:job.close()
        steps.append({'at':utcnow(),'argv':args,'exit_code':code});atomic_json(folder/'PROGRESS.json',{'steps':steps})
        if admin:
            cost=time.monotonic()-began+2;fee=folder/f'CPU-admin-{len(steps):03d}.json'
            atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'GPU_seconds':0,'new_raw':0,'command':args})
            state=read_json(sp);phase=state['forward_phases']['PB1']
            if state.get('active_job') or state.get('active_run_id'):raise ValueError('Cannot account over another active child')
            state['budget_used']['cpu_job_wall_hours']+=cost/3600
            phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
            phase['support_CPU_receipts'].append({'path':fee.relative_to(ROOT).as_posix(),'sha256':sha256(fee)})
            state['updated_at']=utcnow();atomic_json(sp,state)
        if code:raise RuntimeError('Original command failed; no automatic retry or parent restart')
    try:
        for stop in [480,960]:
            if stop==960:
                execute(['scripts/prepare_PB1_supervised_continuation.py','--role','BC','--stop','960'],120,True)
                config=read_json(sp)['forward_phases']['PB1']['last_prepared_config']
                if sha256(ROOT/config['path'])!=config['sha256']:raise ValueError('Latest continuation config changed')
                cp=ROOT/config['path']
                receipt=folder/'capacity-before-960.json'
                execute(['scripts/pb1_capacity_preflight.py','--config',cp.relative_to(ROOT).as_posix(),
                    '--output',receipt.relative_to(ROOT).as_posix()],120)
                if not read_json(receipt)['can_start']:raise RuntimeError('Actual capacity held before new raw; no cap changed')
            phase=read_json(sp)['forward_phases']['PB1'];index=len(phase['role_run_ids']['BC'])+1
            execute(['scripts/run_experiment.py','--config',cp.relative_to(ROOT).as_posix(),'--label',f'pb1-main-bc-science-{index:03d}',
                '--research','--wall-seconds','28740','--hypothesis',
                f'Only latest original full BC/Adam/RNG/input cursor to frozen stop{stop}; no repeated optimization or PPO credit'],28920)
            rid=read_json(sp)['forward_phases']['PB1']['role_run_ids']['BC'][-1]
            execute(['scripts/seal_PB1_supervised_endpoint.py','--run',rid],120,True)
            endpoint=read_json(ROOT/'runs'/rid/'SCIENTIFIC_SUPERVISED_ENDPOINT_SEALED.json')
            if endpoint['actual_complete_training_BO3']!=stop or not endpoint['stage_endpoint_reached']:
                raise RuntimeError('Original latest positive state sealed before fixed stop; continuation needs remaining-quota review')
            if stop==960 and not endpoint['complete']:raise RuntimeError('Latest trained cursor preserved; final fixed validation incomplete')
            case='main_BC_pilot' if stop==480 else 'main_BC_final'
            execute(['scripts/prepare_PB1_main_stage.py','--case',case],120,True)
            cfg=read_json(sp)['forward_phases']['PB1']['last_prepared_config']
            execute(['scripts/run_experiment.py','--config',cfg['path'],'--label','pb1-'+case.replace('_','-')+'-001',
                '--research','--wall-seconds','21600','--hypothesis','Frozen200 complete BO3 at the registered BC endpoint; no selection or extension'],21720)
        atomic_json(folder/'COMPLETE.json',{'at':utcnow(),'steps':steps,'fixed_BC960_and_pilot_final_panels_complete':True,
            'D_engineering_and_C_D_PPO_not_started':True})
    except BaseException as exc:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'error':str(exc),'steps':steps,'all_original_states_failures_and_fees_retained':True,
            'no_automatic_retry_or_quota_increase':True});raise


if __name__=='__main__':main()
