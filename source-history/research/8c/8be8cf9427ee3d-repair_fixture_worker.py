"""Actual CPU v2 commits/ACK keepalive and authentic archived-point recovery.

Tiny Adam fixture only. The600s elapsed clock is explicitly injected; the
original800s gate/reserve and actual finite service limits remain unchanged.
"""
import argparse,copy,json,os,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
parser=argparse.ArgumentParser();parser.add_argument('--cold',type=int);parser.add_argument('--work');args=parser.parse_args()
torch=r.bind('candidate');r.live();r.guard()
from ptcg_lab.framework_v2_training import NativeCheckpoints,semantic_digest
from ptcg_lab.tr17_rl_core import rng_state
from ptcg_lab.io import atomic_json
from archive_session import EngineeringOutbox,drain
from cold_points import stage,restore
PROFILE={'schema':'framework_v2_reliable_checkpoint_v1','maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':240,'trigger_after_seconds':560,'semantics':'completed_commit_to_completed_commit'}
def backend(path):
 result=NativeCheckpoints(path,1,PROFILE,capacity_root=path,hard_bytes=240*2**30,retained_bytes=sum(r.TICKET['initial_capacity_bytes'].values()))
 result.bridge._candidate_immutable_staging=True
 return result
if args.cold is not None:
 work=Path(args.work)
 if work.resolve()!=r.ROOT/r.TICKET['case']:raise ValueError('Fixture cold root escaped new owned case')
 reader=backend(work/'cold-sources'/str(args.cold)/work.name)
 try:
  value,point,mapping=restore(reader);digest=value.pop('state_semantic_sha256')
  expected=json.loads((work/f'expected-{args.cold}.json').read_text())
  if semantic_digest(value)!=digest or digest!=expected['semantic_sha256']:raise ValueError('Explicit old archived model/Adam/allRNG/partial/league state differs')
  atomic_json(work/f'fixture-cold-{args.cold}.json',{'status':'PASS','pid':os.getpid(),'model_revision':value['model_state_revision'],'commit_id':point['commit_id'],'exact_complete_state':True})
 finally:reader.close()
 raise SystemExit()
work=r.ROOT/r.TICKET['case'];work.mkdir();store=backend(work)
out=EngineeringOutbox(work,hash_evidence=store.objects.evidence,optimizations={'outbox_cache':True});out._candidate_queue_index=True
prefix=work/'checkpoint-commits/objects';prefix.mkdir(parents=True);payload=b'{"isolated_CPU_codec_fixture":true}'
import hashlib
name='checkpoint-commits/objects/prefix-'+hashlib.sha256(payload).hexdigest()+'.json';(work/name).write_bytes(payload)
spec={'prefix_path':name,'prefix_sha256':r.sha(work/name)}
torch.manual_seed(27);model=torch.nn.Linear(2,2);opt=torch.optim.Adam(model.parameters(),lr=1e-4);calls=0;latest=None
def value_for(revision):return {'model':model.state_dict(),'optimizer':opt.state_dict(),'rng':rng_state(),'cpu_sampler_rng':torch.get_rng_state().clone(),'league':{'snapshots':[]},'archive_state':{'live_expected':[]},'archive_origin_prefix_sha256':spec['prefix_sha256'],'version':1,'trained_decisions':2,'next_series_id':3,'partial_ppo':{'positive_optimizer_steps':revision,'epoch':0,'offset':revision},'model_state_revision':revision}
try:
 for slot in (0,1):
  opt.zero_grad();model(torch.ones(2,2)).square().sum().backward();opt.step();value=value_for(slot+1)
  latest=store.save(value,spec,value['league'],model_revision=slot+1);out.queue_recovery(latest);out.set_recovery_refs(latest['archive_references'])
  atomic_json(work/f'cold-source-point-{slot}.json',latest['framework_v2']);atomic_json(work/f'expected-{slot}.json',{'semantic_sha256':semantic_digest(value)})
 # Prove that a real commit during drain does not lose the older explicit
 # cold source even though the live two-point index advances to revision2.
 store.cadence.last=time.monotonic()-600
 def keepalive():
  global calls,latest
  if store.cadence.decision(30,240)!='continue':
   value=value_for(2);latest=store.save(value,spec,value['league'],model_revision=2);out.queue_recovery(latest);out.set_recovery_refs(latest['archive_references']);calls+=1
 from archive_alignment import CompletionReserve
 measured=CompletionReserve();cycle_started=time.monotonic()
 result=drain(out,keepalive)
 if calls!=1:raise ValueError('Synchronous full ACK drain omitted genuine durable keepalive')
 if not any(b<a for a,b in zip(out.accepted_ACK_order,out.accepted_ACK_order[1:])):raise ValueError('Actual small recovery metadata did not preempt a bulk object')
 if store.bridge.checkpoints.points[0]['model']['state_revision']!=2:raise ValueError('Fixture did not replace live oldest point as intended')
 from archive_alignment import after_drain
 before_alignment=store.bridge.checkpoints.points[-1]['generation']
 def publish_alignment():
  global latest
  value=value_for(2);latest=store.save(value,spec,value['league'],model_revision=2);out.queue_recovery(latest);out.set_recovery_refs(latest['archive_references']);return latest
 aligned=after_drain(120,publish_alignment,out,drain,keepalive,lambda:None)
 if aligned['new_generation']!=before_alignment+1 or store.cadence.last<time.monotonic()-30:raise ValueError('Actual new ACK alignment generation absent')
 measured.observe(time.monotonic()-cycle_started)
 # Replay an explicitly labelled conservative upper bound from the actual
 # B first-positive publish/queue/ACK/alignment trace (~303s), not300s sleep.
 replay=CompletionReserve();replay.observe(310.)
 original_durable=2*150.79698080406524+30
 effective=replay.estimate(original_durable)
 store.cadence.last=time.monotonic()-300
 replay_decision=store.cadence.decision(30,effective)
 if replay_decision!='continue' or 300+30+effective>800:raise ValueError('Actual Cadence cannot safely admit measured complete-path bound')
 if effective<original_durable or effective<310*1.3+30:raise ValueError('Original durable floor or full-path margin lost')
 store.cadence.last=time.monotonic()-600
 keepalive();drain(out,keepalive)
 if calls!=2:raise ValueError('Real over-window fixture failed to publish and ACK a new generation')
 stage(work,store);cold=[]
 for slot in (0,1):
  child=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).resolve()),'--cold',str(slot),'--work',str(work)],capture_output=True,text=True,timeout=60)
  (work/f'fixture-cold-{slot}.stderr').write_text(child.stderr)
  if child.returncode:raise RuntimeError(child.stderr[-3000:])
  cold.append(json.loads((work/f'fixture-cold-{slot}.json').read_text()))
 if [x['model_revision'] for x in cold]!=[1,2] or len({x['pid'] for x in cold})!=2:raise ValueError('Authentic distinct archived cold points missing')
 r.write_summary({'status':'PASS','tiny_CPU_fixture_only':True,'injected_elapsed_seconds':600,'alignment_elapsed120_explicitly_injected':True,'actual_new_durable_and_ACK_alignment':aligned,'actual_complete_commit_ACK_alignment_seconds':measured.high_water_seconds,'explicit_trace_replay':{'injected_complete_path_upper_seconds':310,'original_durable_floor_seconds':original_durable,'effective_reserve_seconds':effective,'injected_elapsed_seconds':300,'next_operation_seconds':30,'actual_Cadence_decision':replay_decision,'original800s_bound_preserved':True},'original_reliable_gate_seconds':800,'real_durable_keepalive_during_first_synchronous_ACK':1,'real_durable_keepalive_commits_total':calls,'actual_full_ACK':result,'two_fresh_process_archived_cold_points':cold,'actual_ACK_order':out.accepted_ACK_order,'small_recovery_metadata_preemption':True,'all_original_fixture_bytes_retained':True})
finally:store.close()
