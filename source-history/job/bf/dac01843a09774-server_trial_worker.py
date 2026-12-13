"""Actual resource-capped server checks and single short PPO payload."""
import argparse
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from .io import atomic_json,read_json,sha256,utcnow
from .server_workspace import owned_root,inside,admit
from .staged_environment import kernel_snapshot


def materialize(root,job,manifest):
    parent=manifest.get('parent_capsule')
    capsule=job
    if parent:
        capsule=inside(root,root/'jobs'/parent['run_id'])
        if sha256(capsule/'training-manifest.raw.json')!=parent['manifest_sha256']:
            raise ValueError('Parent capsule changed')
        passed=read_json(capsule/'trial-metrics.json')
        if not passed.get('basic_cpu_correctness_passed'):raise ValueError('Parent basic checks did not pass')
        original=read_json(capsule/'training-manifest.raw.json')
    else:original=manifest
    for item in original['file_map']:
        source=inside(root,capsule/'stage'/(item['sha256']+'.blob'))
        if source.stat().st_size!=item['bytes'] or sha256(source)!=item['sha256']:
            raise ValueError('Immutable training input blob changed')
        target=inside(root,job/'control'/item['path']);target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():raise ValueError('Input materialization would overwrite a source')
        os.link(source,target)
    return original,capsule


def gpu_fixture_check(ticket):
    import numpy as np
    import torch
    from .rl_core import load_full_actor
    from .tensor_io import load_torch
    root=owned_root(ticket['project_root'],ticket['project_id']);job=inside(root,ticket['job_directory'])
    manifest=read_json(job/'training-manifest.raw.json');parent=inside(root,root/'jobs'/manifest['parent_capsule']['run_id'])
    fixture=parent/'actor-parity-fixture.pt'
    if sha256(fixture)!=manifest['basic_fixture_sha256']:raise ValueError('CPU fixture changed')
    if torch.cuda.device_count()!=1 or os.environ.get('CUDA_VISIBLE_DEVICES')!=ticket['gpu_uuid']:
        raise ValueError('Trial does not expose exactly the selected authorized GPU')
    torch.set_num_threads(2);torch.backends.cuda.matmul.allow_tf32=False
    model,features,inheritance=load_full_actor(job/'control/agents/frozen/ppo-zero-anchor',manifest['parent_model_sha256'],'cuda')
    sample=load_torch(fixture,map_location='cpu',weights_only=False);rows=sample['rows']
    x=torch.from_numpy(rows).cuda();dirty=x.clone();lo,hi=features.b.OFFSETS['oracle'];dirty[:,lo:hi]=123
    with torch.no_grad():
        scores,values=model.forward_eval(x);poisoned=model.forward_eval(dirty)
        torch.testing.assert_close(scores.cpu(),sample['scores'],rtol=1e-4,atol=2e-4)
        torch.testing.assert_close(values.cpu(),sample['values'],rtol=1e-4,atol=2e-4)
        for clean,changed in zip((scores,values),poisoned):torch.testing.assert_close(clean,changed,rtol=0,atol=0)
    atomic_json(job/'gpu-fixture-check.json',{'at':utcnow(),'passed':True,'single_visible_gpu':True,
        'original_full_actor_inherited':inheritance,'cpu_gpu_tolerances':{'rtol':1e-4,'atol':2e-4},
        'actor_and_critic_oracle_poison_equal':True,'fixture_sha256':sha256(fixture),'gpu_uuid':ticket['gpu_uuid']})


def run(ticket_path):
    ticket=read_json(ticket_path);root=owned_root(ticket['project_root'],ticket['project_id']);job=inside(root,ticket['job_directory'])
    if os.environ.get('PTCG_JOB_RUN_ID')!=ticket['run_id'] or job.name!=ticket['run_id']:
        raise ValueError('Server payload identity differs')
    if sha256(job/'training-manifest.raw.json')!=ticket['manifest_sha256']:raise ValueError('Trial input manifest changed')
    if Path(sys.prefix).resolve()!=root/'.venv':raise ValueError('Payload interpreter is not private')
    manifest=read_json(job/'training-manifest.raw.json');mode=ticket['mode'];deadline=ticket['deadline_unix']
    if mode=='basic_cpu_check' and os.environ.get('CUDA_VISIBLE_DEVICES')!='':raise ValueError('CPU acceptance must hide CUDA')
    protection=kernel_snapshot(ticket);atomic_json(job/'hard-protection.json',{'at':utcnow(),'run_id':job.name,'kernel':protection,
        'mode':mode,'io_hostwide_background_only':True,'gpu_visible':os.environ.get('CUDA_VISIBLE_DEVICES')})
    child=None;child_ticks=None;stop=False;peak_workspace=0;minimum_free=None
    def interrupted(*_):
        nonlocal stop
        stop=True
    signal.signal(signal.SIGTERM,interrupted);signal.signal(signal.SIGINT,interrupted)
    def capacity():
        nonlocal peak_workspace,minimum_free
        record=admit(root,0);peak_workspace=max(peak_workspace,record['workspace_bytes'])
        minimum_free=record['free_bytes'] if minimum_free is None else min(minimum_free,record['free_bytes'])
        return record
    def ticks(pid):return (Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()[19]
    def stop_child():
        if child is None or child.poll() is not None:return
        if ticks(child.pid)!=child_ticks or os.getpgid(child.pid)!=child.pid:
            raise RuntimeError('Child identity changed; refuse signal')
        os.killpg(child.pid,signal.SIGTERM)
        try:child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            if ticks(child.pid)!=child_ticks:raise RuntimeError('Child identity changed before final stop')
            os.killpg(child.pid,signal.SIGKILL);child.wait(timeout=5)
    def execute(argv,child_deadline):
        nonlocal child,child_ticks
        env=dict(os.environ,PTCG_JOB_DEADLINE_UNIX=str(child_deadline),
                 PTCG_ENGINE_MANIFEST_PATH=str(job/'engine-manifest.json'))
        with (job/'logs/payload.log').open('ab') as log:
            child=subprocess.Popen(argv,cwd=job/'control',env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            child_ticks=ticks(child.pid);last=0
            try:
                while child.poll() is None:
                    if stop or time.time()>deadline-75:raise TimeoutError('Owned payload stop/deadline')
                    if time.monotonic()-last>=10:
                        atomic_json(job/'resources.json',{'at':utcnow(),'capacity':capacity(),'kernel':kernel_snapshot(ticket),
                            'child_pid':child.pid,'child_start_ticks':child_ticks})
                        last=time.monotonic()
                    time.sleep(.5)
                if child.returncode:raise RuntimeError('Server payload failed; inspect logs/payload.log')
            finally:stop_child()
        child=None;return
    try:
        capacity();original,capsule=materialize(root,job,manifest)
        from kaggle_environments.envs.cabt.cg import sim
        sim.get_lib();base=Path(sim.__file__).parent
        engine={'platform':'linux','files':{name:{'path':str(base/name),'sha256':sha256(base/name)} for name in ['libcg.so','sim.py','game.py']}}
        atomic_json(job/'engine-manifest.json',engine);engine_hash=sha256(job/'engine-manifest.json')
        source=job/'control';python=str(root/'.venv/bin/python')
        if mode=='basic_cpu_check':
            config=original['audit_config'];config.update(project_path=str(root),engine_manifest_sha256=engine_hash,
                audit_device='cpu',write_actor_fixture=True,replay_path=str(source/'inputs/parity-replay.json.gz'))
            atomic_json(job/'payload-config.json',config)
            command=[python,'-B','-m','ptcg_lab.rl_audit','--config',str(job/'payload-config.json'),'--output',str(job)]
            execute(command,deadline-100);execute(command,deadline-100)
            report=read_json(job/'audit.json')
            if (not report.get('passed') or not report.get('complete') or not report['recovery']['exact_next_update_match']
                    or report['trajectory']['real_official_bo3']!=2 or report['parity']['greedy_action_checks']!=48):
                raise ValueError('Full basic CPU correctness acceptance failed')
            metrics={'at':utcnow(),'complete':True,'engineering_only':True,'basic_cpu_correctness_passed':True,
                'parent_model_sha256':config['parent_model_sha256'],'audit_sha256':sha256(job/'audit.json'),
                'actor_fixture_sha256':sha256(job/'actor-parity-fixture.pt'),'actual_cpu_checkpoint_restart_update_equal':True,
                'audit':report,'gpu_training_verified':False,'source_manifest_sha256':ticket['manifest_sha256'],
                'engine':engine,'promotion_eligible':False}
        else:
            # The GPU-only fixture subprocess exits before the learner starts.
            execute([python,'-B','-m','ptcg_lab.server_trial_worker','--ticket',str(ticket_path),'--gpu-fixture-only'],deadline-100)
            config=original['training_config'];config.update(project_path=str(root),engine_manifest_sha256=engine_hash,
                target_decisions=1000000000,hypothesis_id='ENGINEERING_SHORT_TRIAL_NOT_TR04',
                engineering_only=True,model_selection_forbidden=True)
            for spec in config['league']['fixed_opponents']:
                spec['files']={name.replace('\\','/'):digest for name,digest in spec['files'].items()}
            config['ppo']['rollout_complete_learner_decisions']=256
            atomic_json(job/'payload-config.json',config)
            child_started=time.monotonic()
            execute([python,'-B','-m','ptcg_lab.train_ppo','--config',str(job/'payload-config.json'),'--output',str(job)],deadline-90)
            child_seconds=time.monotonic()-child_started
            from .tensor_io import load_torch
            saved=load_torch(job/'checkpoint.pt',map_location='cpu',weights_only=False)
            summaries=[read_json(path) for path in sorted((job/'series').glob('[0-9]'*6+'.json'))]
            loop_progress=read_json(job/'progress.json')
            if child_seconds<300 or loop_progress['seconds_this_attempt']<300 or saved['version']<1 or not summaries or any(row['statuses']!=['DONE','DONE'] for row in summaries):
                raise ValueError('Short trial lacked300s, a PPO update, or normal complete BO3')
            import torch
            if any(not torch.isfinite(value).all() for value in saved['model'].values()):raise ValueError('Nonfinite checkpoint model')
            if len(saved['model'])!=127 or len(saved['optimizer']['state'])!=97 or len(saved['rng']['cuda'])!=1:
                raise ValueError('Incomplete full actor/optimizer/single-GPU RNG checkpoint')
            metrics={'at':utcnow(),'complete':True,'engineering_only':True,'short_gpu_trial_passed':True,
                'gpu_uuid':ticket['gpu_uuid'],'gpu_index':ticket['gpu_index'],'learner_process_seconds':child_seconds,
                'training_loop_seconds':loop_progress['seconds_this_attempt'],'completed_bo3':len(summaries),
                'bo3_per_minute':len(summaries)/child_seconds*60,'trained_decisions':saved['trained_decisions'],
                'ppo_updates':saved['version'],'checkpoint_sha256':sha256(job/'checkpoint.pt'),
                'model_tensor_count':len(saved['model']),'optimizer_states':len(saved['optimizer']['state']),
                'checkpoint_contains_python_numpy_torch_and_cuda_rng':True,'parent_model_sha256':manifest['parent_model_sha256'],
                'gpu_basic_fixture':read_json(job/'gpu-fixture-check.json'),'league':read_json(job/'league.json'),
                'actual_config':config,'parent_capsule':manifest['parent_capsule'],'engine':engine,
                'scientific_strength_or_promotion_evidence':False,'model_selection_forbidden':True,
                'full_long_unattended_recovery_and_archive_acceptance':False,'all_raw_outputs_retained_on_server':True}
        metrics.update(peak_workspace_bytes=peak_workspace,minimum_free_bytes=minimum_free,
                       kernel_final=kernel_snapshot(ticket),promotion_eligible=False)
        atomic_json(job/'trial-metrics.json',metrics)
    except Exception as exc:
        atomic_json(job/'failure.json',{'at':utcnow(),'error':type(exc).__name__+': '+str(exc),
            'peak_workspace_bytes':peak_workspace,'minimum_free_bytes':minimum_free,'no_promotion_claim':True})
        raise
    finally:stop_child()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--ticket',required=True);parser.add_argument('--gpu-fixture-only',action='store_true')
    args=parser.parse_args()
    if args.gpu_fixture_only:gpu_fixture_check(read_json(args.ticket))
    else:run(args.ticket)


if __name__=='__main__':main()
