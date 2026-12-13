"""Zero-update, same-input diagnosis of the frozen recurrent parity gate."""
import argparse, contextlib, time
from pathlib import Path
import torch
from .io import atomic_json,read_json,utcnow
from .framework_v2_training import semantic_digest
from .ppo_accounting import checkpoint_decisions
from .tr17_framework import admitted_switches
from .tr17_rl_core import load_full_actor,optimizer_for,restore_rng,rng_state
from .tr17_sampling import cpu_replica
from .tr17_gpu_checks import before_optimizer
from .training_checkpoint import load_training_checkpoint
from .rl_resume import resume_journal
from .training_control import TrainingControl

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--ticket',required=True);args=parser.parse_args()
 ticket=read_json(args.ticket);job=Path(ticket['job_directory']);config=read_json(job/'payload-config.json')
 if (config.get('TR17_native_acceptance') is not True or config.get('TR17_engineering_case')!='parity_diagnosis'
     or config['TR17_arm']!='B'):raise ValueError('Registered isolated B engineering diagnosis required')
 switches=admitted_switches(config,job)
 import os
 control=TrainingControl(job,job.name,ticket['lease_epoch'],float(os.environ['PTCG_JOB_DEADLINE_UNIX']),
  lambda *a,**k:None,optimizations=switches)
 control.wait(120);torch.set_num_threads(2);torch.backends.cuda.matmul.allow_tf32=False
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
 restore_rng(saved['rng']);cpu_model=cpu_replica(model)
 if digest()!=expected:raise ValueError('Constructing CPU replica changed original state')
 model._checkpoint_safe_point=lambda:control.wait(90)
 cpu_model._checkpoint_safe_point=lambda:control.wait(90)
 from torch.nn.attention import sdpa_kernel,SDPBackend
 original_fastpath=torch.backends.mha.get_fastpath_enabled()
 rows=[]
 try:
  for name,actor,backend,fastpath in [
   ('original_CPU',cpu_model,None,True),('original_GPU',model,None,True),
   ('math_GPU',model,SDPBackend.MATH,True),('math_no_MHA_fastpath_GPU',model,SDPBackend.MATH,False)]:
   control.wait(150);folder=job/name;folder.mkdir()
   atomic_json(job/'progress.json',{'at':utcnow(),'stage':'zero_update_numerical_diagnosis','case':name,
    'actual_unique':847482,'pending_decisions':8402,'optimizer_steps_executed':0})
   began=time.monotonic();torch.backends.mha.set_fastpath_enabled(fastpath)
   scope=sdpa_kernel(backend) if backend is not None else contextlib.nullcontext()
   with scope:
    try:metrics=before_optimizer(actor,decisions,features.b.STOP,folder,108)
    except ValueError:
     failed=folder/'TR17-real-input-parity-failed.json'
     if not failed.exists():raise
     metrics=read_json(failed)
   if digest()!=expected:raise ValueError('Diagnostic replay changed model/Adam/full RNG')
   rows.append({'case':name,'seconds':time.monotonic()-began,'metrics':metrics})
   atomic_json(job/'TR17-numerical-parity-diagnosis-progress.json',{'at':utcnow(),'cases':rows})
 finally:torch.backends.mha.set_fastpath_enabled(original_fastpath)
 report={'at':utcnow(),'complete':True,'engineering_only':True,'scientific_decision_credit':0,
  'source_run_id':config['segment_source_run_id'],'source_actual_unique':847482,'source_version':108,
  'source_model_Adam_all_RNG_exact_and_unchanged':digest()==expected,'pending_decisions':8402,'cursor':88,
  'new_sampled_decisions':0,'optimizer_steps_executed':0,'frozen_tolerance':1e-4,'cases':rows,
  'production_backend_not_changed_by_diagnosis':True,'promotion_eligible':False}
 atomic_json(job/'TR17-numerical-parity-diagnosis.json',report)
 atomic_json(job/'latest-exact-GPU-restore.json',{'at':utcnow(),'complete':True,'source_run_id':config['segment_source_run_id'],
  'version':108,'actual_unique':847482,'model_optimizer_all_RNG_exact':True,'optimizer_steps_executed':0})

if __name__=='__main__':main()
