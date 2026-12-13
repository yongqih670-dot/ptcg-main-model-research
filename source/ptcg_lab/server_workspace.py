"""Owned hybrid workspace admission; no traversal or cleanup of external data."""
import json
import os
from pathlib import Path
import shutil
import time

_capacity_cache={}


def observed_bytes(root,profile,*,completion_cache=False,dm3_census=False):
    """10s metadata window, with256MiB headroom for bounded concurrent writers.

    Future HDD2 jobs admit one heavy writer (<=4MiB/s), a <=4MiB/s transfer,
    and bounded control/log writers.256MiB exceeds their10s growth envelope.
    Migration separately reserves its entire immutable source before copying.
    Legacy jobs retain their prior exact scan behavior.
    """
    if profile is None:return logical_bytes(root),0,False
    if dm3_census:
        if not completion_cache:
            raise ValueError('DM3 census requires completed-scan growth accounting')
        from .pf1_capacity_scan import scan_logical_bytes
        scan=scan_logical_bytes
        window,headroom=45,768*2**20
        variation='dm3-completed-single-stat-v1'
    else:
        scan=logical_bytes
        window,headroom=10,256*2**20
        variation='completion-accounted-v1' if completion_cache else 'original'
    key=(os.getpid(),str(root),profile['authority_canonical_sha256'],variation);now=time.monotonic()
    cached=_capacity_cache.get(key)
    if cached and 0<=now-cached['at']<window:
        return cached['used']+headroom,cached['retained'],True
    retained=sum(scan(owned_root(previous,profile['project_id'])) for previous in profile['retained_roots'])
    used=scan(root)+retained
    finished=time.monotonic()
    if completion_cache:
        # The old timestamp preceded a9.67s scan, leaving only0.33s of its
        # ten-second cache. Account conservatively for scan-time growth and
        # retain the same ten-second post-observation window and256MiB guard.
        import math
        # The DM3 horizon reserves 16 MiB/s of logical growth plus 48 MiB
        # for bounded concurrent metadata, and charges growth during scanning.
        used+=math.ceil(max(0,finished-now)*(16 if dm3_census else 8)*2**20)
    _capacity_cache[key]={'at':finished if completion_cache else now,'used':used,'retained':retained}
    return used+headroom,retained,False


def owned_root(root,project_id):
    root=Path(root)
    if root.is_symlink():raise ValueError('Workspace root cannot be a symlink')
    root=root.resolve()
    if hasattr(os,'getuid') and root.stat().st_uid!=os.getuid():raise ValueError('Workspace directory UID differs')
    if os.name=='posix' and root.stat().st_mode&0o077:raise ValueError('Workspace root is not private to its owner')
    marker=root/'.ptcg-owner.json'
    if marker.is_symlink():raise ValueError('Workspace owner marker cannot be a symlink')
    if hasattr(os,'getuid') and marker.stat().st_uid!=os.getuid():raise ValueError('Workspace marker UID differs')
    owner=json.loads(marker.read_text(encoding='utf-8'))
    uid=os.getuid() if hasattr(os,'getuid') else owner['uid']
    if owner!={'project_id':project_id,'uid':uid,'root':str(root)}:raise ValueError('Workspace ownership differs')
    return root


def inside(root,path):
    root=Path(root).resolve();path=Path(path)
    if '..' in path.parts or path.is_symlink():raise ValueError('Unsafe workspace path')
    if not path.is_absolute():path=root/path
    try:parts=path.relative_to(root).parts
    except ValueError:raise ValueError('Path is outside owned workspace')
    current=root
    for part in parts:
        current=current/part
        if current.is_symlink():raise ValueError('Writable path traverses a symlink')
        if current.exists() and hasattr(os,'getuid') and current.stat().st_uid!=os.getuid():
            raise ValueError('Writable path UID differs')
    path=path.resolve()
    if root not in path.parents:raise ValueError('Path is outside owned workspace')
    return path


def logical_bytes(root):
    # Do not follow Python venv interpreter symlinks into the system runtime.
    total=0
    for directory,dirs,files in os.walk(root,followlinks=False):
        for name in files+dirs:
            path=Path(directory)/name
            try:
                if path.is_symlink() or path.is_file():total+=path.lstat().st_size
            except FileNotFoundError:pass
    return total


def admit(root,growth,hard_max=None,free_reserve=20*2**30):
    if os.environ.get('PTCG_PF1_PARAMETERS'):
        from .pf1_io import admit as pf1_admit
        return pf1_admit(root,growth,hard_max,free_reserve)
    if os.environ.get('PTCG_AC1_TICKET'):
        ticket=Path(os.environ['PTCG_AC1_TICKET'])
        if ticket.is_symlink() or ticket.resolve()!=ticket or not ticket.stat().st_uid==os.getuid()==1005:
            raise ValueError('AC1 worker capacity ticket ownership differs')
        scope_ticket=json.loads(ticket.read_text())
        if (ticket!=Path(scope_ticket['ticket_path']) or ticket.parent!=Path(scope_ticket['job_directory'])
                or Path(root).resolve()!=Path(scope_ticket['project_root'])
                or (scope_ticket['run_id'],str(scope_ticket['lease_epoch']))!=(os.environ['PTCG_JOB_RUN_ID'],os.environ['PTCG_JOB_LEASE_EPOCH'])
                or free_reserve<20*2**30):
            raise ValueError('AC1 writer cannot borrow another ticket')
        scope=scope_ticket['TR13_runtime_scope']
        from .pb2_server_agent import MEASURED_STORAGE_AUTHORITIES, phase_capacity, validate_PB2_preview_scope
        validate_PB2_preview_scope(scope,scope_ticket['mode'],scope_ticket['new_diagnostic_identity'])
        if scope['authorization'] not in MEASURED_STORAGE_AUTHORITIES or phase_capacity(scope)!=scope_ticket['workspace_hard_max_bytes']:
            raise ValueError('AC1 writer requires the admitted workload capacity')
        return admit_pb2(root,growth,scope,hard_max=hard_max,free_reserve=free_reserve)
    if type(growth) is not int or growth<0:raise ValueError('Invalid growth forecast')
    from .storage_profile import load
    profile=load(root);ceiling=profile['hard_max_bytes'] if profile else 10*2**30
    hard_max=ceiling if hard_max is None else hard_max
    if not 0<hard_max<=ceiling or free_reserve<20*2**30:raise ValueError('Hybrid capacity boundary relaxed')
    return _admit_capacity(root,growth,profile,hard_max,free_reserve)


def admit_pb2(root,growth,scope,*,hard_max=None,free_reserve=20*2**30):
    from .pb2_server_agent import DM3_AUTH, MEASURED_STORAGE_AUTHORITIES, phase_capacity
    ceiling=phase_capacity(scope)
    if scope.get('authorization') not in MEASURED_STORAGE_AUTHORITIES:
        return admit(root,growth,hard_max=ceiling)
    from .storage_profile import ACTIVE, PROJECT, load
    root=owned_root(root,PROJECT)
    if str(root)!=ACTIVE or type(growth) is not int or growth<0:
        raise ValueError('Invalid AC1 capacity request')
    profile=load(root)
    if not profile or profile['schema']!='ptcg_HDD4_PB2_storage_v1' or profile['temporary_full_copy_overlap']:
        raise ValueError('AC1 requires the original private HDD4 storage binding')
    limit=ceiling if hard_max is None else hard_max
    if not 0<limit<=ceiling or free_reserve<20*2**30:
        raise ValueError('AC1 capacity limits cannot exceed the original ticket')
    return _admit_capacity(root,growth,profile,limit,free_reserve,completion_cache=True,
                           dm3_census=(scope.get('authorization')==DM3_AUTH))


def _admit_capacity(root,growth,profile,hard_max,free_reserve,*,completion_cache=False,dm3_census=False):
    used,retained,cached=observed_bytes(root,profile,completion_cache=completion_cache,dm3_census=dm3_census);free=shutil.disk_usage(root).free
    if used+growth>hard_max:raise OSError('Hybrid workspace capacity reached')
    if free-growth<free_reserve:raise OSError('Hybrid filesystem reserve reached')
    return {'workspace_bytes':used,'free_bytes':free,'forecast_growth_bytes':growth,
            'hard_max_bytes':hard_max,'free_reserve_bytes':free_reserve,'retained_old_bytes':retained,
            'metadata_cache_used':cached,'conservative_growth_headroom_bytes':(768 if dm3_census else 256)*2**20 if profile else 0}
