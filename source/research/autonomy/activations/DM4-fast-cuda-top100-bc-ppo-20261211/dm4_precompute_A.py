"""Execute already-frozen A baseline slots while all authorized GPUs are busy."""
from concurrent.futures import ProcessPoolExecutor
import os
import shutil
import time

from dm4_activate import AUTONOMY, ROOT, STAGE, exclusive, idle, load, ref, save, utcnow, verify
from dm4_engineering_controller import LOCK, publish, rpc
from dm4_evaluate import ARMS, D1, endpoint, evaluate_one, freeze, initialize


def logical_bytes(folder):
    return sum(path.stat().st_size for path in folder.rglob('*') if path.is_file())


def main():
    state=idle()
    phase=state['forward_phases']['DM4']
    if phase['status']!='PPO_continuation_ready':
        raise ValueError('Early A baseline slots require a sealed scientifically incomplete endpoint and GPU wait')
    protocol=freeze()
    base=load(ROOT/'runs'/phase['accepted_engineering_run']/'DM4_ENGINEERING_PLAN.json')
    remote={key:base[key] for key in ('root','project_id','parent_source')}
    fixed=[task for task in protocol['A'] if task['arm'] in ARMS[:2]]
    if len(fixed)!=1280:
        raise ValueError('The original two frozen A baseline schedules must have exactly 1,280 slots')
    parent=load(ROOT/'agents/learned/dm3-D1-top100-ppo-endpoint/spec.json')
    specs={ARMS[0]:{'actor':{**parent,'id':ARMS[0]},'deck_sha256':D1,'energy':False},ARMS[1]:endpoint(phase,'BC')[0]}
    original=state['forward_phases']['DM3']
    roster=load(verify(original['opponent_policy_bindings']))['opponents_by_exact_prefix']
    opponents={key:roster[key] for key in dict.fromkeys(task['opponent_prefix'] for task in fixed)}
    for opponent in opponents.values():
        basepath=ROOT/opponent['path']
        for name,digest in opponent['files'].items():
            verify({'path':(basepath/name).relative_to(ROOT).as_posix(),'sha256':digest})
    folder=STAGE/'formal'/'A';folder.mkdir(parents=True,exist_ok=True)
    os.environ['DM3_CPU_DEADLINE']=str(time.time()+3600)
    os.environ['CUDA_VISIBLE_DEVICES']=''
    os.environ['OMP_NUM_THREADS']='1'
    case_start=time.monotonic()
    inputs=[task for task in fixed if not (folder/'accepted'/f"{task['id']}.json").exists()]
    for offset in range(0,len(inputs),64):
        if time.monotonic()-case_start>3300:
            break
        capacity=rpc(remote,'idle_probe',timeout=40)
        save(STAGE/'DM4_SCIENCE_LATEST_CAPACITY.json',capacity)
        if capacity['ready']:
            break
        if capacity['owned_running_jobs'] or shutil.disk_usage(ROOT).free<21*2**30:
            raise RuntimeError('Local A tranche requires an idle project and protected physical space')
        batch=inputs[offset:offset+64]
        began=time.monotonic();before_bytes=logical_bytes(folder)
        with LOCK.open('x',encoding='utf-8') as notice:
            notice.write(f'DM4 local frozen A baseline tranche pid={os.getpid()}\n')
        try:
            with ProcessPoolExecutor(max_workers=10,initializer=initialize,
                                     initargs=(str(folder),specs,opponents,ARMS[0])) as pool:
                completed=[row['task']['id'] for row in pool.map(evaluate_one,batch,chunksize=1)]
        finally:
            LOCK.unlink()
        if completed!=[task['id'] for task in batch]:
            raise ValueError('A baseline precomputation changed its frozen slots')
        spent=time.monotonic()-began
        growth=logical_bytes(folder)-before_bytes
        stats=phase.setdefault('A_baseline_prefix_accounting',{'CPU_seconds':0.,'logical_bytes':0,'source_slots':[]})
        stats['source_slots'].extend(completed);stats['CPU_seconds']+=spent;stats['logical_bytes']+=growth
        state['budget_used']['cpu_job_wall_hours']+=spent/3600
        state['budget_used']['new_workspace_artifacts_gib']+=growth/2**30
        save(folder/'PREFROZEN_BASELINES_PROGRESS.json',{'at':utcnow(),'schedule':ref(STAGE/'FROZEN_EVALUATION_SCHEDULE.json'),
                                                       'accepted_BO3':len(stats['source_slots']),'fixed_baseline_BO3':1280})
        publish(state,'Frozen A baseline slot receipts are sealed pending the complete PPO endpoint panel.')
        print({'sealed_A_baseline_BO3':len(stats['source_slots']),'required':1280},flush=True)


if __name__=='__main__':
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        main()
