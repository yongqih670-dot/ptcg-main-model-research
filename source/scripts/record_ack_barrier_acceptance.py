"""Record the completed real server check without rewriting old receipts."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp)
rid='20261026T125553Z_post-tr08-actual-ack-barrier_b7825d';run=p/'runs'/rid
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect running job first')
validate_no_unreconciled_remote(p,s)
m=read_json(run/'metrics.json');a=m['archive_live_audit'];b=a['production_barrier'];t=read_json(run/'remote-terminal.json')
attempt=read_json(run/'attempts.json')
if len(attempt)!=1 or attempt[0]['status']!='completed' or attempt[0]['exit_code']!=0:raise ValueError('Actual job must have completed')
if not (m['complete'] and m['actual_ACK_lag_barrier_passed'] and a['source_files_untouched'] and a['full_payload_bytes_unchanged']
        and a['Python_numpy_CPU_RNG_unchanged'] and a['full_payload_model_tensors']==127 and a['optimizer_states']==97
        and a['GPU_visible_devices']==a['new_training_updates']==a['new_training_samples']==0
        and a['actual_under_and_over_declared_size_refused']==[1,3]
        and b['ACK_wait_seconds']>=15 and b['post_ACK_writer_rotations']==2
        and b['both_retained_points_clear_of_consumed_refs'] and b['new_rollouts_during_barrier']==0):
    raise ValueError('Incomplete actual barrier evidence')
if t['service_properties']['ExecMainStatus']!='0' or t['service_properties']['ControlGroup']:raise ValueError('Positive completed service required')
kernel=m['kernel_initial']
if (kernel['cpu.max'],kernel['memory.max'],kernel['memory.swap.max'])!=('200000 100000','34359738368','0'):
    raise ValueError('Actual share limits differ')
if m['peak_workspace_bytes']>10*2**30 or m['minimum_free_bytes']<20*2**30:raise ValueError('Original disk safeguards violated')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
# Compare the actual immutable payload against the current production core.
core=['archive_barrier.py','archive_ack.py','archive_outbox.py','archive_compressed.py','archive_prefix.py',
      'checkpoint_refs.py','training_checkpoint.py','train_ppo.py','bounded_io.py','io.py','server_workspace.py']
tested={}
for name in core:
    relative='ptcg_lab/'+name;frozen=run/'source'/relative;current=p/relative
    if sha256(frozen)!=sha256(current):raise ValueError('Core changed after actual server test: '+relative)
    tested[relative]=sha256(frozen)
dest=p/'research/autonomy/engineering/post-TR08-ACK-barrier-actual-acceptance-20261026.json'
if dest.exists():raise RuntimeError('Existing acceptance must be recovered, not overwritten')
receipt={'at':utcnow(),'status':'actual_ACK_lag_barrier_acceptance_passed','engineering_only':True,
    'actual_run_id':rid,'metrics':ev(run/'metrics.json'),'terminal':ev(run/'remote-terminal.json'),
    'actual_CPU_job_seconds':attempt[0]['seconds'],'actual_ACK_wait_seconds':b['ACK_wait_seconds'],
    'post_ACK_writer_rotations':2,'two_retained_points_and_durable_originals_protected':True,
    'actual_full_payload_tensors':127,'actual_optimizer_states':97,'model_optimizer_RNG_unchanged':True,
    'GPU_devices_and_PPO_updates_and_new_samples':0,'actual_CPU_cores':2,'actual_memory_GiB':32,
    'actual_peak_memory_bytes':m['cgroup_memory_peak_bytes'],'actual_project_growth_bytes':m['project_growth_bytes'],
    'actual_peak_workspace_bytes':m['peak_workspace_bytes'],'actual_minimum_free_bytes':m['minimum_free_bytes'],
    'JSON_under_and_over_declared_sizes_refused':[1,3],'tested_production_core':tested,
    'old_all_scientific_attempts_costs_counts_stop_decisions_champion_and_final_pool_unchanged':True,
    'not_an_additional_scientific_attempt_or_strength_claim':True}
atomic_json(dest,receipt)
task=s['research_stage']['engineering_tasks']['POST_TR08_ACK_LAG_BARRIER_ACCEPTANCE']
if task['run_ids']!=[rid]:raise ValueError('Engineering scope identity differs')
task.update(status='completed',completed_at=utcnow(),evidence=ev(dest))
s['shared_server_safety']['actual_ACK_lag_barrier_acceptance']=ev(dest)
s.update(updated_at=utcnow(),current_phase='POST_TR08_ACTUAL_ACK_BARRIER_ACCEPTED',
    next_action='Register a genuine new TR09 epochs2to4 hypothesis from originalfullH002; LR1e-5, originalscientificpanel andbudget unchanged. Require actualacceptedbarrier andperbatchCPU/GPUparity. TR04-08 stayclosed.')
atomic_json(sp,s)
latest=read_json(p/'research/autonomy/latest-continuation.json')
latest.update(at=utcnow(),current_phase=s['current_phase'],active_run_id=None,active_PID=None,exec_session_id=None,
    actual_barrier_acceptance_passed=True,actual_barrier_acceptance=ev(dest),next_action=s['next_action'],
    budget_snapshot=s['budget_used'],TR08_orphan_167_requires_full_cold_audit=False)
atomic_json(p/'research/autonomy/latest-continuation.json',latest)
print({'actual_acceptance':ev(dest),'seconds':attempt[0]['seconds'],'ACK_wait':b['ACK_wait_seconds'],'rotations':2,'budget':s['budget_used']})
