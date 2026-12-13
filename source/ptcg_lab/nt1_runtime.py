"""Local admission of the same protected source-bound NT1 native route."""
from .nt1_framework import validate_manifest_local,validate_report
from .nt1_prepare import validate_local
from .io import read_json,sha256
from pathlib import Path

def validate_shared(root,config,state):
 validate_manifest_local(root,config);validate_local(root,config,state=state)
 from .resource_profile import limits
 limits(config['server_resource_profile'])
 p=config['server_resource_profile']
 if p['cpu_quota_cores']>4 or p['memory_max_bytes']>48*2**30 or config.get('gpu_index') not in (4,5,6,7) or config.get('sampling_device')!='cpu':
  raise ValueError('NT1 original hardware/sampler boundary differs')
 from .shared_capacity import validate
 validate(config['shared_capacity'])
 if not config['engineering_only']:
  ref=state['forward_phases']['NT1']['both_arm_acceptance']
  if config['NT1_acceptance_bundle']!=ref or sha256(Path(root)/ref['path'])!=ref['sha256']:raise ValueError('NT1 accepted two-arm runtime required')
  validate_report(read_json(Path(root)/ref['path']))
