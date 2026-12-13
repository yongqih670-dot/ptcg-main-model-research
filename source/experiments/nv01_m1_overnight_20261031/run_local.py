"""Prepare immutable NV01 run tickets or execute the independent supervisor."""
from pathlib import Path
import argparse,json,sys,time,uuid
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'source'))
from lm.control import atomic,read,sha,authority


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path);parser.add_argument('--seconds',type=int,default=600)
    parser.add_argument('--ticket',type=Path);parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--threads',type=int,default=2);parser.add_argument('--memory-gib',type=int,default=8)
    parser.add_argument('--cpu-start',type=int,default=0);a=parser.parse_args()
    if a.ticket:
        from lm.supervisor import launch
        launch(a.ticket);return
    admitted_start=time.monotonic();auth=authority();config=read(a.config)
    if config['mode'] in ('train','evaluate') and not config.get('engineering_only') and (not (ROOT/'PROTOCOL.json').exists() or not read(ROOT/'reports/CUDA_RESTORE.json').get('passed')):
        raise ValueError('Scientific protocol and actual CUDA recovery must precede long science')
    run_id=time.strftime('%Y%m%dT%H%M%S')+'_'+config['mode']+'_'+uuid.uuid4().hex[:6]
    run=ROOT/'runs'/run_id;run.mkdir();atomic(run/'config.json',config)
    manifest={p.relative_to(ROOT/'source').as_posix():sha(p) for p in (ROOT/'source').rglob('*') if p.is_file()}
    atomic(ROOT/'control/source_manifest.json',manifest)
    total=psutil_count=len(__import__('psutil').Process().cpu_affinity())
    cpu_ids=[(a.cpu_start+i)%total for i in range(min(a.threads,total))]
    t={'scope_id':auth['scope_id'],'run_id':run_id,'job_token':uuid.uuid4().hex,'run_directory':str(run),
       'authorization_sha256':sha(ROOT/'authorization.json'),'config_sha256':sha(run/'config.json'),
       'source_manifest_sha256':sha(ROOT/'control/source_manifest.json'),'execution_limit_seconds':a.seconds,
       'deadline_unix':min(time.time()+a.seconds,auth['deadline_unix']),'cpu_threads':a.threads,'cpu_ids':cpu_ids,
       'memory_max_bytes':a.memory_gib*2**30,
       'role':'scientific' if config['mode'] in ('train','evaluate') and not config.get('engineering_only') else 'engineering',
       'compute_kind':'gpu' if config['mode'] in ('train','correctness','restore','calibration') else 'cpu'}
    atomic(run/'ticket.json',t)
    atomic(run/'source_manifest.json',manifest)
    print(json.dumps({'ticket':str(run/'ticket.json'),'run':str(run)}),flush=True)
    if not a.prepare_only:
        from lm.supervisor import launch
        try:launch(run/'ticket.json')
        except Exception as exc:
            if not (run/'terminal.json').exists():
                elapsed=time.monotonic()-admitted_start
                result=dict(run_id=run.name,terminal=True,reason='admission_refused',detail=repr(exc),returncode=1,
                    job_seconds=elapsed,gpu_job_seconds=0,cpu_job_seconds=elapsed,compute_kind=t['compute_kind'],
                    peak_RSS_bytes=0,peak_GPU_temperature_C=0,resource_telemetry_available=False,identity=None,
                    shared_ledger_written=False,no_worker_created=True)
                atomic(run/'terminal.json',result);state=read(ROOT/'state.json');state['runs'].append(result)
                state['usage']['cpu_job_seconds']+=elapsed;atomic(ROOT/'state.json',state)
            raise


if __name__=='__main__':main()
