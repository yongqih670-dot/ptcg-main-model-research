"""Resumable finite six-case acceptance. Never infer success from a result file."""
import ast,hashlib,json,platform,sys,time
from pathlib import Path
from fo_v2.durable import atomic_json,full_hash,read

def digest(p):return full_hash(p)[0]
def terminal(p):
    if not p.exists():return False
    v=read(p)
    return v.get('returncode')==0 and not v.get('monitor_error') and not v.get('no_progress_stop') and v.get('status','terminal')=='terminal'

def verify_dispatch_only_change(before,current,expected_before_sha256):
    if digest(before)!=expected_before_sha256:raise ValueError('Original frozen workload source changed')
    def body(p):
        tree=ast.parse(p.read_text(encoding='utf-8-sig'))
        return ast.dump(ast.Module(body=[n for n in tree.body if not (isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name=='run_sequence')],type_ignores=[]),include_attributes=False)
    if body(before)!=body(current):raise ValueError('Workload/main/reference configuration changed outside finite dispatch')
    return hashlib.sha256(body(before).encode()).hexdigest()

def measurement_identity(v2):
    frozen=read(v2/'reports/MEASUREMENT_SOURCE_v3.json')
    for name,expected in frozen['source_sha256'].items():
        if name.startswith('source/') and digest(v2/name)!=expected:raise ValueError('Measured runtime drift: '+name)
    # The numerical workload is byte-for-byte equivalent at AST level. Only
    # main-controller dispatch below it changes; retain both complete files.
    before=v2/'repairs/SUPERVISOR_EXIT_RACE_01/benchmarks/pipeline.py'
    verify_dispatch_only_change(before,v2/'benchmarks/pipeline.py',frozen['source_sha256']['benchmarks/pipeline.py'])
    def compute(p):
        tree=ast.parse(p.read_text(encoding='utf-8-sig'))
        return ast.dump(ast.Module(body=[n for n in tree.body if not (isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in ('main','run_sequence')) and not (isinstance(n,ast.If) and isinstance(n.test,ast.Compare))],type_ignores=[]),include_attributes=False)
    if compute(before)!=compute(v2/'benchmarks/pipeline.py'):raise ValueError('Measurement workload changed')
    manifest=read(v2/'baseline/manifest.json');root=v2.parents[2]
    for group in ('baseline','prior_candidate','protected'):
        for name,ref in manifest[group].items():
            if digest(root/name)!=(ref['sha256'] if isinstance(ref,dict) else ref):raise ValueError('Protected source drift: '+name)
    import numpy,torch
    value=dict(frozen_runtime=frozen['source_sha256'],workload_AST_sha256=hashlib.sha256(compute(before).encode()).hexdigest(),
        fixture_sha256=digest(v2/'reports/FIXTURE.json'),refinement_sha256=digest(v2/'reports/FIXTURE_REFINEMENT.json'),
        protocol_sha256=digest(v2/'reports/PIPELINE_PROTOCOL.json'),baseline_sha256=digest(v2/'baseline/manifest.json'),
        environment=dict(python=sys.version,executable=sys.executable,platform=platform.platform(),torch=torch.__version__,numpy=numpy.__version__),
        environment_history='Versions captured at resumed acceptance; original protocol and runtime hashes verified; no package changes performed by this task')
    return value

def verify_result(result,cold):
    if result.get('successful_first_epoch_decisions')!=8203 or result.get('complete_BO3')!=48 or not result.get('full_state_exact_restore') or result.get('scientific_decision_credit')!=0:raise ValueError('Incomplete fixed workload')
    if not all(cold.get(k) is True for k in ('passed','fresh_process','full_actor_optimizer_RNG_digest_exact','two_complete_points')):raise ValueError('Incomplete cold verification')
    if cold['logp_max_abs']>1e-4 or cold['value_max_abs']>2e-4:raise ValueError('Cold numerical gate failed')

def mitigated_retry(v2,kind,repeat,receipt,identity_hash):
    """Only an explicit, fresh, bound zero-step resource diagnosis permits retry."""
    path=v2/'reports/mitigations'/f'{kind}-{repeat}.json'
    if not path.exists():return False
    m=read(path)
    if m.get('measurement_identity_sha256')!=identity_hash or m.get('prior_receipt_sha256')!=digest(receipt) or m.get('kind')!='zero_update_system_RAM_guard' or m.get('optimizer_steps')!=0:raise ValueError('Mitigation does not bind exact failed zero-step attempt')
    if m.get('status')!='resource_restored' or time.time()-m['at']>300:raise ValueError('Resource mitigation stale or incomplete')
    observations=v2/m['observations_path']
    if not observations.resolve().is_relative_to((v2/'reports').resolve()) or digest(observations)!=m['observations_sha256']:raise ValueError('Resource observations changed')
    rows=read(observations)['samples']
    if len(rows)<6 or rows[-1]['at']-rows[0]['at']<50 or min(r['available_GiB'] for r in rows)<11:raise ValueError('RAM not observed stable with original worker headroom')
    trace=v2/m['failure_trace_path']
    if not trace.resolve().is_relative_to((v2/'reports').resolve()) or digest(trace)!=m['failure_trace_sha256'] or "MemoryError: System RAM reserve" not in trace.read_text(encoding='utf-8'):raise ValueError('RAM guard failure proof changed')
    import psutil
    if psutil.virtual_memory().available<11*2**30:raise MemoryError('RAM mitigation no longer holds')
    return True

def run_sequence(api,protocol):
    from pilot_supervisor import run as child
    v2=api.V2;root=api.ROOT;reports=v2/'reports';identity=measurement_identity(v2)
    identity_hash=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest();results=[];seals=reports/'accepted-cases';seals.mkdir(exist_ok=True)
    atomic_json(reports/'RESUME_IDENTITY.json',identity)
    def state(**kw):atomic_json(reports/'CONTINUATION.json',dict(at=time.time(),scope='framework_efficiency_v2_independent_engineering',TR12_resume=False,**kw))
    def launch(mode,kind,repeat):
        label=('worker' if mode=='case' else 'cold-worker')+f'-{kind}-{repeat}'
        n=1
        while (reports/f'{label}-attempt{n}.json').exists():n+=1
        receipt=reports/f'{label}-attempt{n}.json';console=reports/f'{label}-attempt{n}.txt'
        row=child([sys.executable,'-B',str(v2/'benchmarks/pipeline.py'),'--'+mode,kind,'--repeat',str(repeat)],cwd=root,console=console,receipt=receipt,
            progress=reports/(f'live-{kind}-{repeat}.json' if mode=='case' else f'cold-{kind}-{repeat}.json'),stop_file=v2/'STOP',context={'measurement_identity_sha256':identity_hash})
        if not terminal(receipt):raise RuntimeError('Actual child failure; retained receipt: '+str(receipt))
        return receipt
    try:
        for repeat,order in enumerate(protocol['rotation']):
            for kind in order:
                state(status='running',case=kind,repeat=repeat,identity_sha256=identity_hash)
                path=reports/f'pipeline-{kind}-{repeat}.json';coldpath=reports/f'cold-{kind}-{repeat}.json';seal=seals/f'{kind}-{repeat}.json'
                if seal.exists():
                    saved=read(seal)
                    if saved['measurement_identity_sha256']!=identity_hash:raise ValueError('Case identity changed')
                    for name,sha in saved['evidence'].items():
                        if digest(v2/name)!=sha:raise ValueError('Accepted evidence changed: '+name)
                else:
                    def receipt_for(prefix):
                        legacy=reports/f'{prefix}-{kind}-{repeat}.json'
                        attempts=list(reports.glob(f'{prefix}-{kind}-{repeat}-attempt*.json'))
                        if attempts:
                            latest=max(attempts,key=lambda p:int(p.stem.rsplit('attempt',1)[1]))
                            if read(latest).get('context',{}).get('measurement_identity_sha256')!=identity_hash:raise ValueError('Attempt identity mismatch')
                            return latest
                        if legacy.exists():
                            refs=read(v2/'repairs/SUPERVISOR_EXIT_RACE_01/before.json')['files'];name=str(legacy.relative_to(v2)).replace('\\','/')
                            if name not in refs or digest(legacy)!=refs[name]['sha256']:raise ValueError('Legacy terminal evidence changed')
                        return legacy
                    worker=receipt_for('worker');coldworker=receipt_for('cold-worker')
                    if path.exists():
                        if not terminal(worker):raise ValueError('Result lacks proven worker exit; manual recovery required')
                    else:
                        if worker.exists() and not mitigated_retry(v2,kind,repeat,worker,identity_hash):raise ValueError('Unreconciled previous worker; no blind rerun')
                        worker=launch('case',kind,repeat)
                    # The fourth cold result has no wait receipt. Its original
                    # outcome stays unknown; run only cold verification again.
                    if not (coldpath.exists() and terminal(coldworker)):
                        coldworker=launch('cold',kind,repeat)
                    r=read(path);c=read(coldpath);verify_result(r,c)
                    if r['fixture_sha256']!=identity['fixture_sha256']:raise ValueError('Case fixture mismatch')
                    artifacts=v2/'artifacts'/f'{kind}-{repeat}'/'job'
                    evidence=[path,coldpath,worker,coldworker,*[p for p in artifacts.rglob('*') if p.is_file()]]
                    if len(evidence)<=4:raise ValueError('Missing retained recovery files')
                    atomic_json(seal,dict(measurement_identity_sha256=identity_hash,evidence={str(p.relative_to(v2)).replace('\\','/'):digest(p) for p in evidence},
                        worker_receipt=str(worker.relative_to(v2)),cold_receipt=str(coldworker.relative_to(v2)),
                        whole_worker_and_cold_seconds=read(worker)['seconds']+read(coldworker)['seconds'],original_unknown_cold_exit_retained=(kind=='candidate16' and repeat==1),at=time.time()))
                r=read(path);verify_result(r,read(coldpath));r['whole_worker_and_cold_seconds']=read(seal)['whole_worker_and_cold_seconds'];results.append(r)
                if len({x['final_model_optimizer_digest'] for x in results})!=1 or len({x['final_RNG_digest'] for x in results})!=1 or len({x['before_update_rng_digest'] for x in results})!=1:raise ValueError('Strict cross-case parity failed')
        import statistics
        summary={}
        for kind in protocol['variants']:
            samples=[r['whole_worker_and_cold_seconds'] for r in results if r['kind']==kind]
            summary[kind]=dict(n=len(samples),median_seconds=statistics.median(samples),minimum_seconds=min(samples),maximum_seconds=max(samples),samples_seconds=samples)
        for kind in summary:summary[kind]['local_replay_speedup_vs_baseline']=summary['baseline4']['median_seconds']/summary[kind]['median_seconds']
        atomic_json(reports/'PIPELINE_RESULT.json',dict(complete=True,summary=summary,cases=results,full_state_optimizer_rng_exact_parity=True,
            native_server_end_to_end_speedup=None,scientific_decision_credit=0,local_replay_only=True,measurement_identity_sha256=identity_hash))
        state(status='local_acceptance_complete',server_acceptance='not_registered_not_started');print(json.dumps(summary,indent=2))
    except BaseException as error:
        state(status='terminal_failure',error=repr(error),next='preserve and diagnose, no automatic failed-case retry');raise
