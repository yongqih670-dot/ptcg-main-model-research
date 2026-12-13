"""Prospective dispatcher additions; closed stage paths stay unchanged."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=R/'research/autonomy/activations/TR16-volume-600000-20261102'
AUTH=read_json(D/'PREPARED_BINDINGS.json')['authority']

def edit(name,fn):
 p=R/name;old=p.read_text(encoding='utf-8-sig');new=fn(old)
 if old==new:raise ValueError('No route addition: '+name)
 compile(new,str(p),'exec');p.write_text(new,encoding='utf-8')

def prepend_import_block(text,start,end):
 a=text.index(start);b=text.index(end,a)+len(end);block=text[a:b]
 return text[:a]+block.replace('tr15','tr16').replace('TR15','TR16')+'\n'+text[a:]

def run_experiment(t):
 for start,end in [
 ("    from ptcg_lab.tr15_scope import validate_stage as tr15_stage",'    if tr15_stage(root,config,policy,state,research,final,**kw):return'),
 ("    from ptcg_lab.tr15_scope import register as tr15_register",'    if tr15_register(ROOT,config,policy,state,research,final,run_id):return'),
 ("    from ptcg_lab.tr15_scope import validate as tr15_validate",'    if config and tr15_validate(ROOT,config,state):return')]:t=prepend_import_block(t,start,end)
 return t.replace("('TR13','TR14','TR15')","('TR13','TR14','TR15','TR16')")
edit('scripts/run_experiment.py',run_experiment)
edit('ptcg_lab/volume_scope.py',lambda t:prepend_import_block(t,'    from .tr15_scope import limits as tr15_limits','    if forward is not None:return forward'))
edit('ptcg_lab/shared_server_safety.py',lambda t:prepend_import_block(t,'        from .tr15_scope import validate_shared as validate_TR15','        if validate_TR15(root,config,state):return'))
edit('ptcg_lab/active_clock.py',lambda t:t.replace("('TR15','tr15_native')","('TR15','tr15_native'),('TR16','tr16_native')"))
for name in ['systemd_job','archive_outbox','server_trial_worker']:
 def scoped(t):
  needle="        if ticket.get('new_diagnostic_identity')=='TR15':\n            from .tr15_scope import validate_remote"
  assert needle in t
  return t.replace(needle,"        if ticket.get('new_diagnostic_identity')=='TR16':\n            from .tr16_scope import validate_remote\n        elif ticket.get('new_diagnostic_identity')=='TR15':\n            from .tr15_scope import validate_remote")
 edit('ptcg_lab/'+name+'.py',scoped)

def trial(t):
 t=t.replace("('TR13','TR14','TR15')","('TR13','TR14','TR15','TR16')")
 t=t.replace("'tr14_native','tr15_native')","'tr14_native','tr15_native','tr16_native')")
 # Existing filtering also applies to the stage-specific forward route.
 t=t.replace("    if config.get('forward_phase')=='TR15':\n        for name in list(files):", "    if config.get('forward_phase') in ('TR15','TR16'):\n        for name in list(files):")
 needle='    return files\n\n\n'
 filter_block="""    if config.get('forward_phase')=='TR16':
        keep_old={'ptcg_lab/tr15_selfplay.py','ptcg_lab/tr15_framework.py','ptcg_lab/tr15_scope.py'}
        for name in list(files):
            if (name.startswith('ptcg_lab/tr15_') and name not in keep_old) or name in (
                'ptcg_lab/tr16_archive_audit.py','ptcg_lab/tr16_analysis.py'):
                files.pop(name)
    return files


"""
 assert needle in t;t=t.replace(needle,filter_block,1)
 # Add exact parallel imports before each old-phase route.
 for mod,statement in [('prepare','validate_local'),('scope','AUTH,TARGET'),('acceptance_reuse','validate_local as validate_reuse')]:
  old=f"if config.get('forward_phase')=='TR15':\n"
  lines=t.splitlines(keepends=True);out=[];i=0
  while i<len(lines):
   if lines[i].strip()=="if config.get('forward_phase')=='TR15':" and i+1<len(lines) and lines[i+1].strip()==f'from .tr15_{mod} import {statement}':
    indent=lines[i].split('if ')[0];out += [indent+"if config.get('forward_phase')=='TR16':\n",indent+f'    from .tr16_{mod} import {statement}\n',indent+"elif config.get('forward_phase')=='TR15':\n",lines[i+1]];i+=2
   else:out.append(lines[i]);i+=1
  t=''.join(out)
 for mod,statement in [('framework','manifest_fields')]:
  needle="    if config.get('forward_phase')=='TR15':\n        from .tr15_framework import manifest_fields\n        manifest.update(manifest_fields(project,config))"
  assert needle in t;t=t.replace(needle,"    if config.get('forward_phase') in ('TR15','TR16'):\n        if config['forward_phase']=='TR16':from .tr16_framework import manifest_fields\n        else:from .tr15_framework import manifest_fields\n        manifest.update(manifest_fields(project,config))")
 t=t.replace("if config.get('forward_phase')=='TR15':\n        from .framework_v3_exit", "if config.get('forward_phase') in ('TR15','TR16'):\n        from .framework_v3_exit")
 t=t.replace("('TR12','TR13','TR14','TR15')","('TR12','TR13','TR14','TR15','TR16')")
 t=t.replace("if config.get('forward_phase')=='TR15' and config.get('engineering_only') is False", "if config.get('forward_phase') in ('TR15','TR16') and config.get('engineering_only') is False")
 t=t.replace('        from .tr15_archive_audit import run as archive_audit', "        if config['forward_phase']=='TR16':from .tr16_archive_audit import run as archive_audit\n        else:from .tr15_archive_audit import run as archive_audit")
 return t
edit('ptcg_lab/server_trial.py',trial)

def worker(t):
 for mod,statement in [('prepare','prepare'),('acceptance_reuse','validate_remote as validate_reuse')]:
  lines=t.splitlines(keepends=True);out=[];i=0
  while i<len(lines):
   if lines[i].strip()=="if manifest.get('new_diagnostic_identity')=='TR15':" and lines[i+1].strip()==f'from .tr15_{mod} import {statement}':
    indent=lines[i].split('if ')[0];out += [indent+"if manifest.get('new_diagnostic_identity')=='TR16':\n",indent+f'    from .tr16_{mod} import {statement}\n',indent+"elif manifest.get('new_diagnostic_identity')=='TR15':\n",lines[i+1]];i+=2
   else:out.append(lines[i]);i+=1
  t=''.join(out)
 t=t.replace("('TR13','TR14','TR15')","('TR13','TR14','TR15','TR16')")
 t=t.replace("['ptcg_lab.tr15_train'])","['ptcg_lab.tr15_train'],['ptcg_lab.tr16_train'])")
 t=t.replace("driver='ptcg_lab.tr15_train'", "driver='ptcg_lab.tr16_train' if manifest.get('new_diagnostic_identity')=='TR16' else 'ptcg_lab.tr15_train'")
 t=t.replace("cold='ptcg_lab.tr15_cold_recovery'", "cold='ptcg_lab.tr16_cold_recovery' if manifest['new_diagnostic_identity']=='TR16' else 'ptcg_lab.tr15_cold_recovery'")
 t=t.replace("if ticket.get('new_diagnostic_identity')=='TR15':\n            from .tr15_framework import observe", "if ticket.get('new_diagnostic_identity') in ('TR15','TR16'):\n            if ticket['new_diagnostic_identity']=='TR16':from .tr16_framework import observe\n            else:from .tr15_framework import observe")
 return t
edit('ptcg_lab/server_trial_worker.py',worker)

def agent(t):
 needle="    if manifest.get('new_diagnostic_identity')=='TR15':"
 assert needle in t
 new="""    if manifest.get('new_diagnostic_identity')=='TR16':
        authority=AUTH_LITERAL
        engineering=manifest.get('engineering_only') is True
        if manifest.get('TR13_runtime_scope',{}).get('authorization')!=authority:
            raise ValueError('TR16 reservation authority differs')
        if reserve!=(2 if engineering else 16)*2**30:raise ValueError('TR16 forecast differs')
    elif manifest.get('new_diagnostic_identity')=='TR15':""".replace('AUTH_LITERAL',repr(AUTH))
 t=t.replace(needle,new,1)
 needle="                if (p['mode']!='derived_scientific' or preview.get('new_diagnostic_identity')!=stage"
 assert needle in t
 t=t.replace(needle,"                if preview.get('new_diagnostic_identity')=='TR16':\n                    stage='TR16';target=1007152\n                    authority="+repr(AUTH)+"\n"+needle,1)
 needle="            if self.manifest.get('new_diagnostic_identity')=='TR15':\n                from ptcg_lab.tr15_framework import admit_ticket"
 assert needle in t
 t=t.replace(needle,"            if self.manifest.get('new_diagnostic_identity')=='TR16':\n                from ptcg_lab.tr16_framework import admit_ticket\n            elif self.manifest.get('new_diagnostic_identity')=='TR15':\n                from ptcg_lab.tr15_framework import admit_ticket")
 return t
edit('ptcg_lab/server_trial_agent.py',agent)
edit('ptcg_lab/compact_audit.py',lambda t:t.replace("    if config.get('audit_variant')=='tr15_full_archive':", "    if config.get('audit_variant')=='tr16_full_archive':\n        from .tr16_archive_audit import run as audit\n        return audit(config,output)\n    if config.get('audit_variant')=='tr15_full_archive':"))
atomic_json(D/'ROUTE_INSTALLATION.json',{'at':utcnow(),'prospective_dispatch_only':True,
 'changed_files':{p.relative_to(D/'before').as_posix():{'before':sha256(p),'after':sha256(R/p.relative_to(D/'before'))}
  for p in (D/'before').rglob('*.py') if sha256(p)!=sha256(R/p.relative_to(D/'before'))}})
print('TR16 dispatcher additions installed; live policy/state remain unchanged')
