"""Compile the entire frozen Dragapult cohort from native official ZIP members."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import os
import shutil
import time

from dm4_activate import AUTONOMY, ROOT, STAGE, exclusive, idle, load, ref, save, utcnow, verify
from dm4_engineering_controller import publish


OUT=STAGE/'supervision'
GIB=2**30


def initialize():
    import torch
    import dm3_compile_bc as original
    torch.set_num_threads(1)
    original.OUT=OUT
    original.BC_ORIGIN=ROOT/'agents/learned/dm3-D1-top100-ppo-endpoint'
    original.initialize()


def compile_one(task):
    from dm3_compile_bc import compile_one as original
    return original(task)


def compile_cohort():
    state=idle()
    phase=state['forward_phases']['DM4']
    if phase['status']!='BC_cohort_frozen':
        raise ValueError('Scientific compilation requires the sealed DM4 cohort and a passed engineering gate')
    policy=load(AUTONOMY/'policy.json')['budget']
    budget=state['budget_used']
    cohort=load(verify(phase['cohort']))
    whole_split=load(verify(cohort['split']))['split']
    train_valid={eid:label for label in ('train','validation') for eid in whole_split[label]}
    sources={row['episode_id']:row for row in load(verify(cohort['ranked_source']))['sources']}
    heldout=set(cohort['six_heldout_decks'])
    groups=cohort['groups']
    if (len({group['episode_id'] for group in groups})!=len(groups) or any(
        train_valid.get(g['episode_id'])!=g['partition'] or g['winner_deck'] in heldout for g in groups
    )):
        raise ValueError('An eligible compilation group crossed the original holdout boundary')
    if (shutil.disk_usage(ROOT).free<21*GIB or budget['new_workspace_artifacts_gib']+1>policy['new_workspace_artifacts_gib_max']
            or budget['cpu_job_wall_hours']+1>policy['cpu_job_wall_hours_max']-12):
        raise OSError('Insufficient protected resources for the pre-bounded compilation stage')
    (OUT/'groups').mkdir(parents=True,exist_ok=True)
    (OUT/'arrays').mkdir(exist_ok=True)
    start=time.monotonic()
    os.environ['DM3_CPU_DEADLINE']=str(time.time()+3600)
    work=[(group,sources[group['episode_id']]) for group in groups]
    partitions=defaultdict(list)
    delivery={}
    totals=defaultdict(Counter)
    with ProcessPoolExecutor(max_workers=min(12,os.cpu_count() or 1),initializer=initialize) as pool:
        for i,record in enumerate(pool.map(compile_one,work,chunksize=1),1):
            partition=record['selected']['partition']
            games=[]
            for game in record['games']:
                artifact=game['arrays']
                remote=f"inputs/dm4-supervision/{artifact['sha256']}.npz"
                delivery[artifact['sha256']]={'remote_path':remote,'local_path':artifact['path'],
                                             'sha256':artifact['sha256'],'bytes':artifact['bytes']}
                games.append({**game,'arrays':{**artifact,'path':remote}})
                totals[partition].update(bytes=artifact['bytes'],actor_games=1,nonforced=game['metadata']['nonforced'])
            partitions[partition].append({'episode_id':record['episode_id'],'games':games})
            if i%32==0 or i==len(work):
                save(OUT/'PROGRESS.json',{'at':utcnow(),'complete_BO3':i,'target_BO3':len(work),
                                          'seconds':time.monotonic()-start})
    counts={key:len(value) for key,value in partitions.items()}
    if counts!=cohort['counts']:
        raise ValueError('Complete compilation lost or duplicated a frozen winner')
    dataset=OUT/'DATASET.json'
    manifest=OUT/'SOURCES.json'
    save(dataset,{'schema':'dm4_winner_dragapult_BC_v1','cohort':phase['cohort'],'heldout_exact_sha256':sorted(heldout),
                  'train_groups':partitions['train'],'validation_groups':partitions['validation'],
                  'counts':counts,'totals':dict(totals),'test_replays_opened':0,'PPO_credit':0})
    save(manifest,list(delivery.values()))
    elapsed=time.monotonic()-start
    logical=sum(item.stat().st_size for item in OUT.rglob('*') if item.is_file())
    receipt=OUT/'COMPLETE.json'
    save(receipt,{'at':utcnow(),'complete':True,'cohort':phase['cohort'],'dataset':ref(dataset),'sources':ref(manifest),
                  'counts':counts,'totals':dict(totals),'CPU_seconds_charged':elapsed,'logical_bytes':logical,
                  'zero_heldout_winner_decks':True,'all_source_replay_hashes_checked':True,'test_replays_opened':0})
    budget['cpu_job_wall_hours']+=elapsed/3600
    budget['new_workspace_artifacts_gib']+=logical/GIB
    phase['BC_compilation']=ref(receipt)
    phase['status']='BC_data_ready'
    publish(state,'Admit the bounded two-pass pure CUDA full-actor BC job using the frozen winner-only corpus.')
    print(load(receipt),flush=True)


if __name__=='__main__':
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        compile_cohort()
