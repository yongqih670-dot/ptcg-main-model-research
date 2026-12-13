"""Activate confirmed numeric changes after actual private storage gates pass."""
from pathlib import Path
import copy,sys,time,json
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103'
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 started=read_json(D/'PREPARATION_STARTED.json');s=read_json(R/'research/autonomy/state.json');p=read_json(R/'research/autonomy/policy.json')
 validate_no_unreconciled_remote(R,s);assert not s.get('active_job') and not s.get('active_run_id')
 assert sha256(R/'research/autonomy/state.json')==started['before']['research/autonomy/state.json']
 assert sha256(R/'research/autonomy/policy.json')==started['before']['research/autonomy/policy.json']
 b=read_json(D/'AUTHORITY_BINDINGS.json');storage=read_json(D/'SERVER_STORAGE_ACTIVATED.json')
 assert storage['complete'] and storage['active_profile_sha256']==b['profile']['sha256'] and storage['validator_sha256']==sha256(R/'ptcg_lab/storage_profile.py')
 for key in ['old192GiB_ticket_preserved','old192GiB_112growth_rejected','new240GiB_native_112growth_passed','native240GiB_hard_rejected','physical20GiB_rejected','mixed_ticket_rejected']:
  assert storage[key]
 old_phases=copy.deepcopy({k:v for k,v in s['forward_phases'].items() if k!='TR16'})
 phase=s['forward_phases']['TR16'];assert (phase['GPU_hours_max'],phase['CPU_hours_max'],phase['combined_hours_max'])==(51,13,64)
 phase.update(GPU_hours_max=70,CPU_hours_max=13,combined_hours_max=83,
  raw_limits={'training_run_ids':9,'evaluation_run_ids':3,'engineering_run_ids':4},quota_revision_authority=b['authority'],
  quota_proposal_activated=True,continuation_plan=b['plan'],storage_activation=ref(D/'SERVER_STORAGE_ACTIVATED.json'),
  next_segment_admission='pending_CPU_transport_capacity_acceptance',transport_difference_pending=True)
 p['policy_version']='2026-11-03-TR16-confirmed-quota-storage-recovery'
 p['forward_authorizations']['TR16_quota_storage_recovery']=b['authority']
 p['budget'].update(gpu_job_wall_hours_max=139,executed_research_experiments_max=73)
 h=p['execution']['hybrid'];h.update(server_workspace_hard_max_gib=240,server_workspace_warning_gib=200,server_workspace_target_gib=200)
 h['TR16_storage_scope']={'hard_GiB':240,'warning_GiB':200,'authority':b['authority'],'actual_difference_acceptance':ref(D/'SERVER_STORAGE_ACTIVATED.json')}
 assert p['budget']['cpu_job_wall_hours_max']==60 and p['budget']['new_workspace_artifacts_gib_max']==240
 cost=D/'INITIAL_PREPARATION_CPU_POSTED.json';assert not cost.exists();elapsed=time.time()-started['started_unix']
 atomic_json(cost,{'at':utcnow(),'CPU_seconds':elapsed,'method':'bounded controller preparation wall including actual private storage proof; no controlled jobs overlap','posted_once':True})
 s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;phase['confirmed_revision_initial_CPU']=ref(cost)
 s.update(updated_at=utcnow(),status='active',current_phase='TR16_confirmed_CPU_transport_acceptance',next_action='Run the one registered finite CPU transport/capacity difference case, then latest v68 exact GPU/RNG restore inline before remaining science segments003..009; fixed endpoint1007152.')
 atomic_json(R/'research/autonomy/policy.json',p);atomic_json(R/'research/autonomy/state.json',s)
 c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=phase,budget_snapshot=s['budget_used'],active_run_id=None)
 atomic_json(R/'research/autonomy/latest-continuation.json',c)
 assert old_phases=={k:v for k,v in s['forward_phases'].items() if k!='TR16'}
 text='\n\n## 24. 2026-11-03 Directly confirmed TR16 quota and recovery revision\n\nDirect primary-chat answer "同意上述修订并继续" authorizes project139GPU/60CPU hours, research raw73; TR16 70GPU/13CPU/83combined hours, train9/eval3/engineering4 raw. This supersedes section23 numeric caps only. Original final8GPU/12CPU/6raw reserves remain protected. Server240GiB hard/200GiB warning and original HDD2-only ownership/retained HDD1/free20GiB gates have actual difference evidence; old80/192GiB tickets remain unchanged. Local240/200GiB unchanged. Resume only latest complete v68/520633 with6430 pending, fixed1007152 endpoint and original frozen evaluation. Complete one finite CPU transport/capacity difference before science, reuse all unchanged evidence, exact latest CUDA/RNG inline. Shared singleGPU4-7, dynamicCPU4/2/1/48GiB, net8h and safety24h, verified waiting rules, PPO/frozen-self/deck/precision unchanged, no AMP. Failures/fees/raw remain, no automatic extra retries or tenth training raw. No new Goal/chat/agent/heartbeat or full-data upload. Authority: authorizations/TR16-quota-storage-recovery-20261103.json; receipts: activations/TR16-volume-600000-20261102/confirmed-revision-20261103/.\n'
 with (R/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:f.write(text)
 with (R/'AGENTS.md').open('a',encoding='utf-8') as f:f.write('\n2026-11-03 forward entry: direct main-chat TR16 quota/storage confirmation and CURRENT_GOAL section24 supersede section23 numeric caps prospectively: project139GPU/60CPU/raw73, TR16 70GPU/13CPU/83h and train9/eval3/engineering4, server240/200GiB. Latest v68 only; CPU transport/capacity acceptance then inline exact GPU/RNG. All final reserves/science/sharing/sole-controller restrictions persist.\n')
 atomic_json(D/'POLICY_ACTIVATED.json',{'at':utcnow(),'authority':b['authority'],'storage':ref(D/'SERVER_STORAGE_ACTIVATED.json'),
  'initial_CPU_posted':ref(cost),'old_phases_unchanged':True,'historical_GPU_and_raw_charges_unchanged':True,'science_advanced':False,
  'after':{n:sha256(R/n) for n in ['research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md']}})
 print(json.dumps({'policy_activated':True,'phase_caps':[70,13,83],'CPU_preparation_seconds_posted':elapsed,'research_raw_used':s['budget_used']['executed_research_experiments']}))
if __name__=='__main__':main()
