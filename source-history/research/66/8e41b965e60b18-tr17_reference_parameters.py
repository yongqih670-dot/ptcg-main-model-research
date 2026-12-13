"""Skip transfers of parameters unreachable by the inherited CPU core.

Only a tuple of names is retained. Every used parameter is freshly copied on
every call and remains linked to its original CUDA leaf; no table, gradient,
hidden state or learned tensor is cached. The unmodified source hash binds the
absence of these modules from _core and its _card_table call.
"""
import hashlib,inspect
from pathlib import Path

MODEL_SHA256='5ee2d02fa4ac987339456026d356823b614f34da8f1159a1e1f1e7f454b973ee'
EXCLUDED=('value_mlp.','oracle_proj.','critic_readout','critic_blocks.','oracle_value_mlp.','aux_hand.','aux_prize.')

def configure(base,enabled):
    if type(enabled) is not bool:raise ValueError('Explicit boolean required')
    if not enabled:
        base._candidate_reference_parameter_names=None
        return
    source=Path(inspect.getfile(type(base)))
    if hashlib.sha256(source.read_bytes()).hexdigest()!=MODEL_SHA256:
        raise ValueError('Reference-core transfer plan requires exact accepted model source')
    names=tuple(name for name,_ in base.named_parameters())
    included=tuple(name for name in names if not name.startswith(EXCLUDED))
    if not included or len(included)==len(names):raise ValueError('No verified dead transfers')
    base._candidate_reference_parameter_names=(names,frozenset(included))

def parameters(base):
    values=list(base.named_parameters())
    plan=getattr(base,'_candidate_reference_parameter_names',None)
    if plan is not None:
        if tuple(name for name,_ in values)!=plan[0]:raise ValueError('Reference parameter schema changed')
        values=[(name,p) for name,p in values if name in plan[1]]
    return {'base.'+name:p.to('cpu',copy=True) for name,p in values}
