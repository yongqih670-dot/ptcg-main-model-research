"""Zero-update, same-input diagnosis of the frozen recurrent parity gate."""
import argparse, contextlib, time
from pathlib import Path
import torch
from .io import atomic_json,read_json,utcnow
from .framework_v2_training import semantic_digest
from .ppo_accounting import checkpoint_decisions
from .nt1_framework import admitted_switches
from .nt1_rl_core import load_full_actor,optimizer_for,restore_rng,rng_state
from .nt1_gpu_checks import before_optimizer
from .training_checkpoint import load_training_checkpoint
from .rl_resume import resume_journal
from .training_control import TrainingControl

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--ticket',required=True);args=parser.parse_args()
 ticket=read_json(args.ticket);job=Path(ticket['job_directory']);config=read_json(job/'payload-config.json')
 if (config.get('NT1_native_acceptance') is not True or config.get('NT1_engineering_case')!='parity_diagnosis'
     or config['NT1_arm']!='D1'):raise ValueError('Registered isolated B engineering diagnosis required')
 switches=admitted_switches(config,job)
 import os
 os.environ['CUBLAS_WORKSPACE_CONFIG']=':4096:8'
 control=TrainingControl(job,job.name,ticket['lease_epoch'],float(os.environ['PTCG_JOB_DEADLINE_UNIX']),
  lambda *a,**k:None,optimizations=switches)
 control.wait(120);torch.set_num_threads(2);torch.set_float32_matmul_precision('highest')
 torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
 loaded=load_training_checkpoint(job,config['archive_restore'],ticket['lease_epoch']);saved=loaded['saved']
 if checkpoint_decisions(saved)!=847482 or saved['version']!=108 or saved.get('partial_ppo'):
  raise ValueError('Exact failing latest B v108 state required')
 model,features,_=load_full_actor(job/'control'/config['bundle_path'],config['parent_model_sha256'],
  'cuda',reset_value=False,device_guard=lambda:control.wait(120),model_extensions=config['model_extensions'])
 settings=config['ppo'];optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate'])
 model.load_state_dict(saved['model']);optimizer.load_state_dict(saved['optimizer']);restore_rng(saved['rng'])
 def digest():return semantic_digest({'model':model.state_dict(),'optimizer':optimizer.state_dict(),'rng':rng_state()})
 expected=semantic_digest({'model':saved['model'],'optimizer':saved['optimizer'],'rng':saved['rng']})
 if digest()!=expected:raise ValueError('Exact CUDA model/Adam/all-RNG restore differs')
 replay=resume_journal(job,saved,config['archive_restore'],loaded['digest']);decisions=replay['decisions']
 if len(decisions)!=8402 or replay['next_series_id']!=88:raise ValueError('Complete failing pending input/cursor differs')
 restore_rng(saved['rng'])
 if any(p.is_floating_point() and p.dtype!=torch.float32 for p in model.parameters()):raise ValueError('FP32 model required')
 # This is the exact inherited history, not a fabricated zero-update log.
 atomic_json(job/'training-updates.json',saved['updates'])
 model._checkpoint_safe_point=lambda:control.wait(90)
 from torch.nn.attention import sdpa_kernel,SDPBackend
 from .nt1_fp32_norm import install as install_norm,restore as restore_norm
 original_fastpath=torch.backends.mha.get_fastpath_enabled()
 original_blas=torch.backends.cuda.preferred_blas_library()
 original_deterministic=torch.are_deterministic_algorithms_enabled()
 rows=[]
 try:
  for name,backend,normalization in [
   ('cudnn_ieee_native_norm_GPU',SDPBackend.CUDNN_ATTENTION,None),
   ('two_pass_norm_default_GPU',None,'two_pass'),('two_pass_norm_math_GPU',SDPBackend.MATH,'two_pass'),
   ('shifted_norm_default_GPU',None,'shifted_two_pass'),('shifted_norm_math_GPU',SDPBackend.MATH,'shifted_two_pass'),
   ('pairwise_norm_default_GPU',None,'shifted_pairwise'),('pairwise_norm_math_GPU',SDPBackend.MATH,'shifted_pairwise')]:
   control.wait(150);folder=job/name;folder.mkdir()
   atomic_json(job/'progress.json',{'at':utcnow(),'stage':'zero_update_numerical_diagnosis','case':name,
    'actual_unique':847482,'pending_decisions':8402,'optimizer_steps_executed':0})
   began=time.monotonic();torch.backends.mha.set_fastpath_enabled(True)
   scope=sdpa_kernel(backend) if backend is not None else contextlib.nullcontext()
   originals=install_norm(model,normalization) if normalization else []
   try:
    torch.backends.cuda.preferred_blas_library('cublas');torch.use_deterministic_algorithms(False)
    with scope:
     try:metrics=before_optimizer(model,decisions,features.b.STOP,folder,108)
     except ValueError:
      failed=folder/'NT1-real-input-parity-failed.json'
      if not failed.exists():raise
      metrics=read_json(failed)
   except RuntimeError as exc:
    metrics={'complete':False,'unsupported_or_failed':type(exc).__name__+': '+str(exc),'real_decisions_verified':False}
   finally:restore_norm(originals)
   if digest()!=expected:raise ValueError('Diagnostic replay changed model/Adam/full RNG')
   rows.append({'case':name,'seconds':time.monotonic()-began,'metrics':metrics,
    'BLAS':'cublas','deterministic':False,'normalization':normalization or 'original_native',
    'CUBLAS_WORKSPACE_CONFIG':os.environ['CUBLAS_WORKSPACE_CONFIG'],
    'FP32_matmul_precision':torch.get_float32_matmul_precision(),'TF32_matmul':torch.backends.cuda.matmul.allow_tf32,
    'TF32_cudnn':torch.backends.cudnn.allow_tf32})
   atomic_json(job/'NT1-numerical-parity-diagnosis-progress.json',{'at':utcnow(),'cases':rows})
 finally:
  torch.backends.mha.set_fastpath_enabled(original_fastpath)
  torch.backends.cuda.preferred_blas_library(original_blas)
  torch.use_deterministic_algorithms(original_deterministic)
 report={'at':utcnow(),'complete':True,'engineering_only':True,'scientific_decision_credit':0,
  'source_run_id':config['segment_source_run_id'],'source_actual_unique':847482,'source_version':108,
  'source_model_Adam_all_RNG_exact_and_unchanged':digest()==expected,'pending_decisions':8402,'cursor':88,
  'new_sampled_decisions':0,'optimizer_steps_executed':0,'frozen_tolerance':1e-4,'cases':rows,
  'model_parameters_FP32':True,'AMP_enabled':False,'process_only_numerical_backend_configuration':True,
  'production_backend_not_changed_by_diagnosis':True,'promotion_eligible':False}
 atomic_json(job/'NT1-numerical-parity-diagnosis.json',report)
 atomic_json(job/'latest-exact-GPU-restore.json',{'at':utcnow(),'complete':True,'source_run_id':config['segment_source_run_id'],
  'version':108,'actual_unique':847482,'model_optimizer_all_RNG_exact':True,'optimizer_steps_executed':0})

if __name__=='__main__':main()
