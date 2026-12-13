"""Whole-game actor NLL and validation using the isolated CUDA FP32 core."""
import argparse
import math
from pathlib import Path
import random
import signal
import time

import numpy as np
import torch

from .dm4_fast_math import replay
from .pb2_bc_objective import supervised_step
from .tr17_policy_extensions import complete_sequences, value_parameter
from .tr17_rl_core import UNUSED


def actor_optimizer(model):
    parameters=[]
    for name,parameter in model.named_parameters():
        actor=not value_parameter(name) and not name.removeprefix('base.').startswith(UNUSED)
        if actor:
            if not parameter.requires_grad:
                raise ValueError(f'DM4 full-actor BC unexpectedly froze {name}')
            parameters.append(parameter)
    return torch.optim.Adam(parameters,lr=3e-5)


def teacher_logp(model,game,stop,safe=None):
    if (next(model.parameters()).device.type!='cuda' or model.training or '_core' in vars(model.base)
            or torch.backends.cuda.matmul.allow_tf32 or torch.backends.cudnn.allow_tf32
            or torch.is_autocast_enabled()):
        raise ValueError('DM4 BC requires the same unwrapped FP32 CUDA core as PPO')
    if len(complete_sequences(game))!=1 or any(
            row.get('source_role')!='teacher_forced_current_learner_forward_only' for row in game):
        raise ValueError('DM4 teacher replay requires a complete public-view learner game')
    return replay(model,game,stop,safe).logp


def step(model,optimizer,games,stop,safe=None):
    def game_forward(actor,game,stop_token):
        return None,teacher_logp(actor,game,stop_token,safe),None
    return supervised_step(model,optimizer,games,stop,max_grad_norm=.5,game_forward=game_forward)


def validation_nll(model,games,stop,safe=None):
    count,complete=0,0
    negative_log_likelihood=0.
    with torch.no_grad():
        for game in games:
            logp=teacher_logp(model,game,stop,safe)
            negative_log_likelihood-=float(logp.sum())
            count+=len(game)
            complete+=1
    if not count or not math.isfinite(negative_log_likelihood):
        raise ValueError('DM4 BC validation is empty or nonfinite')
    return {'validation_joint_action_NLL':negative_log_likelihood/count,
            'validation_nonforced_decisions':count,'validation_complete_actor_games':complete}


def selected_pass(validation):
    if len(validation)!=2 or [row['pass'] for row in validation]!=[1,2]:
        raise ValueError('DM4 BC selection requires both fixed complete passes')
    a,b=(row['validation_joint_action_NLL'] for row in validation)
    if not (math.isfinite(a) and math.isfinite(b)):
        raise ValueError('DM4 BC validation NLL must be finite')
    return 1 if b>a else 2


def run(config):
    from . import pb2_bc_cursor as cursor
    from .dm4_checkpoint import Journal, descriptor, load_checkpoint, restore
    from .dm4_fast_math import strict_cuda
    from .dm4_fast_model import load_actor
    from .dm4_io import atomic_json, atomic_torch_save, sha256
    from .dm4_server_runtime import ResourceGuard
    from .io import read_json, utcnow
    from .pb2_bc_data import load_teacher_game
    from .server_workspace import inside, owned_root

    root=owned_root(config['root'],config['project_id'])
    job=inside(root,config['job']); control=inside(job,config['control'])
    if (job.name!=config['run_id'] or control!=Path(__file__).resolve().parents[1] or config['job_kind']!='BC'
            or config['engineering_only'] or torch.cuda.device_count()!=1 or config['passes']!=2):
        raise ValueError('A separate admitted two-pass scientific BC job is required')
    guard=ResourceGuard(config)
    strict_cuda()
    torch.set_num_threads(1)
    allowance=(guard.decision['GPU_budget_MiB']-512)*2**20
    torch.cuda.set_per_process_memory_fraction(allowance/torch.cuda.get_device_properties(0).total_memory)
    seed=config['seed']
    torch.manual_seed(seed); np.random.seed(seed); random.seed(seed)
    bundle=inside(control,control/config['bundle_path'])
    model,features=load_actor(bundle,config['parent_model_sha256'],config['model_extensions'],'cuda')
    optimizer=actor_optimizer(model)
    if optimizer.state or len(optimizer.param_groups)!=1:raise ValueError('Fresh BC optimizer required')
    import hashlib
    ids=sorted(map(int,(bundle/'deck.csv').read_text(encoding='utf-8-sig').split()))
    import json
    if len(ids)!=60 or hashlib.sha256(json.dumps(ids,separators=(',',':')).encode()).hexdigest()!=config['specialist_deck']:raise ValueError('Specialist deck')
    from .framework_v2_training import semantic_digest
    def critic():
        return semantic_digest({n:v for n,v in model.named_parameters() if value_parameter(n)})
    initial_value=critic()
    corpus=inside(root,config['dataset_root'])
    dataset_file=inside(corpus,corpus/'DATASET.json')
    if sha256(dataset_file)!=config['dataset_SHA256']:
        raise ValueError('Frozen DM4 BC dataset bytes differ')
    dataset=read_json(dataset_file)
    holdout=set(config['protocol']['heldout_exact_sha256'])
    train,valid=(dataset[key] for key in ('train_groups','validation_groups'))
    if (dataset['schema']!='dm5_specialist_v1' or dataset['test_replays_opened']
            or set(dataset['heldout_exact_sha256'])!=holdout or len(holdout)!=6
            or {group['episode_id'] for group in train} & {group['episode_id'] for group in valid}
            or any(g['metadata']['exact_deck_sha256']!=config['specialist_deck'] or g['metadata']['exact_deck_sha256'] in holdout or g['metadata']['partition']!=partition
                   for partition,groups in (('train',train),('validation',valid)) for group in groups for g in group['games'])):
        raise ValueError('Frozen complete BO3 cohort crossed its public winner or exact holdout gate')

    def training_cursor(number):
        return cursor.begin(train,seed+number,256,dm3_source=True)

    def recheck():
        if sha256(bundle/'model.pt')!=config['parent_model_sha256'] or sha256(dataset_file)!=config['dataset_SHA256']:
            raise ValueError('BC source model or frozen corpus manifest changed')

    journal=Journal(job,config,recheck)
    if config.get('BC_resume'):
        resume=config['BC_resume']
        previous=inside(root,root/'jobs'/resume['source'])
        restored=load_checkpoint(previous,resume['point'])
        if restored['state']['dataset_sha256']!=config['dataset_SHA256'] or restored['state']['parent']!=config['parent_model_sha256']:
            raise ValueError('BC continuation changed its frozen initial inputs')
        restore(model,optimizer,restored)
        state=restored['state']
        cursor.validate(state['BC_cursor'],train)
    else:
        state={'version':0,'cursor':0,'unique':0,'complete_BO3':0,'dataset_sha256':config['dataset_SHA256'],
               'parent':config['parent_model_sha256'],'BC_pass':1,'BC_cursor':training_cursor(1),
               'grad_norm':[],'branch':config['dm5_branch'],'BC_exposure_by_pass':[],'BC_validation':[],'BC_pass_exports':[]}
    journal.save(model,optimizer,state)
    journal.save(model,optimizer,state)
    stopped=False

    def stop(*_):
        nonlocal stopped
        stopped=True

    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)

    def safe():
        if stopped or time.time()+165>=config['deadline_unix']:
            raise TimeoutError('BC reached the cooperative finite checkpoint reserve')
        guard.check(20)
        if journal.due(30):
            journal.save(model,optimizer,state)

    if state['branch']!=config['dm5_branch']:raise ValueError('Mixed BC state')
    guard.idle_callback=lambda:journal.save(model,optimizer,state) if journal.due(40) else None
    def game(record):
        arr=record['arrays']
        source=inside(corpus,corpus/arr['path'])
        return load_teacher_game(source,record['metadata'],learner_revision=state['version'],
                                 expected_sha256=arr['sha256'],expected_logical_sha256=arr['logical_array_sha256'])

    def validate():
        return validation_nll(model,(game(item) for group in valid for item in group['games']),features.b.STOP,safe)

    def progress():
        atomic_json(job/'progress.json',{'at':utcnow(),'run_id':config['run_id'],'BC_pass':state['BC_pass'],
                   'complete_training_BO3_this_pass':state['complete_BO3'],'training_BO3_per_pass':len(train),
                   'optimizer_steps':state['version'],'validation':state['BC_validation'],'PPO_effective_unique':0},durable=False)

    try:
        if 'BC_initial_validation' not in state:
            state['BC_initial_validation']=validate()
            journal.save(model,optimizer,state)
        while state['BC_pass']<=2:
            current=state['BC_cursor']
            while not current['finished']:
                safe()
                selected=cursor.next_batch(current,train,len(train))
                data=[game(train[row['group_index']]['games'][row['game_index']]) for row in selected['games']]
                started=time.monotonic()
                metrics=step(model,optimizer,data,features.b.STOP)
                cursor.acknowledge(current,train,selected,metrics)
                state['grad_norm'].append(metrics['gradient_norm_before_clip'])
                state['version']+=1
                state['complete_BO3']=current['complete_training_BO3']
                state['cursor']=current['group_offset']
                guard.gpu_work_done(time.monotonic()-started)
                if state['version']%16==0:
                    progress()
            number=state['BC_pass']
            validation=validate()
            path=journal.folder/f'BC-pass-{number}.pt'
            atomic_torch_save(path,{k:v.detach().cpu() for k,v in model.state_dict().items()},replace=False)
            exported={'kind':'BC_endpoint','pass':number,**descriptor(job,path)}
            journal.entries.append(exported)
            state['BC_pass_exports'].append({'run_id':config['run_id'],**exported})
            state['BC_exposure_by_pass'].append({key:current[key] for key in ('complete_training_BO3','complete_actor_games',
                                                                             'nonforced_exposures','positive_optimizer_steps')})
            state['BC_validation'].append({'pass':number,**validation})
            state['BC_pass']+=1
            if number==1:
                state['BC_cursor']=training_cursor(2)
                state['cursor']=0
                state['complete_BO3']=0
            journal.save(model,optimizer,state)
            progress()
    except TimeoutError:
        journal.save(model,optimizer,state)
        progress()
        return
    if critic()!=initial_value:raise RuntimeError('Independent value head was updated')
    journal.save(model,optimizer,state)
    number=selected_pass(state['BC_validation'])
    atomic_json(job/'DM4_BC_RESULT.json',{'at':utcnow(),'complete':True,'initial_validation':state['BC_initial_validation'],
                'validation':state['BC_validation'],'passes':state['BC_exposure_by_pass'],'selected_pass':number,
                'selected_endpoint':state['BC_pass_exports'][number-1],
                'fresh_Adam_initial':True,'unchanged_value_head':initial_value,'GPU_peak_bytes':torch.cuda.max_memory_allocated(),
                'branch':state['branch'],'grad_norm':state['grad_norm'],'steps':state['version'],'elapsed':time.time()-config['started_unix'],'PPO_effective_unique_credit':0})


if __name__=='__main__':
    from .io import read_json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True,type=Path)
    run(read_json(parser.parse_args().config))
