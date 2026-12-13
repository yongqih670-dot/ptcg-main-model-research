"""Frozen local native BO3 gate and independent DM4 endpoint panels."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import os
import shutil
import time

import numpy as np

from dm4_activate import AUTONOMY, DM3, PARENT_SHA, ROOT, STAGE, exclusive, idle, load, ref, save, utcnow, verify
from dm4_engineering_controller import LOCK, publish
from dm2_evaluate import counts, interval, resample
from dm3_common import D1, HOLDOUT, PANEL_A, deck, deck_hash
import dm3_evaluate as original


ARMS=('DM3_D1','DM4_BC','DM4_D1')
PLAN=STAGE/'FROZEN_EVALUATION_SCHEDULE.json'


def freeze():
    if PLAN.exists():
        return load(PLAN)
    legacy=DM3/'FROZEN_EVALUATION_SCHEDULE.json'
    frozen=load(legacy)
    mapping=dict(zip(('DM2_INCUMBENT','DM3_D1','DM3_D1_ENERGY_V2'),ARMS,strict=True))
    result={'at':utcnow(),'DM3_reference_schedule':ref(legacy),'native_seed_exposed':False,'A_counts':frozen['A_counts'],
            'A_total_Top30_appearances':frozen['A_total_Top30_appearances'],'bootstrap_repetitions':20000,
            'C_selection_rule':'Choose the literal A+B macro-score leader; if gap <0.003 choose DM4_D1.',
            'C_ids':{'DM3_D1':32000000,'DM2_INCUMBENT':33000000},
            'BC_gate':original.schedule('C',(D1[:12],),('DM4_BC',),100,29500000)}
    for panel in ('A','B'):
        result[panel]=[{**task,'arm':mapping[task['arm']]} for task in frozen[panel]]
    if (len(result['A']),len(result['B']),len(result['BC_gate']))!=(1920,1440,200):
        raise ValueError('DM4 schedule differs from the original fixed cell sizes')
    save(PLAN,result)
    return result


def endpoint(phase,kind):
    result=load(verify(phase[kind+'_endpoint_result']))
    actor=ARMS[1 if kind=='BC' else 2]
    filename='dm4-BC-endpoint' if kind=='BC' else 'dm4-D1-ppo-endpoint'
    path=ROOT/'agents/learned'/filename
    row=result['selected_endpoint'] if kind=='BC' else {
        **result['endpoint'],'run_id':phase[kind+'_endpoint_result']['path'].split('/')[1]}
    model=ROOT/'runs'/row['run_id']/'archive'/row['path']
    if ref(model)['sha256']!=row['sha256']:
        raise ValueError('Exact returned scientific endpoint object differs')
    before=ROOT/'agents/learned/dm3-D1-top100-ppo-endpoint'
    original_spec=load(before/'spec.json')
    if not path.exists():
        path.mkdir()
        inputs=[before/'deck.csv']
        inputs.extend(source for package in ('data','ptcg') for source in (before/package).rglob('*')
                      if source.is_file() and '__pycache__' not in source.parts and source.suffix!='.pyc')
        for source in inputs:
            target=path/source.relative_to(before)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,target)
        shutil.copyfile(model,path/'model.pt')
        files={source.relative_to(path).as_posix():ref(source)['sha256'] for source in path.rglob('*') if source.is_file()}
        document={**original_spec,'id':actor,'path':path.relative_to(ROOT).as_posix(),'model_sha256':row['sha256'],
                  'exact_deck_sha256':D1,'files':files,'DM4_scientific_origin':phase[kind+'_endpoint_result'],'pure_actor':True}
        save(path/'spec.json',document)
    spec=load(path/'spec.json')
    if spec['model_sha256']!=row['sha256'] or ref(path/'model.pt')['sha256']!=row['sha256'] or deck_hash(deck(path/'deck.csv'))!=D1:
        raise ValueError('DM4 isolated endpoint identity changed')
    return {'actor':spec,'deck_sha256':D1,'energy':False},row


def initialize(path,specs,opponents,target):
    original.INCUMBENT=target
    original.RULES={key:value for key,value in original.RULES.items() if key=='DM2_INCUMBENT'}
    original.init_worker(path,specs,opponents)


def evaluate_one(task):
    if shutil.disk_usage(ROOT).free<(20*2**30+256*2**20):
        raise OSError('DM4 official replay admission would cross the physical disk reserve')
    return original.evaluate(task)


def run_grid(tasks,specs,opponents,folder,target,workers):
    index=folder/'RESULT_INDEX.json'
    if index.exists():
        rows=load(index)
        if [row['task'] for row in rows]!=tasks:
            raise ValueError('The already accepted local evaluation schedule differs')
        for row in rows:
            verify(row['series']); verify(row['replay'])
        return rows
    folder.mkdir(parents=True,exist_ok=True)
    started=time.monotonic();rows=[]
    with ProcessPoolExecutor(max_workers=workers,initializer=initialize,initargs=(str(folder),specs,opponents,target)) as pool:
        for row in pool.map(evaluate_one,tasks,chunksize=1):
            rows.append(row)
            if len(rows)%32==0 or len(rows)==len(tasks):
                save(folder/'PROGRESS.json',{'at':utcnow(),'complete_BO3':len(rows),'planned_BO3':len(tasks),
                                             'wall_seconds':time.monotonic()-started})
    save(index,rows)
    return rows


def main(case,workers):
    state=idle();phase=state['forward_phases']['DM4']
    if phase['status'] not in ('BC_training_complete','PPO_training_complete','evaluation_in_progress'):
        raise RuntimeError('The exact scientific endpoint or local evaluation gate is unavailable')
    if case=='gate' and phase['status']!='BC_training_complete':
        raise ValueError('BC gate is a single frozen 200-BO3 evaluation before PPO')
    if case!='gate' and phase['status']=='BC_training_complete':
        raise ValueError('Independent endpoint panels require completed PPO first')
    if len(phase['evaluation_run_ids'])>=10:
        raise RuntimeError('DM4 fixed evaluation raw ceiling reached')
    plan=freeze()
    legacy=load(DM3/'FROZEN_EVALUATION_SCHEDULE.json')
    parent=load(ROOT/'agents/learned/dm3-D1-top100-ppo-endpoint/spec.json')
    if parent['model_sha256']!=PARENT_SHA:
        raise ValueError('Live DM3 evaluation endpoint model changed')
    specs={ARMS[0]:{'actor':{**parent,'id':ARMS[0]},'deck_sha256':D1,'energy':False}}
    specs[ARMS[1]],selected_bc=endpoint(phase,'BC')
    target=ARMS[0];opponents={}
    if case=='gate':
        tasks=[{**row,'opponent':target} for row in plan['BC_gate']]
        folder=STAGE/'formal/BC_gate'
    else:
        specs[ARMS[2]],_=endpoint(phase,'PPO')
        if case in ('A','B'):
            tasks=plan[case]
            folder=STAGE/'formal'/case
            phase3=state['forward_phases']['DM3']
            catalog=load(verify(phase3['opponent_policy_bindings']))['opponents_by_exact_prefix']
            for key in PANEL_A if case=='A' else HOLDOUT:
                opponent=catalog[key]
                path=ROOT/opponent['path']
                if deck_hash(deck(path/'deck.csv'))!=opponent['exact_deck_sha256']:
                    raise ValueError('An independent opponent exact list differs')
                for relative,digest in opponent['files'].items():
                    verify({'path':(path/relative).relative_to(ROOT).as_posix(),'sha256':digest})
                opponents[key]=opponent
        else:
            target=case[2:]
            previous=[load(STAGE/f'PANEL_{panel}.json')['summaries'] for panel in ('A','B')]
            score={arm:sum(panel[arm]['equal_weight_score'] for panel in previous) for arm in ARMS[1:]}
            chosen='DM4_BC' if score['DM4_BC']-score['DM4_D1']>=.003-1e-12 else 'DM4_D1'
            selection=STAGE/'PANEL_C_SELECTION.json'
            if selection.exists() and load(selection)['chosen']!=chosen:
                raise ValueError('The frozen C candidate changed')
            if not selection.exists():
                save(selection,{'at':utcnow(),'A_plus_B_equal_scores':score,'chosen':chosen,'difference_threshold':.003})
            if target=='DM2_INCUMBENT':
                specs[target]=original.incumbent(legacy)
            tasks=[{**task,'opponent':target} for task in original.schedule('C',(D1[:12],),(chosen,),200,plan['C_ids'][target])]
            folder=STAGE/'formal'/case
    wall_limit=1800 if case=='gate' else 14400
    budget=state['budget_used']; policy=load(AUTONOMY/'policy.json')['budget']
    if budget['cpu_job_wall_hours']+wall_limit/3600>policy['cpu_job_wall_hours_max']-12:
        raise RuntimeError('Insufficient ordinary local CPU allowance')
    os.environ['DM3_CPU_DEADLINE']=str(time.time()+wall_limit)
    os.environ['CUDA_VISIBLE_DEVICES']=''
    os.environ['OMP_NUM_THREADS']='1'
    prior_wall=load(folder/'PROGRESS.json')['wall_seconds'] if (folder/'RESULT_INDEX.json').exists() else 0.
    started=time.monotonic()
    with LOCK.open('x',encoding='utf-8') as stream:
        stream.write(f'DM4 local evaluation {case} pid={os.getpid()}\n')
    try:
        rows=run_grid(tasks,specs,opponents,folder,target,workers)
    finally:
        LOCK.unlink()
    if len(rows)!=len(tasks):
        raise ValueError('Native evaluator omitted part of the schedule')
    if case=='gate':
        stats=counts(rows)
        if stats['BO3']!=200:
            raise ValueError('BC gate requires all 200 official BO3s')
        by_seat=[[row for row in rows if row['task']['seat']==seat] for seat in (0,1)]
        if [len(group) for group in by_seat]!=[100,100]:
            raise ValueError('BC gate physical seats must both have 100 completed BO3s')
        rng=np.random.default_rng(2026121105)
        strict_CI=interval(np.mean([resample(counts(group),rng,strict=True) for group in by_seat],axis=0))
        passed=stats['wins']/stats['BO3']>=.4
        report={'at':utcnow(),**stats,'by_seat':[counts(group) for group in by_seat],'CI95_strict_win_rate':strict_CI,
                'passes_40pct':passed,'zero_illegal_actions_errors_random_fallbacks':True,
                'result_index':ref(folder/'RESULT_INDEX.json'),'schedule':ref(PLAN)}
        output=STAGE/'DM4_BC_GATE.json'
        binding=STAGE/'DM4_PPO_START_BINDING.json'
        save(output,report)
        save(binding,{'at':utcnow(),'gate':ref(output),'model_SHA256':selected_bc['sha256'] if passed else PARENT_SHA,
                      'arm':'DM4_BC' if passed else 'DM3_D1','remote_endpoint':selected_bc if passed else None,
                      'PPO_Adam_and_RNG':'Original exact DM3 v20 PPO state, with the evaluated actor weights.'})
        phase.update(status='PPO_start_ready',BC_gate=ref(output),PPO_start_binding=ref(binding))
    else:
        original.ARMS=ARMS;original.INCUMBENT=ARMS[0];original.PLAN=PLAN
        summary=original.summarize(case if case in ('A','B') else 'C',rows,plan)
        output=STAGE/f'PANEL_{case}.json'
        save(output,{**summary,'comparison_target':target if case.startswith('C_') else ARMS[0],
                     'result_index':ref(folder/'RESULT_INDEX.json')})
        phase.setdefault('panels',{})[case]=ref(output)
        phase['status']='all_evaluations_complete' if len(phase['panels'])==4 else 'evaluation_in_progress'
    elapsed=prior_wall+time.monotonic()-started
    logical=sum(path.stat().st_size for path in folder.rglob('*') if path.is_file())
    budget['cpu_job_wall_hours']+=elapsed/3600
    budget['executed_research_experiments']+=1
    staged_bytes=phase.get('A_baseline_prefix_accounting',{}).get('logical_bytes',0) if case=='A' else 0
    budget['new_workspace_artifacts_gib']+=max(0,logical-staged_bytes)/2**30
    phase['evaluation_run_ids'].append(case)
    phase.setdefault('evaluation_accounting',{})[case]={'actual_CPU_seconds':elapsed,'logical_bytes':logical,'result':ref(output)}
    publish(state,'The frozen official BO3 result and complete replay evidence are archived.')
    print(ref(output),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case',choices=('gate','A','B','C_DM3_D1','C_DM2_INCUMBENT'))
    parser.add_argument('--workers',default=10,type=int)
    args=parser.parse_args()
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        main(args.case,args.workers)
