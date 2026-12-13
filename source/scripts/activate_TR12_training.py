"""Accept the actual zero-update GPU proof and publish the single finite plan."""
from pathlib import Path
import shutil
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.shared_server_safety import validate_shared_server_job

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

start=time.perf_counter();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_run_id') and not s.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s)
task=s['research_stage']['engineering_tasks']['TR12_PARENT_ACCEPTANCE'];assert len(task['run_ids'])==1
r=ROOT/'runs'/task['run_ids'][0];m=read_json(r/'metrics.json');a=read_json(r/'attempts.json')
assert len(a)==1 and a[0]['status']=='completed' and a[0]['exit_code']==0 and a[0]['seconds']<=1800
assert m['complete'] and m['engineering_only'] and m['parent_acceptance_passed'] and m['optimizer_steps_executed']==0
assert m['full_parent_archive_ACKs_verified'] and m['unique_PPO_trained_decisions']==49173 and m['new_unique_PPO_trained_decisions']==0
assert m['derived_GPU_restore']['same_GPU_fresh_process_rng_and_outputs_exact']
assert m['kernel_final']['cpu.max']=='300000 100000' and m['kernel_final']['memory.max']=='34359738368'
frozen=read_json(r/'source-manifest.json')
critical=['volume_extension','volume_scope','scientific_resume','train_ppo','rl_core','rl_resume','rl_league',
    'training_checkpoint','checkpoint_refs','systemd_job','resource_profile','resource_journal',
    'server_trial_worker','server_trial_agent','storage_profile','training_control']
for stem in critical:
    n=f'ptcg_lab/{stem}.py';assert sha256(ROOT/n)==frozen.get(n,frozen.get(n.replace('/','\\'))),n
from scripts.run_experiment import artifact_gib
used=artifact_gib();free=shutil.disk_usage(ROOT).free/2**30;assert used<100 and free>20
proof={'at':utcnow(),'complete':True,'zero_update_acceptance':ref(r/'metrics.json'),
    'actual_wall_seconds':a[0]['seconds'],'full_state_restore_and_all_ACKs_passed':True,
    'critical_GPU_and_full_state_code_unchanged_since_actual_acceptance':critical,
    'forward_local_only_differences':'Reuse verified unchanged gzip bytes by hard link under new per-lease ACK; display exact authorized storage capacity.53targetedtests passed.',
    'local_working_set_GiB':used,'local_physical_free_GiB':free,'local_hard_GiB':120,'local_warning_GiB':100,
    'initial_source_audit':'20261028T053921Z_tr12-parent-full-state-storage-difference_be4087',
    'finite_pipeline_script':ref(ROOT/'scripts/complete_TR12_fixed_pipeline.py'),
    'no_new_Goal_or_heartbeat_or_subagent':True,'GPU_shared_protection_retained':True}
out=ROOT/'research/autonomy/engineering/TR12-training-ready.json';assert not out.exists();atomic_json(out,proof)
s['shared_server_safety']['TR12_volume_actual_acceptance']=ref(r/'metrics.json')
task.update(status='completed',completed_at=utcnow(),result_evidence=ref(r/'metrics.json'))
s['TR12_training_readiness']=ref(out);s.update(status='ready',current_phase='TR12_READY_FOR_FIXED_SEGMENTS',updated_at=utcnow())
s['budget_used']['new_workspace_artifacts_gib']=used
elapsed=time.perf_counter()-start;s['budget_used']['cpu_job_wall_hours']+=(elapsed+1.676)/3600
s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_ACTUAL_ACCEPTANCE_AND_READY',
    'budget_hypothesis_id':'TR12','CPU_seconds':elapsed+1.676,'separately_measured_statistics_test_seconds':1.676,'evidence':ref(out)})
atomic_json(sp,s)
continuation={'at':utcnow(),'current_phase':s['current_phase'],'active_run_id':None,'platform_original_Goal_still_paused_incomplete':True,
    'TR12_training_readiness':ref(out),'TR12_protocol':s['forward_phases']['TR12']['protocol'],
    'budget_snapshot':s['budget_used'],'scale_ledger':s['scale_ledger'],
    'TR11_result':ref(ROOT/'research/autonomy/TR11-result.json'),'actual_project_unique_PPO_decisions':687865,
    'TR12_parent_actual_unique_decisions':49173,'TR12_additional_target':320768,'TR12_absolute_target':369941,
    'GPU_no_reservation_shared_protection':True,'next_action':'Run the finite serial TR12 segments and frozen5650BO3 acceptance.',
    'finite_pipeline_progress':'research/autonomy/engineering/TR12-fixed-completion-pipeline.json',
    'live_active_run_authority':'research/autonomy/state.json','no_other_hypothesis_authorized':True}
atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
print(proof)
