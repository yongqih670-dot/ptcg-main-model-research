"""Same frozen 48BO3/8203decisions, CPU engineering only, actual network ACKs."""
import argparse,contextlib,copy,hashlib,json,os,random,shutil,sys,tempfile,time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
os.environ['MKL_CBWR']='COMPATIBLE'
import numpy as np
import psutil,torch
from .fo_v2.durable import Capacity,Objects,atomic_json,read,safe,exclusive,HashEvidence
from .fo_v2.checkpoint import Checkpoints,split_legacy
from .fo_v2.archive import AsyncArchive
from .fo_v2.bundle import validate
from .fo_v2.io_budget import ReadEnvelope
from .fo_v2.transactional import TransactionalObjects as Objects
from .framework_v2_network import NetworkTransport
from .rl_core import optimizer_for,UNUSED,gae,ppo_step,rng_state,evaluate_decisions
from .archive_prefix import canonical_hash,compact_record,fixed_statistics
from .archive_state import initial_state,advance_state
from .training_checkpoint import initialize_recovery,publish_training_checkpoint,load_training_checkpoint,pending_references
from .bounded_io import WriteContext
from .ppo_accounting import update_decisions,ACCOUNTING

ROOT=OUTER_JOB=V2=TICKET=WORKSPEC=CASE_READER=INPUT_JOB=None
RETAINED_HDD1_BYTES=0
def guard():
    if time.time()>=float(os.environ['PTCG_JOB_DEADLINE_UNIX']):raise TimeoutError('Finite engineering payload ended')
    path=OUTER_JOB/'manual-training-control.json'
    if path.exists():
        c=read(path)
        if (c.get('run_id'),c.get('lease_epoch'))!=(TICKET['run_id'],TICKET['lease_epoch']):raise ValueError('Foreign stop')
        if c.get('command')=='stop':raise InterruptedError('User stopped engineering')
    if shutil.disk_usage(ROOT).free<20*2**30:raise OSError('Physical reserve')
def progress(stage,**extra):
    atomic_json(OUTER_JOB/'framework-v2-progress.json',dict(stage=stage,at_unix=time.time(),**extra))
def full_hash(path):
    return CASE_READER.sha256(path),Path(path).stat().st_size

def drain_with_ticket(outbox):
    # A fixed 600-second local transport drain is shorter than the measured
    # real network transfer. The existing immutable ticket remains the bound;
    # this does not extend it or exempt any archive work from accounting.
    guard()
    remaining=float(os.environ['PTCG_JOB_DEADLINE_UNIX'])-time.time()
    if remaining<=0:raise TimeoutError('Finite engineering payload ended')
    outbox.drain(maximum_wait=remaining)
def load_paced(path,reader):
    with reader.open(path) as stream:return torch.load(stream,map_location='cpu',weights_only=False)
def resolve(key):
    from .server_workspace import inside
    ref=next(r for r in WORKSPEC['references'] if r['key']==key);runtime=ref['runtime']
    path=inside(ROOT,runtime['path']) if runtime['kind']=='existing_server' else inside(ROOT,INPUT_JOB/'control'/runtime['path'])
    if path.stat().st_size!=ref['bytes']:raise ValueError('Fixed original input size differs')
    return path,ref
def read_reference(key):
    path,ref=resolve(key);parts=[];h=hashlib.sha256();count=0
    with CASE_READER.open(path) as stream:
        for block in iter(lambda:stream.read(2**20),b''):parts.append(block);h.update(block);count+=len(block)
    if (h.hexdigest(),count)!=(ref['sha256'],ref['bytes']):raise ValueError('Frozen original input changed')
    return b''.join(parts)
def prepare_public_catalog(root,job,reference,reader):
    from .server_workspace import inside
    source=inside(root,reference['source_path']);target=inside(root,job/'control/ptcg_lab/public_cg/metadata.json')
    if source.stat().st_size!=reference['bytes']:raise ValueError('Pinned public catalog size differs')
    if target.exists():
        if reader.sha256(target)!=reference['sha256']:raise ValueError('Existing public catalog differs')
        return
    target.parent.mkdir(parents=True,exist_ok=True);h=hashlib.sha256();count=0
    with reader.open(source) as stream,target.open('xb') as output:
        for block in iter(lambda:stream.read(2**20),b''):output.write(block);h.update(block);count+=len(block)
        output.flush();os.fsync(output.fileno())
    if (h.hexdigest(),count)!=(reference['sha256'],reference['bytes']):raise ValueError('Exact public catalog bytes differ')
def real_fixture():
    import io
    from .rl_core import RLFeatures
    sample=torch.load(io.BytesIO(read_reference('audit')),map_location='cpu',weights_only=False)
    bundle=ROOT/WORKSPEC['original_bundle_server_path'];features=RLFeatures(bundle)
    from ptcg.rl.model import PTCGTransformer,arch_from_state_dict
    actor=PTCGTransformer(**arch_from_state_dict(sample['model'],heads=8),critic='blind')
    actor.load_state_dict(sample['model'],strict=True);actor.eval()
    return actor,features,sample['fixture'],{'sha256':next(r['sha256'] for r in WORKSPEC['references'] if r['key']=='audit')}
def link_retained(source,destination):
    source=Path(source);destination=Path(destination)
    if not source.resolve().is_relative_to(OUTER_JOB) or not destination.resolve().is_relative_to(OUTER_JOB):raise ValueError('Retention link escaped own job')
    destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists():
        if full_hash(source)!=full_hash(destination):raise ValueError('Retention alias differs')
    else:os.link(source,destination)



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
    used=logical_bytes(ROOT)+RETAINED_HDD1_BYTES
    if used+forecast>80*2**30 or shutil.disk_usage(ROOT).free-forecast<20*2**30:raise OSError('Whole project/physical preparation admission failed')
    directory=Path(tempfile.mkdtemp(prefix=f'{kind}-{repeat}-',dir=work)).resolve()
    if directory.parent!=work.resolve():raise ValueError('Temporary root outside isolated workspace')
    archive=directory/'local-archive';job=directory/'job';job.mkdir(mode=0o700)
    project_id='fixed-replay-engineering';atomic_json(job/'.ptcg-owner.json',dict(project_id=project_id,uid=os.getuid() if hasattr(os,'getuid') else 0,root=str(job)))
    # Both paths start with identical existing immutable replay inputs. Preparation
    # is separately timed, and no bytes from original experiments are written.
    context=WriteContext(job,project_id,float(os.environ["PTCG_JOB_DEADLINE_UNIX"]),bytes_per_second=4*2**20,max_file_bytes=128*2**20)
    prepare=time.monotonic()
    rows=[]
    for row,data in source_tapes:
        path=job/row['summary']['trajectory_path'];path.parent.mkdir(exist_ok=True);context.atomic_write(path,lambda f,data=data:f.write(data),expected_bytes=len(data))
        s=job/'series'/f"{row['series_id']:06d}.json";s.parent.mkdir(exist_ok=True)
        # Preserve exact archived summary bytes, including its original SHA.
        raw=read_reference(row['summary_key']);context.atomic_write(s,lambda f,data=raw:f.write(data),expected_bytes=len(raw))
        rows.append(compact_record(json.loads(raw),full_hash(s)[0]))
    prepared_seconds=time.monotonic()-prepare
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
    context.atomic_write(job/'checkpoint.pt',lambda f:torch.save(value,f))
    prefix=dict(schema_version=1,checkpoint={**{k:value[k] for k in ('version','trained_decisions','next_series_id')},'sha256':full_hash(job/'checkpoint.pt')[0]},
                consumed=[],tail=[first],consumed_records_root=canonical_hash([]),consumed_fixed_statistics={},full_fixed_statistics=fixed_statistics([first]))
    atomic_json(job/'prefix.json',prefix);archive_spec=dict(prefix_path='prefix.json',prefix_sha256=full_hash(job/'prefix.json')[0],initial_checkpoint_sha256=full_hash(job/'checkpoint.pt')[0])
    state=initial_state(prefix,archive_spec['prefix_sha256']);value.update(archive_state=state,archive_origin_prefix_sha256=archive_spec['prefix_sha256'])
    rate=16*2**20 if kind=='candidate16' else 4*2**20
    # Fixed fixture completion is the endpoint. The legacy writer requires a
    # deadline argument; no aggregate administrative time budget is imposed.
    # Explicit stop and real resource guards are checked at operation boundaries.
    capacity=Capacity(job,8*2**30,free_reserve=20*2**30)
    reader=CASE_READER
    objects=Objects(job,capacity,stop=guard,rate=rate,reader=reader);cp=Checkpoints(objects,'job',1)
    transport=NetworkTransport(job,OUTER_JOB,TICKET['run_id'],TICKET['lease_epoch'],f'{kind}-{repeat}',reader,stop=guard)
    outbox=AsyncArchive(job/'v2-outbox.json','job',1,transport,validate,stop=guard,batch_objects=1 if kind=='baseline4' else 16)
    phases={};gaps=[];last_commit=time.monotonic();pending=[];all_records=[];logs=[];baseline_read_bytes=0
    def phase(name,fn):
        progress(name,kind=kind,repeat=repeat);atomic_json(V2/'reports'/f'live-{kind}-{repeat}.json',dict(stage=name,at=time.time()))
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
                guard();tape=phase('complete_BO3_replay_load',lambda row=row:load_paced(job/row['summary']['trajectory_path'],reader))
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
            phase('final_archive_drain',lambda:drain_with_ticket(outbox))
            acks={r['object']:r['ack'] for r in outbox.rows['rows'] if r['ack']}
            value['archive_state']=advance_state(value['archive_state'],prefix,archive_spec['prefix_sha256'],cursor,[],acks,'job',1)
            phase('retire_rotation_1',save);phase('retire_rotation_2',save);phase('final_archive_drain',lambda:drain_with_ticket(outbox))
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
                limitations=['Linux server fixed complete-BO3 replay; no native stepping/GPU/AMP.','Original controller receives full bytes and returns durable network ACKs.','Input preparation and cold restoration are separately timed and included in the worker+fresh metric.','Overlapping component/transport times cannot be summed.'])
            target=V2/'reports'/f'pipeline-{kind}-{repeat}.json';atomic_json(target,stats)
            # Preserve full final states and two candidate recovery points.
            artifacts=V2/'artifacts'/f'{kind}-{repeat}'/'job';artifacts.mkdir(parents=True,exist_ok=False)
            if kind=='baseline4':
                index=read(job/'checkpoint-commits/index.json')
                for point in index['commits']:
                    for ref in [point['checkpoint'],point['prefix'],*point['pending']]:
                        dest=artifacts/ref['path'];dest.parent.mkdir(parents=True,exist_ok=True)
                        if not dest.exists():link_retained(job/ref['path'],dest)
                (artifacts/'checkpoint-commits').mkdir(exist_ok=True);link_retained(job/'checkpoint-commits/index.json',artifacts/'checkpoint-commits/index.json')
            else:
                for point in cp.points:
                    for ref in cp._refs(point):
                        p=job/ref['path'];dest=artifacts/ref['path'];dest.parent.mkdir(parents=True,exist_ok=True)
                        if not dest.exists():link_retained(p,dest)
                link_retained(cp.path,artifacts/'recovery-v2.json')
            print(json.dumps({k:stats[k] for k in ('kind','repeat','wall_seconds','successful_first_epoch_decisions','engineering_decisions_per_second','maximum_reliable_commit_gap_seconds')}),flush=True)
            return stats
    finally:
        outbox.close();objects.close()
        # Only this explicitly verified temporary fixture namespace is removed.
        if directory.parent!=work.resolve() or not directory.name.startswith(f'{kind}-{repeat}-'):raise ValueError('Owned fixture path changed')
        # Retain the disposable engineering inputs and all recovery artifacts.

def cold_check(kind,repeat,spec):
    job=V2/'artifacts'/f'{kind}-{repeat}'/'job';expected=read(V2/'reports'/f'pipeline-{kind}-{repeat}.json')
    from .checkpoint_refs import read_index
    points=[]
    def check(value):
        if tensor_digest({'model':value['model'],'optimizer':value['optimizer']})!=expected['final_model_optimizer_digest']:raise ValueError('Cold model/optimizer differs')
        if tensor_digest(value['rng'])!=expected['final_RNG_digest']:raise ValueError('Cold full RNG differs')
    with contextlib.ExitStack() as stack:
        if kind=='baseline4':
            stack.enter_context(patch('ptcg_lab.tensor_io.environment_read_context',return_value=CASE_READER))
            for module in ('ptcg_lab.checkpoint_refs','ptcg_lab.training_checkpoint'):
                stack.enter_context(patch(module+'.sha256',side_effect=CASE_READER.sha256))
            restored=load_training_checkpoint(job,expected['archive_restore_context'],1)['saved'];check(restored)
            index=read_index(job,job.name,1)
            if len(index['commits'])!=2:raise ValueError('Two original recovery points absent')
            for point in index['commits']:
                value=load_paced(job/point['checkpoint']['path'],CASE_READER);check(value);points.append(point['generation'])
        else:
            objects=SimpleNamespace(root=job,evidence=HashEvidence(job,CASE_READER),reader=CASE_READER,stop=guard)
            cp=Checkpoints(objects,'job',1)
            if len(read(cp.path)['points'])!=2:raise ValueError('Two v2 recovery points absent')
            for which in (0,1):
                value,point=cp.restore(which);check(value);points.append(point['generation']);restored=value
    actor,features,decisions,_=real_fixture()
    for name,p in actor.named_parameters():
        if name.startswith(UNUSED):p.requires_grad_(False)
    actor.load_state_dict(restored['model'],strict=True);optimizer=optimizer_for(actor);optimizer.load_state_dict(restored['optimizer'])
    with torch.no_grad():logp,values,_=evaluate_decisions(actor,decisions,features.b.STOP)
    lp=float((logp-torch.tensor(expected['final_audit_logp'],dtype=logp.dtype)).abs().max())
    val=float((values-torch.tensor(expected['final_audit_values'],dtype=values.dtype)).abs().max())
    if lp>1e-4 or val>2e-4:raise ValueError('Frozen numerical gate failed')
    result=dict(passed=True,fresh_process=True,full_actor_optimizer_RNG_digest_exact=True,
        two_complete_points=True,retained_generations=points,model_tensors=len(restored['model']),
        optimizer_states=len(restored['optimizer']['state']),RNG_keys=sorted(restored['rng']),
        CUDA_RNG_payloads=len(restored['rng']['cuda']),logp_max_abs=lp,value_max_abs=val,
        scientific_decision_credit=0,native_journal_engine_acceptance=False)
    atomic_json(V2/'reports'/f'cold-{kind}-{repeat}.json',result);return result

def archive_prior_CPU(spec):
    source=spec.get('prior_CPU_recovery')
    if not source:return 0.
    from .server_workspace import inside
    root=inside(ROOT,'jobs/'+source['run_id']);storage=inside(ROOT,root/'framework-v2-storage')
    if read(root/'identity.json')!=source['identity']:raise ValueError('Prior CPU recovery invocation changed')
    from . import systemd_job
    boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(source['unit'])
    if not systemd_job.terminal(props) or props['ControlGroup'] or systemd_job.identity(props,boot)!=source['identity']:raise ValueError('Prior CPU recovery still active')
    began=time.monotonic();progress('archiving_prior_CPU_recovery')
    transport=NetworkTransport(storage,OUTER_JOB,TICKET['run_id'],TICKET['lease_epoch'],'cpu-recovery',CASE_READER,stop=guard,approved_readonly_source_root=storage)
    files=sorted((storage/'objects').glob('*.bin'))+[storage/'recovery-v2.json'];rows=[]
    for index,path in enumerate(files):
        digest,size=full_hash(path);rows.append(dict(run_id='cpu-recovery',lease_epoch=source['lease_epoch'],sequence=index,
            object=path.relative_to(storage).as_posix(),sha256=digest,bytes=size))
    acks=transport(rows,guard)
    atomic_json(OUTER_JOB/'framework-v2-prior-CPU-archive.json',dict(complete=True,source=source,
        source_files=[{k:r[k] for k in ['object','sha256','bytes']} for r in rows],
        complete_real_network_ACKs=len(acks),acks=acks,seconds=time.monotonic()-began,originals_deleted=0))
    return time.monotonic()-began

def main():
    global ROOT,OUTER_JOB,V2,TICKET,WORKSPEC,CASE_READER,INPUT_JOB,RETAINED_HDD1_BYTES
    started=time.monotonic();p=argparse.ArgumentParser();p.add_argument('--ticket',type=Path,required=True)
    p.add_argument('--case',choices=['baseline4','candidate4'],required=True);p.add_argument('--repeat',type=int,choices=[0,1],required=True);p.add_argument('--cold',action='store_true');a=p.parse_args()
    from .server_workspace import owned_root,inside,logical_bytes
    from .storage_profile import load
    from .staged_environment import kernel_snapshot
    TICKET=read(a.ticket);ROOT=owned_root(TICKET['project_root'],TICKET['project_id']);OUTER_JOB=inside(ROOT,TICKET['job_directory'])
    if str(ROOT)!='/srv/storage2/project_user/ptcg-hybrid-v3' or sys.platform!='linux':raise ValueError('Original Linux HDD2 scope required')
    if (os.environ.get('PTCG_JOB_RUN_ID'),os.environ.get('PTCG_JOB_LEASE_EPOCH'))!=(TICKET['run_id'],str(TICKET['lease_epoch'])):raise ValueError('Runner lease differs')
    manifest_path=OUTER_JOB/'training-manifest.raw.json';raw=manifest_path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=TICKET['manifest_sha256']:raise ValueError('Bound manifest changed')
    manifest=json.loads(raw);spec=manifest['framework_v2_acceptance']
    if (spec['kind'],spec['engineering_only'],spec['write_read_MiB_per_second'])!=('fixed_replay_comparison',True,4):raise ValueError('Finite replay role differs')
    if TICKET.get('framework_v2_approved') is not True or (a.case,a.repeat)!=(spec['case'],spec['repeat']):raise ValueError('Controller-approved case differs')
    quota,period=kernel_snapshot(TICKET)['cpu.max'].split()
    if quota=='max' or int(quota)/int(period)>3 or int(kernel_snapshot(TICKET)['memory.max'])>32*2**30:raise ValueError('CPU/memory authorization exceeded')
    if os.environ.get('CUDA_VISIBLE_DEVICES')!='' or torch.cuda.device_count()!=0:raise ValueError('GPU must remain hidden')
    profile=load(ROOT);RETAINED_HDD1_BYTES=sum(logical_bytes(owned_root(x,TICKET['project_id'])) for x in profile['retained_roots'])
    INPUT_JOB=OUTER_JOB
    if spec.get('input_source_job'):
        source=spec['input_source_job'];INPUT_JOB=inside(ROOT,'jobs/'+source['run_id'])
        if read(INPUT_JOB/'identity.json')!=source['identity'] or hashlib.sha256((INPUT_JOB/'training-manifest.raw.json').read_bytes()).hexdigest()!=source['manifest_sha256']:raise ValueError('Immutable staged input owner differs')
    path=inside(ROOT,INPUT_JOB/'control/framework-v2-inputs/fixture.json')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=spec['input_manifest_sha256']:raise ValueError('Exact fixed replay inputs changed')
    WORKSPEC=read(path)
    if (WORKSPEC['BO3'],WORKSPEC['rollout_decisions'])!=(48,8203):raise ValueError('Frozen same-workload endpoint differs')
    CASE_READER=ReadEnvelope(4*2**20,guard);V2=OUTER_JOB/'framework-v2-performance'
    prepare_public_catalog(ROOT,OUTER_JOB,spec['public_catalog_reference'],CASE_READER)
    for part in ['reports','artifacts','work']:(V2/part).mkdir(parents=True,exist_ok=True)
    atomic_json(V2/'reports/FIXTURE.json',WORKSPEC)
    league_path,_=resolve('league');atomic_json(V2/'reports/FIXTURE_REFINEMENT.json',dict(league_path=league_path.relative_to(ROOT).as_posix()))
    proc=psutil.Process();proc.cpu_affinity(proc.cpu_affinity()[-3:]);torch.set_num_threads(2);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True);torch.backends.mkldnn.deterministic=True;torch.autograd.set_multithreading_enabled(False)
    excluded=0.
    if not a.cold:
        excluded=archive_prior_CPU(spec)
        for ref in WORKSPEC['references']:
            if ref['key'].startswith('bundle-'):
                path,_=resolve(ref['key'])
                if CASE_READER.sha256(path)!=ref['sha256']:raise ValueError('Frozen model/encoder bundle changed')
        import io
        parent=torch.load(io.BytesIO(read_reference('parent')),map_location='cpu',weights_only=False)
        tapes=[(row,read_reference(row['tape_key'])) for row in WORKSPEC['trajectories']]
        result=run_one(a.case,a.repeat,WORKSPEC,parent,tapes)
        artifact=V2/'artifacts'/f'{a.case}-{a.repeat}'/'job'
        index=artifact/('checkpoint-commits/index.json' if a.case=='baseline4' else 'recovery-v2.json')
        digest,size=full_hash(index)
        transfer=NetworkTransport(artifact,OUTER_JOB,TICKET['run_id'],TICKET['lease_epoch'],f'{a.case}-{a.repeat}',CASE_READER,stop=guard)
        result['recovery_index_full_network_ACK']=transfer([dict(run_id='recovery-index',lease_epoch=1,
            sequence=0,object=index.relative_to(artifact).as_posix(),sha256=digest,bytes=size)],guard)[0]
    else:result=cold_check(a.case,a.repeat,WORKSPEC)
    result.update(server_payload_seconds=time.monotonic()-started,prior_CPU_archive_seconds_excluded_from_comparison=excluded,
        complete=True,engineering_only=True,scientific_decision_credit=0,case=a.case,repeat=a.repeat,
        actual_environment=dict(python=sys.version,torch=torch.__version__,numpy=np.__version__,device='cpu',threads=2),
        final_read_bytes=CASE_READER.total)
    suffix='cold' if a.cold else 'warm';atomic_json(OUTER_JOB/f'framework-v2-performance-{suffix}.json',result)
    progress('complete_'+suffix,kind=a.case,repeat=a.repeat)
if __name__=='__main__':main()

