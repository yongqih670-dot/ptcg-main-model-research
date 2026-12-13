"""One finite serial executor for frozen C/D acceptance and genuine training."""
from pathlib import Path
import math,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.freeze_PB2_main_scheme import ref


def main():
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2']
    assert not s.get('active_job') and not s.get('active_run_id') and ph['main_science_protocol'] and ph['arms']['BC']['training_finished']
    index=1
    while (ROOT/'research/autonomy/activations/PB2-coverage-20261111'/('main-finite-executor-'+str(index).zfill(3))).exists():index+=1
    folder=ROOT/'research/autonomy/activations/PB2-coverage-20261111'/('main-finite-executor-'+str(index).zfill(3));folder.mkdir(exist_ok=False)
    scripts=['scripts/run_experiment.py','scripts/accept_PB2_PPO_case.py','scripts/prepare_PB2_PPO_science.py','scripts/prepare_PB2_PPO_continuation.py','scripts/seal_PB2_PPO_endpoint.py','scripts/pb2_capacity_preflight.py','scripts/pb2_main_registration.py','scripts/freeze_PB2_main_scheme.py','scripts/pb2_main_finite_executor.py','scripts/prepare_PB2_exact_input_delivery.py']
    pinned={**read_json(ROOT/ph['current_runtime_candidate']['path'])['runtime_sources'],**{name:sha256(ROOT/name) for name in scripts}}
    end=time.time()+72*3600;steps=[];python=str(ROOT/'.venv/Scripts/python.exe')
    atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'PID':os.getpid(),'created':psutil.Process().create_time(),'deadline_unix':end,'source_hashes':pinned,
        'scope':'At most two original C/D disposable GPU cuts, then serial original zero/latest-only C/D fixed32768 each, at most3 normal-stop science segments per arm. Failures halt for actual diagnosis; no automatic failed-case retry. Final frozen native/offline evaluation remains mandatory after both endpoints.',
        'inherited_BC960_not_retrained':True,'new_Goal_chat_agent_heartbeat':False,'original_Goal_and_NT1_paused':True})
    def execute(argv,maximum,admin=False):
        assert all(sha256(ROOT/name)==digest for name,digest in pinned.items()),'Pinned source changed'
        state=read_json(sp);assert not state.get('active_job') and not state.get('active_run_id')
        began=time.monotonic();job=KillOnCloseJob();code=None
        try:
            child=subprocess.Popen([python,'-X','utf8','-B',*argv],cwd=ROOT);job.assign(child.pid);code=child.wait(timeout=min(maximum,end-time.time()))
        finally:
            job.close()
            if admin:
                cost=time.monotonic()-began+2;fee=folder/('CPU-admin-'+str(len(steps)+1).zfill(3)+'.json')
                atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'argv':argv,'exit_code':code,'new_raw':0})
                state=read_json(sp);phase=state['forward_phases']['PB2'];state['budget_used']['cpu_job_wall_hours']+=cost/3600;phase['support_CPU_receipts'].append(ref(fee));phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600;state['updated_at']=utcnow();atomic_json(sp,state)
        steps.append({'at':utcnow(),'argv':argv,'exit_code':code});atomic_json(folder/'PROGRESS.json',{'steps':steps})
        if code:raise RuntimeError('Original command failed; preserve its state, case and fees for diagnosis')
    def capacity(config,label):
        target=folder/('capacity-'+label+'.json');execute(['scripts/pb2_capacity_preflight.py','--config',config,'--output',target.relative_to(ROOT).as_posix()],180)
        assert read_json(target)['can_start'],'Actual owned capacity needs support before any new registration'
    def continuation_budget():
        state=read_json(sp);phase=state['forward_phases']['PB2'];policy_path=ROOT/'research/autonomy/policy.json';policy=read_json(policy_path)
        unfinished=[r for r in ['C','D'] if not phase['arms'][r].get('training_finished')]
        need=math.ceil(1.3*len(unfinished));train=max(phase['raw_limits']['training'],len(phase['training_run_ids'])+need)
        research=max(policy['budget']['executed_research_experiments_max'],state['budget_used']['executed_research_experiments']+need+math.ceil(1.3*5)+6)
        if train!=phase['raw_limits']['training'] or research!=policy['budget']['executed_research_experiments_max']:
            receipt=folder/('AUTO-continuation-'+str(len(steps)).zfill(3)+'.json')
            atomic_json(receipt,{'at':utcnow(),'authority':phase['authority'],'measured_unfinished_arms':unfinished,'remaining_training_raws_with30pct_margin':need,
                'old_training_cap':phase['raw_limits']['training'],'new_training_cap':train,'old_research_cap':policy['budget']['executed_research_experiments_max'],'new_research_cap':research,
                'fixed32768_science_and_final8GPU12CPU6raw_unchanged':True})
            phase['raw_limits']['training']=train;policy['budget']['executed_research_experiments_max']=research;phase['budget_amendments'].append(ref(receipt));atomic_json(policy_path,policy);atomic_json(sp,state)
    try:
        for role in ['C','D']:
            phase=read_json(sp)['forward_phases']['PB2']
            if role in phase['PPO_arm_difference_acceptance']:continue
            assert end-time.time()>24*3600+300
            if role=='D':
                execute(['scripts/prepare_PB2_exact_input_delivery.py','--role','D'],180)
                phase=read_json(sp)['forward_phases']['PB2']
            cp=phase['prepared_PPO_engineering'][role]['path'];capacity(cp,role+'-engineering')
            ordinal=len(phase['engineering_run_ids'])+1
            engineering_seconds=read_json(ROOT/cp)['training_wall_seconds']
            execute(['scripts/run_experiment.py','--config',cp,'--label','pb2-'+role+'-native-PPO-'+str(ordinal).zfill(3),'--wall-seconds',str(engineering_seconds),'--hypothesis','Disposable real '+role+' whole-native PPO/cold cut; no scientific credit or engineering weight adoption'],24*3600+180)
            rid=read_json(sp)['forward_phases']['PB2']['engineering_run_ids'][-1]
            execute(['scripts/accept_PB2_PPO_case.py','--run',rid],180)
        assert read_json(sp)['forward_phases']['PB2']['PPO_acceptance_complete']
        for role in ['C','D']:
            for segment in range(3):
                phase=read_json(sp)['forward_phases']['PB2'];arm=phase['arms'][role]
                if arm.get('training_finished'):break
                assert end-time.time()>24*3600+300
                continuation_budget()
                if arm.get('positive_optimizer_state_exists'):execute(['scripts/prepare_PB2_PPO_continuation.py','--role',role],180,True)
                else:execute(['scripts/prepare_PB2_PPO_science.py','--role',role],180,True)
                phase=read_json(sp)['forward_phases']['PB2'];cp=phase['last_prepared_config']['path'];ordinal=len(phase['role_run_ids'].get(role,[]))+1
                capacity(cp,role+'-science-'+str(ordinal).zfill(3))
                execute(['scripts/run_experiment.py','--config',cp,'--label','pb2-'+role+'-PPO-science-'+str(ordinal).zfill(3),'--research','--wall-seconds','28800',
                         '--hypothesis','Frozen '+role+' original zero/latest state to32768 effective unique; identical fixed opponents/PPO/fresh equal Adam and seed, full GRU BPTT, no engineering states or test selection'],24*3600+180)
                rid=read_json(sp)['forward_phases']['PB2']['role_run_ids'][role][-1]
                execute(['scripts/seal_PB2_PPO_endpoint.py','--run',rid],180,True)
            assert read_json(sp)['forward_phases']['PB2']['arms'][role]['training_finished'],'Latest full state preserved; finite normal-stop segment bound reached'
        phase=read_json(sp)['forward_phases']['PB2'];atomic_json(folder/'BOTH_TRAINING_ENDPOINTS_COMPLETE_EVALUATION_PENDING.json',{'at':utcnow(),'C':phase['arms']['C']['latest_state_seal'],'D':phase['arms']['D']['latest_state_seal'],'frozen_final_protocol':phase['main_science_protocol'],'final_native_and_unopened500_not_yet_completed':True,'steps':steps})
        ready_path=ROOT/'research/autonomy/activations/PB2-coverage-20261111/FINAL_EVALUATION_DRIVER_READY.json'
        if ready_path.exists():
            ready=read_json(ready_path);entry=ready['entry']
            assert ready['authority']==phase['authority'] and ready['frozen_science_protocol']==phase['main_science_protocol']
            assert entry['path'].startswith('scripts/pb2_') and entry['path'].endswith('.py') and '..' not in Path(entry['path']).parts and sha256(ROOT/entry['path'])==entry['sha256']
            execute([entry['path']],min(48*3600,end-time.time()))
            print({'C_D_training_complete':True,'frozen_final_evaluation_driver_finished':True},flush=True)
        else:print({'C_D_training_complete':True,'final_frozen_evaluation_pending':True},flush=True)
    except BaseException as exc:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'error':str(exc),'steps':steps,'original_full_states_fees_and_failures_retained':True,'no_parent_restart_or_failed_case_retry':True});raise


if __name__=='__main__':main()
