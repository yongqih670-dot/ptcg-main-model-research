"""Continue the sealed original BC480 to frozen960 and its fixed200 panel."""
from pathlib import Path
import os, subprocess, sys, time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob


def main():
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB1']
    if s.get('active_job') or s.get('active_run_id') or (ROOT/'research/autonomy/job.lock').exists():
        raise ValueError('Previous original job must be fully terminal')
    arm=ph['arms']['BC'];sealref=arm['latest_state_seal'];seal=read_json(ROOT/sealref['path'])
    if (sha256(ROOT/sealref['path'])!=sealref['sha256'] or arm.get('training_finished')
            or not arm['positive_optimizer_state_exists']
            or seal['actual_complete_training_BO3']!=480 or seal['actual_optimizer_steps']!=421):
        raise ValueError('Only the actual sealed latest original BC480/421 source')
    if len(ph['training_run_ids'])>=ph['raw_limits']['training']:
        raise ValueError('One already authorized training raw is required')
    cp=ROOT/'configs/pb1-main-bc-science-004.json';c=read_json(cp)
    if (sha256(cp)!='8aeeeefc87e725df264df17417744f3a8f79079de4723a964d1dde1e5b03b1a1'
            or c.get('PB1_fork_input') or c['source_run_id']!=arm['latest_scientific_source']):
        raise ValueError('Continue the original positive Adam/RNG/cursor; never restart a fork')
    capacity=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/BC480-resume-20261111/CAPACITY_MAIN004.json'
    admission=read_json(capacity)
    if (not admission['can_start'] or admission['source_config']['sha256']!=sha256(cp)
            or time.time()-admission['at_server_unix']>300):
        raise ValueError('Fresh same-config capacity admission required')
    proto=ph['main_science_protocol'];protocol=read_json(ROOT/proto['path'])
    if sha256(ROOT/proto['path'])!=proto['sha256'] or protocol['BC_stop_points']['BC']!=[480,960]:
        raise ValueError('Frozen endpoints changed')
    folder=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/main-BC-finite-executor-004'
    folder.mkdir(exist_ok=False)
    scripts=['scripts/run_experiment.py','scripts/prepare_PB1_main_stage.py',
        'scripts/prepare_PB1_auxiliary_stage.py','scripts/seal_PB1_supervised_endpoint.py',
        'scripts/pb1_evaluate.py','scripts/pb1_main_BC_finite_executor_004.py']
    pinned={**read_json(ROOT/ph['current_runtime_candidate']['path'])['runtime_sources'],
        **{p:sha256(ROOT/p) for p in scripts},proto['path']:proto['sha256']}
    python=str(ROOT/'.venv/Scripts/python.exe');limit=time.time()+24*3600;steps=[]
    atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'PID':os.getpid(),
        'process_created':psutil.Process().create_time(),'deadline_unix':limit,'source_hashes':pinned,
        'scope':'Latest original480/421 -> fixed960 -> native final200; no other training or engineering',
        'maximum_new_training_raws':1,'requested_per_training_raw_seconds':28740,
        'unchanged_original_maximum_seconds':28800,'no_automatic_retry_or_quota_amendment':True,
        'initial_actual_admission':{'path':capacity.relative_to(ROOT).as_posix(),'sha256':sha256(capacity)}})

    def execute(args,maximum,admin=False):
        if any(sha256(ROOT/p)!=h for p,h in pinned.items()):raise ValueError('Pinned source changed')
        state=read_json(sp)
        if state.get('active_run_id') or state.get('active_job'):raise ValueError('Only one active job')
        if time.time()+60>limit:raise TimeoutError('Finite stage safety window')
        began=time.monotonic();job=KillOnCloseJob()
        try:
            child=subprocess.Popen([python,'-B',*args],cwd=ROOT);job.assign(child.pid)
            code=child.wait(timeout=min(maximum,limit-time.time()))
        finally:job.close()
        steps.append({'at':utcnow(),'argv':args,'exit_code':code})
        atomic_json(folder/'PROGRESS.json',{'steps':steps})
        if admin:
            cost=time.monotonic()-began+2;fee=folder/f'CPU-admin-{len(steps):03d}.json'
            atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'GPU_seconds':0,'new_raw':0,'command':args})
            state=read_json(sp);phase=state['forward_phases']['PB1']
            if state.get('active_job') or state.get('active_run_id'):raise ValueError('Active child not terminal')
            state['budget_used']['cpu_job_wall_hours']+=cost/3600
            phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
            phase['support_CPU_receipts'].append({'path':fee.relative_to(ROOT).as_posix(),'sha256':sha256(fee)})
            state['updated_at']=utcnow();atomic_json(sp,state)
        if code:raise RuntimeError('Original command failed; no automatic retry or parent restart')

    try:
        execute(['scripts/run_experiment.py','--config',cp.relative_to(ROOT).as_posix(),
            '--label','pb1-main-bc-science-004','--research','--wall-seconds','28740','--hypothesis',
            'Latest original BC480/421 full Adam/RNG/input cursor to frozen960; no repeated optimization or PPO credit'],28920)
        rid=read_json(sp)['forward_phases']['PB1']['role_run_ids']['BC'][-1]
        execute(['scripts/seal_PB1_supervised_endpoint.py','--run',rid],120,True)
        endpoint=read_json(ROOT/'runs'/rid/'SCIENTIFIC_SUPERVISED_ENDPOINT_SEALED.json')
        if endpoint['actual_complete_training_BO3']!=960 or not endpoint['complete']:
            raise RuntimeError('Latest state preserved before complete960/validation; no extra raw admitted')
        execute(['scripts/prepare_PB1_main_stage.py','--case','main_BC_final'],120,True)
        cfg=read_json(sp)['forward_phases']['PB1']['last_prepared_config']
        if sha256(ROOT/cfg['path'])!=cfg['sha256']:raise ValueError('Fixed evaluation config changed')
        execute(['scripts/run_experiment.py','--config',cfg['path'],'--label','pb1-main-BC-final-001',
            '--research','--wall-seconds','21600','--hypothesis',
            'Frozen200 complete BO3 at fixed BC960 endpoint; no checkpoint selection or sample extension'],21720)
        atomic_json(folder/'COMPLETE.json',{'at':utcnow(),'steps':steps,
            'fixed_BC960_and_final200_complete':True,'D_engineering_and_C_D_PPO_not_started':True})
    except BaseException as exc:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'error':str(exc),'steps':steps,
            'all_original_states_failures_and_fees_retained':True,'no_automatic_retry_or_quota_increase':True})
        raise


if __name__=='__main__':main()
