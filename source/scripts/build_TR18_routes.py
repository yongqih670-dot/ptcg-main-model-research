"""Derive an explicit isolated TR18 namespace; preserve TR17 worker bytes."""
from pathlib import Path
import hashlib,json,re
R=Path(__file__).resolve().parents[1]
D=R/'research/autonomy/activations/TR18-tactical-D0D1-20261106'
mapping={};before={}
def convert(text):
 text=text.replace('TR17-full-scheme-AB-20261104','TR18-tactical-D0D1-20261106').replace('TR17_full_scheme_AB_20261104','TR18_tactical_features_20261106')
 text=text.replace('TR17-full-scheme-AB-confirmed-20261104','TR18-tactical-confirmed-20261106')
 text=text.replace('TR17','TR18').replace('tr17','tr18').replace('2026110400','2026110600').replace('2026110402','2026110602')
 for a,b in [('arm_A.json','arm_D0.json'),('arm_B.json','arm_D1.json'),("'A'","'D0'"),("'B'","'D1'"),('"A"','"D0"'),('"B"','"D1"')]:text=text.replace(a,b)
 return text
def derive(p):
 q=p.with_name(p.name.replace('TR17','TR18').replace('tr17','tr18'))
 assert not q.exists(),str(q)
 raw=p.read_bytes();text=convert(raw.decode('utf-8-sig').replace('\r\n','\n'));q.write_text(text,encoding='utf-8')
 mapping[q.relative_to(R).as_posix()]={'source':p.relative_to(R).as_posix(),'source_sha256':hashlib.sha256(raw).hexdigest(),'initial_derived_sha256':hashlib.sha256(q.read_bytes()).hexdigest()}
for p in (R/'ptcg_lab').glob('tr17_*.py'):derive(p)
for name in ['register_TR17_parent_fork_case.py','prepare_TR17_gpu_cases.py','run_TR17_registered_case.py',
 'tr17_control_support.py','tr17_budget_support.py','tr17_science_pipeline.py','forecast_TR17_cost.py','refresh_TR17_continuation.py',
 'admit_TR17_after_engineering.py','prepare_TR17_final_archive.py']:
 derive(R/'scripts'/name)
# Add explicit stage dispatches; old branches remain byte-identical apart from
# the new preceding opt-in branch. Save complete original shared source first.
def edit(name,old,new,count=1):
 p=R/name
 if name not in before:
  b=D/'before-routes'/name;b.parent.mkdir(parents=True,exist_ok=True);b.write_bytes(p.read_bytes());before[name]=hashlib.sha256(b.read_bytes()).hexdigest()
 t=p.read_text(encoding='utf-8-sig');assert t.count(old)>=count,(name,old);p.write_text(t.replace(old,new,count),encoding='utf-8')
edit('scripts/run_experiment.py','    from ptcg_lab.tr17_scope import validate_stage as tr17_stage',
 "    from ptcg_lab.tr18_scope import validate_stage as tr18_stage\n    if tr18_stage(root,config,policy,state,research,final,**kw):return\n    from ptcg_lab.tr17_scope import validate_stage as tr17_stage")
edit('scripts/run_experiment.py','    from ptcg_lab.tr17_scope import register as tr17_register',
 "    from ptcg_lab.tr18_scope import register as tr18_register\n    if tr18_register(ROOT,config,policy,state,research,final,run_id):return\n    from ptcg_lab.tr17_scope import register as tr17_register")
edit('scripts/run_experiment.py','    from ptcg_lab.tr17_scope import validate as tr17_validate',
 "    from ptcg_lab.tr18_scope import validate as tr18_validate\n    if config and tr18_validate(ROOT,config,state):return\n    from ptcg_lab.tr17_scope import validate as tr17_validate")
edit('scripts/run_experiment.py',"('TR13','TR14','TR15','TR16','TR17')","('TR13','TR14','TR15','TR16','TR17','TR18')")
edit('ptcg_lab/server_trial.py',"    if config.get('forward_phase')=='TR17':", "    if config.get('forward_phase')=='TR18':\n        from .tr18_server import run as tr18_run\n        return tr18_run(config,output)\n    if config.get('forward_phase')=='TR17':")
edit('ptcg_lab/volume_scope.py','    from .tr17_scope import limits as tr17_limits',
 '    from .tr18_scope import limits as tr18_limits\n    forward=tr18_limits(root,config,kind,policy,state)\n    if forward:return forward\n    from .tr17_scope import limits as tr17_limits')
edit('ptcg_lab/shared_server_safety.py','        from .tr17_scope import validate_shared as validate_TR17',
 '        from .tr18_scope import validate_shared as validate_TR18\n        if validate_TR18(root,config,state):return\n        from .tr17_scope import validate_shared as validate_TR17')
edit('ptcg_lab/compact_audit.py',"    if config.get('audit_variant')=='tr17_parent_forks':", "    if config.get('audit_variant')=='tr18_parent_forks':\n        from .tr18_fork import run as audit\n        return audit(config,output)\n    if config.get('audit_variant')=='tr18_cadence':\n        from .tr18_cadence_acceptance import run as audit\n        return audit(config,output)\n    if config.get('audit_variant')=='tr18_runtime_cpu':\n        from .tr18_archive_audit import run as audit\n        return audit(config,output)\n    if config.get('audit_variant')=='tr17_parent_forks':")
edit('ptcg_lab/active_clock.py',"('TR17','tr17_native')):","('TR17','tr17_native'),('TR18','tr18_native')):")
edit('ptcg_lab/active_clock.py',"if read_json(self.job/'ticket.json').get('new_diagnostic_identity')=='TR17':", "if read_json(self.job/'ticket.json').get('new_diagnostic_identity') in ('TR17','TR18'):")
for name in ['ptcg_lab/systemd_job.py','ptcg_lab/archive_outbox.py']:
 edit(name,"if ticket.get('new_diagnostic_identity')=='TR17':", "if ticket.get('new_diagnostic_identity')=='TR18':\n            from .tr18_scope import validate_remote\n        elif ticket.get('new_diagnostic_identity')=='TR17':")
# Inference routing, model options and evaluation seed/capture are implemented
# in their explicit TR18 modules, never relabelled as TR17 observations.
(D/'DERIVED_ROUTES.json').write_text(json.dumps({'sources':mapping,'shared_before':before},indent=2)+'\n',encoding='utf-8')
print('derived',len(mapping),'shared routes',len(before))
