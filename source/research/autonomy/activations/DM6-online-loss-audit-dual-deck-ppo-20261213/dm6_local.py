"""Finite local CPU accounting for DM6, including failed attempts."""
from dm6_base import *
from datetime import datetime,timezone
import uuid
def controlled(label,kind,seconds,space,fn):
    with exclusive(LOCK):
        s=idle();h=phase(s);validate_no_unreconciled_remote(ROOT,s)
        budgetcheck(s,cpu=seconds/3600,raw=1,local=space)
        runs=h[kind+'_run_ids'];check(len(runs)<h['raw_limits'][kind],'raw limit')
        rid=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_dm6-'+label+'_'+uuid.uuid4().hex[:6]
        folder=M/'local'/rid;folder.mkdir(parents=True,exist_ok=False)
        start=time.monotonic(); deadline=time.time()+seconds
        job={'run_id':rid,'pid':os.getpid(),'kind':kind,'label':label,'at':utcnow(),'deadline_unix':deadline,'code':filemap_code()}
        put(folder/'ticket.json',job)
        with (A/'job.lock').open('x') as out:json.dump(job,out)
        s.update(active_job=job,active_run_id=rid);runs.append(rid);s['budget_used']['executed_research_experiments']+=1
        publish(s,'Bounded CPU '+label)
        os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='',PYTHONDONTWRITEBYTECODE='1',DM3_CPU_DEADLINE=str(deadline))
        try:
            fn(s,h)
            check(time.time()<=deadline,'CPU ticket exceeded')
            job['status']='complete'
        except BaseException as ex:
            job.update(status='failed',error=str(ex)[-1500:]);raise
        finally:
            job['CPU_seconds']=time.monotonic()-start
            job['local_free']=shutil.disk_usage(ROOT).free
            logical=sum(f.stat().st_size for f in M.rglob('*') if f.is_file())
            job['logical_stage_bytes']=logical
            s['budget_used']['new_workspace_artifacts_gib']+=(logical-h.get('last_logical_bytes',0))/GIB
            h['last_logical_bytes']=logical
            s['budget_used']['cpu_job_wall_hours']+=job['CPU_seconds']/3600
            h.setdefault('receipts',[]).append(put(folder/'receipt.json',job))
            check(load(A/'job.lock')['run_id']==rid and load(SP)['active_run_id']==rid,'local identity')
            (A/'job.lock').unlink()
            s.update(active_job=None,active_run_id=None)
            publish(s,'DM6 '+label+' '+job['status']+'. Check frozen gates before next action.')
            print(rid,job['status'],job['CPU_seconds'],flush=True)
def filemap_code():
    return [ref(x) for x in list(sorted(M.glob('*.py')))+list(sorted((ROOT/'ptcg_lab').glob('dm6*.py')))]
