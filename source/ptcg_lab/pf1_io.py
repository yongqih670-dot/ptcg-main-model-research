"""Prospective PF1 capacity admission under the unchanged bounded I/O path."""
from pathlib import Path
import hashlib,json,os,shutil

_cache=None

def admit(root,growth,hard_max=None,free_reserve=20*2**30):
    global _cache
    from .server_workspace import owned_root,inside,observed_bytes
    parameter_path=Path(os.environ['PTCG_PF1_PARAMETERS']);stat=parameter_path.stat();key=(str(parameter_path),stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns,stat.st_uid)
    if _cache is None or _cache[0]!=key:
        assert parameter_path.resolve()==parameter_path and stat.st_uid==os.getuid()==1005
        p=json.loads(parameter_path.read_text());phase=p['forward_phase']
        assert (phase=='PF1' and p['case'] in ('PF1_GPU_difference','PF1_train','PF1_evaluation')) or (phase=='DH1' and p['case'] in ('DH1_GPU_fixture','DH1_train'))
        owner=owned_root(p['project_root'],p['project_id']);assert parameter_path.parent==owner/'jobs'/p['job'].rsplit('/',1)[-1]
        control=parameter_path.parent/'control';protocol=p['protocol'];path=control/protocol['path'];assert hashlib.sha256(path.read_bytes()).hexdigest()==protocol['sha256'];contract=json.loads(path.read_text());authority=contract['authority'];auth=control/authority['path'];assert hashlib.sha256(auth.read_bytes()).hexdigest()==authority['sha256']
        authorization=json.loads(auth.read_text())
        if phase=='PF1':
            assert authorization['source_thread_id']=='00000000-0000-0000-0000-19b8fc7fa74b' and authorization['verbatim_human_execution_instruction']=='指挥主对话执行该实验'
        else:
            assert authorization['source_thread']=='00000000-0000-0000-0000-f0fa2d08f80e' and authorization['thread']=='00000000-0000-0000-0000-a4f1bb14869b'
            assert authorization['goal_created']==1795885695 and contract['technical_contract']['fixed_training_target_BO3']==3072
        profile=p['hs1_storage_profile'];base=json.loads((owner/'.ptcg-storage.json').read_text());assert profile['authority']==authority and profile['root']==str(owner) and profile['project_id']==p['project_id'] and p['case'] in profile['allowed_cases']
        assert profile['free_reserve_bytes']==20*2**30 and profile['retained_roots']==base['retained_roots'] and hashlib.sha256(json.dumps(base,sort_keys=True,separators=(',',':')).encode()).hexdigest()==profile['base_profile_canonical_sha256']
        _cache=(key,owner,profile)
    _,owner,profile=_cache;assert Path(root).resolve()==owner and type(growth) is int and growth>=0
    ceiling=profile['hard_max_bytes'];limit=ceiling if hard_max is None else hard_max
    assert 0<limit<=ceiling and free_reserve>=20*2**30
    used,retained,cached=observed_bytes(owner,profile,completion_cache=True);free=shutil.disk_usage(owner).free
    if used+growth>limit:raise OSError('Authorized PF1 workspace capacity reached')
    if free-growth<free_reserve:raise OSError('Original20GiB physical reserve reached')
    return {'workspace_bytes':used,'retained_old_bytes':retained,'free_bytes':free,'forecast_growth_bytes':growth,'hard_max_bytes':limit,'free_reserve_bytes':free_reserve,'metadata_cache_used':cached,'PF1_prospective_profile_only':True}
