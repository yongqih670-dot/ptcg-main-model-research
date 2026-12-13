"""Full 8203-decision fixed-tape pipeline; no new scientific volume.

Sampling is recorded complete-BO3 replay, not a native environment. This cannot
establish the native server end-to-end speedup. Both paths use the unchanged
production PPO, full original parent optimizer and RNG, and complete archives.
"""
import argparse,contextlib,copy,gzip,hashlib,io,json,os,random,shutil,statistics,sys,tempfile,time,uuid
from pathlib import Path
from unittest.mock import patch
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2]
sys.path[:0]=[str(ROOT),str(V2/'source'),str(V2.parent/'benchmarks')]
os.environ['MKL_CBWR']='COMPATIBLE'  # process-local controlled CPU reference
import numpy as np
import psutil
import torch
from fo_v2.durable import Capacity,Objects,atomic_json,full_hash,read,safe,exclusive
from fo_v2.checkpoint import Checkpoints,split_legacy
from fo_v2.archive import AsyncArchive
from fo_v2.bundle import LocalBundleTransport,LocalObjectTransport,validate
from fo_v2.io_budget import ReadEnvelope
from fo_v2.transactional import TransactionalObjects as Objects
from ptcg_lab.rl_core import optimizer_for,UNUSED,gae,ppo_step,rng_state,restore_rng,evaluate_decisions
from ptcg_lab.archive_prefix import canonical_hash,compact_record,fixed_statistics
from ptcg_lab.archive_state import initial_state,advance_state
from ptcg_lab.checkpoint_refs import checked_reference
from ptcg_lab.training_checkpoint import initialize_recovery,publish_training_checkpoint,load_training_checkpoint,pending_references
from ptcg_lab.bounded_io import WriteContext
from ptcg_lab.bounded_read import ReadContext,PacedReader
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.ppo_accounting import update_decisions,ACCOUNTING


_last_heavy_guard=0.
_pilot_parent=None
def guard():
    global _last_heavy_guard
    if (V2/'STOP').exists():raise InterruptedError('Explicit engineering user stop')
    now=time.monotonic()
    if now-_last_heavy_guard<1:return
    if _pilot_parent:
        owner=read(V2/'reports/pilot-owner.json')
        if owner['token']!=os.environ.get('PTCG_FO_PILOT_TOKEN') or not psutil.pid_exists(owner['pid']) or psutil.Process(owner['pid']).create_time()!=owner['created']:raise RuntimeError('Original pilot controller identity no longer valid')
    if psutil.virtual_memory().available<8*2**30:raise MemoryError('System RAM reserve')
    if psutil.Process().memory_info().rss>8*2**30:raise MemoryError('Own 8GiB envelope')
    if shutil.disk_usage(ROOT).free<20*2**30:raise OSError('Physical disk reserve')
    state=read(ROOT/'research/autonomy/state.json')
    if state.get('active_job'):raise RuntimeError('Sole mainline controller has active job; engineering yields')
    _last_heavy_guard=now


def load_original(row):
    path=ROOT/row['archive_root']/row['archive_relative']
    if row.get('ack_value'):verify_archive(ROOT/row['archive_root'],row['ack_value'])
    with gzip.open(path,'rb') as f:return torch.load(f,map_location='cpu',weights_only=False)

def restore_local_rng(value):
    random.setstate(value['python']);np.random.set_state(value['numpy']);torch.set_rng_state(value['torch'])

def tensor_digest(value):
    h=hashlib.sha256()
    def visit(v):
        if torch.is_tensor(v):h.update(str((v.dtype,tuple(v.shape))).encode());h.update(v.detach().cpu().contiguous().numpy().tobytes())
        elif isinstance(v,np.ndarray):h.update(v.tobytes())
        elif isinstance(v,dict):
            for k in sorted(v,key=str):h.update(str(k).encode());visit(v[k])
        elif isinstance(v,(tuple,list)):
            for x in v:visit(x)
        else:h.update(repr(v).encode())
    visit(value);return h.hexdigest()


def run_one(kind,repeat,spec,parent,source_tapes):
    guard();work=V2/'work';work.mkdir(exist_ok=True)
    from ptcg_lab.server_workspace import logical_bytes
    forecast=sum(len(data) for row,data in source_tapes)+1024*2**20
    used=logical_bytes(ROOT)
    if used+forecast>120*2**30 or shutil.disk_usage(ROOT).free-forecast<20*2**30:raise OSError('Whole project/physical preparation admission failed')
    directory=Path(tempfile.mkdtemp(prefix=f'{kind}-{repeat}-',dir=work)).resolve()
    if directory.parent!=work.resolve():raise ValueError('Temporary root outside isolated workspace')
    archive=directory/'local-archive';job=directory/'job';job.mkdir(mode=0o700)
    project_id='fixed-replay-engineering';atomic_json(job/'.ptcg-owner.json',dict(project_id=project_id,uid=os.getuid() if hasattr(os,'getuid') else 0,root=str(job)))
    # Both paths start with identical existing immutable replay inputs. Preparation
    # is separately timed, and no bytes from original experiments are written.
    prepare=time.monotonic()
    rows=[]
    for row,data in source_tapes:
        path=job/row['summary']['trajectory_path'];path.parent.mkdir(exist_ok=True);path.write_bytes(data)
        s=job/'series'/f"{row['series_id']:06d}.json";s.parent.mkdir(exist_ok=True)
        # Preserve exact archived summary bytes, including its original SHA.
        sr=row['summary_archive'];raw=gzip.open(ROOT/sr['archive_root']/sr['archive_relative'],'rb').read();s.write_bytes(raw)
        rows.append(compact_record(row['summary'],full_hash(s)[0]))
    prepared_seconds=time.monotonic()-prepare
    from common import real_fixture
    actor,features,audit_decisions,_=real_fixture()
    for n,p in actor.named_parameters():
        if n.startswith(UNUSED):p.requires_grad_(False)
    settings=spec['ppo'];optimizer=optimizer_for(actor,settings['actor_learning_rate'],settings['value_head_learning_rate'])
    actor.load_state_dict(parent['model'],strict=True);optimizer.load_state_dict(copy.deepcopy(parent['optimizer']))
    restore_local_rng(parent['rng']);value={k:copy.deepcopy(v) for k,v in parent.items() if k not in ('model','optimizer','archive_state','archive_origin_prefix_sha256')}
    refinement=read(V2/'reports/FIXTURE_REFINEMENT.json')
    value['league']=read(ROOT/refinement['league_path'])
    value.update(model=actor.state_dict(),optimizer=optimizer.state_dict(),decision_accounting=ACCOUNTING)
    # Original initial pending BO3 471 is already complete at this parent cursor.
    first=next(r for r in rows if r['series_id']==471);value['next_series_id']=473
    torch.save(value,job/'checkpoint.pt')
    prefix=dict(schema_version=1,checkpoint={**{k:value[k] for k in ('version','trained_decisions','next_series_id')},'sha256':full_hash(job/'checkpoint.pt')[0]},
                consumed=[],tail=[first],consumed_records_root=canonical_hash([]),consumed_fixed_statistics={},full_fixed_statistics=fixed_statistics([first]))
    atomic_json(job/'prefix.json',prefix);archive_spec=dict(prefix_path='prefix.json',prefix_sha256=full_hash(job/'prefix.json')[0],initial_checkpoint_sha256=full_hash(job/'checkpoint.pt')[0])
    state=initial_state(prefix,archive_spec['prefix_sha256']);value.update(archive_state=state,archive_origin_prefix_sha256=archive_spec['prefix_sha256'])
    rate=16*2**20 if kind=='candidate16' else 4*2**20
    # Fixed fixture completion is the endpoint. The legacy writer requires a
    # deadline argument; no aggregate administrative time budget is imposed.
    # Explicit stop and real resource guards are checked at operation boundaries.
    context=WriteContext(job,project_id,float('inf'),bytes_per_second=4*2**20,max_file_bytes=128*2**20)
    capacity=Capacity(job,8*2**30,free_reserve=20*2**30)
    reader=ReadEnvelope(rate,guard)
    objects=Objects(job,capacity,stop=guard,rate=rate,reader=reader);cp=Checkpoints(objects,'job',1)
    transport=LocalObjectTransport(job,archive) if kind=='baseline4' else LocalBundleTransport(objects,archive)
    outbox=AsyncArchive(job/'v2-outbox.json','job',1,transport,validate,stop=guard,batch_objects=1 if kind=='baseline4' else 16)
    phases={};gaps=[];last_commit=time.monotonic();pending=[];all_records=[];logs=[];baseline_read_bytes=0
    def phase(name,fn):
        atomic_json(V2/'reports'/f'live-{kind}-{repeat}.json',dict(stage=name,at=time.time()))
        began=time.monotonic();result=fn();phases[name]=phases.get(name,0.)+time.monotonic()-began;return result
    def refs():
        return [dict(path=p,sha256=full_hash(job/p)[0],bytes=(job/p).stat().st_size) for p in pending_references(value['archive_state'])]
    def save():
        nonlocal last_commit,baseline_read_bytes
        guard();cursor={k:value[k] for k in ('version','trained_decisions','next_series_id')}
        current_rng=rng_state();current_rng['cuda']=copy.deepcopy(parent['rng']['cuda'])
        value.update(model=actor.state_dict(),optimizer=optimizer.state_dict(),rng=current_rng)
        if kind=='baseline4':
            result=publish_training_checkpoint(job,value,archive_spec,1,_verified={});point=result['recovery']
            queued=[point['checkpoint'],point['prefix'],*point['pending']]
            for r in queued:baseline_read_bytes+=r['bytes']
        else:
            m,t=split_legacy(value)
            if not cp.model or cp.model['version']!=value['version']:cp.publish_model(value['version'],m)
            # Existing production journals already contain complete pending data.
            references=[dict(path='prefix.json',sha256=archive_spec['prefix_sha256'],bytes=(job/'prefix.json').stat().st_size)]
            for p in pending_references(value['archive_state']):
                path=job/p;s=path.stat();digest=next((r['trajectory_sha256'] if p==r['trajectory_path'] else r['summary_sha256'] for r in value['archive_state']['live_expected'] if p in (r['trajectory_path'],f"series/{r['series_id']:06d}.json")),None)
                references.append(dict(path=p,sha256=digest,bytes=s.st_size))
            result=cp.commit(t,cursor,references);point=result['point'];queued=cp.archive_references()
        outbox.queue(queued);outbox.pump();now=time.monotonic();gaps.append(now-last_commit);last_commit=now
    started=time.monotonic()
    try:
        with contextlib.ExitStack() as stack:
            if kind=='baseline4':
                stack.enter_context(patch('ptcg_lab.tensor_io.environment_context',return_value=context))
                stack.enter_context(patch('ptcg_lab.checkpoint_refs.environment_context',return_value=context))
                stack.enter_context(patch('ptcg_lab.checkpoint_refs.environment_read_context',return_value=reader))
                stack.enter_context(patch('ptcg_lab.tensor_io.environment_read_context',return_value=reader))
                for module in ('ptcg_lab.checkpoint_refs','ptcg_lab.training_checkpoint'):
                    stack.enter_context(patch(module+'.sha256',side_effect=reader.sha256))
                phase('initial_recovery',lambda:initialize_recovery(job,{k:v for k,v in value.items() if k not in ('archive_state','archive_origin_prefix_sha256')},archive_spec,state,1))
            else:phase('initial_recovery',save)
            for index,row in enumerate(spec['trajectories']):
                guard();tape=phase('complete_BO3_replay_load',lambda row=row:torch.load(job/row['summary']['trajectory_path'],map_location='cpu',weights_only=False))
                pending.extend(tape['decisions']);all_records.append(rows[index])
                value['next_series_id']=max(value['next_series_id'],row['series_id']+1)
                value['cpu_sampler_rng']=tape['cpu_sampler_rng_after'];restore_local_rng(tape['rng_after'])
                cursor={k:value[k] for k in ('version','trained_decisions','next_series_id')}
                value['archive_state']=advance_state(state,prefix,archive_spec['prefix_sha256'],cursor,all_records,{},'job',1)
                # Existing complete inputs are queued while sampling/replay runs.
                outbox.queue([dict(path=row['summary']['trajectory_path'],sha256=row['object_sha256'],bytes=row['raw_bytes']),
                              dict(path=f"series/{row['series_id']:06d}.json",sha256=row['summary_archive']['object_sha256'],bytes=row['summary_archive']['raw_bytes'])]);outbox.pump()
                if index in (15,31,47):phase('checkpoint_before_update',save)
            if len(pending)!=8203:raise ValueError('Full same-policy rollout changed')
            advantages,returns=gae(pending,settings['gamma'],settings['gae_lambda']);advantages=(advantages-advantages.mean())/(advantages.std()+1e-8)
            before_update_rng=rng_state();began=time.monotonic();stop=False
            for epoch in range(settings['epochs']):
                indices=np.random.permutation(len(pending))
                for offset in range(0,len(indices),settings['minibatch_initial']):
                    guard();chosen=indices[offset:offset+settings['minibatch_initial']]
                    metric=ppo_step(actor,optimizer,[pending[i] for i in chosen],advantages[chosen],returns[chosen],features.b.STOP,
                        clip=settings['clip'],entropy_coef=settings['entropy_coefficient'],value_coef=settings['value_loss_coefficient'],max_grad_norm=settings['max_grad_norm'],
                        target_kl=settings['target_kl'],normalize_advantages=False,critic_updates_shared_trunk=settings.get('critic_updates_shared_trunk',True))
                    logs.append(dict(epoch=epoch,offset=offset,batch=len(chosen),**metric));outbox.pump()
                    atomic_json(V2/'reports'/f'live-{kind}-{repeat}.json',dict(stage='PPO',epoch=epoch,offset=offset,completed_minibatches=len(logs),at=time.time()))
                    if metric['skipped_for_kl']:stop=True;break
                if stop:break
            phases['PPO_full_rollout']=time.monotonic()-began
            update=dict(version=value['version']+1,decisions=len(pending),steps=logs);unique=update_decisions(update)
            if unique<=0:raise ValueError('Engineering optimizer did not cover any decisions')
            update['unique_PPO_trained_decisions']=unique;value['updates'].append(update);value['version']+=1;value['trained_decisions']+=len(pending)
            value['unique_PPO_trained_decisions']=value.get('unique_PPO_trained_decisions',0)+unique
            cursor={k:value[k] for k in ('version','trained_decisions','next_series_id')}
            value['archive_state']=advance_state(value['archive_state'],prefix,archive_spec['prefix_sha256'],cursor,[],{},'job',1)
            phase('checkpoint_after_update',save)
            # End-of-fixture requires complete local archive for both. Its wait
            # stays inside pipeline wall, even though future updates may overlap.
            phase('final_archive_drain',outbox.drain)
            acks={r['object']:r['ack'] for r in outbox.rows['rows'] if r['ack']}
            value['archive_state']=advance_state(value['archive_state'],prefix,archive_spec['prefix_sha256'],cursor,[],acks,'job',1)
            phase('retire_rotation_1',save);phase('retire_rotation_2',save);phase('final_archive_drain',outbox.drain)
            restored=phase('full_restore',lambda:load_training_checkpoint(job,archive_spec,1)['saved'] if kind=='baseline4' else cp.restore()[0])
            if tensor_digest(restored)!=tensor_digest(value):raise ValueError('Full model/optimizer/RNG/tail restore differs')
            with torch.no_grad():audit_logp,audit_values,_=evaluate_decisions(actor,audit_decisions,features.b.STOP)
            wall=time.monotonic()-started
            stats=dict(kind=kind,repeat=repeat,fixture_sha256=full_hash(V2/'reports/FIXTURE.json')[0],wall_seconds=wall,
                successful_first_epoch_decisions=unique,engineering_decisions_per_second=unique/wall,scientific_decision_credit=0,
                complete_BO3=48,rollout_decisions=8203,PPO_steps=logs,phases_seconds=phases,
                prepare_seconds_excluded=prepared_seconds,objects=objects.stats,hash_evidence_bytes_read=objects.evidence.bytes_read,
                hash_evidence_cache_hits=objects.evidence.hits,capacity_full_scans=capacity.scans,
                transport=transport.stats,maximum_reliable_commit_gap_seconds=max(gaps),
                controlled_read_bytes=reader.total,configured_read_write_bytes_per_second=rate,
                full_state_exact_restore=True,final_model_optimizer_digest=tensor_digest({'model':restored['model'],'optimizer':restored['optimizer']}),
                before_update_rng_digest=tensor_digest(before_update_rng),final_RNG_digest=tensor_digest(restored['rng']),
                final_audit_logp=audit_logp.tolist(),final_audit_values=audit_values.tolist(),
                archive_restore_context=archive_spec,
                final_pending_archive_objects=outbox.pending()['objects'],own_RSS_bytes=psutil.Process().memory_info().rss,
                host_IO_counters=psutil.Process().io_counters()._asdict(),
                limitations=['Local Windows fixed complete-BO3 replay, no native environment stepping or network.','Local16MiB/s is not server I/O acceptance.','Replay input preparation is separately timed.','Component totals exclude overlapping archive thread time; do not add transport time to wall.'])
            target=V2/'reports'/f'pipeline-{kind}-{repeat}.json';atomic_json(target,stats)
            # Preserve full final states and two candidate recovery points.
            artifacts=V2/'artifacts'/f'{kind}-{repeat}'/'job';artifacts.mkdir(parents=True,exist_ok=False)
            if kind=='baseline4':
                index=read(job/'checkpoint-commits/index.json')
                for point in index['commits']:
                    for ref in [point['checkpoint'],point['prefix'],*point['pending']]:
                        dest=artifacts/ref['path'];dest.parent.mkdir(parents=True,exist_ok=True)
                        if not dest.exists():shutil.copyfile(job/ref['path'],dest)
                (artifacts/'checkpoint-commits').mkdir(exist_ok=True);shutil.copyfile(job/'checkpoint-commits/index.json',artifacts/'checkpoint-commits/index.json')
            else:
                for point in cp.points:
                    for ref in cp._refs(point):
                        p=job/ref['path'];dest=artifacts/ref['path'];dest.parent.mkdir(parents=True,exist_ok=True)
                        if not dest.exists():shutil.copyfile(p,dest)
                shutil.copyfile(cp.path,artifacts/'recovery-v2.json')
            print(json.dumps({k:stats[k] for k in ('kind','repeat','wall_seconds','successful_first_epoch_decisions','engineering_decisions_per_second','maximum_reliable_commit_gap_seconds')}),flush=True)
            return stats
    finally:
        outbox.close();objects.close()
        # Only this explicitly verified temporary fixture namespace is removed.
        if directory.parent==work.resolve() and directory.name.startswith(f'{kind}-{repeat}-'):shutil.rmtree(directory)


def cold_check(kind,repeat,spec):
    job=V2/'artifacts'/f'{kind}-{repeat}'/'job';expected=read(V2/'reports'/f'pipeline-{kind}-{repeat}.json')
    reader=ReadEnvelope(16*2**20 if kind=='candidate16' else 4*2**20,guard)
    if kind=='baseline4':
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch('ptcg_lab.tensor_io.environment_read_context',return_value=reader))
            for module in ('ptcg_lab.checkpoint_refs','ptcg_lab.training_checkpoint'):stack.enter_context(patch(module+'.sha256',side_effect=reader.sha256))
            restored=load_training_checkpoint(job,expected['archive_restore_context'],1)['saved'];two=len(read(job/'checkpoint-commits/index.json')['commits'])==2
    else:
        capacity=Capacity(job,8*2**30,free_reserve=20*2**30);objects=Objects(job,capacity,rate=None,reader=reader)
        try:
            cp=Checkpoints(objects,'job',1);restored,_=cp.restore();two=len(cp.points)==2
        finally:objects.close()
    from common import real_fixture
    actor,features,decisions,_=real_fixture()
    for name,p in actor.named_parameters():
        if name.startswith(UNUSED):p.requires_grad_(False)
    actor.load_state_dict(restored['model'],strict=True);optimizer=optimizer_for(actor);optimizer.load_state_dict(restored['optimizer'])
    if tensor_digest({'model':restored['model'],'optimizer':restored['optimizer']})!=expected['final_model_optimizer_digest']:raise ValueError('Cold full-state digest differs')
    if tensor_digest(restored['rng'])!=expected['final_RNG_digest']:raise ValueError('Cold full RNG differs')
    with torch.no_grad():logp,values,_=evaluate_decisions(actor,decisions,features.b.STOP)
    lp=float((logp-torch.tensor(expected['final_audit_logp'],dtype=logp.dtype)).abs().max());val=float((values-torch.tensor(expected['final_audit_values'],dtype=values.dtype)).abs().max())
    if lp>1e-4 or val>2e-4 or not two:raise ValueError('Cold numerical/two-point acceptance failed')
    from ptcg_lab.ppo_accounting import checkpoint_decisions
    actual=checkpoint_decisions(restored)
    atomic_json(V2/'reports'/f'cold-{kind}-{repeat}.json',dict(passed=True,fresh_process=True,full_actor_optimizer_RNG_digest_exact=True,
        model_tensors=len(restored['model']),optimizer_states=len(restored['optimizer']['state']),RNG_keys=sorted(restored['rng']),
        CUDA_RNG_payloads=len(restored['rng']['cuda']),two_complete_points=True,logp_max_abs=lp,value_max_abs=val,
        engineering_lineage_unique=actual,scientific_decision_credit=0,native_journal_engine_acceptance=False))

def main():
    global _pilot_parent,_last_heavy_guard
    parser=argparse.ArgumentParser();parser.add_argument('--repeats',type=int,default=2);parser.add_argument('--case',choices=['baseline4','candidate4','candidate16']);parser.add_argument('--cold',choices=['baseline4','candidate4','candidate16']);parser.add_argument('--repeat',type=int,choices=[0,1],default=0);args=parser.parse_args()
    if args.repeats!=2:raise ValueError('Frozen local pilot has exactly two repeats')
    if args.case or args.cold:
        owner=read(V2/'reports/pilot-owner.json')
        if owner.get('phase')!='running' or owner['token']!=os.environ.get('PTCG_FO_PILOT_TOKEN') or owner['pid'] not in {p.pid for p in psutil.Process().parents()}:raise ValueError('Fixed worker requires its original finite controller')
        if psutil.Process(owner['pid']).create_time()!=owner['created']:raise ValueError('Pilot controller PID reused')
        _pilot_parent=owner;_last_heavy_guard=0.
    proc=psutil.Process();proc.cpu_affinity(proc.cpu_affinity()[-3:]);torch.set_num_threads(2);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True);torch.backends.mkldnn.deterministic=True;torch.autograd.set_multithreading_enabled(False)
    spec=read(V2/'reports/FIXTURE.json');guard()
    protocol=dict(schema=2,repeats=2,variants=['baseline4','candidate4','candidate16'],rotation=[['baseline4','candidate4','candidate16'],['candidate16','candidate4','baseline4']],
        fixture_sha256=full_hash(V2/'reports/FIXTURE.json')[0],ppo=spec['ppo'],save_boundaries=[15,31,47],
        refinement_sha256=full_hash(V2/'reports/FIXTURE_REFINEMENT.json')[0],
        CPU_reference_backend=dict(MKL_CBWR='COMPATIBLE',deterministic_algorithms=True,autograd_multithreading=False,precision='fp32'),
        object_publication='transactional_double_path_reservation',recovery_index_schema=3,immutable_descriptors_archived=True,
        total_CPU_affinity=proc.cpu_affinity(),torch_threads=2,archive_threads=1,own_memory_ceiling_GiB=8,minimum_available_RAM_GiB=8,
        administrative_training_limits_changed=False,engineering_scientific_credit=0,server_acceptance=False)
    path=V2/'reports/PIPELINE_PROTOCOL.json'
    if path.exists() and read(path)!=protocol:raise ValueError('Pipeline protocol changed')
    atomic_json(path,protocol)
    if args.cold:return cold_check(args.cold,args.repeat,spec)
    if args.case:
        parent=load_original(spec['parent']);tapes=[]
        for row in spec['trajectories']:
            guard();p=ROOT/row['archive_root']/row['archive_relative'];raw=gzip.open(p,'rb').read()
            if hashlib.sha256(raw).hexdigest()!=row['object_sha256']:raise ValueError('Fixture changed before replay')
            tapes.append((row,raw))
        return run_one(args.case,args.repeat,spec,parent,tapes)
    with exclusive(V2/'pilot.lock'):
        token=uuid.uuid4().hex;owner=dict(pid=os.getpid(),created=proc.create_time(),token=token,phase='running',at=time.time())
        atomic_json(V2/'reports/pilot-owner.json',owner);os.environ['PTCG_FO_PILOT_TOKEN']=token
        try:return run_sequence(protocol)
        finally:
            owner.update(phase='terminal',at=time.time());atomic_json(V2/'reports/pilot-owner.json',owner)

def run_sequence(protocol):
    from pilot_supervisor import run as run_child
    results=[]
    for repeat,order in enumerate(protocol['rotation']):
        for kind in order:
            path=V2/'reports'/f'pipeline-{kind}-{repeat}.json'
            if not path.exists():
                report=run_child([sys.executable,'-B',str(Path(__file__)),'--case',kind,'--repeat',str(repeat)],cwd=ROOT,
                    console=V2/'reports'/f'worker-{kind}-{repeat}.txt',receipt=V2/'reports'/f'worker-{kind}-{repeat}.json',
                    progress=V2/'reports'/f'live-{kind}-{repeat}.json',stop_file=V2/'STOP')
                if report['returncode']:raise RuntimeError('Fixed engineering worker failed; retain receipts and diagnose, no blind restart')
            result=read(path)
            if not (V2/'reports'/f'cold-{kind}-{repeat}.json').exists():
                report=run_child([sys.executable,'-B',str(Path(__file__)),'--cold',kind,'--repeat',str(repeat)],cwd=ROOT,
                    console=V2/'reports'/f'cold-worker-{kind}-{repeat}.txt',receipt=V2/'reports'/f'cold-worker-{kind}-{repeat}.json',
                    progress=V2/'reports'/f'cold-{kind}-{repeat}.json',stop_file=V2/'STOP')
                if report['returncode']:raise RuntimeError('Fresh cold acceptance failed')
            worker=read(V2/'reports'/f'worker-{kind}-{repeat}.json');cold=read(V2/'reports'/f'cold-worker-{kind}-{repeat}.json')
            result['whole_worker_and_cold_seconds']=worker['seconds']+cold['seconds'];atomic_json(path,result)
            results.append(result)
    digests={r['final_model_optimizer_digest'] for r in results};rngs={r['final_RNG_digest'] for r in results};starts={r['before_update_rng_digest'] for r in results}
    if len(digests)!=1 or len(rngs)!=1 or len(starts)!=1:raise ValueError('Variant model/optimizer/RNG parity failed')
    summary={}
    for kind in protocol['variants']:
        samples=[r for r in results if r['kind']==kind];walls=[r['whole_worker_and_cold_seconds'] for r in samples]
        summary[kind]=dict(n=len(samples),median_seconds=statistics.median(walls),minimum_seconds=min(walls),maximum_seconds=max(walls),samples_seconds=walls)
    for kind in protocol['variants']:summary[kind]['local_replay_speedup_vs_baseline']=summary['baseline4']['median_seconds']/summary[kind]['median_seconds']
    atomic_json(V2/'reports/PIPELINE_RESULT.json',dict(complete=True,summary=summary,full_state_optimizer_rng_exact_parity=True,
        native_server_end_to_end_speedup=None,scientific_decision_credit=0,local_replay_only=True))
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
