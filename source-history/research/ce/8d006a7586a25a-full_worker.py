"""Full production-dimension fixed-input PPO, actual ACKs and cold recovery.

All optimizer work is a disposable engineering fork. Original checkpoints,
trajectories, source counters and all scientific registries remain read-only.
"""
import argparse,copy,json,os,signal,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
p=argparse.ArgumentParser();p.add_argument('arm',choices=['A','B']);p.add_argument('variant',choices=['baseline','candidate']);p.add_argument('--cold',type=int);p.add_argument('--work');p.add_argument('--qualification',action='store_true');args=p.parse_args()
began=time.monotonic();torch=r.bind(args.variant);r.live();r.guard()
import numpy as np
import real_inputs
from ptcg_lab import tr17_rl_core as core,tr17_transaction as tx
from ptcg_lab.framework_v2_training import NativeCheckpoints,semantic_digest,advance_native_state
from ptcg_lab.tr17_gpu_checks import cpu,error,audit_bptt
from ptcg_lab.tr17_checkpoint_reserve import CheckpointReserve
from ptcg_lab.io import atomic_json,read_json,sha256
from ptcg_lab.archive_prefix import load_prefix
from ptcg_lab.ppo_accounting import update_decisions
from archive_session import EngineeringOutbox,drain
from ptcg_lab import phase_timing as timing
timing.configure(r.ROOT,timing.SPEC,'cold-'+str(args.cold) if args.cold is not None else 'main')
import instrumentation,importlib
CALIBRATION=instrumentation.calibrate(timing._timer,1000)
PROFILE={'schema':'framework_v2_reliable_checkpoint_v1','maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':240,'trigger_after_seconds':560,'semantics':'completed_commit_to_completed_commit'}
DIAGNOSTICS=r.input_source(args.arm)[0]['config'].get('continuous_parent_actual_decisions') is not None

def backend_for(work):
 spec,_=r.input_source(args.arm)
 backend=NativeCheckpoints(work,1,PROFILE,capacity_root=work,hard_bytes=256*2**30,retained_bytes=r.TICKET['initial_capacity_bytes']['retained'],optimizations=spec['config']['framework_v3_optimizations'])
 # Keep the durable capacity ledger inside this case. Scan the actual owned
 # whole writable project before admission and every original reconciliation;
 # never overwrite the production root's capacity.json.
 from ptcg_lab.server_workspace import logical_bytes
 backend.capacity.scan=lambda:logical_bytes(r.PROJECT)
 backend.capacity.reconcile()
 backend._candidate_reference_plan=args.variant=='candidate'
 backend.bridge._candidate_immutable_staging=args.variant=='candidate'
 return backend

def step(net,opt,ds,partial,settings,stop,cache=None):
 while True:
  ids=tx.next_batch(partial,settings['epochs'],cache) if cache is not None else tx.next_batch(partial,settings['epochs'])
  if ids is None:raise ValueError('No unexecuted original PPO batch')
  try:
   metrics=core.ppo_step(net,opt,[ds[i] for i in ids],partial['advantages'][ids],partial['returns'][ids],stop,
    clip=settings['clip'],entropy_coef=settings['entropy_coefficient'],value_coef=settings['value_loss_coefficient'],max_grad_norm=settings['max_grad_norm'],
    target_kl=settings['target_kl'],normalize_advantages=False,critic_updates_shared_trunk=settings.get('critic_updates_shared_trunk',True),record_gradient_components=bool(DIAGNOSTICS and partial['epoch']==0 and partial['offset']==0))
  except torch.cuda.OutOfMemoryError:
   opt.zero_grad(set_to_none=True);torch.cuda.empty_cache()
   alternatives=[x for x in settings['minibatch_memory_fallbacks'] if x<partial['minibatch']]
   if not alternatives:raise
   partial['minibatch']=max(alternatives);continue
  break
 if cache is not None:tx.acknowledge(partial,ids,metrics,settings['epochs'],len(ds),cache)
 else:tx.acknowledge(partial,ids,metrics,settings['epochs'],len(ds))
 torch.cuda.synchronize()
 return metrics,ids

def captured(net,opt,partial,metrics,ids):
 return {'model':cpu(net.state_dict()),'optimizer':cpu(opt.state_dict()),'rng':cpu(core.rng_state()),'partial':cpu(partial),'metrics':metrics,'indices':ids.copy()}

def read_work_inputs(work,saved,mapping):
 ds=[]
 for row in sorted(saved['archive_state']['live_expected'],key=lambda x:x['series_id']):
  path=work/mapping[row['trajectory_path']]['path']
  if sha256(path)!=row['trajectory_sha256']:raise ValueError('Cold trajectory hash differs')
  data=torch.load(path,map_location='cpu',weights_only=False)
  if data['summary']['statuses']!=['DONE','DONE']:raise ValueError('Cold input is not complete BO3')
  if data['policy_version']==saved['version']:ds.extend(data['decisions'])
 return ds

def cold():
 timing.base('explicit_archived_cold_restore')
 work=Path(args.work)
 if work.resolve()!=r.ROOT/r.TICKET['case']:raise ValueError('Cold source escaped this engineering case')
 cold_work=work/'cold-sources'/str(args.cold)/work.name
 backend=backend_for(cold_work)
 from cold_points import restore as restore_cold
 saved,point,mapping=restore_cold(backend)
 expected=saved.pop('state_semantic_sha256')
 if semantic_digest(saved)!=expected:raise ValueError('All cold model/Adam/RNG/pending/league semantics differ')
 spec,source=r.input_source(args.arm);net,opt,features,meta=real_inputs.model(args.arm,args.variant,source,spec,saved,'cuda')
 ds=read_work_inputs(cold_work,saved,mapping);partial=copy.deepcopy(saved['partial_ppo']);settings=spec['config']['ppo'];tx.validate(partial,len(ds),settings['epochs'],decisions=ds)
 core.restore_rng(saved['rng'])
 if error(cpu(core.rng_state()),cpu(saved['rng']))!=0:raise ValueError('All cold RNG not exact')
 before={'model':cpu(net.state_dict()),'optimizer':cpu(opt.state_dict()),'rng':cpu(core.rng_state()),'partial':partial}
 if semantic_digest(before)!=read_json(work/f'expected-state-{args.cold}.json')['semantic_sha256']:raise ValueError('Cold pre-step complete state differs from actual warm reference')
 del before
 guard_state={'at':0}
 def check():
  if time.monotonic()-guard_state['at']>2:r.guard(60);guard_state['at']=time.monotonic()
 net._checkpoint_safe_point=check
 timing.base('cold_actual_next_optimizer_step')
 metrics,ids=step(net,opt,ds,partial,settings,features.b.STOP)
 actual=captured(net,opt,partial,metrics,ids);expected=torch.load(work/f'expected-{args.cold}.pt',map_location='cpu',weights_only=False)
 delta=error(expected,actual)
 if delta>5e-6:raise ValueError('Full-size cold next step exceeds5e-6: '+str(delta))
 report={'status':'PASS','point':args.cold,'commit_id':point['commit_id'],'full_state_exact':True,'all_RNG_exact':True,'real_decisions':len(ds),'actual_next_batch':len(ids),'next_step_max_error':delta,'wall_seconds':time.monotonic()-began,'fresh_process_pid':os.getpid(),'live':r.live(),'science_credit':0}
 atomic_json(work/f'cold-{args.cold}.json',report);backend.close()

def main():
 timing.base('source_restore_and_initial_checks')
 if args.qualification and args.arm=='A':
  check=subprocess.run([sys.executable,'-I','-B',str(r.ROOT/'linux_checks_worker.py')],capture_output=True,text=True,timeout=120)
  (r.ROOT/'qualification-checks.stdout').write_text(check.stdout);(r.ROOT/'qualification-checks.stderr').write_text(check.stderr)
  if check.returncode:raise RuntimeError('Qualification Linux regressions failed: '+check.stderr[-4000:])
 spec,source,value,source_point,mapping,ds,shards=real_inputs.load(args.arm)
 source_digest=value.pop('state_semantic_sha256');settings=spec['config']['ppo'];work=r.ROOT/r.TICKET['case'];work.mkdir()
 phases={'source_restore':time.monotonic()-began};stage=time.monotonic()
 timing.base('canonical_input_staging')
 # Every canonical new file is a separate copy; original storage is read-only.
 from ptcg_lab.fo_v2.io_budget import ReadEnvelope
 staging_guard={'at':0.}
 def check_staging():
  if time.monotonic()-staging_guard['at']>2:r.guard(60);staging_guard['at']=time.monotonic()
 reader=ReadEnvelope(4*2**20,stop=check_staging)
 import hashlib
 for name,ref in mapping.items():
  dest=work/name;dest.parent.mkdir(parents=True,exist_ok=True);h=hashlib.sha256();count=0
  with reader.open(source/ref['path']) as src,dest.open('xb') as target:
   while data:=src.read(2**20):target.write(data);h.update(data);count+=len(data)
   target.flush();os.fsync(target.fileno())
  if h.hexdigest()!=ref['sha256'] or count!=ref['bytes']:raise ValueError('Exact staged original differs')
 phases['exact_staging']=time.monotonic()-stage
 archive_spec=spec['config']['archive_restore'];prefix=load_prefix(work/archive_spec['prefix_path'],archive_spec['prefix_sha256'])
 timing.base('model_and_actual_native_replay_preparation')
 net,opt,features,meta=real_inputs.model(args.arm,args.variant,source,spec,value,'cuda')
 torch.cuda.set_per_process_memory_fraction(10*2**30/torch.cuda.get_device_properties(0).total_memory)
 t=time.monotonic()
 timing.base('immutable_input_bootstrap')
 from native_replay import replay
 native_report=replay(args.arm,args.variant,source,spec,value,mapping,net,features,work)
 phases['same_actual_native_public_input_replay']=time.monotonic()-t
 atomic_json(work/'league.json',value['league'])
 core.restore_rng(value['rng']);backend=backend_for(work)
 # Match the original prepared-source path: immutable bootstrap belongs to
 # preparation, before the first reliable runtime commit. It must not inflate
 # the high-water estimate of recurring model/tail checkpoint publication.
 t=time.monotonic()
 from ptcg_lab.framework_v2_training import pending_digests
 required=pending_digests(value['archive_state']);required[archive_spec['prefix_path']]=archive_spec['prefix_sha256']
 required.update({row['path']:row['sha256'] for row in value['league']['snapshots']})
 for name,digest in required.items():
  checked=backend.checked(name,digest);backend.bridge.stage(name,work/name,digest,checked['bytes'])
 phases['immutable_bootstrap_before_runtime_cadence']=time.monotonic()-t
 outbox=EngineeringOutbox(work,optimizations=spec['config']['framework_v3_optimizations'],hash_evidence=backend.objects.evidence)
 outbox._candidate_queue_index=args.variant=='candidate'
 outbox._candidate_delta_transport=args.variant=='candidate'
 reserve=CheckpointReserve();revision=value['model_state_revision'];partial=None;checkpoints=[];network=[];cold_reports=[];warm_reports=[];step_times=[];reliable_events=[]
 cache=None
 if args.variant=='candidate':
  from ptcg_lab.tr17_candidate_layout import SequenceEnds
  cache=SequenceEnds()
 from archive_alignment import CompletionReserve
 completion_reserve=CompletionReserve()
 last_guard=0;busy=False;latest_point=None;inactive_checkpoint=None;archive_high_water=0.
 def recovery_reserve():
  return completion_reserve.estimate(reserve.estimate(0,0,False))
 def mark_reliable():
  acked={row['object'] for row in outbox.records() if outbox._ack(row) is not None};now=time.monotonic();complete=[]
  for checkpoint in checkpoints:
   needed={ref['path'] for ref in backend.bridge.checkpoints._refs(checkpoint['point'])}
   if needed<=acked:
    if checkpoint['ACK_completed_monotonic'] is None:checkpoint['ACK_completed_monotonic']=now
    complete.append(checkpoint)
  if not complete:return
  newest=max(complete,key=lambda c:c['point']['generation']);generation=newest['point']['generation']
  if reliable_events and generation<=reliable_events[-1]['generation']:return
  if reliable_events and now-reliable_events[-1]['completed_monotonic']>800:raise RuntimeError('Reliable full recovery-graph ACK gap exceeds800s')
  reliable_events.append({'generation':generation,'completed_monotonic':now})
  atomic_json(work/'reliable-ACK.json',{'run_id':r.TICKET['case'],'unit':r.TICKET['unit'],'invocation':os.environ['INVOCATION_ID'],'generation':generation,'completed_monotonic':now})
  atomic_json(work/'engineering-progress.json',{'stage':'reliable_commit','revision':newest['point']['model']['state_revision'],'positive_steps':0 if partial is None else partial['positive_optimizer_steps'],'at':time.time(),'science_credit':0})
 outbox.on_recovery_ack=mark_reliable
 @timing.timed('durable_checkpoint_publication')
 def publish():
  nonlocal latest_point
  t=time.monotonic();current=inactive_checkpoint if inactive_checkpoint is not None else dict(value,model=net.state_dict(),optimizer=opt.state_dict(),rng=core.rng_state(),partial_ppo=partial)
  point=backend.save(current,archive_spec,value['league'],model_revision=revision)
  reserve.observe(time.monotonic()-t);checkpoints.append({'point':point['framework_v2'],'commit_seconds':time.monotonic()-t,'ACK_completed_monotonic':None})
  outbox.queue_recovery(point);latest_point=point;outbox.set_recovery_refs(point['archive_references']);mark_reliable()
  return point
 def archive_keepalive():
  if args.arm=='B':
   decision=backend.cadence.decision(30,reserve.estimate(0,0,False))
  else:
   decision=backend.cadence.decision(30,recovery_reserve())
  if decision=='operation_exceeds_safe_window':raise RuntimeError('Measured reliable commit cannot fit800s')
  if decision!='continue':publish()
 @timing.timed('reliable_save_and_full_ACK')
 def save():
  nonlocal busy,archive_high_water
  if busy:raise RuntimeError('Recursive engineering commit')
  busy=True;t=time.monotonic()
  try:
   publish()
   paused,pending=outbox.backpressured(512*2**20)
   before_keepalives=len(checkpoints)
   transfer_started=time.monotonic()
   drained=drain(outbox,archive_keepalive);drained.update(backpressure_before=paused,pending_bytes_before=pending['pending_bytes'],all_computation_paused_until_full_ACK=True,durable_keepalive_commits_during_transfer=len(checkpoints)-before_keepalives)
   archive_high_water=max(archive_high_water,time.monotonic()-transfer_started)
   network.append(drained)
   from archive_alignment import after_drain
   aligned=after_drain(time.monotonic()-transfer_started,publish,outbox,drain,archive_keepalive,mark_reliable)
   if aligned is not None:drained['post_archive_real_durable_alignment']=aligned
   # Reliable comparison includes durable local ACK completion too.
   now=time.monotonic()
   mark_reliable()
   completion_reserve.observe(time.monotonic()-t)
   return latest_point
  finally:busy=False
 def safe():
  nonlocal last_guard
  if time.monotonic()-last_guard>2:r.guard(max(60,recovery_reserve()));last_guard=time.monotonic()
  decision=backend.cadence.decision(30,recovery_reserve())
  if decision=='operation_exceeds_safe_window':raise RuntimeError('Measured adaptive reserve cannot fit the original800s window')
  if not busy and decision!='continue':save()
 net._checkpoint_safe_point=safe
 save();t=time.monotonic()
 timing.base('full_original_input_parity_and_BPTT')
 from full_parity import before_optimizer
 parity=before_optimizer(net,ds,features.b.STOP,work,value['version']);phases['full_input_parity']=time.monotonic()-t
 if args.arm=='B':audit_bptt(net,ds,features,work)
 adv,ret=core.gae(ds,settings['gamma'],settings['gae_lambda']);adv=(adv-adv.mean())/(adv.std()+1e-8)
 partial=tx.begin(ds,adv,ret,settings['minibatch_initial']);tx.validate(partial,len(ds),settings['epochs'],decisions=ds)
 # Bind the original full two-epoch batch order before any optimizer update.
 schedule_rng=core.rng_state();schedule_cursor=copy.deepcopy(partial);schedule=[]
 while not schedule_cursor['finished']:
  chosen=tx.next_batch(schedule_cursor,settings['epochs']);schedule.append(chosen.tolist())
  tx.acknowledge(schedule_cursor,chosen,{'skipped_for_kl':False},settings['epochs'],len(ds))
 core.restore_rng(schedule_rng)
 flat=[i for batch in schedule for i in batch];permutations=[flat[e*len(ds):(e+1)*len(ds)] for e in range(settings['epochs'])]
 atomic_json(work/'frozen-batch-schedule.json',{'input_semantic_sha256':semantic_digest(ds),'initial_schedule':schedule,'epoch_permutations':permutations,'minibatch':settings['minibatch_initial'],'memory_fallbacks':settings['minibatch_memory_fallbacks'],'original_KL_early_stop_preserved':True})
 actual_batches=[]
 timing.base('original_full_PPO_transaction')
 while not partial['finished']:
  safe();t=time.monotonic();epoch,offset=partial['epoch'],partial['offset'];metrics,ids=step(net,opt,ds,partial,settings,features.b.STOP,cache);step_times.append(time.monotonic()-t)
  if ids.tolist()!=permutations[epoch][offset:offset+len(ids)]:raise ValueError('Original frozen decision permutation changed')
  actual_batches.append(ids.tolist())
  if not metrics['skipped_for_kl']:revision+=1
  count=partial['positive_optimizer_steps']
  if count in (1,2) and not metrics['skipped_for_kl']:
   point=save();slot=count-1
   atomic_json(work/f'cold-source-point-{slot}.json',point['framework_v2'])
   state={'model':cpu(net.state_dict()),'optimizer':cpu(opt.state_dict()),'rng':cpu(core.rng_state())};original_partial=copy.deepcopy(partial)
   results=[]
   net._checkpoint_safe_point=lambda:r.guard(240)
   for repeat in range(2):
    net.load_state_dict(state['model']);opt.load_state_dict(copy.deepcopy(state['optimizer']));core.restore_rng(state['rng'])
    cursor=copy.deepcopy(original_partial);m,chosen=step(net,opt,ds,cursor,settings,features.b.STOP,cache);results.append(captured(net,opt,cursor,m,chosen))
   delta=error(results[0],results[1])
   if delta>5e-6:raise ValueError('Full-size uninterrupted repeatability exceeds5e-6')
   torch.save(results[0],work/f'expected-{slot}.pt');atomic_json(work/f'expected-state-{slot}.json',{'semantic_sha256':semantic_digest(dict(state,partial=original_partial))});warm_reports.append({'slot':slot,'maximum_error':delta,'source_commit_id':point['framework_v2']['commit_id']})
   net.load_state_dict(state['model']);opt.load_state_dict(copy.deepcopy(state['optimizer']));core.restore_rng(state['rng']);partial=original_partial;opt.zero_grad(set_to_none=True)
   net._checkpoint_safe_point=safe;del results,state
   if count==2:
    from cold_points import stage as stage_cold_points
    stage_cold_points(work,backend)
    # Reverify publication identities and complete a genuine full ACK before
    # the cold interval. Retain the SAME cadence/writer throughout both cold
    # children; a CPU snapshot can durably keepalive without any optimizer.
    save()
    inactive_checkpoint=dict(value,model=cpu(net.state_dict()),optimizer=cpu(opt.state_dict()),rng=cpu(core.rng_state()),partial_ppo=copy.deepcopy(partial))
    del net,opt;torch.cuda.empty_cache()
    timing.base('two_independent_cold_process_wait')
    for index in (0,1):
     r.guard(300);t=time.monotonic()
     command=[sys.executable,'-I','-B',str(Path(__file__).resolve()),args.arm,args.variant,'--cold',str(index),'--work',str(work)]
     child=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
     try:
      cold_deadline=time.monotonic()+min(600,r.TICKET['deadline_unix']-time.time()-240)
      while True:
       try:stdout,stderr=child.communicate(timeout=min(1,max(.01,cold_deadline-time.monotonic())));break
       except subprocess.TimeoutExpired:
        if time.monotonic()>=cold_deadline:raise
        safe()
     except subprocess.TimeoutExpired:
      if child.poll() is None and os.getpgid(child.pid)==child.pid:os.killpg(child.pid,signal.SIGKILL)
      child.wait(timeout=5);raise
     (work/f'cold-{index}.stdout').write_text(stdout);(work/f'cold-{index}.stderr').write_text(stderr)
     if child.returncode:raise RuntimeError('Real full cold restore failed: '+stderr[-3000:])
     cold_reports.append(read_json(work/f'cold-{index}.json'))
    saved,_=backend.restore();digest=saved.pop('state_semantic_sha256')
    if semantic_digest(saved)!=digest:raise ValueError('Parent continuation changed after cold checks')
    net,opt,features,meta=real_inputs.model(args.arm,args.variant,source,spec,saved,'cuda');partial=saved['partial_ppo'];core.restore_rng(saved['rng']);net._checkpoint_safe_point=safe;inactive_checkpoint=None
    # Re-anchor before continuing the original partial cursor, never restart.
    save()
    timing.base('original_full_PPO_transaction')
  elif backend.cadence.decision(30,recovery_reserve())!='continue':save()
 if len(cold_reports)!=2:raise ValueError('Frozen full workload did not produce both positive recovery points')
 completed=copy.deepcopy(partial)
 if args.arm=='B':save()
 timing.base('full_update_and_opponent_publication')
 row={'version':value['version']+1,'decisions':len(ds),'series_ids':[int(Path(name).stem.split('-s')[1]) for name,_ in shards],'terminal_rounds':sum(d['terminal'] for d in ds),'minibatch':partial['minibatch'],'steps':partial['logs'],'positive_optimizer_steps':partial['positive_optimizer_steps'],'actor_lr':settings['actor_learning_rate'],'value_lr':settings['value_head_learning_rate']}
 row['unique_PPO_trained_decisions']=update_decisions(row)
 from ptcg_lab.ppo_accounting import checkpoint_decisions
 value.update(version=value['version']+1,trained_decisions=value['trained_decisions']+len(ds),unique_PPO_trained_decisions=checkpoint_decisions(value)+row['unique_PPO_trained_decisions'],updates=[*value['updates'],row])
 from ptcg_lab.tr17_sampling import cpu_replica
 from ptcg_lab.tr17_selfplay import TR17League
 deck=list(map(int,(source/'control'/spec['config']['bundle_path']/'deck.csv').read_text(encoding='utf-8-sig').split()))
 league=TR17League(source/'control',work,spec['config']['league'],net,features,deck,opponent_template=cpu_replica(net));league.freeze(value['version']);value['league']=read_json(work/'league.json')
 cursor={k:value[k] for k in ('version','trained_decisions','next_series_id')}
 value['archive_state']=advance_native_state(backend,value['archive_state'],prefix,archive_spec,cursor,work.name,1);partial=None
 save();save()
 torch.save({'model':cpu(net.state_dict()),'optimizer':cpu(opt.state_dict()),'rng':cpu(core.rng_state()),'completed_partial':completed,'source_semantic_sha256':source_digest},work/'final-engineering-state.pt')
 atomic_json(work/'full-update.json',row)
 atomic_json(work/'instrumentation-calibration.json',CALIBRATION)
 atomic_json(work/'phase-timing-main.json',timing._timer.report())
 from closeout_bundle import archive_extras
 timing.base('complete_original_byte_archival_closeout')
 extra_archive=archive_extras(work,backend,outbox,drain,keepalive=archive_keepalive)
 if time.monotonic()-checkpoints[-1]['ACK_completed_monotonic']>800:raise RuntimeError('Final full archival exceeded reliable checkpoint window')
 timing.publish(force=True,science_credit=0)
 from ptcg_lab.server_workspace import logical_bytes
 metrics={'native_replay':native_report,'extra_evidence_full_ACK':extra_archive,'retained_logical_bytes':logical_bytes(work),'actual_batch_sizes':[len(x) for x in actual_batches],
          'immutable_object_writer_stats':dict(backend.objects.stats),'qualification_only':args.qualification,
          'lossless_wire_delta_stats':dict(getattr(outbox,'_delta_transport_stats',{})),
          'adaptive_checkpoint_reserve_high_water_seconds':reserve.high_water_seconds,'full_ACK_transfer_high_water_seconds':archive_high_water,'complete_recovery_save_high_water_seconds':completion_reserve.high_water_seconds,'reserve_basis':'max(original_durable_reserve,1.3*complete_publish_queue_ACK_alignment_high_water+30s)','measured_publication_and_full_ACK_reserve_seconds':recovery_reserve(),'instrumentation_calibration':CALIBRATION,'phase_timing':timing._timer.report(),
          'reliable_full_graph_ACK_events':reliable_events,'completed_full_ACK_gaps_seconds':[reliable_events[i]['completed_monotonic']-reliable_events[i-1]['completed_monotonic'] for i in range(1,len(reliable_events))]}
 r.write_summary({'status':'PASS','arm':args.arm,'variant':args.variant,'full_production_architecture':meta,'source_semantic_sha256':source_digest,'input_decisions':len(ds),'input_complete_BO3':len(shards),'full_parity':parity,'positive_optimizer_steps':completed['positive_optimizer_steps'],'successful_first_epoch_unique':row['unique_PPO_trained_decisions'],'two_fresh_process_cold_points':cold_reports,'warm_repeats':warm_reports,'checkpoints':checkpoints,'actual_network_ACK_cycles':network,'PPO_step_seconds':step_times,'exclusive_phases':phases,'worker_wall_seconds':time.monotonic()-began,'GPU_max_bytes':torch.cuda.max_memory_allocated(),'final_state_sha256':sha256(work/'final-engineering-state.pt'),'engineering_version_only':value['version'],'all_original_data_retained':True,'production_training_started':False})
 summary=json.loads((r.ROOT/'summary.json').read_text());summary.update(metrics);(r.ROOT/'summary.json').write_text(json.dumps(summary,indent=2))
 backend.close()

modules={name:importlib.import_module('ptcg_lab.'+name) for name in ('server_workspace','archive_state','framework_v2_training','tr17_rl_core','tr17_outbox')}
try:
 with instrumentation.install(modules,timing._timer):
  if args.cold is not None:cold()
  else:main()
finally:timing.publish(force=True,science_credit=0)
