"""Add only the new explicit stage's local counted-job admission routes."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,sha256,utcnow
DEST=ROOT/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
def edit(name,replacements):
 path=ROOT/name;text=path.read_text(encoding='utf-8');old=sha256(path)
 for needle,new in replacements:
  assert needle in text,(name,needle);text=text.replace(needle,new,1)
 compile(text,name,'exec');path.write_text(text,encoding='utf-8');return {'before':old,'after':sha256(path)}
records={}
records['scripts/run_experiment.py']=edit('scripts/run_experiment.py',[
 ('    from ptcg_lab.tr16_scope import validate_stage as tr16_stage',
  '    from ptcg_lab.tr17_scope import validate_stage as tr17_stage\n    if tr17_stage(root,config,policy,state,research,final,**kw):return\n    from ptcg_lab.tr16_scope import validate_stage as tr16_stage'),
 ('    from ptcg_lab.tr16_scope import register as tr16_register',
  '    from ptcg_lab.tr17_scope import register as tr17_register\n    if tr17_register(ROOT,config,policy,state,research,final,run_id):return\n    from ptcg_lab.tr16_scope import register as tr16_register'),
 ('    from ptcg_lab.tr16_scope import validate as tr16_validate',
  '    from ptcg_lab.tr17_scope import validate as tr17_validate\n    if config and tr17_validate(ROOT,config,state):return\n    from ptcg_lab.tr16_scope import validate as tr16_validate'),
 ("('TR13','TR14','TR15','TR16')) and attempt_id", "('TR13','TR14','TR15','TR16','TR17')) and attempt_id")])
records['ptcg_lab/volume_scope.py']=edit('ptcg_lab/volume_scope.py',[
 ('    from .tr16_scope import limits as tr16_limits',
  '    from .tr17_scope import limits as tr17_limits\n    forward=tr17_limits(root,config,kind,policy,state)\n    if forward is not None:return forward\n    from .tr16_scope import limits as tr16_limits')])
records['ptcg_lab/shared_server_safety.py']=edit('ptcg_lab/shared_server_safety.py',[
 ('        from .tr16_scope import validate_shared as validate_TR16',
  '        from .tr17_scope import validate_shared as validate_TR17\n        if validate_TR17(root,config,state):return\n        from .tr16_scope import validate_shared as validate_TR16')])
records['ptcg_lab/compact_audit.py']=edit('ptcg_lab/compact_audit.py',[
 ("    if config.get('audit_variant')=='tr16_transport_capacity':",
  "    if config.get('audit_variant')=='tr17_parent_forks':\n        from .tr17_fork import run as audit\n        return audit(config,output)\n    if config.get('audit_variant')=='tr17_cadence':\n        from .tr17_cadence_acceptance import run as audit\n        return audit(config,output)\n    if config.get('audit_variant')=='tr16_transport_capacity':")])
atomic_json(DEST/'LOCAL_ROUTE_INSTALLATION.json',{'at':utcnow(),'changes':records,'old_stage_routes_retained':True,
 'no_scientific_training_admitted':True})
print('TR17 local counted-job routes installed')
