"""Phase-bound full-state continuation for the accepted DM4 CUDA PPO lane."""
import argparse
from collections import defaultdict
from concurrent.futures import wait
from pathlib import Path
import signal
import subprocess
import time

import numpy as np
import torch

from . import dm4_sampler
from .dm4_checkpoint import Journal, descriptor, load_checkpoint, restore, verified
from .dm4_fast_math import strict_cuda
from .dm4_fast_model import load_actor
from .dm4_fast_train import freeze, load_parent, optimize, validate_settings, verify_models
from .dm4_io import atomic_json, atomic_torch_save, sha256
from .dm4_server_runtime import ResourceGuard
from .io import read_json, utcnow
from .server_workspace import inside, owned_root
from .tr17_rl_core import optimizer_for


def summarized_update(row,state,timing):
    successful=[item for item in row['steps'] if not item['skipped_for_kl']]
    means={label:float(np.mean([step[label] for step in successful])) for label in ('approx_kl','entropy','value_loss','grad_norm')}
    planned_exposures=2*row['decisions']
    actual_exposures=sum(item['batch'] for item in successful)
    return {**means,'version':row['version'],'new_effective_unique':row['unique_PPO_trained_decisions'],
            'total_DM4_unique':state['unique'],'total_DM4_BO3':state['complete_BO3'],
            'completed_optimizer_steps':row['positive_optimizer_steps'],'planned_decisions':row['decisions'],
            'KL_stopped_optimizer':bool(row['steps'][-1]['skipped_for_kl']),
            'successful_first_epoch_fraction':row['unique_PPO_trained_decisions']/row['decisions'],
            'successful_full_update_fraction':actual_exposures/planned_exposures,
            'opponents':{key:entry.copy() for key,entry in state['opponents'].items()},
            'sampler_learner':row['sampler_learner'], 'segment_phase_seconds':dict(timing)}


def run(config):
    root=owned_root(config['root'],config['project_id'])
    job=inside(root,config['job']);control=inside(job,config['control'])
    if (job.name!=config['run_id'] or control!=Path(__file__).resolve().parents[1] or config['job_kind']!='PPO'
            or config['engineering_only'] or torch.cuda.device_count()!=1 or config['new_BO3_goal']!=3000
            or config['new_effective_unique_goal']!=700000):
        raise ValueError('Expected the fixed two-threshold DM4 scientific PPO lane')
    guard=ResourceGuard(config)
    strict_cuda();torch.set_num_threads(1)
    allowance=(guard.decision['GPU_budget_MiB']-512)*2**20
    torch.cuda.set_per_process_memory_fraction(allowance/torch.cuda.get_device_properties(0).total_memory)
    settings=config['protocol']['PPO_settings'];validate_settings(settings)
    bundle=inside(control,control/config['bundle_path'])
    model,features=load_actor(bundle,config['parent_model_sha256'],config['model_extensions'],'cuda')
    optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate'])
    resume=config.get('PPO_resume')
    if resume:
        source=inside(root,root/'jobs'/resume['source'])
        value=load_checkpoint(source,resume['point'])
        restore(model,optimizer,value)
        state=value['state']
        if state['scientific_start_model_SHA256']!=config['scientific_start_model_SHA256']:
            raise ValueError('PPO continuation changed its original BC gate winner')
        sample_rng=np.random.default_rng()
        sample_rng.bit_generator.state=state['sample_rng']
    else:
        state,sample_rng=load_parent(config,model,optimizer)
        selected=config['scientific_start_model_SHA256']
        if selected!=config['parent_model_sha256']:
            start=inside(control,control/'dm4-scientific-start.pt')
            if sha256(start)!=selected:
                raise ValueError('The exact BC gate winner differs')
            model.load_state_dict(torch.load(start,map_location='cpu',weights_only=True),strict=True)
        state.update(scientific_start_model_SHA256=selected,model_health=[],consecutive_KL_early=0)
    journal=Journal(job,config,lambda:verify_models(control,config,state))
    if resume:
        journal.entries.extend(config['inherited_objects'])
        for entry in state['pending_objects']:
            verified(job,entry)
        snapshot=verified(job,state['history'][-1]['model'])
    else:
        snapshot=freeze(job,control,config,model,state)
        journal.entries.append({'kind':'snapshot',**state['history'][-1]['model']})
    journal.save(model,optimizer,state)
    journal.save(model,optimizer,state)
    atomic_json(job/'DM4_PPO_START_RESTORE.json',{'at':utcnow(),'run_id':config['run_id'],'resumed_from':resume['point'] if resume else None,
                'full_model_Adam_and_all_RNG_exact':True,'scientific_start_model_SHA256':state['scientific_start_model_SHA256'],
                'effective_unique':state['unique'],'next_series_id':state['cursor'],'pending_shards':len(state['pending_objects'])})
    timing=defaultdict(float)
    countdown=False

    def stop(*_):
        nonlocal countdown
        countdown=True

    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)

    def shared_wait_checkpoint():
        if countdown:
            atomic_json(job/'DM4_WORKER_STOP.json',{'at':utcnow(),'run_id':config['run_id']},durable=False)
            raise TimeoutError('Owned DM4 service received a stop while sharing paused computation')
        if journal.due(30):
            journal.save(model,optimizer,state)

    guard.idle_callback=shared_wait_checkpoint

    def safe(seconds=30):
        if countdown or time.time()+seconds+120>config['deadline_unix']:
            atomic_json(job/'DM4_WORKER_STOP.json',{'at':utcnow(),'run_id':config['run_id']},durable=False)
            raise TimeoutError('DM4 has reached its finite cooperative cutoff')
        began=time.monotonic()
        guard.check(seconds)
        timing['shared_resource_guard']+=time.monotonic()-began
        if journal.due(seconds+30):
            journal.save(model,optimizer,state)

    def progress(status):
        result={'at':utcnow(),'run_id':config['run_id'],'status':status,'version':state['version'],
                'next_series_id':state['cursor'],'completed_updates':len(state['updates']),
                'new_effective_unique':state['unique'],'new_complete_BO3':state['complete_BO3'],
                'timings':dict(timing),'checkpoint_count':len(journal.points),'last_health':state['model_health'][-1:]}
        atomic_json(job/'progress.json',result,durable=False)

    pending=journal.pending(state)
    limit=settings['rollout_complete_learner_decisions']
    reason='goal_reached'
    try:
        with dm4_sampler.pool(config) as workers:
            while True:
                safe()
                progress('running')
                if (state['unique']>=config['new_effective_unique_goal'] and state['complete_BO3']>=config['new_BO3_goal']
                        and state['partial'] is None and not pending):
                    break
                if len(pending)<limit:
                    began=time.monotonic()
                    safe(120)
                    assigned=dm4_sampler.tasks(state,config['protocol'],min(config['CPU_cores']-1,6),snapshot,sample_rng)
                    futures=[workers.submit(dm4_sampler.sample,item) for item in assigned]
                    waiting=set(futures)
                    while waiting:
                        _,waiting=wait(waiting,timeout=5)
                        safe(10)
                    finished=[f.result() for f in futures]
                    timing['parallel_native_collection']+=time.monotonic()-began
                    if [row['summary']['series_id'] for row in finished]!=[task['series_id'] for task in assigned]:
                        raise ValueError('Frozen native task sequence or complete results differ')
                    for material in finished:
                        row=material['summary']
                        reward=row['rewards'][row['learner_seat']]
                        count=state['opponents'].setdefault(row['opponent'],{'BO3':0,'wins':0,'losses':0,'draws':0})
                        count['BO3']+=1
                        count['wins' if reward>0 else 'losses' if reward<0 else 'draws']+=1
                        journal.observe(material)
                        pending.extend(d for game in material['trajectories'] for d in game['decisions'])
                    state['cursor']+=len(finished)
                    state['complete_BO3']+=len(finished)
                    state['sample_rng']=sample_rng.bit_generator.state
                    journal.flush(state)
                    continue
                row=optimize(model,optimizer,features,pending,state,journal,settings,timing,safe,guard.gpu_work_done)
                pending=[]
                health=summarized_update(row,state,timing)
                state['model_health'].append(health)
                early=health['KL_stopped_optimizer'] and health['successful_full_update_fraction']<.5
                state['consecutive_KL_early']=state['consecutive_KL_early']+1 if early else 0
                snapshot=freeze(job,control,config,model,state)
                journal.entries.append({'kind':'snapshot',**state['history'][-1]['model']})
                journal.save(model,optimizer,state)
                atomic_json(job/'DM4_SAMPLER_LEARNER_DIVERGENCE.json',{
                    'updates':[item['sampler_learner'] for item in state['model_health']]})
                if state['consecutive_KL_early']>=2:
                    reason='consecutive_KL_health_stop'
                    break
    except TimeoutError:
        reason='finite_ticket_boundary'
    except subprocess.CalledProcessError as exc:
        if not countdown:
            reason='resource_telemetry_stop'
            atomic_json(job/'DM4_SCIENCE_FAILURE.json',{'at':utcnow(),'error':str(exc),'type':type(exc).__name__})
        else:
            reason='finite_ticket_boundary'
    except (FloatingPointError,ValueError,RuntimeError) as exc:
        reason='numerical_or_engine_health_stop'
        atomic_json(job/'DM4_SCIENCE_FAILURE.json',{'at':utcnow(),'error':str(exc),'type':type(exc).__name__})
    point=journal.save(model,optimizer,state)
    progress(reason)
    finished=reason=='goal_reached'
    output={'at':utcnow(),'status':reason,'complete':finished,'latest_recovery_point':point,
            'history_models':[{'kind':'snapshot',**item['model']} for item in state['history']],
            'pending_objects':state['pending_objects'],'new_effective_unique':state['unique'],
            'new_complete_BO3':state['complete_BO3'],'updates':len(state['updates']),
            'model_health':state['model_health'],'opponents':state['opponents'],'next_series_id':state['cursor']}
    if finished:
        path=job/'dm4-objects/model.pt'
        atomic_torch_save(path,{k:v.detach().cpu() for k,v in model.state_dict().items()},replace=False)
        output['endpoint']={'kind':'scientific_endpoint',**descriptor(job,path)}
        journal.entries.append(output['endpoint'])
        journal._publish()
    atomic_json(job/'DM4_PPO_RESULT.json',output)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,required=True)
    run(read_json(parser.parse_args().config))
