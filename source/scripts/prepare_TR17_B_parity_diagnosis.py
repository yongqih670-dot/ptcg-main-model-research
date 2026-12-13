"""Register a bounded same-input zero-update GPU diagnosis under existing authority."""
import copy,sys,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,utcnow
from tr17_control_support import reference,source,archive_sources,register,freeze_runtime_candidate
from tr17_budget_support import extend
from tr17_science_pipeline import support

def main():
 with support('B_frozen_parity_numerical_diagnosis_preparation'):
  base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-b001-recovery-20261105'
  state=read_json(root/'research/autonomy/state.json');entry=state['forward_phases']['TR17']['arms']['B']
  RID='20261105T035922Z_tr17-b-science-001_fe278e';run=root/'runs'/RID
  if entry.get('latest_scientific_source')!=RID or entry['actual_new_unique']!=8362:raise ValueError('Exact latest fully preserved B state required')
  with (dest/'CPU-frozen-gates.log').open('xb') as log:
   result=subprocess.run([sys.executable,'-X','utf8','-m','unittest','tests.test_tr17_runtime','tests.test_tr17_optimizer_snapshot','tests.test_tr17_transaction','-v'],cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=180)
  if result.returncode:raise ValueError('Original frozen gates/transaction regression failed')
  runtime=freeze_runtime_candidate(root)
  before=state['forward_phases']['TR17']['accepted_runtime_manifest']
  old=read_json(root/before['path'])['runtime_sources'];new=read_json(root/runtime['path'])['runtime_sources']
  changed=sorted(k for k in set(old)|set(new) if old.get(k)!=new.get(k))
  if changed!=['ptcg_lab/tr17_parity_diagnosis.py','ptcg_lab/tr17_server.py','ptcg_lab/tr17_server_worker.py']:
   raise ValueError('Only isolated diagnostic role may change before actual diagnosis')
  report=dest/'NUMERICAL_DIAGNOSIS_REGISTERED.json'
  atomic_json(report,{'at':utcnow(),'source_failure':reference(root,run/'remote-results/TR17-real-input-parity-failed.json'),
   'latest_full_state':entry['latest_full_state_proof'],'frozen_tolerance':1e-4,
   'new_runtime':runtime,'prior_accepted_runtime':before,'changed_sources':changed,
   'same_real_complete_pending_decisions':8402,'new_scientific_decisions':0,'optimizer_steps':0,
   'maximum_GPU_job_seconds':3600,'no_new_science_or_production_backend_change':True,
   'original_frozen_gates_regression':reference(root,dest/'CPU-frozen-gates.log')})
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='One isolated GPU zero-update same8402-input CPU/defaultGPU/mathGPU diagnosis of frozen1e-4 parity failure.',
   evidence=[reference(root,report),reference(root,dest/'POSTFLIGHT_COMPLETE.json')],remaining_science={'A':0,'B':91638})
  cfg=copy.deepcopy(read_json(run/'config.json'));cfg.pop('TR17_frozen_start',None);cfg.pop('TR17_acceptance_bundle',None)
  idx=run/'remote-results/recovery-v2.json'
  cfg.update(engineering_only=True,TR17_engineering_case='parity_diagnosis',source_run_id=RID,
   existing_restore_source=source(root,RID),source_v2={'index_sha256':reference(root,idx)['sha256'],'point':read_json(idx)['points'][-1]},
   framework_v3_manifest=runtime,local_archive_sources=archive_sources(root,RID),inline_archive_postflight=False,
   training_wall_seconds=3600,reserved_future_bytes=2*2**30)
  path=base/'configs/tr17-b-numerical-diagnosis-001.json'
  register(root,cfg,path,'Isolated latest B state/8402 complete pending; exact unchanged1e-4 gate CPU/GPU kernel diagnosis,zero optimizer updates')
  print({'config':path.relative_to(root).as_posix(),'runtime':runtime,'test_log':str(dest/'CPU-frozen-gates.log')})

if __name__=='__main__':main()
