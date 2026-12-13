"""Register one counted CPU engineering case, never a scientific start."""
from pathlib import Path
import copy,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_scope import AUTH
DEST=ROOT/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
s=read_json(ROOT/'research/autonomy/state.json');p=s['forward_phases']['TR17'];old=s['forward_phases']['TR16']
assert not s.get('active_job') and not s.get('active_run_id') and not p['engineering_run_ids']
cfg={'job_kind':'compact_audit','audit_variant':'tr17_parent_forks','forward_phase':'TR17',
 'hypothesis_id':'TR17_CPU_PARENT_FORKS','budget_hypothesis_id':'TR17','engineering_only':True,
 'TR17_authorization':AUTH,'TR17_protocol':p['protocol'],'workers':1,'maximum_attempts':1,
 'training_wall_seconds':1800,'project_path':str(ROOT),'bundle_path':'agents/learned/tr16-v107-839120-endpoint',
 'parent_model_sha256':'0ada280a371f7e59d948890016adf9f1e6bf05ebbc4e3bffc03f733947586707',
 'parent_full_state_audit':p['parent_full_state_audit'],'parent_archive_catalog':p['parent_archive_catalog'],
 'ppo':read_json(ROOT/'research/autonomy/TR16-training-frozen.json')['ppo']}
path=DEST/'configs/tr17-cpu-parent-forks-001.json';path.parent.mkdir(exist_ok=True);assert not path.exists();atomic_json(path,cfg)
digest=hashlib.sha256(json.dumps(cfg,sort_keys=True,separators=(',',':')).encode()).hexdigest()
registry_path=ROOT/'research/autonomy/TR17-approved-configurations.json';registry=read_json(registry_path)
registry['configs'][digest]={'path':path.relative_to(ROOT).as_posix(),'role':'engineering','registered_at':utcnow()}
atomic_json(registry_path,registry)
print({'configuration':str(path),'config_sha256':sha256(path)})
