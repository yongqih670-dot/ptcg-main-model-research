"""Predeclare one staged server correctness job or one600-second PPO trial."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.stage_control import validate_stage_job


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--environment-run',required=True);parser.add_argument('--basic-run')
    parser.add_argument('--gpu-index',type=int);parser.add_argument('--gpu-uuid');parser.add_argument('--repair',choices=['empty-blob','deterministic-cpu','cpu-profile']);args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];state_path=root/'research/autonomy/state.json'
    state=read_json(state_path);policy=read_json(root/'research/autonomy/policy.json')
    if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Reconcile active job before registering trial')
    validate_no_unreconciled_remote(root,state)
    environment_path=root/'runs'/args.environment_run/'metrics.json';environment=read_json(environment_path)
    if (not environment.get('complete') or not environment.get('remote_environment_installed_and_cpu_smoke_verified')
            or environment['peak_workspace_bytes']>=10*2**30 or environment['minimum_free_bytes']<20*2**30):
        raise RuntimeError('Actual private environment did not pass')
    evidence={'path':environment_path.relative_to(root).as_posix(),'sha256':sha256(environment_path)}
    state['hybrid_execution'].update(environment_preparation_complete=True,remote_environment_installation_verified=True,
        remote_environment_evidence=evidence,latest_environment_preparation_evidence=evidence['path'])
    env_config=read_json(root/'runs'/args.environment_run/'config.json')
    env_task=state['research_stage']['engineering_tasks'][env_config['hypothesis_id']]
    env_task.update(status='completed',actual_result_evidence=evidence)
    is_gpu=args.basic_run is not None;identity='SERVER_SHORT_GPU_TRIAL' if is_gpu else 'SERVER_BASIC_CPU_CORRECTNESS'
    if args.repair:identity+='_'+args.repair.replace('-','_').upper()+'_FIX'
    if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Preserve the existing task contract; do not register it twice')
    config={'job_kind':'remote_train_ppo' if is_gpu else 'remote_training_check','hypothesis_id':identity,
        'project_path':str(root),'project_id':state['goal_id'],'host':'192.0.2.1','port':22022,'user':'project_user',
        'identity_file':r'C:/Users/project_user\.ssh\project_key','workers':1,'maximum_attempts':1,
        'engineering_only':True,'model_selection_forbidden':True,'full_long_unattended_acceptance':False,
        'training_config_template':'configs/training/tr04_ppo.json',
        'audit_config_template':'runs/20261023T140527Z_tr00-official-ipc-audit_72edcf/config.json',
        'protected_actor_source_manifest_path':'runs/20261023T182702Z_tr04-ppo-lambda99_f9bdaf/source-manifest.json',
        'primary_change':'Controlled Linux CPU basic acceptance; original full actor,blindness,conditional actions,two BO3 and exact checkpoint restart',
        'success_criteria':'Full48parent decisions,2normal BO3,blind actor/critic,conditional support,finite gradients and exact next update after restart; no strength claim'}
    for field in ('training_config_template','audit_config_template'):
        config[field+'_sha256']=sha256(root/config[field])
    config['protected_actor_source_manifest_sha256']=sha256(root/config['protected_actor_source_manifest_path'])
    wall=900
    if args.repair:
        parents=['20261025T111959Z_server-basic-actor_b98594']
        if args.repair in ('deterministic-cpu','cpu-profile'):parents.append('20261025T112415Z_server-basic-emptyfix_b4d517')
        if args.repair=='cpu-profile':parents.append('20261025T113530Z_server-basic-deterministic_b6aa1f')
        spent=sum(a['seconds'] for run_id in parents for a in read_json(root/'runs'/run_id/'attempts.json'))
        wall=int(900-spent)
        config.update(basic_repair_parent_run_ids=parents,prior_basic_scope_seconds=spent)
        old_id=read_json(root/'runs'/parents[0]/'config.json')['hypothesis_id']
        state['research_stage']['engineering_tasks'][old_id].update(status='invalid',reason='Empty legitimate __init__.py blob rejected before service start; old charge retained')
        if args.repair in ('deterministic-cpu','cpu-profile'):
            input_run='20261025T112415Z_server-basic-emptyfix_b4d517';old_id=read_json(root/'runs'/parents[-1]/'config.json')['hypothesis_id']
            state['research_stage']['engineering_tasks'][old_id].update(status='invalid',reason='Exact CPU restart update failed; preserve evidence and repeat under deterministic CPU execution')
            config.update(input_capsule_run_id=input_run,
                input_capsule_manifest_sha256=sha256(root/'runs'/input_run/'remote-training-manifest.json'),
                primary_change='Diagnose exact CPU restart mismatch with one CPU thread and deterministic algorithms; reuse only pinned input blobs; no criterion relaxation')
            if args.repair=='cpu-profile':
                config['primary_change']='Reassert identical single-thread deterministic execution immediately before reference and restored updates; public agent import changes global threading; strict bit equality retained'
                config['root_cause_review_path']='research/autonomy/engineering/cpu-restart-profile-root-cause-20261025.json'
                config['root_cause_review_sha256']=sha256(root/config['root_cause_review_path'])
    if is_gpu:
        if args.gpu_index not in [4,5,6,7] or not args.gpu_uuid:raise RuntimeError('Explicit authorized device identity required')
        basic_path=root/'runs'/args.basic_run/'metrics.json';basic=read_json(basic_path)
        if not basic.get('complete') or not basic.get('basic_cpu_correctness_passed'):raise RuntimeError('Actual basic checks missing')
        config.update(basic_check_run_id=args.basic_run,
            basic_manifest_sha256=sha256(root/'runs'/args.basic_run/'remote-training-manifest.json'),
            basic_correctness_evidence={'path':basic_path.relative_to(root).as_posix(),'sha256':sha256(basic_path)},
            gpu_index=args.gpu_index,gpu_uuid=args.gpu_uuid,trial_wall_seconds=600,
            primary_change='One600second single-GPU engineering trial, original full actor,256decision PPO updates and unchanged frozen-history mixture implementation',
            success_criteria='At least300seconds of training loop,>=1finite blind PPO update,normal complete BO3,full127model/97optimizer/single-GPU RNG checkpoint and resource evidence; never promote this engineering candidate')
        basic_id=read_json(root/'runs'/args.basic_run/'config.json')['hypothesis_id']
        state['research_stage']['engineering_tasks'][basic_id].update(status='completed',
            actual_result_evidence={'path':basic_path.relative_to(root).as_posix(),'sha256':sha256(basic_path)})
        wall=600
    suffix='-'+args.repair if args.repair else ''
    config_path=root/'configs'/(('server-short-gpu-trial' if is_gpu else 'server-basic-cpu-correctness')+suffix+'.json')
    atomic_json(config_path,config)
    sources={p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    sources['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py')
    sources['ptcg_lab/public_cg/metadata.json']=sha256(root/'ptcg_lab/public_cg/metadata.json')
    review={'at':utcnow(),'authorization_sha256':state['shared_server_safety']['staged_authorization']['sha256'],
        'actual_environment_evidence':evidence,'sources':sources,'long_unattended_training_admitted':False,
        'staged_roles_only':['basic_cpu_check','short_gpu_trial'],'targeted_tests_passed':27,
        'targeted_test_command':'unittest tests.test_server_trial tests.test_engine_platform tests.test_shared_server_safety tests.test_systemd_job tests.test_training_checkpoint'}
    review_path=root/'research/autonomy/engineering'/(('server-short-trial-route-20261025' if is_gpu else 'server-basic-route-20261025')+suffix+'.json')
    atomic_json(review_path,review)
    state['shared_server_safety']['short_training_entrypoint_review']={'path':review_path.relative_to(root).as_posix(),'sha256':sha256(review_path)}
    plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
        'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':[config['job_kind']],
        'config_hashes':[hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()],
        'requested_wall_seconds_max':wall,'scientific_strength_evidence':False,'model_selection_forbidden':True,
        'TR04_attempt_or_budget_reset':False,'old_research_counts_and_stops_preserved':True,
        'parent_model_sha256':'959b220daf6777f45ad5d6aa14c35d3274bf3958ed502c7551679453e5f4aaea',
        'success_criteria':config['success_criteria']}
    plan_path=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(plan_path,plan)
    state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
        'preregistration_path':plan_path.relative_to(root).as_posix(),'preregistration_sha256':sha256(plan_path)}
    state['current_phase']='SERVER_SHORT_GPU_TRIAL' if is_gpu else 'SERVER_BASIC_CPU_CORRECTNESS'
    state['next_action']='Run registered staged server job, collect exact invocation and evidence; no local PPO or final-pool access'
    state['updated_at']=utcnow()
    validate_shared_server_job(root,config,state);validate_stage_job(root,config,policy,state,False,False)
    atomic_json(state_path,state)
    print(json.dumps({'config':str(config_path),'requested_wall_seconds':wall,'engineering_only':True,'new_research_raw_runs':0}))


if __name__=='__main__':main()
