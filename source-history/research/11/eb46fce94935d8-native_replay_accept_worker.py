"""Actual full B native replay and recurrent overflow API difference proof."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
torch=r.bind('candidate');r.live();r.guard(180)
if r.TICKET['CPU_affinity']!=[0,1,2,3] or torch.get_num_threads()!=2 or torch.get_num_interop_threads()!=1:raise ValueError('Native exact replay requires the frozen4CPU/2Torch/1interop environment')
import real_inputs
from native_replay import replay
spec,source,value,point,mapping,ds,shards=real_inputs.load('B')
work=r.ROOT/r.TICKET['case'];work.mkdir()
net,opt,features,meta=real_inputs.model('B','candidate',source,spec,value,'cpu')
report=replay('B','candidate',source,spec,value,mapping,net,features,work)
if not report['all_actions_features_trajectories_sampler_RNG_exact'] or report['full_model_synthetic_overflow']['raw_options']<=features.b.STOP or report['full_model_synthetic_overflow']['rows']<2:raise ValueError('Actual full recurrent native/overflow difference proof missing')
r.write_summary({'status':'PASS','arm':'B','original_full_input_decisions':len(ds),'original_complete_BO3':len(shards),'native_replay_source_sha256':r.sha(r.ROOT/'native_replay.py'),'native':report,'full_model':meta,'positive_optimizer_steps':0,'science_credit':0})
