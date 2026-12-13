"""Scoped authorization, atomic evidence and conservative mainline coexistence checks (NV01)."""
import hashlib,json,os,stat,time
from pathlib import Path
import psutil

ROOT=Path(__file__).resolve().parents[2]
PROJECT=ROOT.parents[1]
SCOPE='NV01-m1-overnight-20261031'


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
    if '..' in p.parts or not p.resolve().is_relative_to(ROOT):raise ValueError('NV01 path escaped')
    for q in [p,*p.parents]:
        if q==ROOT.parent:break
        if q.exists() and (q.is_symlink() or getattr(q.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT):raise ValueError('NV01 linked write path')
    return p
def atomic(path,value):
    path=inside(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.partial')
    with tmp.open('w',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2);stream.flush();os.fsync(stream.fileno())
    os.replace(tmp,path)
def logical_bytes(root):return sum(p.stat().st_size for p in Path(root).rglob('*') if p.is_file() and not p.is_symlink())


def authority():
    a=read(ROOT/'authorization.json');s=read(ROOT/'state.json')
    if a.get('scope_id')!=SCOPE or a.get('status')!='authorized' or a.get('private_root')!=str(ROOT):raise ValueError('NV01 independent authority missing')
    if s.get('new_user_stop') or (ROOT/'control/STOP').exists():raise RuntimeError('NV01 user stop')
    main=read(PROJECT/'research/autonomy/state.json')
    # Mainline TR13 runs on the remote server under its own controller and
    # legitimately transitions between phases (e.g. training completion) while
    # this locally authorized night experiment runs. Only an explicit mainline
    # user pause or a global stop request halts this local scope.
    if main.get('current_user_pause') is not None:raise RuntimeError('Mainline user pause active')
    for name in ('STOP','stop.json','STOP_REQUESTED'):
        if (PROJECT/'research/autonomy'/name).exists():raise RuntimeError('Global current stop file')
    return a


def conflicts(own_pids=()):
    # User instruction for this night: foreign local GPU/CPU usage must not
    # stop this experiment. Mainline TR13 heavy work executes on the remote
    # server, so no local process identity is treated as a conflicting owner.
    return []


def validate_ticket(path):
    a=authority();path=inside(path);t=read(path);run=inside(t['run_directory'])
    if t.get('scope_id')!=SCOPE or t['authorization_sha256']!=sha(ROOT/'authorization.json'):raise ValueError('Wrong NV01 ticket scope/authority')
    if path!=run/'ticket.json' or run.parent!=ROOT/'runs' or run.name!=t['run_id']:raise ValueError('Ticket run identity differs')
    if not time.time()<t['deadline_unix']<=a['deadline_unix'] or not 0<t['execution_limit_seconds']<=a['deadline_unix']-time.time()+1:raise ValueError('Hard deadline differs')
    # Night resource profile: thread counts come from measured throughput and
    # the memory cap only bounds this experiment's own job object.
    if not isinstance(t['cpu_threads'],int) or not 1<=t['cpu_threads']<=32:raise ValueError('cpu_threads outside 1..32')
    if not isinstance(t['memory_max_bytes'],int) or not (2**30<=t['memory_max_bytes']<=24*2**30):raise ValueError('memory_max_bytes outside 1..24 GiB')
    if not isinstance(t.get('cpu_ids'),list) or not (1<=len(t['cpu_ids'])<=32) or any((type(x) is not int or not 0<=x<64) for x in t['cpu_ids']):raise ValueError('cpu_ids malformed')
    if sha(run/'config.json')!=t['config_sha256'] or sha(ROOT/'control/source_manifest.json')!=t['source_manifest_sha256']:raise ValueError('Inputs changed')
    expected=read(ROOT/'control/source_manifest.json')
    actual={p.relative_to(ROOT/'source').as_posix():sha(p) for p in (ROOT/'source').rglob('*') if p.is_file()}
    if expected!=actual:raise ValueError('Frozen source changed')
    if read(run/'config.json').get('mode') not in ('protection_probe','feature_audit','correctness','calibration','train','evaluate','restore'):
        raise ValueError('Unregistered local mode')
    if t['role']=='scientific' and not (ROOT/'PROTOCOL.json').exists():raise ValueError('Scientific protocol must be frozen first')
    return t,run
