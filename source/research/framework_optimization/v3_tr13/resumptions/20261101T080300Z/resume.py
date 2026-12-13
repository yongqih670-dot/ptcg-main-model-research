"""Finite continuation of three frozen cases; requires an explicit activation receipt."""
import argparse,hashlib,json,os,secrets,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent;V3=HERE.parents[1];ROOT=V3.parents[2]
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(2**20),b''):h.update(block)
    return h.hexdigest()
def write(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.partial')
    with tmp.open('w',encoding='utf-8',newline='\n') as stream:json.dump(x,stream,ensure_ascii=False,indent=2);stream.flush();os.fsync(stream.fileno())
    os.replace(tmp,p)
def activated():
    if not (HERE/'RESUME_ACTIVATION.json').exists():raise PermissionError('Capacity choice is pending; no job may launch')
    a=read(HERE/'RESUME_ACTIVATION.json')
    if a['status']!='authorized' or a['science_credit']!=0 or a['approved_project_hard_bytes'] not in (120*2**30,200*2**30):raise ValueError('Explicit bounded resume activation required')
    if a['runner_sha256']!=sha(Path(__file__)):raise ValueError('Continuation code differs from signed activation')
    os.environ.update(V3_RESUME_ORIGINAL_ROOT=str(V3),V3_RESUME_BUDGET_DEADLINE=str(a['active_budget_deadline']),V3_RESUME_PROJECT_HARD_BYTES=str(a['approved_project_hard_bytes']))
    sys.path[:0]=[str(V3/'baseline'),str(HERE/'harness')]
    return a
def frozen_check(a):
    protocol=read(V3/'reports/PERFORMANCE_PROTOCOL.json')
    if sha(V3/'reports/PERFORMANCE_PROTOCOL.json')!=a['frozen_protocol_sha256']:raise ValueError('Frozen protocol changed')
    for name,digest in protocol['benchmarks'].items():
        if sha(V3/name)!=digest:raise ValueError('Original frozen harness changed: '+name)
    for name,row in read(HERE/'DERIVATIVE_HARNESS.json')['changes'].items():
        if sha(HERE/'harness'/Path(name).name)!=row['derived_sha256']:raise ValueError('Derived harness changed: '+name)
    for name,digest in read(V3/'reports/framework-v3-manifest.json')['runtime_sources'].items():
        if sha(V3/'candidate'/name)!=digest:raise ValueError('Frozen candidate changed: '+name)
    for name,row in protocol['baseline_runtime_sources'].items():
        if sha(V3/'baseline'/name)!=row['sha256']:raise ValueError('Frozen baseline changed: '+name)
    for name,digest in protocol['external_actor_assets'].items():
        if sha(ROOT/name)!=digest:raise ValueError('Frozen external actor input changed: '+name)
    for name,key in [('INPUTS.json','inputs_sha256'),('framework-v3-manifest.json','candidate_manifest_sha256'),('QUALIFICATION.json','correctness_sha256')]:
        if sha(V3/'reports'/name)!=protocol[key]:raise ValueError('Frozen input or qualification changed: '+name)
    return protocol
def child(mode,label,variant):
    a=activated();frozen_check(a)
    if mode in ('perf','replay-cold'):
        sys.argv=[str(HERE/'harness/worker.py'),mode,label,'--variant',variant]
        import worker
        return worker.main()
    import common,psutil
    psutil.Process().cpu_affinity(psutil.Process().cpu_affinity()[-3:]);common.admitted_worker()
    if mode=='interruption-proof':
        # Verify both saved producer tails and unchanged parent model/optimizer.
        # No replay, queue repair, optimizer call, checkpoint save or cleanup.
        sys.path.insert(0,str(V3/variant))
        import torch
        torch.set_num_threads(2)
        from ptcg_lab.framework_v2_training import semantic_digest
        job=common.job_path(label);common.setup_environment(job)
        backend,_=common.native_backend(job,variant)
        try:
            parent=common.legacy_parent(read(V3/'reports/INPUTS.json'))
            tails=read(job/'expected-tails.json');points=[]
            for which in (0,1):
                value,point=backend.restore(which);payload=dict(value)
                expected_hash=payload.pop('state_semantic_sha256')
                if semantic_digest(payload)!=expected_hash:raise ValueError('Saved producer semantic state differs')
                if value['version']!=11 or value['trained_decisions']!=79641 or value['model_state_revision']!=0 or value['partial_ppo'] is not None:raise ValueError('Positive or unknown update: must not restart from parent')
                ref=tails[str(point['generation'])]
                if common.sha(job/ref['path'])!=ref['sha256']:raise ValueError('Saved producer tail changed')
                tail=torch.load(job/ref['path'],map_location='cpu',weights_only=False)
                counts=common.strict_state(tail,{k:v for k,v in value.items() if k not in ('model','optimizer')})
                common.strict_state({k:parent[k] for k in ('model','optimizer')},{k:value[k] for k in ('model','optimizer')})
                points.append(dict(generation=point['generation'],cursor=value['next_series_id'],producer_semantic_hash_verified=True,producer_tail_exact=True,parent_model_optimizer_exact=True,counts=counts))
            if sorted(p['generation'] for p in points)!=[6,7] or max(p['cursor'] for p in points)!=520:raise ValueError('Unexpected interrupted recovery graph')
            # execute() cannot enter optimize() before ingest() completes its
            # additional mandatory save. No generation8/tail8 was published.
            if '8' in tails:raise ValueError('Post-ingest state requires a separate update audit')
            write(HERE/'jobs'/f'{label}-interruption-proof-result.json',dict(passed=True,points=points,optimizer_updates=0,science_credit=0,performance_result_valid=False,disposition='External shutdown invalidates incomplete performance attempt; retain it intact and repeat same frozen case from unchanged parent only'))
        finally:backend.close()
    elif mode=='retention':
        import compact
        result=compact.compact(label);write(HERE/'jobs'/f'{label}-retention-result.json',result)
    elif mode=='resume-integrity':
        import torch
        torch.set_num_threads(2)
        warm=read(V3/'reports'/f'{label}-final.json');old=read(V3/'reports'/f'{label}-replay-cold.json');job=common.job_path(label)
        if common.sha(job/'expected.pt')!=warm['expected_sha256'] or common.sha(job/'next-step.pt')!=warm['next_step_sha256']:raise ValueError('Saved producer expectations changed during closed intermission')
        result=common.cold_points(job,variant)
        if result['points']!=old['points']:raise ValueError('Current full recovery differs from completed original cold proof')
        result.update(one_time_resume_preparation=True,excluded_from_primary_protocol_window=True,reason='Independent post-intermission integrity check; no new BO3/PPO or completed case repetition')
        write(HERE/'jobs'/f'{label}-resume-integrity-result.json',result)
    else:raise ValueError('Unsupported finite child')
def controller():
    import msvcrt,psutil
    a=activated();protocol=frozen_check(a)
    import common
    from supervisor import run
    lock=(V3/'controller.lock').open('a+b');lock.seek(0);lock.write(b'0');lock.flush();lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    me=psutil.Process();me.cpu_affinity(me.cpu_affinity()[-3:]);token=secrets.token_hex(24)
    owner=dict(phase='running',pid=os.getpid(),created=me.create_time(),token=token,stage='frozen_performance_continuation',started=time.time(),resume_receipt=str(HERE/'RESUME_ACTIVATION.json'))
    os.environ['V3_TOKEN']=token;write(V3/'reports/owner.json',owner)
    ledger=read(V3/'reports/JOB_LEDGER.json');rows=ledger['rows'];prefix=list(rows);completed=False;failed=None
    def charged():return a['previous_closed_CPU_seconds']+a['preflight_CPU_seconds']+time.time()-a['active_window_started_at']
    def update_costs():
        total=charged();write(HERE/'RESUME_COSTS.json',dict(at=time.time(),previous_closed_CPU_seconds=a['previous_closed_CPU_seconds'],preflight_CPU_seconds=a['preflight_CPU_seconds'],new_active_window_seconds=time.time()-a['active_window_started_at'],cumulative_CPU_seconds=total,cap_seconds=43200,cap_satisfied=total<=43200,GPU_seconds=0,closed_intermission_charged=False,wait_deduction_seconds=0))
    def reserve(limit):
        common.guard()
        if charged()+limit>43200:raise RuntimeError('Original cumulative12h reservation cannot fit this finite endpoint')
    def finite(mode,label,variant,limit):
        reserve(limit);frozen_check(a)
        os.environ['V3_DEADLINE']=str(min(time.time()+limit-35,a['active_budget_deadline']))
        canonical=mode in ('perf','replay-cold')
        receipt=(V3/'reports' if canonical else HERE/'jobs')/f'{label}-{mode}-process.json'
        if receipt.exists():raise ValueError('Existing result cannot be overwritten: '+str(receipt))
        console=receipt.with_name(receipt.name.replace('-process.json','-console.txt'));job=common.job_path(label)
        write(V3/'reports/CONTINUATION.json',dict(at=time.time(),phase='frozen_performance_continuation',active_local_controller=dict(pid=owner['pid'],created=owner['created']),active_finite_job_receipt=str(receipt.relative_to(V3)),science_credit=0,active_scientific_job=None))
        context=dict(scientific_credit=0,stage=mode,variant=variant,original_worker_sha256=sha(V3/'benchmarks/worker.py'),original_replay_sha256=sha(V3/'benchmarks/replay.py'),continuation_sha256=sha(Path(__file__)),capacity_bytes=a['approved_project_hard_bytes'],protocol_sha256=a['frozen_protocol_sha256'])
        result=run([sys.executable,'-B',str(Path(__file__)),'--child',mode,label,variant],cwd=str(ROOT),console=console,receipt=receipt,progress=job/'progress.json',stop_file=V3/'STOP',context=context,maximum_seconds=limit)
        rows.append(dict(path=str(receipt.relative_to(V3)),CPU_job_seconds=result['seconds'],returncode=result['returncode'],GPU_seconds=0,one_time_preparation=mode=='resume-integrity'))
        if rows[:len(prefix)]!=prefix:raise ValueError('Historical fee rows changed')
        write(V3/'reports/JOB_LEDGER.json',dict(rows=rows,CPU_job_seconds=sum(r['CPU_job_seconds'] for r in rows),cap_seconds=43200,historical_ledgers_modified=False));update_costs()
        if result['returncode']!=0:raise RuntimeError('Finite continuation child failed; original evidence retained, no blind retry')
        return result
    def cadence(label):
        events=[json.loads(s) for s in (common.job_path(label)/'framework-v2-cadence.jsonl').read_text(encoding='utf-8').splitlines()]
        count=len(protocol['ingest_checkpoint_BO3'])+4
        if len(events)!=count or any(e.get('within_maximum_gap') is False for e in events):raise ValueError('Original800s cadence acceptance failed')
        write(V3/'reports'/f'{label}-cadence.json',dict(passed=True,events=events,maximum_seconds=800,expected_commits=count))
    def memory_admission(minimum,limit,phase):
        # Original first-case peak plus unchanged8GiB system reserve and256MiB
        # start margin. No minibatch, thread or memory-limit relaxation.
        stable=None;began=time.monotonic()
        while True:
            try:reserve(limit)
            except MemoryError:
                # No child exists during admission. Keep a lightweight watcher
                # while host RAM is low; all guards run again before Popen.
                if me.memory_info().rss>8*2**30:raise
            available=psutil.virtual_memory().available
            if available>=minimum:
                stable=stable or time.monotonic()
                if time.monotonic()-stable>=30:return
            else:stable=None
            resource=dict(at=time.time(),available_RAM_bytes=available,required_RAM_bytes=minimum,elapsed=time.monotonic()-began,status='waiting_for_original_reserve_plus_observed_peak',target_phase=phase,identity=dict(pid=owner['pid'],created=owner['created']),no_wait_exemption_claimed=True)
            write(HERE/'RESOURCE_ADMISSION.json',resource)
            write(V3/'reports/CONTINUATION.json',dict(at=time.time(),phase='resource_admission',active_local_controller=dict(pid=owner['pid'],created=owner['created']),active_finite_job_receipt=None,active_scientific_job=None,science_credit=0,resource_admission=resource))
            if time.monotonic()-began>=1800:raise MemoryError('Finite1800s memory admission wait exhausted; no performance case started')
            update_costs();time.sleep(5)
    try:
        reserve(900)
        first=protocol['order'][0]
        retained=read(V3/'retained'/f"{first['label']}.json")
        if not all(retained[k] for k in ('full_archive_verified','two_recovery_points_cold_verified','released_new_temporary_bytes')):raise ValueError('Completed first case retention cannot be reused')
        interrupted=protocol['order'][1]['label']
        memory_admission(a['prior_cold_peak_RSS_bytes']+8*2**30+256*2**20,900,'interrupted_case_zero_update_proof')
        finite('interruption-proof',interrupted,'candidate',900)
        proof=read(HERE/'jobs'/f'{interrupted}-interruption-proof-result.json')
        if not proof['passed'] or proof['optimizer_updates']!=0:raise ValueError('Incomplete case cannot be repeated')
        # Preserve the entire interrupted attempt and exact original receipts.
        # Every resolved source/destination is checked inside this V3 root.
        source=(V3/'work'/interrupted).resolve();dest=(HERE/'interrupted'/interrupted).resolve()
        if not source.is_relative_to(V3.resolve()) or not dest.is_relative_to(HERE.resolve()) or dest.exists():raise ValueError('Invalid owned preservation move')
        source.rename(dest)
        old_receipt=None
        for suffix in ('perf-process.json','perf-console.txt'):
            source=(V3/'reports'/f'{interrupted}-{suffix}').resolve();dest=(HERE/'interrupted'/source.name).resolve()
            if not source.is_relative_to(V3.resolve()) or not dest.is_relative_to(HERE.resolve()) or dest.exists():raise ValueError('Invalid receipt preservation move')
            source.rename(dest)
            if suffix=='perf-process.json':old_receipt=dest
        closure=read(HERE/'INTERRUPTION_CLOSURE.json')
        rows.append(dict(path=str(old_receipt.relative_to(V3)),CPU_job_seconds=closure['interrupted_worker_seconds_upper_bound'],returncode=None,GPU_seconds=0,exitcode_source=None,terminal_evidence='Verified host shutdown and new boot, no Popen.wait receipt exists',performance_sample_valid=False,closure=str((HERE/'INTERRUPTION_CLOSURE.json').relative_to(V3))))
        write(V3/'reports/JOB_LEDGER.json',dict(rows=rows,CPU_job_seconds=sum(r['CPU_job_seconds'] for r in rows),cap_seconds=43200,historical_ledgers_modified=False))
        write(HERE/'INTERRUPTED_ATTEMPT_PRESERVED.json',dict(at=time.time(),zero_update_proof=True,original_case_preserved_in=str((HERE/'interrupted'/interrupted).relative_to(V3)),original_process_receipt_preserved_in=str(old_receipt.relative_to(V3)),same_frozen_case_repeated_without_completed_sample_selection=True,old_deadline_unchanged=True))
        for case in protocol['order'][1:]:
            label=case['label'];variant=case['variant'];memory_admission(a['prior_warm_peak_RSS_bytes']+8*2**30+256*2**20,protocol['warm_job_maximum_seconds'],'warm_'+label)
            finite('perf',label,variant,protocol['warm_job_maximum_seconds'])
            finite('replay-cold',label,variant,1800);cadence(label)
            finite('retention',label,variant,1800)
        completed=True
    except BaseException as error:
        failed=repr(error);raise
    finally:
        update_costs();owner.update(phase='terminal',finished=time.time());write(V3/'reports/owner.json',owner)
        write(HERE/'TERMINAL.json',dict(at=time.time(),completed=completed,error=failed,science_credit=0,active_local_job=None))
        write(V3/'reports/CONTINUATION.json',dict(at=time.time(),phase='frozen_performance_continuation_completed' if completed else 'frozen_performance_continuation_stopped_with_evidence',active_local_controller=None,active_local_job=None,active_scientific_job=None,science_credit=0,resumption=str(HERE.relative_to(V3))))
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1);lock.close()
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser();parser.add_argument('--child',nargs=3);args=parser.parse_args()
    if args.child:child(*args.child)
    else:controller()
