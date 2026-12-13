"""Independent real codec readers of two explicit fully ACKed sealed points.

Each fresh process hashes every reference of its chosen authentic manifest.
Only this engineering case gets new hardlink names; no scientific source or
old point is changed. Canonical files are read via their verified object map.
"""
import json,os
from pathlib import Path
import runtime as r
def stage(work,backend):
 from ptcg_lab.fo_v2.durable import safe,atomic_json,sync_dir
 points=[json.loads((work/f'cold-source-point-{i}.json').read_text()) for i in (0,1)]
 total=sum(sum(ref['bytes'] for ref in {ref['path']:ref for ref in backend.bridge.checkpoints._refs(point)}.values()) for point in points)
 token=backend.capacity.reserve(total);created=0
 try:
  for slot,point in enumerate(points):
   target=work/'cold-sources'/str(slot)/work.name;target.mkdir(parents=True)
   for ref in {ref['path']:ref for ref in backend.bridge.checkpoints._refs(point)}.values():
    src=safe(work,ref['path']);dst=safe(target,ref['path']);dst.parent.mkdir(exist_ok=True)
    if src.stat().st_size!=ref['bytes']:raise ValueError('Archived explicit cold source size changed')
    os.link(src,dst);created+=ref['bytes']
   sync_dir(target/'objects')
   atomic_json(target/'recovery-v2.json',{'schema':3,'run_id':work.name,'epoch':1,'points':[point]})
 finally:backend.capacity.finish(token,created)
 return total
def restore(backend):
 import torch
 from ptcg_lab.fo_v2.durable import read
 # NativeCheckpoints construction has independently full-hashed this entire
 # one-point recovery graph. Revalidate identities without another full scan.
 checkpoints=backend.bridge.checkpoints;index=read(checkpoints.path);checkpoints._validate_index(index);point=index['points'][0]
 def load(ref):
  with backend.objects.reader.open(backend.root/ref['path']) as stream:return torch.load(stream,map_location='cpu',weights_only=False)
 value={**load(point['model']['object']),**load(point['tail'])}
 if any(value[k]!=point['cursor'][k] for k in point['cursor']) or point['model'].get('state_revision')!=value.get('model_state_revision'):raise ValueError('Explicit cold complete cursor/revision differs')
 mapping=value.pop('v2_reference_map')
 allowed={ref['path']:ref for ref in point['references']}
 if any(allowed.get(ref['path'])!=ref for ref in mapping.values()):raise ValueError('Explicit cold canonical map differs from authentic manifest')
 backend.bridge.reference_map=mapping
 return value,point,mapping
