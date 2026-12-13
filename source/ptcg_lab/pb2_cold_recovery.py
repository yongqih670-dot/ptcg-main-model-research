"""Fresh server process restores both v2 points and checks full semantic values."""
import argparse
import os
from pathlib import Path
import torch
from .io import read_json,atomic_json,utcnow
from .framework_v2_training import NativeCheckpoints,semantic_digest
from .server_workspace import owned_root,inside
from .pb2_scope import validate_remote
from .tr17_rl_core import load_full_actor,optimizer_for,restore_rng,rng_state


def main():
    p=argparse.ArgumentParser();p.add_argument('--ticket',required=True);a=p.parse_args()
    ticket=read_json(a.ticket);root=owned_root(ticket['project_root'],ticket['project_id'])
    job=inside(root,ticket['job_directory'])
    validate_remote(ticket['TR13_runtime_scope'],ticket['mode'],ticket['new_diagnostic_identity'])
    if (os.environ.get('PTCG_JOB_RUN_ID'),os.environ.get('PTCG_JOB_LEASE_EPOCH'))!=(job.name,str(ticket['lease_epoch'])):
        raise ValueError('Cold recovery run/lease differs')
    config=read_json(job/'payload-config.json');torch.set_num_threads(2)
    from .pb2_framework import admitted_switches,storage_ceiling
    switches=admitted_switches(config,job)
    latest_only=config.get('PB2_native_acceptance') is False
    reuse=None
    from .training_control import TrainingControl
    control=TrainingControl(job,job.name,ticket['lease_epoch'],float(os.environ['PTCG_JOB_DEADLINE_UNIX']),lambda *a,**k:None,optimizations=switches)
    control.wait(90)
    backend=NativeCheckpoints(job,ticket['lease_epoch'],config['framework_v2_checkpoint_cadence'],capacity_root=root,hard_bytes=storage_ceiling(ticket),
                              retained_bytes=config.get('readonly_retained_bytes',0),optimizations=switches)
    results=[]
    try:
        if len(backend.bridge.checkpoints.points)!=2:raise ValueError('Two reliable recovery points required')
        model,features,_=load_full_actor(job/'control'/config['bundle_path'],config['parent_model_sha256'],'cuda',reset_value=False,model_extensions=config.get('model_extensions'))
        from .pb2_adapter import configure as configure_adapter
        configure_adapter(model,config)
        settings=config['bc'] if config['PB2_arm'] in ('BC','OPPONENT_BC') else config['ppo']
        optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate'])
        for which in ((-1,) if latest_only else (0,1)):
            control.wait(90)
            value,point=backend.restore(which)
            expected=value.pop('state_semantic_sha256')
            if semantic_digest(value)!=expected:raise ValueError('Cold full state semantic hash differs')
            if reuse:
                from .pb2_acceptance_reuse import check_state
                check_state(value,reuse)
            model.load_state_dict(value['model']);optimizer.load_state_dict(value['optimizer']);restore_rng(value['rng'])
            if semantic_digest(model.state_dict())!=semantic_digest(value['model']):raise ValueError('CUDA model values differ')
            if semantic_digest(optimizer.state_dict())!=semantic_digest(value['optimizer']):raise ValueError('CUDA optimizer values differ')
            if semantic_digest(rng_state())!=semantic_digest(value['rng']):raise ValueError('Restored all RNG streams differ')
            results.append({'generation':point['generation'],'cursor':point['cursor'],
                'unique_PPO_trained_decisions':value['unique_PPO_trained_decisions'],
                'partial_PPO_preserved':value.get('partial_ppo') is not None,
                'full_CPU_and_GPU_values_RNG_exact':True,'semantic_sha256':expected})
        report={'at':utcnow(),'complete':True,'fresh_process':True,'optimizer_steps_executed':0,
            'no_scientific_decision_credit':True,'two_recovery_points_retained':True}
        if latest_only:report.update(checked_points=results,latest_only=True,reused_acceptance_sha256=config['PB2_acceptance_bundle_sha256'])
        else:report['two_points']=results
        atomic_json(job/'framework-v2-cold-recovery.json',report)
    finally:backend.close()


if __name__=='__main__':main()
