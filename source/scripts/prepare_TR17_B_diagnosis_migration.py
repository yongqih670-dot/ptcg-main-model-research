"""New bounded diagnostic ticket after exact zero-update resource-stop reconciliation."""
import copy,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.tr17_framework import validate_manifest_local
from tr17_control_support import reference,register
from tr17_budget_support import extend
from tr17_science_pipeline import support

def main():
 with support('B_zero_update_diagnosis_resource_migration_preparation'):
  base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-b001-recovery-20261105'
  RID='20261105T062918Z_tr17-b-numerical-diagnosis-002_034460';run=root/'runs'/RID
  state=read_json(root/'research/autonomy/state.json')
  if state.get('active_job') or state.get('active_run_id'):raise ValueError('Old diagnostic must be fully reconciled')
  validate_no_unreconciled_remote(root,{'remote_job':read_json(run/'remote-job.json')})
  attempt=read_json(run/'attempts.json')[-1]
  if attempt['status']!='failed' or attempt['verified_shared_wait_seconds']<=0:raise ValueError('Expected resource-stopped original attempt')
  stop=read_json(dest/'BLOCKED_DIAGNOSIS_MIGRATION_STOP_REQUEST.json')
  if stop['request']['run_id']!=RID:raise ValueError('Owned zero-update stop proof differs')
  proof=dest/'RESOURCE_MIGRATION_REGISTERED.json'
  observation=sorted((run/'diagnostics').glob('capacity-*.json'))[-1]
  cards=read_json(observation)['observation']['authorized_GPUs']
  free6=next(x for x in cards if x['index']==6)
  if free6['free_MiB']<12288:raise ValueError('No sufficient authorized migration capacity')
  atomic_json(proof,{'at':utcnow(),'old_diagnostic_run_id':RID,'old_terminal':reference(root,run/'remote-terminal.json'),
   'stop_request':reference(root,dest/'BLOCKED_DIAGNOSIS_MIGRATION_STOP_REQUEST.json'),
   'actual_authorized_GPU_capacity':reference(root,observation),'prospective_preferred_GPU':free6,
   'old_gross_seconds':attempt['seconds'],'original_counted_GPU_seconds_retained':attempt['counted_execution_seconds'],
   'verified_shared_wait_seconds_exempt':attempt['verified_shared_wait_seconds'],
   'wrapper_overhead':reference(root,base/'case-execution/tr17-b-numerical-diagnosis-002-CPU-overhead.json'),
   'no_GPU_diagnosis_or_optimizer_step_had_begun':True,'latest_scientific_source_unchanged':'20261105T035922Z_tr17-b-science-001_fe278e',
   'source_actual_unique':847482,'pending_decisions':8402,'cursor':88,'old_failure_attempt_and_ticket_unchanged':True,
   'new_ticket_start_reprobes_all_authorized_GPUs_and_requires_exact_latest_GPU_restore':True})
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='Move the not-yet-started zero-update numerical diagnosis from capacity-blocked GPU7 to a currently available authorized card; old wait/fees retained.',
   evidence=[reference(root,proof)],remaining_science={'A':0,'B':91638})
  cfg=copy.deepcopy(read_json(base/'configs/tr17-b-numerical-diagnosis-002.json'))
  cfg.update(gpu_index=6,gpu_uuid=free6['uuid'])
  validate_manifest_local(root,cfg)
  path=base/'configs/tr17-b-numerical-diagnosis-003.json'
  register(root,cfg,path,'New same-input zero-update IEEE FP32 diagnosis ticket after exact terminal/empty-unit proof; prospective GPU6 preference, unchanged authorized4-7/start capacity checks')
  print({'config':path.relative_to(root).as_posix(),'old_net_GPU_seconds':attempt['counted_execution_seconds'],
   'verified_wait_exempt':attempt['verified_shared_wait_seconds'],'science_unchanged':True})

if __name__=='__main__':main()
