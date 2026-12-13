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
    means={label:float(np.mean([step[label] for step in successful])) for label in ('approx_kl','entropy','policy_loss','value_loss','grad_norm')}
    planned_exposures=2*row['decisions']
    actual_exposures=sum(item['batch'] for item in successful)
    import copy
    return {**means,'branch':state['branch'],'series_start':row['start_cursor'],'cursor':row['until_cursor'],
            'new_BO3':row['until_cursor']-row['start_cursor'],'at':row['at'],'minibatch':row['minibatch'],
            'decision_identity':row['decision_digest'],'positive_exposures':actual_exposures,'skip_count':len(row['steps'])-len(successful),
            'max_attempted_KL':max(item['approx_kl'] for item in row['steps']),
            'cumulative_seats':copy.deepcopy(state['seat_counts']),'version':row['version'],'new_effective_unique':row['unique_PPO_trained_decisions'],
            'total_DM5_unique':state['unique'],'total_DM5_BO3':state['complete_BO3'],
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
    from .framework_v2_training import semantic_digest
    if (state['branch']!=config['dm5_branch'] or state['protocol_signature']!=config['protocol_signature']
        or state['lineage']['source']!=config['science_parent_run'] or state['cursor']!=3670+state['complete_BO3']
        or len(state['history'])!=91+len(state['updates']) or state['version']!=110+len(state['updates'])
        or state['unique']!=sum(u['unique_PPO_trained_decisions'] for u in state['updates'])
        or semantic_digest(sample_rng.bit_generator.state)!=semantic_digest(state['sample_rng'])):raise ValueError('Restart identity')
    if resume:
        if (value['run_id']!=resume['source'] or value['configuration_sha256']!=config['plan_sha256']
            or config['inherited_objects']!=[{'kind':'snapshot',**x['model']} for x in state['history']]+state['pending_objects']):
            raise ValueError('Unaccepted branch source')
        journal.entries.extend(config['inherited_objects'])
        for entry in state['pending_objects']:
            verified(job,entry)
        snapshot=verified(job,state['history'][-1]['model'])
    else:
        snapshot=freeze(job,control,config,model,state)
        journal.entries.extend(config['initial_snapshots'])
    journal.save(model,optimizer,state)
    journal.save(model,optimizer,state)
    atomic_json(job/'DM4_PPO_START_RESTORE.json',{'at':utcnow(),'run_id':config['run_id'],'resumed_from':resume['point'] if resume else None,
                'full_model_Adam_and_all_RNG_exact':True,'scientific_start_model_SHA256':state['scientific_start_model_SHA256'],
                'effective_unique':state['unique'],'next_series_id':state['cursor'],'pending_shards':len(state['pending_objects']),
                'branch':state['branch'],'unique':state['unique'],'complete_BO3':state['complete_BO3'],'version':state['version'],
                'source':state['lineage'],'original_semantics':state['restored_parent_state_semantic_sha256'],
                'history_count':len(state['history']),'sampler':semantic_digest(state['sample_rng']),
                'partial_steps':state['partial']['positive_optimizer_steps'] if state['partial'] else 0})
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
                        key=row['slot'] if row['slot']!='fixed' else row['opponent']
                        unit=state['seat_counts'].setdefault(key,[[0,0,0],[0,0,0]])[row['learner_seat']]
                        unit[0 if reward>0 else 1 if reward<0 else 2]+=1
                        journal.observe(material)
                        pending.extend(d for game in material['trajectories'] for d in game['decisions'])
                    state['cursor']+=len(finished)
                    state['complete_BO3']+=len(finished)
                    state['sample_rng']=sample_rng.bit_generator.state
                    journal.flush(state)
                    continue
                row=optimize(model,optimizer,features,pending,state,journal,settings,timing,safe,guard.gpu_work_done)
                pending=[]
                timing['durable_total']=journal.durable_seconds
                timing['shared_wait_observed']=guard.shared_wait_seconds
                timing['segment_wall']=time.time()-config['started_unix']
                health=summarized_update(row,state,timing)
                health['run_id']=config['run_id']
                prev_row=state['model_health'][-1] if state['model_health'] else {}
                same=prev_row.get('run_id')==config['run_id']
                last=prev_row['segment_phase_seconds'] if same else {}
                elapsed=timing['segment_wall']-last.get('segment_wall',0)
                elapsed-=timing['shared_wait_observed']-last.get('shared_wait_observed',0)
                health['segment_includes_resumed_exposure']=bool(resume and not same)
                health['segment_update_seconds']=elapsed
                health['BO3_per_hour']=health['new_BO3']*3600/elapsed
                health['unique_per_hour']=health['new_effective_unique']*3600/elapsed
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
    output={'branch':state['branch'],'lineage':state['lineage'],'minibatch_reductions':state['minibatch_reductions'],
            'durable_seconds':journal.durable_seconds,'timing':dict(timing),'seat_counts':state['seat_counts'],
            'GPU_peak_bytes':torch.cuda.max_memory_allocated(),'at':utcnow(),'status':reason,'complete':finished,'latest_recovery_point':point,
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
    if finished:
        import sys,gc
        del features,model,optimizer
        gc.collect();torch.cuda.empty_cache()
        subprocess.run([sys.executable,'-B','-m','ptcg_lab.dm4_science_ppo','--cold','--config',config['path']],
                    cwd=control,timeout=max(1,config['deadline_unix']-time.time()-60),check=True)
        if not read_json(job/'DM5_FINAL_COLD.json')['passed']:raise RuntimeError('Final cold verification failed')



def final_cold(config):
    import sys
    from .framework_v2_training import semantic_digest
    from .ppo_accounting import update_decisions
    root=owned_root(config['root'],config['project_id']);job=inside(root,config['job'])
    control=inside(job,config['control'])
    if (job.name!=config['run_id'] or control!=Path(__file__).resolve().parents[1] or config['job_kind']!='PPO'
        or config['engineering_only'] or torch.cuda.device_count()!=1):
        raise ValueError('Cold validation requires the same owned GPU service')
    guard=ResourceGuard(config)
    strict_cuda();torch.set_num_threads(1)
    torch.cuda.set_per_process_memory_fraction((guard.decision['GPU_budget_MiB']-512)*2**20/torch.cuda.get_device_properties(0).total_memory)
    branch=config['dm5_branch'];index=read_json(job/'DM4_OBJECT_INDEX.json');points=index['recovery_points']
    if len(points)!=2 or max(index['reliable_checkpoint_gaps_seconds'])>800:raise ValueError('Cold recovery point cadence')
    model,features=load_actor(control/config['bundle_path'],config['parent_model_sha256'],config['model_extensions'],'cuda')
    settings=config['protocol']['PPO_settings']
    optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate'])
    semantics=[]
    for point in points:
        value=load_checkpoint(job,point)
        if value['run_id']!=job.name or value['configuration_sha256']!=config['plan_sha256']:raise ValueError('Cold identity')
        restore(model,optimizer,value)
        state=value['state']
        rng=np.random.default_rng()
        rng.bit_generator.state=state['sample_rng']
        if (state['branch']!=branch or state['protocol_signature']!=config['protocol_signature']
            or semantic_digest(rng.bit_generator.state)!=semantic_digest(state['sample_rng'])
            or semantic_digest(state['legacy_sampler_rng'])!=config['parent_sampler']['legacy_sampler_rng']):
            raise ValueError('Cold RNG or league change')
        semantics.append(value['semantic_sha256'])
    if (state['unique']<700000 or state['complete_BO3']<3000 or state['cursor']!=3670+state['complete_BO3']
        or state['partial'] is not None or state['pending_objects'] or state['gpu_behavior_logp'] is not None
        or state['version']!=110+len(state['updates']) or len(state['updates'])!=len(state['model_health'])
        or len(state['history'])!=91+len(state['updates'])):raise ValueError('Cold endpoint conditions')
    verify_models(control,config,state)
    position=3670;credit=0
    for version,(u,health) in enumerate(zip(state['updates'],state['model_health'],strict=True),111):
        if credit>=700000 and position-3670>=3000:raise ValueError('Beyond first qualifying update')
        if u['start_cursor']!=position or u['version']!=version or u['branch']!=branch or u['until_cursor']<=position:
            raise ValueError('Chronology of PPO updates changed')
        position=u['until_cursor'];credit+=update_decisions(u)
        if (health['total_DM5_unique']!=credit or health['total_DM5_BO3']!=position-3670
                or u['sampler_learner']['first_batch_ratio_max_abs']>1e-6):
            raise ValueError('PPO coverage verification')
    if position!=state['cursor'] or credit!=state['unique']:raise ValueError('Stage counters')
    history=[]
    for i,row in enumerate(state['history']):
        if row['version']!=i+20 or i>=91 and not row['actor']['id'].startswith('DM5-'+branch+'-self-'):
            raise ValueError('Foreign history')
        if i%8==0:guard.check(4)
        entry=row['model']
        sem=semantic_digest(torch.load(verified(job,entry),weights_only=True,map_location='cpu'))
        if i<91 and (sem!=config['history_semantics'][i] or dict(kind='snapshot',**entry)!=config['initial_snapshots'][i]):
            raise ValueError('Parent history mutated')
        history.append({'version':i+20,'semantic':sem,'sha256':entry['sha256']})
    endpoint=next(x for x in index['objects'] if x['kind']=='scientific_endpoint')
    final=semantic_digest(torch.load(verified(job,endpoint),weights_only=True,map_location='cpu'))
    if final!=history[-1]['semantic'] or final!=semantic_digest(model.state_dict()):raise ValueError('Cold export changed')
    atomic_json(job/'DM5_FINAL_COLD.json',dict(passed=True,branch=branch,run=job.name,parent_run=config['science_parent_run'],
        checkpoint=points[-1],points=points,full_semantics=semantics,history=history,first_joint_threshold_verified=True,
        complete_BO3=position-3670,unique=credit,all_model_Adam_rng_sampler_exact=True,new_optimizer_steps=0,
        at=utcnow(),fresh_process=True,model_semantic=final,identity=state['protocol_signature']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--cold',action='store_true')
    args=parser.parse_args()
    (final_cold if args.cold else run)(read_json(args.config))
