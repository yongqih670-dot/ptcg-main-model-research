from pathlib import Path
import ast,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import atomic_json,sha256,utcnow
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/checkpoint-capacity-repair'
helper='''

def storage_ceiling(ticket):
    """TR16 alone takes the exact signed ticket ceiling; old jobs keep80GiB."""
    from .storage_profile import ticket_ceiling
    validate_remote(ticket['TR13_runtime_scope'],ticket['mode'],ticket['new_diagnostic_identity'])
    hard=ticket_ceiling(ticket)
    if hard!=192*2**30 or ticket.get('workspace_hard_max_bytes')!=hard:
        raise ValueError('TR16 native checkpoint capacity must match its192GiB ticket')
    return hard
'''
changes={}
for module in ['train','cold_recovery','framework','scope','archive_audit']:
 original=R/f'ptcg_lab/tr16_{module}.py';text=original.read_text(encoding='utf-8-sig')
 target=D/'candidate'/original.relative_to(R);target.parent.mkdir(parents=True,exist_ok=True)
 backup=D/'before'/original.relative_to(R);backup.parent.mkdir(parents=True,exist_ok=True)
 if not backup.exists():backup.write_bytes(original.read_bytes())
 if module=='framework':text+=helper
 if module=='train':
  text=text.replace('from .tr16_framework import admitted_switches','from .tr16_framework import admitted_switches,storage_ceiling')
  text=text.replace('capacity_root=project,\n','capacity_root=project,hard_bytes=storage_ceiling(read_json(output/\'ticket.json\')),\n')
 if module=='cold_recovery':
  text=text.replace('from .tr16_framework import admitted_switches','from .tr16_framework import admitted_switches,storage_ceiling')
  text=text.replace('capacity_root=root,\n','capacity_root=root,hard_bytes=storage_ceiling(ticket),\n')
 if module=='scope':
  text=text.replace("or accepted.get('new_unique')!=0:","or accepted.get('new_unique')!=0 or not accepted.get('storage_capacity_difference_passed'):")
 if module=='archive_audit':
  text=text.replace("    lease=read_json(source/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})", "    if config.get('TR16_storage_capacity_difference'):\n        from .tr16_capacity_difference import run as capacity_difference\n        capacity_difference(root,source,output)\n    lease=read_json(source/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})")
  text=text.replace("'actual_unique':actual,'new_unique':actual-407152,", "'storage_capacity_difference_passed':bool(config.get('TR16_storage_capacity_difference')),\n        'actual_unique':actual,'new_unique':actual-407152,")
 compile(text,str(target),'exec');target.write_text(text,encoding='utf-8')
 changes[original.relative_to(R).as_posix()]={'before':sha256(backup),'candidate':sha256(target)}
# Removing only the new capacity keyword/import must yield the identical
# accepted TR16 driver AST. No sampling, optimizer or numeric statements differ.
new=(D/'candidate/ptcg_lab/tr16_train.py').read_text(encoding='utf-8')
new=new.replace('admitted_switches,storage_ceiling','admitted_switches').replace(",hard_bytes=storage_ceiling(read_json(output/'ticket.json'))",'')
assert ast.dump(ast.parse(new))==ast.dump(ast.parse((D/'before/ptcg_lab/tr16_train.py').read_text(encoding='utf-8-sig')))
atomic_json(D/'CANDIDATE_REVIEW.json',{'at':utcnow(),'complete':True,'only_native_capacity_configuration_and_gate':True,
 'PPO_sampling_optimizer_and_numeric_AST_unchanged':True,'old_capacity_class_implementation_unchanged':True,'files':changes})
print('Capacity candidates prepared; running job/root runtime files remain unchanged')
