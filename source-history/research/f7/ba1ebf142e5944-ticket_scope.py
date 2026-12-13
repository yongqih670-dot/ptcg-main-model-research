"""Unactivated draft: one exact eight-case forward ticket exception only."""
import hashlib,json
from pathlib import Path

AUTHORITY_FILE='FORWARD_BENCHMARK_AUTHORITY.json'

def validate_authority(value,parent_sha256):
    required={
        'schema':1,'status':'AUTHORIZED_BY_DIRECT_USER',
        'scope':'framework-v4-exactly-eight-unissued-engineering-measurements',
        'revision':'v4_20261107',
        'qualified_cases':{'A':'framework-v4-20261107T030632Z-f225d94804','B':'framework-v4-20261107T035132Z-7c9182e2fc'},
        'project_id':'00000000-0000-0000-0000-4000ec5b6d9f',
        'original_whole_job_seconds':7200,'new_whole_job_seconds':8100,
        'runtime_seconds':7860,'startup_terminal_reserve_seconds':240,
        'allowed_indices':list(range(8)),'scientific_credit':0,
        'project_budgets_and_final_reserves_unchanged':True,
        'storage_and_all_correctness_performance_gates_unchanged':True,
        'old_tickets_unchanged':True,
    }
    if not isinstance(value,dict) or any(value.get(k)!=v for k,v in required.items()):
        raise ValueError('Exact direct-user eight-case scope authorization required')
    if value.get('parent_authority_sha256')!=parent_sha256 or len(parent_sha256)!=64:
        raise ValueError('Original completion authority binding differs')
    if not isinstance(value.get('direct_user_reply'),str) or not value['direct_user_reply'].strip():
        raise ValueError('Actual direct user decision must be retained')
    return 8100

def bounds(policy_whole_seconds,root):
    root=Path(root);path=root/AUTHORITY_FILE
    default=min(7200,int(policy_whole_seconds))
    if not path.exists():return {'whole_seconds':default,'runtime_seconds':default-240,'authority':None}
    if int(policy_whole_seconds)!=7200:
        raise ValueError('Original per-job policy changed; recheck this narrow exception')
    if root.name!='v4_20261107' or root.parent.name!='revisions':
        raise ValueError('This exception cannot be reused for another revision')
    data=path.read_bytes();value=json.loads(data)
    parent=hashlib.sha256((root/'AUTHORITY.json').read_bytes()).hexdigest()
    whole=validate_authority(value,parent)
    return {'whole_seconds':whole,'runtime_seconds':whole-240,
            'authority':{'path':AUTHORITY_FILE,'sha256':hashlib.sha256(data).hexdigest(),
                         'whole_seconds':whole,'runtime_seconds':whole-240,'allowed_indices':list(range(8))}}
