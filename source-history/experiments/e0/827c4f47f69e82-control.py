"""Scoped authorization, atomic evidence and conservative TR12 coexistence checks."""
import hashlib,json,os,stat,time
from pathlib import Path
import psutil

ROOT=Path(__file__).resolve().parents[2]
PROJECT=ROOT.parents[2]
SCOPE='LM02-local-modeling-20261029'


def read(path):
    # Windows atomic replacement can briefly deny a read while the mainline
    # controller commits state. Retry boundedly; persistent denial still
    # fails closed and never changes file permissions or uses stale state.
    for attempt in range(4):
        try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
        except PermissionError:
            if attempt==3:raise
            time.sleep(.1*(attempt+1))
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def inside(path):
    p=Path(path)
    if not p.is_absolute():p=ROOT/p
    if '..' in p.parts or not p.resolve().is_relative_to(ROOT):raise ValueError('LM02 path escaped')
    for q in [p,*p.parents]:
        if q==ROOT.parent:break
        if q.exists() and (q.is_symlink() or getattr(q.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT):raise ValueError('LM02 linked write path')
    return p
def atomic(path,value):
    path=inside(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.partial')
    with tmp.open('w',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2);stream.flush();os.fsync(stream.fileno())
    os.replace(tmp,path)
def logical_bytes(root):return sum(p.stat().st_size for p in Path(root).rglob('*') if p.is_file() and not p.is_symlink())


def authority():
    a=read(ROOT/'authorization.json');s=read(ROOT/'state.json')
    if a.get('scope_id')!=SCOPE or a.get('status')!='authorized' or a.get('private_root')!=str(ROOT):raise ValueError('LM02 independent authority missing')
    if s.get('new_user_stop') or (ROOT/'control/STOP').exists():raise RuntimeError('LM02 user stop')
    main=read(PROJECT/'research/autonomy/state.json')
    # TR12 may be ready for evaluation after its own user-requested training
    # stop. This separately authorized local experiment never restarts TR12.
    tr12_closed=(main.get('status')=='stopped_by_user' and main.get('current_phase')=='TR12_EARLY_STOP_RECOVERY_AND_EVALUATION_COMPLETE' and main.get('active_job') is None)
    if tr12_closed:
        receipt=read(PROJECT/'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json')
        tr12_closed=receipt.get('training_stopped_by_user') is True and receipt.get('source_run_id')=='20261028T120947Z_tr12-volume-segment-002-timed_f86562'
    if (main.get('status') not in ('running','ready') and not tr12_closed) or main.get('current_user_pause') is not None:raise RuntimeError('Mainline current stop/unknown status')
    for name in ('STOP','stop.json','STOP_REQUESTED'):
        if (PROJECT/'research/autonomy'/name).exists():raise RuntimeError('Global current stop file')
    return a


def conflicts(own_pids=()):
    dangerous=('evaluate','compact_audit','cpu_sampling_check','gpu_restore','local_cache','restore_capsule','local_selfplay','bounded_checkpoint_audit','linux_probe','server_trial')
    found=[];processes=list(psutil.process_iter(['pid','name','cmdline','create_time']))
    # A server_trial launcher is not itself a local GPU workload. Permit it
    # only while its identity-bound run publishes fresh remote-running proof.
    # Local preparation/restore/archive stages or stale evidence fail closed.
    remote_configs=set();remote_pids=set()
    for process in processes:
        info=process.info;args=info.get('cmdline') or []
        if 'ptcg_lab.server_trial' not in args or '--output' not in args or '--config' not in args:continue
        try:
            out=Path(args[args.index('--output')+1]);cfg=Path(args[args.index('--config')+1])
            if out.parent!=PROJECT/'runs' or cfg!=out/'config.json':continue
            c=read(cfg);p=read(out/'progress.json')
            if not c.get('server_project_root','').startswith('/srv/storage2/') or not c.get('host'):continue
            if p.get('stage')!='running' or time.time()-(out/'progress.json').stat().st_mtime>90:continue
            if not p.get('resources',{}).get('kernel',{}).get('cpu.max'):continue
            remote_pids.add(info['pid']);remote_configs.add(sha(cfg))
        except (OSError,ValueError,KeyError,IndexError):continue
    for process in processes:
        try:
            info=process.info
            if info['pid'] in own_pids or info['name'].lower() not in ('python.exe','pythonw.exe'):continue
            args=info['cmdline'] or [];joined=' '.join(args).lower()
            if str(ROOT).lower() in joined:continue
            if info['pid'] in remote_pids:continue
            if 'run_experiment.py' in joined and '--config' in args:
                try:
                    cfg=Path(args[args.index('--config')+1]);cfg=cfg if cfg.is_absolute() else PROJECT/cfg
                    if sha(cfg) in remote_configs:continue
                except (OSError,IndexError):pass
            if (any(word in joined for word in dangerous) or ('tr12' in joined and 'run_experiment' in joined)) and ('ptcg' in joined or 'pokemon' in joined):
                found.append({'pid':info['pid'],'created':info['create_time'],'reason':'TR12_local_priority_work'})
        except psutil.NoSuchProcess:continue
        except psutil.AccessDenied:found.append({'pid':process.pid,'reason':'unknown_python_identity'})
    return found


def validate_ticket(path):
    a=authority();path=inside(path);t=read(path);run=inside(t['run_directory'])
    if t.get('scope_id')!=SCOPE or t.get('authorization_sha256')!=sha(ROOT/'authorization.json'):raise ValueError('Wrong LM02 ticket scope/authority')
    if path!=run/'ticket.json' or run.parent!=ROOT/'runs' or run.name!=t['run_id']:raise ValueError('Ticket run identity differs')
    if not time.time()<t['deadline_unix']<=a['deadline_unix'] or not 0<t['execution_limit_seconds']<=a['deadline_unix']-time.time()+1:raise ValueError('Hard deadline differs')
    if t['cpu_threads']!=2 or t['memory_max_bytes']!=8*2**30:raise ValueError('Initial resource profile differs')
    if sha(run/'config.json')!=t['config_sha256'] or sha(ROOT/'control/source_manifest.json')!=t['source_manifest_sha256']:raise ValueError('Inputs changed')
    expected=read(ROOT/'control/source_manifest.json')
    actual={p.relative_to(ROOT/'source').as_posix():sha(p) for p in (ROOT/'source').rglob('*') if p.is_file()}
    if expected!=actual:raise ValueError('Frozen source changed')
    if read(run/'config.json').get('mode') not in ('protection_probe','feature_audit','correctness','calibration','train','evaluate','restore'):
        raise ValueError('Unregistered local mode')
    if t['role']=='scientific' and not (ROOT/'PROTOCOL.json').exists():raise ValueError('Scientific protocol must be frozen first')
    return t,run
