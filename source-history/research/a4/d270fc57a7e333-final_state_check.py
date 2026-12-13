"""Bounded independent full final model/Adam/all-RNG/workload comparison."""
import importlib,io,json,os,sys,time,types
from pathlib import Path
import psutil
from performance import ROOT,read
def compare(protocol,rows):
 os.environ['CUDA_VISIBLE_DEVICES']=''
 import torch
 torch.set_num_threads(1)
 proc=psutil.Process();proc.cpu_affinity([proc.cpu_affinity()[0]])
 project=ROOT.parents[4];sys.path.insert(0,str(project))
 from ptcg_lab.archive_compressed import verify_archive
 package=types.ModuleType('_v4_exact_numeric_checks');package.__path__=[str(ROOT/'baseline/ptcg_lab')];sys.modules[package.__name__]=package
 error=importlib.import_module(package.__name__+'.tr17_gpu_checks').error
 started=time.monotonic();gates={};comparisons={}
 def guard():
  if time.monotonic()-started>1800 or proc.memory_info().rss>2*2**30 or psutil.virtual_memory().available<8*2**30:raise RuntimeError('Bounded local final-state audit reserve')
 def load(row):
  guard();folder=Path(row['source_folder'])
  expected_root=ROOT if row['arm']=='B' else project/read(ROOT/'PARENT_REFERENCE.json')['parent_revision']
  if folder.resolve()!=expected_root/'reports'/('job-'+row['run_case']):raise ValueError('Full original state source escaped declared old/new revision')
  report=read(folder/'stdout.json');summary=report['summary'];expected=protocol['qualification'][row['arm']]
  same=(summary['actual_batch_sizes']==expected['expected_actual_batch_sizes'] and summary['positive_optimizer_steps']==expected['expected_positive_optimizer_steps'] and summary['successful_first_epoch_unique']==expected['expected_successful_first_epoch_unique'])
  gates[row['run_case']+'_same_workload']=same
  ref=summary['extra_evidence_full_ACK']['original_file_references']['final-engineering-state.pt']
  acks=[json.loads(line) for line in (folder/'actual-archive-ACKs.jsonl').read_text(encoding='utf-8').splitlines()]
  ack=next(x for x in acks if x['sha256']==ref['sha256'] and x['bytes']==ref['bytes'])
  raw=verify_archive(folder/'full-archive',ack,collect=True)
  return torch.load(io.BytesIO(raw),map_location='cpu',weights_only=False)
 for arm in ('A','B'):
  cases=[row for row in rows if row['arm']==arm];reference=load(cases[0]);comparisons[arm]=[]
  def state_payload(value):
   partial=dict(value['completed_partial']);partial['logs']=[{k:log[k] for k in ('epoch','offset','batch','skipped_for_kl')} for log in partial['logs']]
   return dict(value,completed_partial=partial)
  for row in cases[1:]:
   actual=load(row);difference=error(state_payload(reference),state_payload(actual));metrics_difference=error(reference['completed_partial']['logs'],actual['completed_partial']['logs']);guard();comparisons[arm].append({'reference':cases[0]['run_case'],'other':row['run_case'],'full_model_Adam_RNG_partial_state_max_error':difference,'diagnostic_loss_gradient_metrics_max_error_nonstate':metrics_difference});del actual
   gates[row['run_case']+'_complete_state']=difference<=5e-6
  del reference
 return {'gates':gates,'comparisons':comparisons,'wall_seconds':time.monotonic()-started,'no_GPU_used':True,'full_original_byte_ACKs_reverified':True}
