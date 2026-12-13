"""Actual CPU-only endpoint copy and full-size archive tail, zero PPO/GPU."""
import argparse,copy,hashlib,json,os,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
torch=r.bind('baseline');r.live();r.guard(120)
if r.TICKET['kind']!='CPU' or r.TICKET['GPU_index'] is not None or torch.cuda.is_available():raise ValueError('CPU-only fixture')
from ptcg_lab.io import atomic_json,read_json,sha256
from ptcg_lab.framework_v2_training import NativeCheckpoints,semantic_digest
from ptcg_lab.tr17_checkpoint_reserve import CheckpointReserve
from ptcg_lab.fo_v2.io_budget import ReadEnvelope
from ptcg_lab.fo_v2.durable import identity,safe
from ptcg_lab import phase_timing as timing
from archive_alignment import CompletionReserve
from archive_session import EngineeringOutbox,drain
args=argparse.Namespace(arm='B',variant='baseline')
timing.configure(r.ROOT,timing.SPEC,'CPU-archive-tail')

def run():
 began=time.monotonic();request=read_json(r.ROOT/'ARCHIVE_REQUEST.json')
 if request['case']!='framework-v8-20261108T030742Z-83125c5af8':raise ValueError('Exact failed original only')
 source=r.PROJECT/'engineering'/request['case']
 if source.is_symlink() or source.resolve()!=source or source.stat().st_uid!=os.getuid():raise ValueError('Source identity')
 ticket=read_json(source/'ticket.json')
 if ticket['manifest_sha256']!=request['manifest_sha256']:raise ValueError('Source binding')
 terminal=read_json(source/'result.json')
 if terminal['returncode']!=1 or terminal['terminal']['MainPID']!='0' or terminal['terminal']['ControlGroup']:raise ValueError('Original failed terminal')
 original=source/'packet'/request['case'];points=read_json(original/'recovery-v2.json')['points']
 point=next(p for p in points if p['generation']==28)
 if point['model']['state_revision']!=225:raise ValueError('Actual completed optimizer endpoint only')
 reader=ReadEnvelope(4*2**20,stop=lambda:r.guard(60))
 source_identities={}
 def checked_load(ref):
  path=safe(original,ref['path']);before=identity(path)
  if reader.sha256(path)!=ref['sha256'] or before[2]!=ref['bytes'] or identity(path)!=before:raise ValueError('Fresh source full hash')
  source_identities[str(path)]=before
  with reader.open(path) as f:return torch.load(f,map_location='cpu',weights_only=False)
 value={**checked_load(point['model']['object']),**checked_load(point['tail'])}
 mapping=value.pop('v2_reference_map');expected=value.pop('state_semantic_sha256')
 if semantic_digest(value)!=expected:raise ValueError('Full original CPU model/Adam/all saved RNG/tail semantic differs')
 if value['partial_ppo'] is not None:raise ValueError('Completed endpoint only; no optimizer or cursor changes')
 original_state_digest=semantic_digest(value)
 work=r.ROOT/r.TICKET['case'];work.mkdir()
 def copy_original(path,dest,digest=None):
  before=identity(path);h=hashlib.sha256();dest.parent.mkdir(parents=True,exist_ok=True)
  with reader.open(path) as src,dest.open('xb') as out:
   while data:=src.read(2**20):out.write(data);h.update(data)
   out.flush();os.fsync(out.fileno())
  if identity(path)!=before or (digest is not None and h.hexdigest()!=digest):raise ValueError('Original copy changed')
  source_identities[str(path)]=before
 for name,ref in mapping.items():copy_original(safe(original,ref['path']),safe(work,name),ref['sha256'])
 # Real original full-size warm/cold evidence is archived byte for byte.
 selected=['expected-0.pt','expected-1.pt','expected-state-0.json','expected-state-1.json','cold-0.json','cold-1.json','cold-0.stdout','cold-1.stdout','cold-0.stderr','cold-1.stderr','TR17-selfplay-snapshot-audit.json','TR17-real-input-parity.json','native-replay.json','frozen-batch-schedule.json']
 for name in selected:copy_original(original/name,work/name)
 atomic_json(work/'league.json',value['league'])
 spec,_=r.input_source('B');archive_spec=spec['config']['archive_restore']
 profile={'schema':'framework_v2_reliable_checkpoint_v1','maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':240,'trigger_after_seconds':560,'semantics':'completed_commit_to_completed_commit'}
 backend=NativeCheckpoints(work,1,profile,capacity_root=work,hard_bytes=240*2**30,retained_bytes=r.TICKET['initial_capacity_bytes']['retained'],optimizations=spec['config']['framework_v3_optimizations'])
 from ptcg_lab.server_workspace import logical_bytes
 backend.capacity.scan=lambda:logical_bytes(r.PROJECT);backend.capacity.reconcile()
 backend._candidate_reference_plan=False;backend.bridge._candidate_immutable_staging=False
 outbox=EngineeringOutbox(work,optimizations=spec['config']['framework_v3_optimizations'],hash_evidence=backend.objects.evidence)
 outbox._candidate_queue_index=False;outbox._candidate_delta_transport=False
 reserve=CheckpointReserve();completion_reserve=CompletionReserve()
 # Explicit adversarial reserve seed from the failed original's measured
 # sufficient lower bound. No clock or real elapsed time is altered.
 completion_reserve.observe(575.)
 revision=value['model_state_revision'];partial=None;checkpoints=[];network=[];reliable_events=[]
 busy=False;latest_point=None;inactive_checkpoint=value;archive_high_water=0.
 net=opt=core=None
 def recovery_reserve():
     return completion_reserve.estimate(reserve.estimate(0, 0, False))
 def mark_reliable():
     acked = {row['object'] for row in outbox.records() if outbox._ack(row) is not None}
     now = time.monotonic()
     complete = []
     for checkpoint in checkpoints:
         needed = {ref['path'] for ref in backend.bridge.checkpoints._refs(checkpoint['point'])}
         if needed <= acked:
             if checkpoint['ACK_completed_monotonic'] is None:
                 checkpoint['ACK_completed_monotonic'] = now
             complete.append(checkpoint)
     if not complete:
         return
     newest = max(complete, key=lambda c: c['point']['generation'])
     generation = newest['point']['generation']
     if reliable_events and generation <= reliable_events[-1]['generation']:
         return
     if reliable_events and now - reliable_events[-1]['completed_monotonic'] > 800:
         raise RuntimeError('Reliable full recovery-graph ACK gap exceeds800s')
     reliable_events.append({'generation': generation, 'completed_monotonic': now})
     atomic_json(work / 'reliable-ACK.json', {'run_id': r.TICKET['case'], 'unit': r.TICKET['unit'], 'invocation': os.environ['INVOCATION_ID'], 'generation': generation, 'completed_monotonic': now})
     atomic_json(work / 'engineering-progress.json', {'stage': 'reliable_commit', 'revision': newest['point']['model']['state_revision'], 'positive_steps': 0 if partial is None else partial['positive_optimizer_steps'], 'at': time.time(), 'science_credit': 0})
 @timing.timed('durable_checkpoint_publication')
 def publish():
     nonlocal latest_point
     t = time.monotonic()
     current = inactive_checkpoint if inactive_checkpoint is not None else dict(value, model=net.state_dict(), optimizer=opt.state_dict(), rng=core.rng_state(), partial_ppo=partial)
     point = backend.save(current, archive_spec, value['league'], model_revision=revision)
     reserve.observe(time.monotonic() - t)
     checkpoints.append({'point': point['framework_v2'], 'commit_seconds': time.monotonic() - t, 'ACK_completed_monotonic': None})
     outbox.queue_recovery(point)
     latest_point = point
     outbox.set_recovery_refs(point['archive_references'])
     mark_reliable()
     return point
 def archive_keepalive():
     if args.arm == 'B':
         decision = backend.cadence.decision(30, reserve.estimate(0, 0, False))
     else:
         decision = backend.cadence.decision(30, recovery_reserve())
     if decision == 'operation_exceeds_safe_window':
         raise RuntimeError('Measured reliable commit cannot fit800s')
     if decision != 'continue':
         publish()
 @timing.timed('reliable_save_and_full_ACK')
 def save():
     nonlocal busy, archive_high_water
     if busy:
         raise RuntimeError('Recursive engineering commit')
     busy = True
     t = time.monotonic()
     try:
         publish()
         paused, pending = outbox.backpressured(512 * 2 ** 20)
         before_keepalives = len(checkpoints)
         transfer_started = time.monotonic()
         drained = drain(outbox, archive_keepalive)
         drained.update(backpressure_before=paused, pending_bytes_before=pending['pending_bytes'], all_computation_paused_until_full_ACK=True, durable_keepalive_commits_during_transfer=len(checkpoints) - before_keepalives)
         archive_high_water = max(archive_high_water, time.monotonic() - transfer_started)
         network.append(drained)
         from archive_alignment import after_drain
         aligned = after_drain(time.monotonic() - transfer_started, publish, outbox, drain, archive_keepalive, mark_reliable)
         if aligned is not None:
             drained['post_archive_real_durable_alignment'] = aligned
         now = time.monotonic()
         mark_reliable()
         completion_reserve.observe(time.monotonic() - t)
         return latest_point
     finally:
         busy = False

 outbox.on_recovery_ack=mark_reliable
 assert backend.cadence.decision(30,recovery_reserve())=='operation_exceeds_safe_window'
 assert backend.cadence.decision(30,reserve.estimate(0,0,False))!='operation_exceeds_safe_window'
 save();save()
 torch.save({'model':value['model'],'optimizer':value['optimizer'],'rng':value['rng'],'completed_partial':None,'CPU_zero_update_archive_fixture':True,'source_semantic_sha256':original_state_digest},work/'final-engineering-state.pt')
 atomic_json(work/'full-update.json',{'CPU_zero_update_fixture':True,'original_completed_engineering_update':value['updates'][-1],'new_optimizer_steps':0})
 atomic_json(work/'instrumentation-calibration.json',{'CPU_zero_update_fixture':True,'no_GPU_timing_claim':True})
 atomic_json(work/'phase-timing-main.json',timing._timer.report())
 from closeout_bundle import archive_extras
 extras=archive_extras(work,backend,outbox,drain,keepalive=archive_keepalive)
 mark_reliable()
 if time.monotonic()-reliable_events[-1]['completed_monotonic']>800:raise RuntimeError('Actual full ACK gap exceeds800')
 if semantic_digest(value)!=original_state_digest:raise ValueError('CPU archival changed full saved model/Adam/RNG/tail')
 for path,before in source_identities.items():
  if identity(Path(path))!=before:raise ValueError('Original source changed')
 gaps=[b['completed_monotonic']-a['completed_monotonic'] for a,b in zip(reliable_events,reliable_events[1:])]
 if any(g>800 for g in gaps):raise ValueError('Hard800 gate')
 summary={'status':'PASS','scope':'CPU_FULL_SIZE_ZERO_UPDATE_ARCHIVE_TAIL_ONLY','source_case':request['case'],'source_generation':28,'source_model_revision':225,'original_full_state_semantic_sha256':original_state_digest,'full_saved_model_Adam_all_RNG_tail_semantics_exact':True,'originals_unchanged':True,'new_optimizer_steps':0,'GPU_work':False,'performance_sample':False,'production_activated':False,'science_credit':0,'reserve_seed_from_original_lower_bound_seconds':575.,'original_complete_reserve_gate_still_rejects_new_computation':True,'copied_candidate_control_AST_functions':['recovery_reserve','mark_reliable','publish','archive_keepalive','save'],'full_graph_ACK_events':reliable_events,'completed_full_ACK_gaps_seconds':gaps,'independent800s_watchdog_required':True,'actual_extra_evidence_full_ACK':extras,'checkpoints':checkpoints,'network':network,'actual_wall_seconds':time.monotonic()-began,'source_full_hash_copy_bytes':reader.total,'full_size_evidence_bytes':{n:(work/n).stat().st_size for n in ['expected-0.pt','expected-1.pt','final-engineering-state.pt']},'unique_PPO_original_counter':value.get('unique_PPO_trained_decisions'),'raw_legacy_original_trained_counter':value['trained_decisions']}
 r.write_summary(summary);backend.close()

try:run()
finally:timing.publish(force=True,science_credit=0)
