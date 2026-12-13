"""Last bounded engineering startup, CPU checks while all authorized GPUs busy."""
import sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


def main():
    root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);p=read_json(root/'research/autonomy/policy.json')
    if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect previous job first')
    validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
    identity='HDD2_ACTUAL_FULL_RECOVERY_ACCEPTANCE';row=s['research_stage']['engineering_tasks'][identity]
    expected=['20261026T173643Z_hdd2-full-restore_21404e','20261026T173947Z_hdd2-full-restore-repair1_a6a45e']
    if row['run_ids']!=expected:raise ValueError('Exact two recorded zero-startup failures required')
    spent=0
    for rid in expected:
        run=root/'runs'/rid;attempt=read_json(run/'attempts.json')
        if len(attempt)!=1 or attempt[0]['status']!='failed' or (run/'remote-job.json').exists():raise ValueError('Prior remote service might have started')
        spent+=attempt[0]['seconds']
    config=read_json(root/'configs/hdd2-full-recovery-acceptance-repair1.json');remaining=min(config['original_deadline_unix']-time.time(),1200-spent)
    if remaining<600:raise ValueError('Existing engineering time boundary insufficient')
    config.update(gpu_restore_required=False,cpu_throughput_probe=True,engineering_retry_index=2,
        engineering_retry_of=expected[-1],primary_change='CPU-only third/final bounded engineering startup becauseGPU4-7allbusy. Verify fullCPUrestore/allCUDAbytespreserved,simulator,blind/conditionals,CPURNG,newprocess,stop,plus2vs4threadrealselfplaythroughput; noCUDArestoreclaim/switch/PPO.')
    config['server_resource_profile']={**config['server_resource_profile'],'cpu_quota_cores':4}
    cp=root/'configs/hdd2-CPU-recovery-acceptance.json';atomic_json(cp,config)
    prior=root/row['preregistration_path'];plan=read_json(prior);pp=root/f'research/autonomy/preregistrations/{identity}-forward-CPU-final-start.json'
    if pp.exists():raise RuntimeError('Do not reset final engineering startup')
    atomic_json(pp,{**plan,'at':utcnow(),'config_hashes':[*plan['config_hashes'],canonical_hash(config)],
        'prior_plan':{'path':prior.relative_to(root).as_posix(),'sha256':sha256(prior)},'maximum_additional_starts':1,
        'two_prior_failed_starts_seconds_preserved':spent,'CPU_only_scope_does_not_pass_CUDA_or_open_training':True})
    row.update(preregistration_path=pp.relative_to(root).as_posix(),preregistration_sha256=sha256(pp))
    validate_stage_job(root,config,p,s,False,False);validate_shared_server_job(root,config,s)
    s['storage_migration'].update(GPU_restore_blocked_by_occupied_authorized_cards=True,
        GPU_availability_evidence={'path':'research/environment/hdd2-acceptance-GPU-availability-20261027.json','sha256':sha256(root/'research/environment/hdd2-acceptance-GPU-availability-20261027.json')},
        CPU_acceptance_config=cp.relative_to(root).as_posix(),engineering_start_limit=3)
    atomic_json(sp,s);print({'config':str(cp),'wall_seconds':int(remaining),'prior_seconds_preserved':spent,'training_admitted':False})


if __name__=='__main__':main()
