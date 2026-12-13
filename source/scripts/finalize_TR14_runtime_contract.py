"""Exercise generated service limits/outbox fencing, then bind final phase metadata."""
from pathlib import Path
import copy,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.systemd_job import service_command
from ptcg_lab.archive_outbox import ArchiveOutbox
from ptcg_lab.tr14_scope import AUTH,TARGET
from ptcg_lab.tr14_acceptance_reuse import envelope,validate_local
D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031'
cfg=read_json(D/'configuration-template.json');root=cfg['server_project_root'];job=root+'/jobs/20261031T000000Z_tr14-contract-test'
scope={'authorization':AUTH,'absolute_unique_target':TARGET,'CPU_quota_cores':4,'memory_max_bytes':48*2**30,
 'execution_limit_seconds':28800,'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60}
now=time.time();ticket={'unit':'ptcg-hybrid-trial-tr14-contract.service','kind':'train_ppo','mode':'derived_scientific',
 'project_root':root,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','deadline_unix':now+28800,
 'TR13_runtime_scope':scope,'new_diagnostic_identity':'TR14','cpu_quota_cores':4,'memory_max_bytes':48*2**30,
 'workspace_hard_max_bytes':80*2**30,'server_resource_profile':cfg['server_resource_profile'],'storage_profile':cfg['storage_profile'],
 'control_root':job+'/control','job_directory':job,'ticket_path':job+'/ticket.json','run_id':'20261031T000000Z_tr14-contract-test',
 'lease_epoch':1,'python_kind':'venv','gpu_uuid':cfg['gpu_uuid']}
command=service_command(ticket,now)
assert '--property=TimeoutStopSec=45s' in command and '--property=CPUQuota=400%' in command and '--property=MemoryMax='+str(48*2**30) in command
bad=copy.deepcopy(ticket);bad['TR13_runtime_scope']['absolute_unique_target']=206935
try:service_command(bad,now)
except ValueError:pass
else:raise AssertionError('Old target accepted for TR14 service')
(ROOT/'tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix='tr14-fence-',dir=ROOT/'tmp') as tmp:
 p=Path(tmp);t=dict(ticket,run_id=p.name);atomic_json(p/'ticket.json',t)
 assert ArchiveOutbox(p,p.name,1)._allowed('objects/model-'+'a'*64+'.bin')
 t['new_diagnostic_identity']='TR13';atomic_json(p/'ticket.json',t)
 try:ArchiveOutbox(p,p.name,1)._allowed('objects/model-'+'a'*64+'.bin')
 except ValueError:pass
 else:raise AssertionError('Archive accepted a mismatched scientific identity')
import ptcg_lab.tr14_scope as module
original=module.validate
try:
 module.validate=lambda *a,**k:{'baseline_budget_used':{'gpu_job_wall_hours':0,'cpu_job_wall_hours':0},'GPU_hours_max':16,'CPU_hours_max':6,'combined_hours_max':22}
 state={'budget_used':{'gpu_job_wall_hours':0,'cpu_job_wall_hours':0}}
 assert module.limits(ROOT,{'engineering_only':True,'training_wall_seconds':1800},'cpu',state=state)['job_seconds_max']==1800
 try:module.limits(ROOT,{'engineering_only':True,'training_wall_seconds':1801},'cpu',state=state)
 except ValueError:pass
 else:raise AssertionError('Engineering limit widened')
finally:module.validate=original
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
proof=D/'RUNTIME_CONTRACT_ACCEPTED.json';atomic_json(proof,{'at':utcnow(),'complete':True,'actual_service_command_generated_without_launch':True,
 'server80GiB_4CPU_48GiB_45second_stop_bounds_preserved':True,'wrong_phase_target_and_archive_identity_rejected':True,
 'TR14_engineering1800second_limit_enforced':True,'native_or_GPU_training_steps_executed':0})
for name in ['SEGMENT_ACCEPTANCE_REUSE.json','configuration-template.json','phase-prepared.json']:
 p=D/name;before=D/'before-final-runtime-contract'/name;before.parent.mkdir(parents=True,exist_ok=True);assert not before.exists();before.write_bytes(p.read_bytes())
doc=read_json(D/'SEGMENT_ACCEPTANCE_REUSE.json')
doc['phase_runtime_sources']={k:sha256(ROOT/k) for k in doc['phase_runtime_sources']}
doc['phase_runtime_sources']['ptcg_lab/systemd_job.py']=sha256(ROOT/'ptcg_lab/systemd_job.py')
doc['accepted_evidence']['TR14_runtime_and_caps']=ref(proof)
atomic_json(D/'SEGMENT_ACCEPTANCE_REUSE.json',doc);scope_doc=envelope(doc,ref(D/'SEGMENT_ACCEPTANCE_REUSE.json'));validate_local(ROOT,scope_doc)
cfg['acceptance_reuse']=scope_doc;atomic_json(D/'configuration-template.json',cfg)
phase=read_json(D/'phase-prepared.json');phase.update(acceptance_reuse=scope_doc,remote_configuration_template=ref(D/'configuration-template.json'));atomic_json(D/'phase-prepared.json',phase)
print('PASS: actual service command, bounded cooperative stop, archive phase fence, engineering cap and final certificate')
