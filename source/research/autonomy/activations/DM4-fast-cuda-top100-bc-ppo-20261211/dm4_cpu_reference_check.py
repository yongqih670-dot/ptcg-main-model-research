"""Compare the isolated entry against a complete archived native BO3."""
import gzip
import io

import torch

from dm4_activate import PARENT_RUN, PARENT_SHA, ROOT, STAGE, ref, save, utcnow
from ptcg_lab.dm4_fast_math import replay
from ptcg_lab.dm4_fast_model import load_actor
from ptcg_lab.tr17_rl_core import evaluate_decisions, load_full_actor


def main():
    torch.set_num_threads(1)
    parent=ROOT/'agents/learned/dm3-D1-top100-ppo-endpoint'
    source=ROOT/'runs'/PARENT_RUN/'online-archive'/PARENT_RUN/'objects/rollouts/v0019-s000666.pt.gz'
    with gzip.open(source,'rb') as stream:
        archived=torch.load(io.BytesIO(stream.read()),map_location='cpu',weights_only=False)
    options={'heads':4,'memory_size':128,'zone_readout':True}
    model,features=load_actor(parent,PARENT_SHA,options,'cpu')
    original,_,_=load_full_actor(parent,PARENT_SHA,reset_value=False,model_extensions=options)
    keys=model.state_dict()
    other=original.state_dict()
    weights_exact=set(keys)==set(other) and all(torch.equal(t,other[k]) for k,t in keys.items())
    with torch.no_grad():
        old=evaluate_decisions(original,archived['decisions'],features.b.STOP)
        new=replay(model,archived['decisions'],features.b.STOP)
    errors={name:float((a-b).abs().max()) for name,a,b in zip(('logp','value','entropy'),old,(new.logp,new.value,new.entropy),strict=True)}
    result={'at':utcnow(),'passed':weights_exact and max(errors.values())<1e-4,'parent_model_sha256':PARENT_SHA,
            'original_model_tensor_values_exact':weights_exact,'source':ref(source),'complete_native_BO3':1,
            'learner_decisions':len(archived['decisions']),'maximum_absolute_errors':errors,'device':'cpu'}
    if not result['passed']:
        raise ValueError(result)
    save(STAGE/'DM4_CPU_REAL_ROLLOUT_CHECK.json',result)
    print(result,flush=True)


if __name__=='__main__':
    main()
