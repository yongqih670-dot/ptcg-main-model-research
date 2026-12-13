"""Register one counted CPU engineering case, never a scientific start."""
from pathlib import Path
import copy,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.nt1_scope import AUTH
DEST=ROOT/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
s=read_json(ROOT/'research/autonomy/state.json');p=s['forward_phases']['NT1']
binding=read_json(ROOT/p['parent_binding']['path'])
p['parent_full_state_audit']={k:binding['full_state_proof'][k] for k in ('path','sha256')}
catalog=ROOT/Path(binding['full_state_proof']['path']).with_name('verified-archive-catalog.json')
p['parent_archive_catalog']={'path':catalog.relative_to(ROOT).as_posix(),'sha256':sha256(catalog)}
atomic_json(ROOT/'research/autonomy/state.json',s)
assert not s.get('active_job') and not s.get('active_run_id') and not p['engineering_run_ids']
cfg={'job_kind':'compact_audit','audit_variant':'nt1_parent_forks','forward_phase':'NT1',
 'hypothesis_id':'NT1_CPU_PARENT_FORKS','budget_hypothesis_id':'NT1','engineering_only':True,
 'NT1_authorization':AUTH,'NT1_protocol':p['protocol'],'workers':1,'maximum_attempts':1,
 'training_wall_seconds':1800,'project_path':str(ROOT),'bundle_path':'agents/learned/tr17-b-endpoint',
 'parent_model_sha256':binding['parent_export_spec']['model_sha256'],'parent_binding':p['parent_binding'],
 'parent_full_state_audit':p['parent_full_state_audit'],'parent_archive_catalog':p['parent_archive_catalog'],
 'ppo':read_json(DEST/'frozen-design/arm_D0.json')['ppo']}
path=DEST/'configs/nt1-cpu-parent-forks-001.json';path.parent.mkdir(exist_ok=True);assert not path.exists();atomic_json(path,cfg)
digest=hashlib.sha256(json.dumps(cfg,sort_keys=True,separators=(',',':')).encode()).hexdigest()
registry_path=ROOT/'research/autonomy/NT1-approved-configurations.json';registry=read_json(registry_path)
registry['configs'][digest]={'path':path.relative_to(ROOT).as_posix(),'role':'engineering','registered_at':utcnow()}
atomic_json(registry_path,registry)
print({'configuration':str(path),'config_sha256':sha256(path)})
