"""Sole tracked finite executor for the already frozen480/960 main BC stage."""
from pathlib import Path
import os,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob

def main():
    began=time.monotonic();state=read_json(ROOT/'research/autonomy/state.json');ph=state['forward_phases']['PB1']
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Before panel and its wrapper must be terminal')
    protocol=read_json(ROOT/ph['main_science_protocol']['path'])
    if protocol['BC_stop_points']['BC']!=[480,960] or protocol['PPO_effective_unique_decisions_per_arm']!=8192:
        raise ValueError('This finite executor only implements the already frozen480/960 route')
    before=[r for r in ph['evaluation_run_ids'] if read_json(ROOT/'runs'/r/'config.json').get('PB1_evaluation_case')=='main_BC_before']
    if len(before)!=1 or not read_json(ROOT/'runs'/before[0]/'metrics.json')['complete']:raise ValueError('Frozen actual before200 must finish first')
    if ph['arms']['BC'].get('positive_optimizer_state_exists'):raise ValueError('This executor begins the first original main BC only')
    folder=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/main-BC-finite-executor-001';folder.mkdir(exist_ok=False)
    scripts=['scripts/run_experiment.py','scripts/prepare_PB1_main_stage.py','scripts/prepare_PB1_auxiliary_stage.py',
        'scripts/prepare_PB1_supervised_continuation.py','scripts/seal_PB1_supervised_endpoint.py','scripts/pb1_evaluate.py',
        'scripts/pb1_main_BC_finite_executor.py']
    runtime=read_json(ROOT/ph['current_runtime_candidate']['path'])
    pinned={**runtime['runtime_sources'],**{name:sha256(ROOT/name) for name in scripts},
            ph['main_science_protocol']['path']:ph['main_science_protocol']['sha256']}
    deadline=time.time()+24*3600;steps=[];python=str(ROOT/'.venv/Scripts/python.exe')
    atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'PID':os.getpid(),'deadline_unix':deadline,'source_hashes':pinned,
        'scope':'Only original main BC480, fixed pilot200, latest-only960, fixed final200; no D engineering or C/D PPO',
        'no_new_Goal_chat_agent_service_scheduler_or_heartbeat':True,'training_raws_max':2,
        'no_automatic_compute_storage_or_raw_amendment':True})
    def execute(args,maximum):
        if any(sha256(ROOT/name)!=digest for name,digest in pinned.items()):raise ValueError('A pinned execution source changed')
        if time.time()+min(maximum,60)>deadline:raise TimeoutError('Finite stage safety window')
        current=read_json(ROOT/'research/autonomy/state.json')
        if current.get('active_job') or current.get('active_run_id'):raise ValueError('Previous actual job not reconciled')
        job=KillOnCloseJob()
        try:
            child=subprocess.Popen([python,'-B',*args],cwd=ROOT)
            job.assign(child.pid)
            code=child.wait(timeout=min(maximum,deadline-time.time()))
        finally:job.close()
        steps.append({'at':utcnow(),'argv':[python,'-B',*args],'exit_code':code})
        atomic_json(folder/'PROGRESS.json',{'steps':steps})
        if code:raise RuntimeError('Bounded stage stopped on original command failure; no retry or source restart')
    def stop(reason):
        atomic_json(folder/'BOUNDED_STOP.json',{'at':utcnow(),'reason':reason,'steps':steps,
            'original_latest_scientific_state_retained':True,'no_unregistered_continuation':True})
        print({'bounded_stage_stop':reason},flush=True)
    try:
        for stop_at in [480,960]:
            current=read_json(ROOT/'research/autonomy/state.json');phase=current['forward_phases']['PB1']
            if phase['raw_limits']['training']-len(phase['training_run_ids'])< (4 if stop_at==480 else 3):
                return stop('The full remaining fixed BC stops plus original C/D require a new directly confirmed training slot; no cap change')
            if stop_at==480:
                execute(['scripts/prepare_PB1_main_stage.py','--case','BC_initial'],120)
            else:execute(['scripts/prepare_PB1_supervised_continuation.py','--role','BC','--stop','960'],120)
            phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['PB1'];config_ref=phase['last_prepared_config']
            if sha256(ROOT/config_ref['path'])!=config_ref['sha256']:raise ValueError('Frozen latest configuration changed')
            index=len(phase['role_run_ids'].get('BC',[]))+1
            execute(['scripts/run_experiment.py','--config',config_ref['path'],'--label',f'pb1-main-bc-science-{index:03d}',
                '--research','--wall-seconds','28800','--hypothesis',f'One fixed qualified full-game main BC pass to registered stop{stop_at}; frozen cohort, full original BPTT/numerical gates, no PPO credit or model selection'],28920)
            phase=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['PB1'];rid=phase['role_run_ids']['BC'][-1]
            execute(['scripts/seal_PB1_supervised_endpoint.py','--run',rid],120)
            seal=read_json(ROOT/'runs'/rid/'SCIENTIFIC_SUPERVISED_ENDPOINT_SEALED.json')
            if seal['actual_complete_training_BO3']!=stop_at or not seal['stage_endpoint_reached']:
                return stop(f'Original positive main BC safely checkpointed before frozen stop{stop_at}; latest-only continuation needs a revised remaining-raw forecast before launch')
            if stop_at==960 and not seal['complete']:raise ValueError('The final full-pass seal must be complete')
            case='main_BC_pilot' if stop_at==480 else 'main_BC_final'
            execute(['scripts/prepare_PB1_main_stage.py','--case',case],120)
            config_ref=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['PB1']['last_prepared_config']
            execute(['scripts/run_experiment.py','--config',config_ref['path'],'--label','pb1-'+case.replace('_','-')+'-001',
                '--research','--wall-seconds','21600','--hypothesis','Frozen same-panel complete200 BO3 for the registered main BC endpoint; no checkpoint selection or sample extension'],21720)
        atomic_json(folder/'COMPLETE.json',{'at':utcnow(),'steps':steps,'fixed_full_main_BC960_and_both_registered_native_panels_complete':True,
            'D_real_engineering_and_C_D_PPO_not_started':True,'executor_wall_seconds':time.monotonic()-began})
        print({'fixed_main_BC_stage_complete':True,'D_and_PPO_still_held':True},flush=True)
    except BaseException as exc:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'error':str(exc),'steps':steps,'no_automatic_retry_or_parent_restart':True})
        raise

if __name__=='__main__':main()
