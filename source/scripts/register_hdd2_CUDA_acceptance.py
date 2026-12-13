"""New previously blocked CUDA gate only, not another CPU/TH hypothesis run."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);p=read_json(root/'research/autonomy/policy.json')
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect prior job first')
validate_activation(root,p,s);validate_no_unreconciled_remote(root,s)
name='HDD2_CUDA_FULL_RECOVERY_ACCEPTANCE'
if name in s['research_stage']['engineering_tasks']:raise RuntimeError('Only one unstarted CUDA gate, no reset')
cpu=root/'runs/20261026T175701Z_hdd2-CPU-evidence-return_59042a';cm=read_json(cpu/'metrics.json')
if not cm.get('complete') or not cm.get('all_files_hash_verified_and_fsynced_locally'):raise ValueError('CPU proofs must be durably archived first')
fresh=read_json(cpu/'archive/fresh-process-restore.json')
if not fresh.get('all127_model_and97_optimizer_exact') or fresh.get('CUDA_RNG_actually_reproduced') is not False:raise ValueError('Must be the still-unfulfilled actual CUDA gate')
c=read_json(root/'configs/hdd2-full-recovery-acceptance.json')
c.update(hypothesis_id=name,gpu_restore_required=True,cpu_throughput_probe=False,
    CPU_actual_archive={'path':(cpu/'metrics.json').relative_to(root).as_posix(),'sha256':sha256(cpu/'metrics.json')},
    previous_engineering_run_ids=['20261026T173643Z_hdd2-full-restore_21404e','20261026T173947Z_hdd2-full-restore-repair1_a6a45e','20261026T174414Z_hdd2-CPU-restore-and-throughput_a330b2','20261026T174645Z_hdd2-CPU-metadata-repair_20549a'],
    primary_change='Previously blocked actual CUDA gate now GPU6/7/4read-onlyprobeidle: full two127model97optimizer/allRNG/CPU-GPU48conditional parity/oracle/restart/identitystop on relocated environment.0newPPO, existingCPUproof archived.',
    success_criteria='OneauthorizedidleGPU,2CPU32GiB,<=900s kernel+controllerbound, fullrealCUDA RNG andfreshprocess, zeroPPO, allproofstate/metadata archived andexact ownstop authenticated. No switch ifnotcomplete.')
cp=root/'configs/hdd2-CUDA-full-recovery-acceptance.json';atomic_json(cp,c);pp=root/f'research/autonomy/preregistrations/{name}.json'
atomic_json(pp,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,'maximum_attempts':1,
    'requested_wall_seconds_max':900,'allowed_job_kinds':['server_storage_acceptance'],'config_hashes':[canonical_hash(c)],
    'distinct_gate_from_exhausted_CPU_acceptance_starts':True,'no_training_attempt_or_hypothesis_reopen':True})
s['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],'preregistration_path':pp.relative_to(root).as_posix(),'preregistration_sha256':sha256(pp)}
validate_stage_job(root,c,p,s,False,False);validate_shared_server_job(root,c,s)
s['storage_migration'].update(CUDA_acceptance_config=cp.relative_to(root).as_posix(),CPU_actual_archive=c['CPU_actual_archive'],
    GPU_restore_blocked_by_occupied_authorized_cards=False)
atomic_json(sp,s);print({'config':str(cp),'CUDA_gate_previously_not_passed':True,'scientific_attempts_added':0})
