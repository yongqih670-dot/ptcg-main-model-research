"""One original shared opponent pass, latest-only bounded continuations."""
from pathlib import Path
import os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

def main():
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2']
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Previous original job must be terminal')
    if not ph['arms']['OPPONENT_BC'].get('positive_optimizer_state_exists'):raise ValueError('Latest original positive state is required')
    cp=ROOT/'configs/pb2-opponent-bc-science-011.json'
    capacity=ROOT/'research/autonomy/activations/PB2-coverage-20261111/CAPACITY_OPPONENT011.json';receipt=read_json(capacity)
    if not receipt['can_start'] or receipt['source_config']!=ref(cp) or time.time()-receipt['at_server_unix']>300:
        raise ValueError('Fresh bound capacity needed before the first registration')
    folder=ROOT/'research/autonomy/activations/PB2-coverage-20261111/opponent-finite-executor-008';folder.mkdir(exist_ok=False)
    pinned={**read_json(ROOT/ph['current_runtime_candidate']['path'])['runtime_sources'],
        **{p:sha256(ROOT/p) for p in ['scripts/run_experiment.py','scripts/seal_PB2_supervised_endpoint.py',
            'scripts/prepare_PB2_supervised_continuation.py','scripts/pb2_capacity_preflight.py','scripts/pb2_opponent_finite_executor_008.py',
            'scripts/pb2_cpu_job.py','scripts/pb2_native_coverage.py']}}
    end=time.time()+24*3600;steps=[]
    atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'PID':os.getpid(),'created':psutil.Process().create_time(),'deadline_unix':end,
        'scope':'Latest-only fixed shared opponent993BO3 pass, up to3 normal-stop training segments, then up to3 bounded CPU segments for original fixed360 native development BO3. Main ownBC/C_D remain unfrozen; no disposable GPU acceptance.',
        'source_hashes':pinned,'maximum_training_raws':3,'requested_seconds_per_raw':21540,'same_original_full_state_after_any_positive_update':True})
    python=str(ROOT/'.venv/Scripts/python.exe')
    def execute(args,maximum,admin=False):
        if any(sha256(ROOT/p)!=digest for p,digest in pinned.items()):raise ValueError('Executed pinned source changed')
        state=read_json(sp)
        if state.get('active_run_id') or state.get('active_job'):raise ValueError('Only one original active job')
        began=time.monotonic();job=KillOnCloseJob()
        try:
            child=subprocess.Popen([python,'-X','utf8','-B',*args],cwd=ROOT);job.assign(child.pid)
            code=child.wait(timeout=min(maximum,end-time.time()))
        finally:job.close()
        steps.append({'at':utcnow(),'argv':args,'exit_code':code});atomic_json(folder/'PROGRESS.json',{'steps':steps})
        if admin:
            fee=folder/f'CPU-admin-{len(steps):03d}.json';cost=time.monotonic()-began+2
            atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'new_raw':0,'argv':args})
            state=read_json(sp);phase=state['forward_phases']['PB2'];state['budget_used']['cpu_job_wall_hours']+=cost/3600
            phase['support_CPU_receipts'].append(ref(fee));phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
            state['updated_at']=utcnow();atomic_json(sp,state)
        if code:raise RuntimeError('Original command failed; preserve case and fees, no automatic failure retry')
    try:
        for segment in range(3):
            if time.time()+22200>end:raise TimeoutError('Finite stage window cannot admit another full segment')
            phase=read_json(sp)['forward_phases']['PB2'];index=len(phase['role_run_ids']['OPPONENT_BC'])+1
            if segment:
                execute(['scripts/prepare_PB2_supervised_continuation.py','--role','OPPONENT_BC','--stop','993'],120,True)
                cp=ROOT/read_json(sp)['forward_phases']['PB2']['last_prepared_config']['path']
                out=folder/f'capacity-before-{index:03d}.json'
                execute(['scripts/pb2_capacity_preflight.py','--config',cp.relative_to(ROOT).as_posix(),'--output',out.relative_to(ROOT).as_posix()],120)
                if not read_json(out)['can_start']:raise RuntimeError('Actual filesystem capacity needs support before the next original segment')
            execute(['scripts/run_experiment.py','--config',cp.relative_to(ROOT).as_posix(),
                '--label',f'pb2-opponent-bc-science-{index:03d}','--research','--wall-seconds','21540','--hypothesis',
                'One shared zone/GRU policy adapter over34 exact decks, fixed993 wholeBO3/267724 nonforced one-pass targets; inherited Transformer fixed, fullGRU BPTT, no PPO credit'],21720)
            rid=read_json(sp)['forward_phases']['PB2']['role_run_ids']['OPPONENT_BC'][-1]
            execute(['scripts/seal_PB2_supervised_endpoint.py','--run',rid],180,True)
            sealed=read_json(ROOT/'runs'/rid/'SCIENTIFIC_SUPERVISED_ENDPOINT_SEALED.json')
            if sealed['complete']:
                for native_segment in range(3):
                    execute(['scripts/pb2_cpu_job.py','native','--seconds','1800'],1870)
                    native_path=ROOT/'research/autonomy/activations/PB2-coverage-20261111/native-development-v1/metrics.json'
                    if read_json(native_path)['complete']:break
                else:raise RuntimeError('Original native development rows retained; finite window needs another continuation')
                atomic_json(folder/'COMPLETE.json',{'at':utcnow(),'steps':steps,'shared_opponent993BO3_complete':True,'frozen_native360BO3_complete':True,'native_metrics':ref(native_path),'actual_endpoint':ref(ROOT/'runs'/rid/'SCIENTIFIC_SUPERVISED_ENDPOINT_SEALED.json'),
                    'next_action':'Read completed frozen360 native development results, choose own candidate and freeze main matchedBC/C_D from actual costs and challenge. No extra per-deck GPU acceptance.'})
                print({'complete':True,'run_id':rid,'actual_BO3':sealed['actual_complete_training_BO3'],'actual_nonforced':sealed['actual_nonforced_exposures']},flush=True)
                return
        raise RuntimeError('Latest positive source retained; finite executor reached its segment limit')
    except BaseException as exc:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'error':str(exc),'steps':steps,'all_original_states_fees_and_failures_preserved':True,'next_action':'Inspect real terminal/latest state and continue authorized route; never restart an original parent after positive updates'})
        raise

if __name__=='__main__':main()
