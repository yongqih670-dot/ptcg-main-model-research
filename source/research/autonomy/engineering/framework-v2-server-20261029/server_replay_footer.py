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
