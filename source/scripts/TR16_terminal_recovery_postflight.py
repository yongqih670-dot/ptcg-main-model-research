"""Finish the failed scientific raw's missing archive/latest-state postflight.

No service start, raw registration or attempt retry. Append actual CPU support
costs without altering closed attempt receipts, under its remaining8h net and
original24h window, additionally bounded to1800s.
"""
from pathlib import Path
import copy,io,json,os,sys,time,subprocess
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr13_terminal_archive import complete
from ptcg_lab.tr16_archive_audit import run as audit
from ptcg_lab.tr16_acceptance_reuse import scientific_sources
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.rl_resume import resume_journal
from ptcg_lab.server_boundary_audit import ssh_command
import torch
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/clock-recovery-20261103'
RID='20261102T153218Z_tr16-volume-segment-001_ab385e';source=R/'runs'/RID
def ref(p):return {'path':Path(p).relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 began=time.monotonic();s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR16']
 assert not s.get('active_run_id') and not s.get('active_job') and len(phase['training_run_ids'])==1
 lease=read_json(source/'remote-job.json');previous=read_json(source/'attempts.json')
 assert previous[0]['status']=='failed' and previous[0]['counted_execution_seconds']==20599.875
 started=read_json(D/'POSTFLIGHT_STARTED.json') if (D/'POSTFLIGHT_STARTED.json').exists() else None
 deadline=min((started['began_unix'] if started else time.time())+1800,lease['deadline_unix']-60)
 assert deadline-time.time()>100 and 28800-previous[0]['counted_execution_seconds']>=1800
 backup=D/'before';backup.mkdir(exist_ok=True)
 for name in ['research/autonomy/state.json','research/autonomy/latest-continuation.json','ptcg_lab/active_clock.py','ptcg_lab/server_trial.py','ptcg_lab/server_trial_worker.py']:
  target=backup/name;target.parent.mkdir(parents=True,exist_ok=True)
  if not target.exists():target.write_bytes((R/name).read_bytes())
 os.environ['PTCG_JOB_DEADLINE_UNIX']=str(deadline)
 output=D/RID;output.mkdir(exist_ok='--tail-only' in sys.argv);os.environ['PTCG_JOB_RUN_ID']=RID
 if started is None:atomic_json(D/'POSTFLIGHT_STARTED.json',{'at':utcnow(),'began_unix':time.time(),'same_scientific_raw':RID,
  'old_net_seconds':20599.875,'postflight_seconds_max':1800,'original_hard_deadline_unix':lease['deadline_unix'],
  'no_new_engineering_raw_or_attempt_or_service':True})
 try:
  if '--tail-only' not in sys.argv:complete(R,{'source_run_id':RID,'prior_archive_catalogs':[phase['latest_archive_catalog']]},output)
  registration={'at':utcnow(),'source_run_id':RID,'basis_certificate':phase['acceptance_reuse']['reference'],
   'allowed_core_changes':[],'new_scientific_sources':scientific_sources(R),'new_runtime_sources':{},
   'recovery_index_sha256':sha256(source/'remote-results/recovery-v2.json'),
   'scope':'Latest failed positive state and unoptimized complete tail; runtime clock difference is separately bound before science.'}
  if '--tail-only' not in sys.argv:atomic_json(D/'LATEST_STATE_REGISTRATION.json',registration)
  config={'project_path':str(R),'source_run_id':RID,'baseline_update_digest':phase['baseline_update_digest'],
   'acceptance_reuse':phase['acceptance_reuse'],'failure_recovery':ref(D/'LATEST_STATE_REGISTRATION.json')}
  if '--tail-only' not in sys.argv:audit(config,output)
  proof=read_json(output/'metrics.json');assert proof['actual_unique']==487519 and proof['new_unique']==80367
  index=read_json(source/'remote-results/recovery-v2.json');point=index['points'][-1]
  assert point['generation']==61 and point['cursor']['version']==64
  evidence=read_json(D/'READONLY_FAILURE_EVIDENCE.json');rows=evidence['tail_series']
  assert [x['series_id'] for x in rows]==list(range(2861,2878))
  acks={}
  archive=source/'online-archive'
  for f in (archive/RID/'acks').glob('*.json'):
   a=read_json(f);acks[a['object']]=a
  def payload(relative,digest):
   a=acks[relative];assert a['sha256']==digest
   return verify_archive(archive,a,collect=True)
  references=[];materialized=R/'tmp/TR16-v64-tail';materialized.mkdir(parents=True,exist_ok=True)
  assert materialized.resolve().is_relative_to((R/'tmp').resolve())
  for row in rows:
   sid=row['series_id'];summary=row['summary'];assert summary['statuses']==['DONE','DONE']
   for relative,digest in [(f'series/{sid:06d}.json',row['sha256']),(f'rollouts/v0064-s{sid:06d}.pt',summary['trajectory_sha256'])]:
    a=acks[relative];references.append({'path':relative,'sha256':digest,'bytes':a['bytes']})
    raw=payload(relative,digest);path=materialized/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    if relative.endswith('.pt'):
     v=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=False)
     assert int(v['policy_version'])==64 and len(v['decisions'])==summary['learner_decisions']
     assert set(v['rng_after'])=={'python','numpy','torch','cuda'} and 'cpu_sampler_rng_after' in v
  model=torch.load(io.BytesIO(payload(point['model']['object']['path'],point['model']['object']['sha256'])),map_location='cpu',weights_only=False)
  tail=torch.load(io.BytesIO(payload(point['tail']['path'],point['tail']['sha256'])),map_location='cpu',weights_only=False)
  saved={**model,**tail};mapping=saved.pop('v2_reference_map');saved.pop('state_semantic_sha256')
  names=[n for n,v in mapping.items() if v['sha256']==saved['archive_origin_prefix_sha256']];assert len(names)==1
  prefix_name=names[0];q=materialized/prefix_name;q.parent.mkdir(parents=True,exist_ok=True)
  q.write_bytes(payload(mapping[prefix_name]['path'],mapping[prefix_name]['sha256']));prefix=read_json(q)
  spec={'prefix_path':prefix_name,'prefix_sha256':saved['archive_origin_prefix_sha256'],'initial_checkpoint_sha256':prefix['checkpoint']['sha256']}
  journal=resume_journal(materialized,saved,spec,None)
  assert len(journal['decisions'])==3243 and journal['next_series_id']==2878
  inflight=json.loads(evidence['files']['inflight.json']['tail']);assert inflight['series_id']==2878
  plan={'source_run_id':RID,'source_v2_index_sha256':proof['source_v2_index_sha256'],'point_generation':61,
   'series_ids':list(range(2861,2878)),'pending_decisions':3243,'references':references,
   'journal_next_series_id':2878,'next_series_id_after_interruption_exclusion':2879,'inflight':inflight}
  atomic_json(D/'complete-postcheckpoint-tail.json',plan)
  proof.update(latest_pending_decisions=3243,checkpoint_pending_decisions=proof['latest_pending_decisions'],
   complete_tail_verification={'at':utcnow(),'complete_BO3':17,'unoptimized_decisions':3243,'next_series_id':2879,
    'last_complete_RNG_and_CPU_sampler_sha256':semantic_digest({'rng':journal['rng_after'],'CPU_sampler':journal['cpu_sampler_rng_after']})},
   complete_postcheckpoint_tail=plan)
  atomic_json(D/'FULL_v64_CPU_AND_TAIL_ACCEPTED.json',proof)
  assert time.time()<deadline and time.monotonic()-began<1800
  s=read_json(R/'research/autonomy/state.json');assert not s.get('active_job') and not s.get('active_run_id')
  phase=s['forward_phases']['TR16'];phase.update(latest_full_state_source=RID,
   latest_full_state_audit=ref(D/'FULL_v64_CPU_AND_TAIL_ACCEPTED.json'),latest_archive_catalog=ref(output/'verified-archive-catalog.json'),
   actual_unique=487519,actual_additional_unique=80367,latest_pending_decisions=3243,scientific_training_started=True,
   continuation_complete_tail=ref(D/'complete-postcheckpoint-tail.json'),
   recovery_required_from_positive_updates={'run_id':RID,'status':'verified','local_recovery_proof':ref(D/'FULL_v64_CPU_AND_TAIL_ACCEPTED.json'),
    'fresh_exact_GPU_restore_required_before_any_science':True,'no_parent_v54_restart':True})
  phase['accepted_sources'].append({'run_id':RID,'proof':phase['latest_full_state_audit'],'catalog_reference':phase['latest_archive_catalog']})
  s.update(status='recovering',current_phase='TR16_v64_clock_repair_prepared',updated_at=utcnow())
  atomic_json(R/'research/autonomy/state.json',s)
  atomic_json(D/'POSTFLIGHT_COMPLETE.json',{'at':utcnow(),'complete':True,'same_scientific_raw':RID,'actual_unique':487519,'tail_pending':3243,
   'standalone_engineering_raw_added':0,'research_raw_added':0,'service_started_or_signaled':False})
  print(json.dumps({'complete':True,'actual_unique':487519,'unoptimized_tail':3243,'next_series_id':2879}))
 finally:
  elapsed=time.monotonic()-began;s=read_json(R/'research/autonomy/state.json');assert not s.get('active_job') and not s.get('active_run_id')
  record={'at':utcnow(),'same_scientific_raw':RID,'CPU_support_seconds':elapsed,'original_attempt_unchanged':True,
   'old_net_plus_postflight_seconds':20599.875+elapsed,'within_original8h_net':20599.875+elapsed<=28800,
   'within_original_hard_window':time.time()<lease['deadline_unix'],'no_new_raw_attempt_or_engineering_ticket':True}
  cost=D/('POSTFLIGHT_CPU_ACCOUNTING_tail.json' if '--tail-only' in sys.argv else 'POSTFLIGHT_CPU_ACCOUNTING.json')
  atomic_json(cost,record);s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
  s['forward_phases']['TR16'].setdefault('terminal_recovery_postflight_CPU_history',[]).append(ref(cost))
  s['forward_phases']['TR16']['terminal_recovery_postflight_CPU']=ref(cost)
  atomic_json(R/'research/autonomy/state.json',s)
if __name__=='__main__':main()
