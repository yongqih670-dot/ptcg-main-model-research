"""Forward-authorized HDD2 storage; old immutable tickets keep their old caps."""
import hashlib
import json
import os
from pathlib import Path

OLD='/srv/storage1/project_user/ptcg-hybrid-v3'
NEW='/srv/storage2/project_user/ptcg-hybrid-v3'
ACTIVE='/srv/storage4/project_user/ptcg-hybrid-v3'
PROJECT='00000000-0000-0000-0000-4000ec5b6d9f'
GIB=2**30


def validate(value,root):
    if value.get('schema')=='ptcg_HDD4_PB2_storage_v1':
        authority={'path':'research/autonomy/authorizations/PB2-HDD4-migration-20261112.json','sha256':'679c3c934bb5ea0c24bb7f5e5f7aeedc20ec51e13fb4a841c097c7b8182dd883'}
        digest=hashlib.sha256(json.dumps(authority,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        overlap=value.get('temporary_full_copy_overlap')
        if (type(overlap) is not bool or str(root)!=ACTIVE or value.get('project_id')!=PROJECT or value.get('root')!=ACTIVE
                or value.get('hard_max_bytes')!=(700 if overlap else 304)*GIB
                or value.get('warning_bytes')!=(600 if overlap else 264)*GIB
                or value.get('free_reserve_bytes')!=20*GIB or value.get('retained_roots')!=[OLD,NEW]
                or value.get('authority')!=authority or value.get('authority_canonical_sha256')!=digest):
            raise ValueError('HDD4 migration root/capacity/retained-copy authority differs')
        return value
    if value.get('schema')=='ptcg_HDD2_NT1_storage_v1':
        authority={'path':'research/autonomy/authorizations/NT1-tactical-TR17B-confirmed-20261109.json','sha256':'9fd5679777c7c339440f15f1fd1fcfc971a24e1664002ca0bbcf269b8368d3d9'}
        digest=hashlib.sha256(json.dumps(authority,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if (str(root)!=NEW or value.get('project_id')!=PROJECT or value.get('root')!=NEW
                or value.get('hard_max_bytes')!=304*GIB or value.get('warning_bytes')!=264*GIB
                or value.get('free_reserve_bytes')!=20*GIB or value.get('retained_roots')!=[OLD]
                or value.get('authority')!=authority or value.get('authority_canonical_sha256')!=digest):
            raise ValueError('NT1 measured forward storage amendment differs')
        return value
    if value.get('schema')=='ptcg_HDD2_TR16_storage_v4':
        authority=value.get('authority',{})
        digest=hashlib.sha256(json.dumps(authority,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if (str(root)!=NEW or value.get('project_id')!=PROJECT or value.get('root')!=NEW
                or value.get('hard_max_bytes')!=240*GIB or value.get('warning_bytes')!=200*GIB
                or value.get('free_reserve_bytes')!=20*GIB or value.get('retained_roots')!=[OLD]
                or digest!='105d85cd4630822d836399729d8aaed67809cb0ae9a70f91e723c7f906b921cd'
                or value.get('authority_canonical_sha256')!=digest):
            raise ValueError('TR16 confirmed storage revision or ownership scope differs')
        return value
    if value.get('schema')=='ptcg_HDD2_TR16_storage_v3':
        authority=value.get('authority',{})
        digest=hashlib.sha256(json.dumps(authority,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if (str(root)!=NEW or value.get('project_id')!=PROJECT or value.get('root')!=NEW
                or value.get('hard_max_bytes')!=192*GIB or value.get('warning_bytes')!=160*GIB
                or value.get('free_reserve_bytes')!=20*GIB or value.get('retained_roots')!=[OLD]
                or digest!='d86c2937cec00aaf7d5457f3cbc3e677406e0f400e1a5349195ddfc4d5ae2813' or value.get('authority_canonical_sha256')!=digest):
            raise ValueError('TR16 storage authority or ownership scope differs')
        return value
    if value.get('schema')=='ptcg_HDD2_TR12_storage_v2':
        authority=value.get('authority',{})
        digest=hashlib.sha256(json.dumps(authority,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if (str(root)!=NEW or value.get('project_id')!=PROJECT or value.get('root')!=NEW
                or value.get('hard_max_bytes')!=80*GIB or value.get('warning_bytes')!=64*GIB
                or value.get('free_reserve_bytes')!=20*GIB or value.get('retained_roots')!=[OLD]
                or value.get('authority_file_sha256')!='971709f6510a8c83527dd42175a9459e12861c00544f489067765dc6d2412ff4'
                or digest!='c28ba45a6e163ce620bc6399e833cd5bfc8165b211a5e359b8e16f054077d6eb'
                or value.get('authority_canonical_sha256')!=digest):
            raise ValueError('TR12 storage authority or ownership scope differs')
        return value
    if (str(root)!=NEW or value.get('schema')!='ptcg_HDD2_storage_v1'
            or value.get('project_id')!=PROJECT or value.get('root')!=NEW
            or value.get('hard_max_bytes')!=50*GIB or value.get('free_reserve_bytes')!=20*GIB
            or value.get('warning_bytes')!=40*GIB or value.get('retained_roots')!=[OLD]):
        raise ValueError('Unrecognized authorized storage profile')
    authority=value['authority'];encoded=json.dumps(authority,sort_keys=True,separators=(',',':')).encode()
    if hashlib.sha256(encoded).hexdigest()!=value.get('authority_canonical_sha256'):
        raise ValueError('Storage authority digest differs')
    if (authority.get('authorized_target_root')!=NEW or authority.get('source_root_read_only')!=OLD
            or authority.get('server_total_project_working_set_hard_GiB')!=50
            or authority.get('server_free_disk_reserve_GiB')!=20
            or authority.get('old_copy_preserved_until_verified_and_evidence_archived') is not True):
        raise ValueError('Storage authority scope differs')
    return value


def load(root):
    root=Path(root);path=root/'.ptcg-storage.json'
    if not path.exists():return None
    if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid():
        raise ValueError('Storage profile ownership differs')
    return validate(json.loads(path.read_text()),root)


def ticket_ceiling(ticket):
    profile=ticket.get('storage_profile')
    if profile is None:return 10*GIB
    validate(profile,ticket['project_root'])
    scope=ticket.get('TR13_runtime_scope',{})
    if 'AC1_capacity' in scope:
        from .pb2_server_agent import validate_PB2_preview_scope, phase_capacity
        validate_PB2_preview_scope(scope,ticket['mode'],ticket['new_diagnostic_identity'])
        if profile['schema']!='ptcg_HDD4_PB2_storage_v1' or profile['temporary_full_copy_overlap']:
            raise ValueError('AC1 job must use the accepted HDD4 ownership profile')
        return phase_capacity(scope)
    return profile['hard_max_bytes']
