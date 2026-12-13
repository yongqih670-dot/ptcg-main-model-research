"""Isolated full-parameter native BO3 PPO on the original CUDA core."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from collections import defaultdict

import numpy as np
import torch

from . import dm4_sampler, tr17_transaction as cursor
from .dm4_checkpoint import Journal, descriptor, load_checkpoint, restore
from .dm4_fast_math import behavior_logp, ppo_step, strict_cuda
from .dm4_fast_model import load_actor
from .dm4_io import atomic_json, atomic_torch_save, sha256
from .framework_v2_training import semantic_digest
from .io import read_json, utcnow
from .pb2_gpu_checks import error
from .ppo_accounting import update_decisions
from .retained_source import resolve
from .server_workspace import inside, owned_root
from .tr16_source import read_full
from .tr17_rl_core import gae, optimizer_for, rng_state


def validate_settings(settings):
    expected={'actor_learning_rate':1e-5,'value_head_learning_rate':1e-4,'rollout_complete_learner_decisions':8192,
              'epochs':2,'clip':.2,'target_kl':.02,'gamma':1.,'gae_lambda':1.,'entropy_coefficient':.01,
              'max_grad_norm':.5,'value_loss_coefficient':.5,'minibatch_initial':256}
    if any(settings[key]!=v for key,v in expected.items()):
        raise ValueError('The original PPO parameters differ from the authorized DM4 protocol')


def load_parent(config, model, optimizer):
    root=Path(config['root'])
    source,_=resolve(root,config['project_id'],config['parent_source'])
    raw,point,_=read_full(source,source.name,config['parent_source']['lease_epoch'],config['parent_index_SHA256'])
    wanted=raw['state_semantic_sha256']
    if (wanted!=config['parent_full_state_semantic_SHA256'] or point!=config['parent_point']
            or point['cursor']['version']!=20 or point['cursor']['trained_decisions']!=164010):
        raise ValueError('The actual v20 DM3 training state differs')
    restore(model,optimizer,raw)
    parent_rng=raw['cpu_sampler_rng'].cpu().numpy().tobytes()
    import hashlib
    parallel_seed=int.from_bytes(hashlib.sha256(parent_rng).digest()[:16],'little')
    rng=np.random.default_rng(parallel_seed)
    return {'version':20,'cursor':point['cursor']['next_series_id'],'unique':0,'complete_BO3':0,'pending_objects':[],
            'partial':None,'gpu_behavior_logp':None,'updates':[],'history':[],'opponents':{},'sample_rng':rng.bit_generator.state,
            'restored_parent_state_semantic_sha256':wanted,'legacy_sampler_rng':raw['cpu_sampler_rng']}, rng


def freeze(job, control, config, model, state):
    destination=control/'dm4-snapshots'/f"v{state['version']:05d}"
    destination.mkdir(parents=True,exist_ok=False)
    model_file=destination/'model.pt'
    atomic_torch_save(model_file,{k:v.detach().cpu() for k,v in model.state_dict().items()},replace=False)
    deck=control/config['bundle_path']/'deck.csv'
    os.link(deck,destination/'deck.csv')
    candidates=config['protocol']['fixed_opponents']
    model_spec=next(item for item in candidates if item['id']=='dm2-D1-selfplay-anchor')
    actor={**model_spec,'id':f"DM4-self-v{state['version']:05d}",'kind':'zone_memory_rl',
           'path':destination.relative_to(control).as_posix(),'model_sha256':sha256(model_file)}
    state['history'].append({'actor':actor,'model':descriptor(job,model_file),'version':state['version']})
    return model_file


def optimize(model, optimizer, features, decisions, state, journal, settings, timing, safe, pace):
    start=time.monotonic()
    if state['partial'] is None:
        # A successfully optimized rollout must never be republished as the
        # pending prefix of the next learner version by the post-update point.
        journal.flush(state,force=True)
        due=None
        def between_chunks():
            nonlocal due
            if due is not None:
                pace(time.monotonic()-due)
            safe(25)
            due=time.monotonic()
        old,diagnostic=behavior_logp(model,decisions,features.b.STOP,between_chunks)
        if due is not None:
            pace(time.monotonic()-due)
        timing['GPU_behavior_recompute']+=time.monotonic()-start
        advantages,returns=gae(decisions,settings['gamma'],settings['gae_lambda'])
        advantages=(advantages-advantages.mean())/(advantages.std()+1e-8)
        state['partial']=cursor.begin(decisions,advantages,returns,settings['minibatch_initial'])
        state['gpu_behavior_logp']=old
        state['divergence']={**diagnostic,'behavior_version':state['version']}
    partial=state['partial']
    cursor.validate(partial,len(decisions),settings['epochs'],decisions=decisions)
    while not partial['finished']:
        safe(45)
        inds=cursor.next_batch(partial,settings['epochs'])
        first=len(partial['logs'])==0
        began=time.monotonic()
        arguments=([decisions[i] for i in inds],state['gpu_behavior_logp'][inds],partial['advantages'][inds],
                   partial['returns'][inds],features.b.STOP,settings)
        try:
            metrics=ppo_step(model,optimizer,*arguments,first=first,safe_point=None)
        except torch.cuda.OutOfMemoryError:
            optimizer.zero_grad(set_to_none=True)
            torch.cuda.empty_cache()
            smaller=[n for n in settings['minibatch_memory_fallbacks'] if n<partial['minibatch']]
            if not smaller:
                raise
            partial['minibatch']=max(smaller)
            continue
        duration=time.monotonic()-began
        timing['GPU_PPO_forward_backward']+=duration
        cursor.acknowledge(partial,inds,metrics,settings['epochs'])
        if first:
            state['divergence']['first_batch_ratio_max_abs']=metrics['first_batch_ratio_max_abs']
        pace(duration)
    row={'version':state['version']+1,'decisions':len(decisions),'steps':partial['logs'],
         'positive_optimizer_steps':partial['positive_optimizer_steps'],'sampler_learner':state['divergence'],
         'series_ids':list(dict.fromkeys(d['series_id'] for d in decisions)), 'at':utcnow()}
    row['unique_PPO_trained_decisions']=update_decisions(row)
    if not row['positive_optimizer_steps']:
        raise ValueError('DM4 PPO performed no successful optimizer steps')
    state['version']+=1
    state['unique']+=row['unique_PPO_trained_decisions']
    state['updates'].append(row)
    state.update(partial=None,gpu_behavior_logp=None,pending_objects=[])
    return row


def state_report(job, config, state, timings, journal, began, measured):
    now=time.time()
    result={'at':utcnow(),'run_id':config['run_id'],'status':'running','version':state['version'],
            'next_series_id':state['cursor'],'effective_unique':state['unique'],'total_complete_BO3':state['complete_BO3'],
            'completed_updates':len(state['updates']),'stage_GPU_seconds':now-config['started_unix'],
            'measurement_elapsed_seconds':max(0,min(now-began,900)), 'measured_complete_BO3':sum(t<=began+900 for t in measured),
            'timings':{**timings,'durable_operations':journal.durable_seconds},
            'reliable_points':len(journal.points),'last_gaps_seconds':journal.gaps[-2:]}
    atomic_json(job/'progress.json',result,durable=False)
    return result


def receipt_for_state(model,optimizer):
    def cpu(values):
        from .pb2_gpu_checks import cpu as original
        return original(values)
    return {'model':cpu(model.state_dict()),'optimizer':cpu(optimizer.state_dict()),'rng':cpu(rng_state())}


def verify_models(control, config, state):
    from .dm4_checkpoint import verified
    dm4_sampler.verify_frozen_files(control,config['protocol'],config['endpoint_model'])
    for snapshot in state['history']:
        verified(Path(config['job']), snapshot['model'])


def cold_verify(config, model, optimizer, features, job):
    from .dm4_server_runtime import ResourceGuard
    guard=ResourceGuard(config)
    reference=read_json(job/'DM4_COLD_INPUT.json')
    raw=load_checkpoint(job,reference['source'])
    restore(model,optimizer,raw)
    state=raw['state']
    verification=Journal(job,config,lambda:None)
    decisions=verification.pending(state)
    def bounded(_):
        if time.time()>config['deadline_unix']-45:
            raise TimeoutError('DM4 cold comparison exhausted the same finite ticket')
        guard.check()
    result=optimize(model,optimizer,features,decisions,state,verification,config['protocol']['PPO_settings'],
                    defaultdict(float),bounded,guard.gpu_work_done)
    from .dm4_checkpoint import verified
    warm=torch.load(verified(job,reference['repeat_expected']),map_location='cpu',weights_only=False)
    machine=receipt_for_state(model,optimizer)
    difference=error(machine,warm['full'])
    exact_cursor=result['series_ids']==warm['update']['series_ids'] and result['unique_PPO_trained_decisions']==warm['update']['unique_PPO_trained_decisions']
    report={'at':utcnow(),'passed':difference<=5e-6 and exact_cursor,'model_Adam_ALL_RNG_exactly_restored':True,
            'model_Adam_RNG_maximum_difference':difference,'tolerance':5e-6,'complete_update_repeated':True,
            'same_original_complete_BO3':exact_cursor,'scope':'disposable_engineering_only','source':reference['source']}
    atomic_json(job/'DM4_COLD_RECOVERY.json',report)
    if not report['passed']:
        raise ValueError('Cold same-input update differs from the uninterrupted full update')


def run(config, *, cold=False):
    root=owned_root(config['root'],config['project_id'])
    job=inside(root,config['job']);control=inside(job,config['control'])
    if job.name!=config['run_id'] or control!=Path(__file__).resolve().parents[1] or not config['engineering_only']:
        raise ValueError('DM4 engineering must run inside its exact isolated owned ticket')
    if not torch.cuda.is_available() or torch.cuda.device_count()!=1:
        raise ValueError('A single authorized CUDA device is required')
    os.environ['PTCG_ENGINE_MANIFEST_PATH']=str(control/'environment-manifest.json')
    os.environ['PTCG_PROJECT_ROOT']=str(root)
    os.environ['PTCG_PROJECT_ID']=config['project_id']
    torch.set_num_threads(1)
    strict_cuda()
    from .dm4_server_runtime import ResourceGuard
    guard=ResourceGuard(config)
    allocator_allowance=(guard.decision['GPU_budget_MiB']-512)*2**20
    torch.cuda.set_per_process_memory_fraction(allocator_allowance/torch.cuda.get_device_properties(0).total_memory)
    settings=config['protocol']['PPO_settings']
    validate_settings(settings)
    model,features=load_actor(control/config['bundle_path'],config['parent_model_sha256'],config['model_extensions'],'cuda')
    optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate'])
    if cold:
        cold_verify(config,model,optimizer,features,job)
        return
    state, sample_rng=load_parent(config,model,optimizer)
    atomic_json(job/'DM4_ORIGINAL_RESTORE.json',{'at':utcnow(),'version':20,'effective_unique':164010,
        'source':config['parent_source'],'full_state_semantic_sha256':state['restored_parent_state_semantic_sha256'],
        'model_Adam_CPU_CUDA_RNG_values_exact':True,'original_CPU_sampler_retained':True,
        'native_core_unwrapped':True,'CUDA_devices':torch.cuda.device_count(),'engine':config['engine_manifest_sha256']})
    recheck=lambda: verify_models(control,config,state)
    journal=Journal(job,config,recheck)
    snapshot=freeze(job,control,config,model,state)
    journal.entries.append({'kind':'snapshot',**state['history'][-1]['model']})
    journal.save(model,optimizer,state)
    journal.save(model,optimizer,state)
    timing=defaultdict(float)
    stopped=False
    def stop(*_):
        nonlocal stopped
        stopped=True
    signal.signal(signal.SIGINT,stop)
    signal.signal(signal.SIGTERM,stop)
    def safe(seconds):
        if stopped or time.time()+seconds+100>config['deadline_unix']:
            raise TimeoutError('DM4 reached the safe engineering deadline')
        began=time.monotonic()
        guard.check(seconds)
        timing['shared_resource_guard']+=time.monotonic()-began
        if journal.due(seconds+30):
            journal.save(model,optimizer,state)

    started=time.time();completed=[];pending=[];cold_source=None
    try:
        with dm4_sampler.pool(config) as workers:
            while True:
                safe(120)
                progress=state_report(job,config,state,timing,journal,started,completed)
                observed=time.time()-started>=900
                rate=progress['measured_complete_BO3']*4
                if observed and (rate<150 or len(state['updates'])>=2):
                    break
                if len(pending)<settings['rollout_complete_learner_decisions']:
                    began=time.monotonic()
                    tasks=dm4_sampler.tasks(state,config['protocol'],min(config['CPU_cores']-1,6),snapshot,sample_rng)
                    finished=list(workers.map(dm4_sampler.sample,tasks,chunksize=1))
                    timing['parallel_native_collection']+=time.monotonic()-began
                    if [row['summary']['series_id'] for row in finished] != [task['series_id'] for task in tasks]:
                        raise ValueError('DM4 sampler omitted or duplicated an assigned complete game')
                    for item in finished:
                        row=item['summary']
                        completed.append(row['completed_unix'])
                        win=1 if row['rewards'][row['learner_seat']]>0 else 0
                        stats=state['opponents'].setdefault(row['opponent'],{'BO3':0,'wins':0})
                        stats['BO3']+=1
                        stats['wins']+=win
                        journal.observe(item)
                        pending.extend(d for game in item['trajectories'] for d in game['decisions'])
                    state['cursor']+=len(finished)
                    state['complete_BO3']+=len(finished)
                    state['sample_rng']=sample_rng.bit_generator.state
                    journal.flush(state)
                    continue
                if len(state['updates'])==1:
                    cold_source=journal.save(model,optimizer,state)
                row=optimize(model,optimizer,features,pending,state,journal,settings,timing,safe,guard.gpu_work_done)
                if len(state['updates'])==2:
                    path=journal.folder/'warm-repeat-reference.pt'
                    atomic_torch_save(path,{'full':receipt_for_state(model,optimizer),'update':row},replace=False)
                    expected=descriptor(job,path)
                    journal.entries.append({'kind':'warm_reference',**expected})
                    atomic_json(job/'DM4_COLD_INPUT.json',{'source':cold_source,'repeat_expected':expected})
                pending.clear()
                snapshot=freeze(job,control,config,model,state)
                journal.entries.append({'kind':'snapshot',**state['history'][-1]['model']})
                journal.save(model,optimizer,state)
    except Exception:
        if journal.rows or journal.due():
            journal.save(model,optimizer,state)
        raise
    report=state_report(job,config,state,timing,journal,started,completed)
    rate=report['measured_complete_BO3']*4
    report.update(measured_interval_seconds=900,BO3_per_hour=rate,seconds_per_BO3=3600/rate if rate else None,
                  scientific_unique_credit=0,engineering_weights_promotable=False,updates=state['updates'])
    journal.save(model,optimizer,state)
    atomic_json(job/'DM4_SAMPLER_LEARNER_DIVERGENCE.json',{'updates':[row['sampler_learner'] for row in state['updates']]})
    if rate<150:
        report.update(status='hard_stop_throughput',passed=False)
        atomic_json(job/'DM4_ENGINEERING_RESULT.json',report)
        return
    result=subprocess.run([sys.executable,'-B','-m','ptcg_lab.dm4_fast_train','--cold','--config',config['path']],
                          cwd=control,timeout=max(1,config['deadline_unix']-time.time()-30),check=True)
    cold_result=read_json(job/'DM4_COLD_RECOVERY.json')
    if not cold_result['passed']:
        raise ValueError('DM4 cold recovery failed')
    report.update(status='accepted' if rate>=250 else 'below_throughput_gate',passed=rate>=250,
                  cold_recovery=cold_result,cold_exit_code=result.returncode)
    atomic_json(job/'DM4_ENGINEERING_RESULT.json',report)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--cold',action='store_true')
    args=parser.parse_args()
    run(read_json(args.config),cold=args.cold)
