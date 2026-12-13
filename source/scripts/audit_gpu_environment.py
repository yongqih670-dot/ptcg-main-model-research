"""Verify the copied project CUDA runtime without changing global packages."""
import importlib.metadata as metadata
import sys
from pathlib import Path
import torch
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,sha256,utcnow

environment=(ROOT/'.venv-gpu').resolve()
assert Path(sys.prefix).resolve()==environment
assert environment in Path(torch.__file__).resolve().parents
assert environment in Path(np.__file__).resolve().parents
assert not any(str(Path(sys.base_prefix)/'Lib/site-packages').lower()==str(p).lower() for p in sys.path)
assert torch.cuda.is_available()
torch.set_num_threads(1)
torch.cuda.set_per_process_memory_fraction(min(1,10*2**30/torch.cuda.get_device_properties(0).total_memory))
x=torch.randn(128,128,device='cuda',requires_grad=True);loss=(x@x).square().mean();loss.backward();torch.cuda.synchronize()
assert torch.isfinite(loss) and torch.isfinite(x.grad).all()
binary=Path(torch.__file__).parent/'lib/torch_cuda.dll'
files={'runtime_copy':ROOT/'research/environment/gpu-runtime-copy.json','torch_module':Path(torch.__file__),'torch_cuda_dll':binary,'static_card_metadata':ROOT/'ptcg_lab/public_cg/metadata.json'}
report={'at':utcnow(),'python':sys.executable,'python_version':sys.version,'packages':dict(sorted((d.metadata['Name'],d.version) for d in metadata.distributions())),
    'files':{k:{'path':str(p),'sha256':sha256(p)} for k,p in files.items()},'device':torch.cuda.get_device_name(),
    'capability':list(torch.cuda.get_device_capability()),'total_vram_bytes':torch.cuda.get_device_properties(0).total_memory,
    'cuda_runtime':torch.version.cuda,'peak_smoke_bytes':torch.cuda.max_memory_reserved(),'finite_forward_and_backward':True,
    'source_isolation':'Torch and dependencies are physically inside .venv-gpu; no system-site-packages',
    'scope':'CUDA dependency smoke only; no game strength claim; Windows training environment, not Linux submission validation'}
atomic_json(ROOT/'research/environment/gpu-manifest.json',report)
print({k:v for k,v in report.items() if k not in ('files','packages','python_version')})
