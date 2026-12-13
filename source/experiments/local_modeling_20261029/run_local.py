"""Prepare immutable local run tickets or execute the independent supervisor."""
from pathlib import Path
import argparse,json,sys,time,uuid
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'source'))
from lm.control import atomic,read,sha,authority


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path);parser.add_argument('--seconds',type=int,default=600)
    parser.add_argument('--ticket',type=Path);parser.add_argument('--prepare-only',action='store_true');a=parser.parse_args()
    if a.ticket:
        from lm.supervisor import launch
        launch(a.ticket);return
    auth=authority();config=read(a.config)
    if config['mode'] in ('train','evaluate') and not config.get('engineering_only') and (not (ROOT/'PROTOCOL.json').exists() or not read(ROOT/'reports/CUDA_RESTORE.json').get('passed')):
        raise ValueError('Scientific protocol and actual CUDA recovery must precede long science')
    if config['mode']=='calibration' and not 300<=a.seconds<=600:raise ValueError('Short trial must be 300..600 seconds')
    run_id=time.strftime('%Y%m%dT%H%M%S')+'_'+config['mode']+'_'+uuid.uuid4().hex[:6]
    run=ROOT/'runs'/run_id;run.mkdir();atomic(run/'config.json',config)
    manifest={p.relative_to(ROOT/'source').as_posix():sha(p) for p in (ROOT/'source').rglob('*') if p.is_file()}
    atomic(ROOT/'control/source_manifest.json',manifest)
    t={'scope_id':auth['scope_id'],'run_id':run_id,'job_token':uuid.uuid4().hex,'run_directory':str(run),
       'authorization_sha256':sha(ROOT/'authorization.json'),'config_sha256':sha(run/'config.json'),
       'source_manifest_sha256':sha(ROOT/'control/source_manifest.json'),'execution_limit_seconds':a.seconds,
       'deadline_unix':min(time.time()+a.seconds,auth['deadline_unix']),'cpu_threads':2,'memory_max_bytes':8*2**30,
       'role':'scientific' if config['mode'] in ('train','evaluate') and not config.get('engineering_only') else 'engineering',
       'compute_kind':'cpu' if config['mode']=='protection_probe' else 'gpu'}
    atomic(run/'ticket.json',t)
    print(json.dumps({'ticket':str(run/'ticket.json'),'run':str(run)}),flush=True)
    if not a.prepare_only:
        from lm.supervisor import launch
        launch(run/'ticket.json')


if __name__=='__main__':main()
