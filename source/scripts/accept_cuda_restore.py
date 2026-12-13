"""Record real original-TR04 CUDA proof without opening long-training gates."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
root=Path(__file__).resolve().parents[1];state_path=root/'research/autonomy/state.json';state=read_json(state_path)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active controlled job first')
directory=(root/'runs'/args.run).resolve()
if directory.parent!=root/'runs':raise ValueError('CUDA proof escaped workspace')
config=read_json(directory/'config.json');metrics=read_json(directory/'metrics.json');report=metrics['gpu_restore_audit']
attempts=read_json(directory/'attempts.json')
if config.get('check_variant')!='gpu_existing' or len(attempts)!=1 or attempts[0]['status']!='completed' or attempts[0]['exit_code']!=0 or attempts[0]['seconds']>300:
    raise ValueError('Completed bounded original CUDA proof required')
validate_no_unreconciled_remote(root,{'remote_job':read_json(directory/'remote-job.json')})
required=['complete','passed','fresh_process_verified','original_TR04_cuda_rng_application_verified',
    'checkpoint_and_last_pending_rng_reproduced','source_bytes_unchanged','same_GPU_outputs_and_rng_exact','model_selection_forbidden']
if any(report.get(key) is not True for key in required) or not metrics.get('original_TR04_CUDA_restore_verified'):raise ValueError('Actual GPU proof incomplete')
if (report['full_model_tensors'],report['optimizer_states'],report['conditional_logp_checks'])!=(127,97,48) or report['conditional_logp_tolerance']!=1e-4 or report['conditional_logp_max_error']>1e-4:
    raise ValueError('Original full-state/numerical criteria differ')
source=config['existing_restore_source']
if report['cursor']!=source['cursor'] or report['source_checkpoint_sha256']!=source['checkpoint_reference']['sha256'] or report['source_run_id']!=source['run_id'] or report['gpu_uuid']!=config['gpu_uuid']:
    raise ValueError('Original source/cursor/device binding differs')
if report['training_updates_executed']!=0 or metrics['training_updates_executed']!=0 or report['long_unattended_training_admitted'] is not False:
    raise ValueError('Engineering proof cannot consume scientific training or open long-run gate')
if read_json(directory/'remote-results/gpu-restore-audit.json')!=report:raise ValueError('Raw durable GPU audit differs')
probe=read_json(directory/'server-start-observation.json')['gpu-start-probe.json'];row=probe['selected_row']
if int(row[0]) not in [4,5,6,7] or int(row[0])!=config['gpu_index'] or row[1]!=config['gpu_uuid'] or int(row[2])>64 or int(row[3])>1 or not probe['no_existing_compute_users']:
    raise ValueError('Authorized idle single GPU was not confirmed at launch')
if metrics['peak_workspace_bytes']>10*2**30 or metrics['minimum_free_bytes']<20*2**30 or metrics['cgroup_memory_peak_bytes']>4*2**30 or report['gpu_peak_allocated_bytes']>10*2**30:
    raise ValueError('Actual resource envelope exceeded')
original='34f2a4db2602ccf041ba274c44c286af689aff362bfb79780709af1acddef1f4'
if report['original_checkpoint_sha256']!=original or sha256(root/'runs/20261023T182702Z_tr04-ppo-lambda99_f9bdaf/checkpoint.pt')!=original:
    raise ValueError('Original scientific checkpoint changed')
def evidence(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
result={'at':utcnow(),'classification':'actual_original_TR04_CUDA_restore_passed_engineering_only','run_id':directory.name,
    'metrics':evidence(directory/'metrics.json'),'raw_report':evidence(directory/'remote-results/gpu-restore-audit.json'),
    'report':report,'actual_GPU_job_seconds':attempts[0]['seconds'],'torch_GPU_peak_allocated_bytes':report['gpu_peak_allocated_bytes'],
    'NVML_sampling_note':'Short inference allocations may fall between10s resource samples; sampled0MiB does not mean no GPU usage.',
    'TR04_scientific_attempt_untouched':True,'live_archive_fault_integration_still_pending':True,
    'long_unattended_training_admitted':False,'promotion_eligible':False}
path=root/'research/autonomy/engineering/TR04-CUDA-restore-result-20261025.json';atomic_json(path,result)
state['research_stage']['engineering_tasks'][config['hypothesis_id']].update(status='completed',completed_at=utcnow(),actual_result_evidence=evidence(directory/'metrics.json'))
state['hybrid_execution'].update(original_TR04_CUDA_rng_application_verified=True,original_TR04_CUDA_restore_evidence=evidence(path),
    full_long_run_acceptance_still_pending=True,remote_training_active=False)
state['current_phase']='HYBRID_LIVE_ARCHIVE_ACCEPTANCE_PENDING';state['updated_at']=utcnow()
state['next_action']='Complete durable lossless compressed NEW rollout storage and actual live server archive/ACK/backpressure/fault integration; retain raw byte hashes and old archives. Then activate full hybrid route and continue originalTR04 remaining scientific attempt<=3600s; no local PPO or premature final evaluation.'
atomic_json(state_path,state)
print({'CUDA_restore_passed':True,'GPU_job_seconds':attempts[0]['seconds'],'max_logp_error':report['conditional_logp_max_error'],'scientific_updates':0,'long_training_admitted':False})
