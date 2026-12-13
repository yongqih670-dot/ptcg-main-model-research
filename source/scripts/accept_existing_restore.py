"""Accept only the completed real Linux proof; leave all other gates closed."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
root=Path(__file__).resolve().parents[1];state_path=root/'research/autonomy/state.json';state=read_json(state_path)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect controlled job completion first')
directory=(root/'runs'/args.run).resolve()
if directory.parent!=root/'runs':raise ValueError('Proof run escaped project')
config=read_json(directory/'config.json');metrics=read_json(directory/'metrics.json');report=metrics['restore_audit']
if config.get('check_variant')!='compact_existing' or not config.get('model_selection_forbidden'):
    raise ValueError('Expected independently registered read-only source proof')
attempts=read_json(directory/'attempts.json')
if len(attempts)!=1 or attempts[0]['status']!='completed' or attempts[0]['exit_code']!=0:raise ValueError('Actual controlled job did not complete')
validate_no_unreconciled_remote(root,{'remote_job':read_json(directory/'remote-job.json')})
required=['complete','linux_full_compact_restore_verified','fresh_process_verified','cpu_rng_application_verified',
    'cuda_rng_bytes_preserved','pending_update_input_exact','fixed_statistics_and_cursor_exact',
    'two_published_recovery_points_verified','unpublished_hot_checkpoint_ignored','all_pending_shards_and_summaries_pinned',
    'existing_source_files_untouched']
if not metrics.get('complete') or any(report.get(key) is not True for key in required):raise ValueError('Real Linux proof is incomplete')
if (report['full_model_tensors'],report['optimizer_states'],report['history_members'],report['pending_shards'],report['pending_decisions'])!=(127,97,31,35,5430):
    raise ValueError('Full original checkpoint/history/update-input coverage differs')
if report['conditional_logp_checks']!=48 or report['conditional_logp_tolerance']!=1e-4 or report['conditional_logp_max_error']>1e-4:
    raise ValueError('Original strict conditional log-prob criterion failed')
if report['training_updates_executed']!=0 or report['cuda_rng_application_verified'] is not False or report['live_archive_ack_integrated'] is not False or report['long_unattended_training_admitted'] is not False:
    raise ValueError('Read-only proof cannot authorize GPU/long-training/ACK acceptance')
if report['existing_source_run_id']!=config['existing_restore_source']['run_id'] or report['existing_source_lease_epoch']!=config['existing_restore_source']['lease_epoch']:
    raise ValueError('Source run or original fenced lease differs')
if read_json(directory/'remote-results/restore-audit.json')!=report:raise ValueError('Raw durable report and parsed metrics differ')
original=root/'runs/20261023T182702Z_tr04-ppo-lambda99_f9bdaf/checkpoint.pt'
expected='34f2a4db2602ccf041ba274c44c286af689aff362bfb79780709af1acddef1f4'
if report['original_checkpoint_sha256']!=expected or sha256(original)!=expected:raise ValueError('Original scientific checkpoint changed')
protected={'research/opponents/release_anchor.json':'e50ade72d159608b06745f65c3a9cf3bfbdc321de34654cda4010f48f2ccd2de',
    'research/opponents/final_holdout_v2.json':'d5131485786e65c077c30dcae67f56dc3fec975b5b87b14a99c36fca677bb6f9'}
if any(sha256(root/path)!=digest for path,digest in protected.items()):raise ValueError('Protected anchor/final pool changed')
def evidence(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
result={'at':utcnow(),'classification':'actual_linux_compact_restore_passed_engineering_only',
    'run_id':directory.name,'metrics':evidence(directory/'metrics.json'),'raw_report':evidence(directory/'remote-results/restore-audit.json'),
    'source_failed_job_still_failed':report['existing_source_run_id'],'original_source_attempts_preserved':True,
    'parent_scope_not_extended':True,'no_reupload_or_parent_file_writes':True,'actual_cpu_job_seconds':attempts[0]['seconds'],
    'report':report,'protected_hashes':protected,'GPU_rng_application_still_pending':True,
    'live_archive_fault_integration_still_pending':True,'long_unattended_training_admitted':False,'promotion_eligible':False}
result_path=root/'research/autonomy/engineering/TR04-linux-restore-result-20261025.json';atomic_json(result_path,result)
identity=config['hypothesis_id'];state['research_stage']['engineering_tasks'][identity].update(status='completed',completed_at=utcnow(),actual_result_evidence=evidence(directory/'metrics.json'))
state['hybrid_execution'].update(compact_restore_verified_on_linux=True,compact_linux_restore_evidence=evidence(result_path),
    full_long_run_acceptance_still_pending=True,remote_training_active=False)
state['current_phase']='HYBRID_LIVE_ARCHIVE_AND_CUDA_ACCEPTANCE_PENDING'
state['next_action']='Use actual Linux restore proof to complete bounded real server online archive/ACK/backpressure/fault integration and original-checkpoint CUDA RNG application. Keep oldTR04 second attempt<=3600s untouched until scientific continuation; no local PPO, no final-pool access or premature long-training activation.'
state['updated_at']=utcnow();atomic_json(state_path,state)
print({'actual_Linux_restore_passed':True,'run_id':directory.name,'model_tensors':127,'optimizer_states':97,
    'pending_decisions':5430,'max_logp_error':report['conditional_logp_max_error'],'long_training_admitted':False})
