"""Isolate the unaccepted TR18 candidates; retain every old experiment identity."""
from pathlib import Path
import hashlib,json
R=Path(__file__).resolve().parents[1]
D=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
mapping={};before={}
def convert(text):
 return text.replace('TR18-tactical-D0D1-20261106','NT1-TR17B-tactical-20261109').replace('TR18_tactical_features_20261106','NT1_TR17B_tactical_20261109').replace('TR18-tactical-confirmed-20261106','NT1-tactical-TR17B-confirmed-20261109').replace('TR18','NT1').replace('tr18','nt1').replace('2026110600','2026110901').replace('2026110602','2026110902')
paths=list((R/'ptcg_lab').glob('tr18_*.py'))
paths += [R/'scripts'/name for name in ['register_TR18_parent_fork_case.py','prepare_TR18_gpu_cases.py','run_TR18_registered_case.py','tr18_control_support.py','tr18_budget_support.py','tr18_science_pipeline.py','forecast_TR18_cost.py','refresh_TR18_continuation.py','admit_TR18_after_engineering.py','prepare_TR18_final_archive.py']]
for src in paths:
 dst=src.with_name(src.name.replace('TR18','NT1').replace('tr18','nt1'));assert not dst.exists(),dst
 dst.write_text(convert(src.read_text(encoding='utf-8-sig')),encoding='utf-8')
 mapping[dst.relative_to(R).as_posix()]={'source':src.relative_to(R).as_posix(),'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'initial_candidate_sha256':hashlib.sha256(dst.read_bytes()).hexdigest()}
def edit(name,old,new,count=1):
 path=R/name
 if name not in before:
  dst=D/'before-routes'/name;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(path.read_bytes());before[name]=hashlib.sha256(dst.read_bytes()).hexdigest()
 text=path.read_text(encoding='utf-8-sig');assert text.count(old)>=count,(name,old)
 path.write_text(text.replace(old,new,count),encoding='utf-8')
for func,alias,args in [('validate_stage','stage','root,config,policy,state,research,final,**kw'),('register','register','ROOT,config,policy,state,research,final,run_id'),('validate','validate','ROOT,config,state')]:
 old=f'    from ptcg_lab.tr18_scope import {func} as tr18_{alias}'
 new=f'    from ptcg_lab.nt1_scope import {func} as nt1_{alias}\n    if '+('config and ' if alias=='validate' else '')+f'nt1_{alias}({args}):return\n'+old
 edit('scripts/run_experiment.py',old,new)
edit('scripts/run_experiment.py',"('TR13','TR14','TR15','TR16','TR17','TR18')","('TR13','TR14','TR15','TR16','TR17','TR18','NT1')")
edit('ptcg_lab/server_trial.py',"    if config.get('forward_phase')=='TR18':","    if config.get('forward_phase')=='NT1':\n        from .nt1_server import run as nt1_run\n        return nt1_run(config,output)\n    if config.get('forward_phase')=='TR18':")
edit('ptcg_lab/volume_scope.py','    from .tr18_scope import limits as tr18_limits','    from .nt1_scope import limits as nt1_limits\n    forward=nt1_limits(root,config,kind,policy,state)\n    if forward:return forward\n    from .tr18_scope import limits as tr18_limits')
edit('ptcg_lab/shared_server_safety.py','        from .tr18_scope import validate_shared as validate_TR18','        from .nt1_scope import validate_shared as validate_NT1\n        if validate_NT1(root,config,state):return\n        from .tr18_scope import validate_shared as validate_TR18')
edit('ptcg_lab/compact_audit.py',"    if config.get('audit_variant')=='tr18_parent_forks':","    if config.get('audit_variant')=='nt1_parent_forks':\n        from .nt1_fork import run as audit\n        return audit(config,output)\n    if config.get('audit_variant')=='nt1_cadence':\n        from .nt1_cadence_acceptance import run as audit\n        return audit(config,output)\n    if config.get('audit_variant')=='nt1_runtime_cpu':\n        from .nt1_archive_audit import run as audit\n        return audit(config,output)\n    if config.get('audit_variant')=='tr18_parent_forks':")
edit('ptcg_lab/active_clock.py',"('TR18','tr18_native')):","('TR18','tr18_native'),('NT1','nt1_native')):")
edit('ptcg_lab/active_clock.py',"in ('TR17','TR18'):","in ('TR17','TR18','NT1'):")
for name in ['ptcg_lab/systemd_job.py','ptcg_lab/archive_outbox.py']:
 edit(name,"if ticket.get('new_diagnostic_identity')=='TR18':","if ticket.get('new_diagnostic_identity')=='NT1':\n            from .nt1_scope import validate_remote\n        elif ticket.get('new_diagnostic_identity')=='TR18':")
# Evaluation routes opt in only for the new tactical kind.
text=(R/'ptcg_lab/public_agent.py').read_text(encoding='utf-8-sig')
anchor='def create_agent('
pos=text.index(anchor);line=text.index('\n',pos)
insertion="\n    if spec.get('kind')=='nt1_tactical_rl':\n        from .nt1_memory_agent import ZoneMemoryAgent\n        return ZoneMemoryAgent(spec,seat,seed)"
# Verify the actual factory parameter names before adding this route.
assert 'spec' in text[pos:line] and 'seat' in text[pos:line] and 'seed' in text[pos:line]
edit('ptcg_lab/public_agent.py',text[pos:line],text[pos:line]+insertion)
(D/'DERIVED_ROUTES.json').write_text(json.dumps({'sources':mapping,'shared_before':before,'candidate_only_requires_B_compatibility_repairs':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'isolated_modules':len(mapping),'shared_routes':len(before)}))
