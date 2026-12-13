"""Ensure reuse accepts new values but rejects format, code and environment drift."""
from pathlib import Path
import copy
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import torch
from ptcg_lab.tr13_acceptance_reuse import AUTH,canonical_hash,format_signature,envelope,check_state,certificate,validate_remote,scientific_sources
from ptcg_lab.tr13_gpu_cursor_acceptance import compare_tensors
ROOT=Path(__file__).resolve().parents[1]
state={'model':{'weight':torch.ones(2,3)},'optimizer':{'state':{0:{'step':torch.tensor(1.),'exp_avg':torch.zeros(2,3)}},'param_groups':[{'params':[0]}]},
       'rng':{'python':(),'numpy':(),'torch':torch.get_rng_state(),'cuda':[torch.get_rng_state()]},'cpu_sampler_rng':torch.get_rng_state()}
evidence={name:{} for name in ['native_GPU','initial_full_archive','initial_two_cold_points','first_real_CUDA_partial_PPO']}
doc={'authority':AUTH,'complete':True,'recovery_index_schema':3,'latest_only':True,'two_recovery_points_retained':True,
     'accepted_evidence':evidence,'model_format_sha256':canonical_hash(format_signature(state)),
     'scientific_sources':scientific_sources(ROOT),'runtime_environment_sha256':canonical_hash({'version':'same'}),
     'native_engine_files':{'native':'abc'},'training_config':{'ppo':{'epochs':2}},'source_bundle_inputs':{'actor':'fixed'}}
scope=envelope(doc,{})
new=copy.deepcopy(state);new['model']['weight'].add_(5);assert check_state(new,scope)
for change in ['shape','optimizer_dtype','cuda_count']:
    broken=copy.deepcopy(state)
    if change=='shape':broken['model']['weight']=torch.ones(3,3)
    if change=='optimizer_dtype':broken['optimizer']['state'][0]['exp_avg']=torch.zeros(2,3,dtype=torch.float64)
    if change=='cuda_count':broken['rng']['cuda'].append(torch.get_rng_state())
    try:check_state(broken,scope)
    except ValueError:pass
    else:raise AssertionError('Format mutation accepted: '+change)
bad=copy.deepcopy(scope);bad['document']['latest_only']=False
try:certificate(bad)
except ValueError:pass
else:raise AssertionError('Changed certificate accepted')
ticket={'new_diagnostic_identity':'TR13','project_root':'private','gpu_uuid':'owned'}
manifest={'acceptance_reuse':scope,'training_config':doc['training_config'],'file_map':[{'path':'actor','sha256':'fixed'}]}
engine={'files':{'native':{'sha256':'abc'}}}
with patch('ptcg_lab.tr13_acceptance_reuse.runtime_fingerprint',return_value={'version':'same'}):
    validate_remote(None,ticket,manifest,engine)
with patch('ptcg_lab.tr13_acceptance_reuse.runtime_fingerprint',return_value={'version':'changed'}):
    try:validate_remote(None,ticket,manifest,engine)
    except ValueError:pass
    else:raise AssertionError('Changed runtime accepted')
with patch('ptcg_lab.tr13_acceptance_reuse.scientific_sources',return_value={'changed':'code'}):
    try:validate_remote(None,ticket,manifest,engine)
    except ValueError:pass
    else:raise AssertionError('Changed training code accepted')
print('PASS: changed trained values accepted; shape/optimizer/RNG, certificate, environment and code drift rejected')
baseline={'x':torch.ones(4)}
assert compare_tensors(baseline,{'x':torch.ones(4)+1e-7},baseline)['passed']
assert not compare_tensors(baseline,{'x':torch.ones(4)+1e-2},baseline)['passed']
assert not compare_tensors(baseline,{'x':torch.full((4,),float('nan'))},baseline)['passed']
print('PASS: bounded GPU arithmetic accepts roundoff and rejects substantial/nonfinite divergence')
