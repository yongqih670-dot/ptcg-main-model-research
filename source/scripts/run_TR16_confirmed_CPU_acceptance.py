"""Run the one directly authorized additional CPU engineering raw."""
from pathlib import Path
import sys,json,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=e.DEST/'confirmed-revision-20261103'
def main():
 repair='--repair' in sys.argv
 s=e.idle_state();p=s['forward_phases']['TR16']
 assert len(p['engineering_run_ids'])==(4 if repair else 3) and p['raw_limits']['engineering_run_ids']==(5 if repair else 4)
 if repair:assert p.get('CPU_repair_authority')
 src=read_json(R/'runs'/p['latest_full_state_source']/'config.json')
 cfg={k:src[k] for k in ['host','port','user','identity_file','project_id','server_project_root']}
 cfg.update(job_kind='compact_audit',audit_variant='tr16_transport_capacity',hypothesis_id='TR16_TRANSPORT_CAPACITY_ACCEPTANCE',
  budget_hypothesis_id='TR16',engineering_only=True,training_wall_seconds=1800,
  source_run_id=p['latest_full_state_source'],revision_authority=p['quota_revision_authority'],
  storage_profile=read_json(D/'SERVER_STORAGE_PROFILE.json'),storage_difference=e.reference(D/'SERVER_STORAGE_ACTIVATED.json'),
  primary_change='CPU-only real SSH response-loss/same-invocation reconnect and exact ACK replay; adopt actual signed240GiB native capacity proof.',
  success_criteria='Three bounded new channels, same kernel identity, full original bytes/ACK, invalid identities/deadlines rejected, actual180s EOF grace owned termination; zero science/GPU.')
 names=[x.relative_to(R).as_posix() for x in (R/'ptcg_lab').rglob('*.py') if '__pycache__' not in x.parts]
 names+=['scripts/execute_TR16.py','scripts/run_experiment.py','scripts/run_TR16_confirmed_CPU_acceptance.py']
 manifest=e.DEST/'executor-source-manifest.json';atomic_json(manifest,{'at':utcnow(),'purpose':'Confirmed CPU transport/capacity difference only; no scientific launch','files':{n:sha256(R/n) for n in sorted(names)}})
 e.EXECUTOR_MANIFEST_SHA=sha256(manifest)
 began=time.monotonic()
 try:
  if repair:cfg['CPU_repair_authority']=p['CPU_repair_authority']
  rid,metrics=e.run_job(cfg,'tr16-net-fix' if repair else 'tr16-net-cpu',False,1800)
  assert metrics['complete'] and metrics['actual_disconnect_grace_stopped_owned_service']
  atomic_json(D/'CPU_TRANSPORT_ACCEPTED.json',{'at':utcnow(),'complete':True,'run_id':rid,'metrics':e.reference(R/'runs'/rid/'metrics.json'),
   'remote_terminal':e.reference(R/'runs'/rid/'remote-terminal.json'),'storage':cfg['storage_difference'],'scientific_updates':0})
  print(json.dumps({'CPU_acceptance_passed':True,'run_id':rid,'grace_seconds':metrics['actual_disconnect_grace_seconds']}),flush=True)
 finally:
  s=read_json(R/'research/autonomy/state.json');overhead=max(0,time.monotonic()-began-e.ATTEMPT_GROSS_SECONDS)
  cost=D/('CPU_ACCEPTANCE_REPAIR_COORDINATOR_ACCOUNTING.json' if repair else 'CPU_ACCEPTANCE_COORDINATOR_ACCOUNTING.json');assert not cost.exists()
  atomic_json(cost,{'at':utcnow(),'CPU_seconds':overhead,'controlled_attempt_gross_excluded':e.ATTEMPT_GROSS_SECONDS})
  if not s.get('active_job') and not s.get('active_run_id'):
   s['budget_used']['cpu_job_wall_hours']+=overhead/3600;s['forward_phases']['TR16']['CPU_acceptance_coordinator_accounting']=e.reference(cost)
   atomic_json(R/'research/autonomy/state.json',s)
if __name__=='__main__':main()
