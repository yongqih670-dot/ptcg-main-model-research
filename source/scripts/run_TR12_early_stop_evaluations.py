"""Finite, same-chat, serial frozen evaluation only. Never starts training."""
import argparse,os,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import psutil
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from scripts.TR12_acceptance_steps import validate_evaluation,ref

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--retry-unstarted',action='store_true');args=parser.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert not s.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists();validate_no_unreconciled_remote(ROOT,s)
    phase=s['forward_phases']['TR12'];assert phase['no_further_training'] and not phase['evaluation_run_ids']
    proof=phase['full_early_stop_recovery_acceptance'];assert sha256(ROOT/proof['path'])==proof['sha256'] and read_json(ROOT/proof['path'])['complete']
    path=ROOT/'research/autonomy/engineering/TR12-early-stop-evaluation-pipeline.json'
    plan={'at':utcnow(),'status':'starting','controller_thread_id':s['controller_thread_id'],
        'process':{'pid':os.getpid(),'created':psutil.Process().create_time()},'steps':[],'runs':{},
        'training_forbidden':True,'no_Goal_chat_subagent_or_heartbeat':True,'full_recovery_acceptance':proof}
    sources=[*ROOT.glob('ptcg_lab/*.py'),ROOT/'scripts/run_experiment.py',ROOT/'scripts/finalize_TR12_early_stop.py',
             ROOT/'research/autonomy/policy.json',*ROOT.glob('configs/TR12/early-stop-*ary.json'),
             ROOT/'configs/TR12/early-stop-smoke.json',ROOT/'configs/TR12/early-stop-development.json']
    frozen={p.relative_to(ROOT).as_posix():sha256(p) for p in sources};plan['frozen_sources']=frozen
    if path.exists():
        assert args.retry_unstarted
        previous=read_json(path)
        assert previous['status']=='needs_reconciliation' and not previous['runs'] and len(previous['steps'])==1
        assert previous['steps'][0]['role']=='smoke' and previous['steps'][0]['exit_code']==1
        assert not s['research_stage']['engineering_tasks']['TR12_EARLY_STOP_SMOKE']['run_ids']
        assert previous['frozen_sources']==frozen
        err=(ROOT/'output/TR12-early-stop-smoke-runner.log').read_bytes()
        assert b'PermissionError' in err and b'artifact_gib' in err and b'tools' in err
        for identity in [previous['process'],previous['steps'][0]['process']]:
            try:assert abs(psutil.Process(identity['pid']).create_time()-identity['created'])>.02
            except psutil.NoSuchProcess:pass
        backup=path.with_name('TR12-early-stop-evaluation-pipeline.before-permission-retry.json');assert not backup.exists()
        backup.write_bytes(path.read_bytes())
        runner_backup=ROOT/'output/TR12-early-stop-smoke-runner.before-permission-retry.log';assert not runner_backup.exists()
        runner_backup.write_bytes(err)
        charge=previous['steps'][0]['wall_seconds'];s['budget_used']['cpu_job_wall_hours']+=charge/3600
        s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_EVAL_PREINITIALIZATION_PERMISSION_FAILURE',
            'budget_hypothesis_id':'TR12','CPU_seconds':charge,'no_run_or_samples_created':True,'evidence':ref(backup)})
        atomic_json(sp,s)
        plan['steps']=previous['steps'];plan['preinitialization_retry']={'at':utcnow(),'previous':ref(backup),
            'reason':'Sandbox denied read-only historical tools/bin capacity scan before any run. Re-execute with normal owner permissions; frozen inputs unchanged.',
            'original_failure_seconds_charged':charge,'no_raw_or_attempt_reset':True}
    else:assert not args.retry_unstarted
    def save(status):plan.update(at=utcnow(),status=status);atomic_json(path,plan)
    def idle():
        current=read_json(sp);assert not current.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
        validate_no_unreconciled_remote(ROOT,current)
        if any(sha256(ROOT/p)!=h for p,h in frozen.items()):raise RuntimeError('Frozen evaluation sources changed; no automatic retry')
        return current
    save('starting')
    try:
        for role,seconds,count,stage,seed in [('smoke',1800,50,'TR12_engineering_smoke',2026302800),
             ('primary',21600,3200,'TR12_primary_fixed_opponent',2026102800),
             ('development',21600,2400,'TR12_secondary_development',2026202800)]:
            before=idle();cfg=f'configs/TR12/early-stop-{role}.json'
            command=[sys.executable,'-B','scripts/run_experiment.py','--config',cfg,'--label',f'tr12-early-stop-{role}','--wall-seconds',str(seconds)]
            if role!='smoke':command.append('--research')
            entry={'at':utcnow(),'role':role,'command':command};plan['steps'].append(entry);save('executing_'+role)
            began=time.monotonic()
            with (ROOT/f'output/TR12-early-stop-{role}-runner.log').open('wb') as log:
                child=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
                entry['process']={'pid':child.pid,'created':psutil.Process(child.pid).create_time()};save('executing_'+role)
                code=child.wait(timeout=seconds+300)
            entry.update(exit_code=code,wall_seconds=time.monotonic()-began);save('between_jobs')
            after=idle();rid=after['last_run_id'];assert rid!=before.get('last_run_id')
            run=ROOT/'runs'/rid;attempts=read_json(run/'attempts.json')
            if code or attempts[-1]['status']!='completed':raise RuntimeError('Fixed evaluation incomplete; preserve all samples and original limits, no automatic retries')
            validate_evaluation(run,stage,count,seed);plan['runs'][role]=rid;save('verified_'+role)
        args=[sys.executable,'-B','scripts/finalize_TR12_early_stop.py']
        for key,rid in plan['runs'].items():args+=['--'+key,rid]
        with (ROOT/'output/TR12-early-stop-final-analysis.log').open('wb') as log:
            result=subprocess.run(args,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=1800)
        if result.returncode:raise RuntimeError('Final statistical analysis failed; completed samples retained')
        plan['report']=ref(ROOT/'research/autonomy/TR12-result.json');save('complete')
    except BaseException as error:
        plan['failure']={'type':type(error).__name__,'message':str(error)};save('needs_reconciliation');raise
    print({'complete':True,'report':plan['report'],'runs':plan['runs']})
if __name__=='__main__':main()
