"""Actual explicit new A-reuse/B4 authority; no old scope or spare measurement."""
import hashlib,json
from pathlib import Path
AUTHORITY_FILE='FORWARD_BENCHMARK_AUTHORITY.json'
def validate_authority(value,parent_sha256):
 required={'schema':2,'status':'AUTHORIZED_BY_DIRECT_USER',
  'scope':'framework-v8-reuse-all-A4-and-exactly-four-new-B-engineering-measurements',
  'revision':'v8_20261108_idle_GPU4','project_id':'00000000-0000-0000-0000-4000ec5b6d9f',
  'qualified_cases':{'A':'framework-v4-20261107T030632Z-f225d94804','B':'framework-v4-20261107T035132Z-7c9182e2fc'},
  'original_whole_job_seconds':7200,'new_whole_job_seconds':8100,'runtime_seconds':7860,
  'startup_terminal_reserve_seconds':240,'allowed_indices':list(range(4)),
  'allowed_arm':'B','exact_new_order':['baseline','candidate','candidate','baseline'],
  'scientific_credit':0,'project_budgets_and_final_reserves_unchanged':True,
  'storage_and_all_correctness_performance_gates_unchanged':True,'old_tickets_unchanged':True,
  'old_eight_protocol_remains_invalid':True,'old_135minute_scope_not_reused':True,
  'local_server_hard_GiB':240,'local_server_warning_GiB':200,'physical_free_GiB':20,
  'RAM_admission_GiB':11,'RAM_runtime_reserve_GiB':8,
  'parent_invalid_closeout_sha256':'ceb047592216fac757f283a73132014afff5bdf530744954e2b70f41e2b52410',
  'historical_A_eligibility_sha256':'105ae6f48e982ba8468a6c78dd37819252b83e4c6d02e434cc352c82abc1c47e',
  'approved_draft_sha256':'fe81e86778c183f51ff857e63024c70f2d8e80d7ecf0d465ea14557ba616b20a',
  'historical_four_B_reply':'允许复用 A 四例，新增 B 四案（推荐）',
  'prior_invalid_V6_protocol_sha256':'9e898cd601eed58d303b5bfede813afd9bb0eb30986096b85e7266b525ac7bca',
  'prior_invalid_V7_protocol_sha256':'bf691421f8ece987453d9abfb9abfdfb277d50c3ab0b9866232d7a78bd811161','new_complete_B4_confirmation_required':True}
 if not isinstance(value,dict) or any(type(value.get(k)) is not type(v) or value.get(k)!=v for k,v in required.items()):raise ValueError('Exact new B4 direct-user authority required')
 if not isinstance(value.get('direct_user_reply'),str) or not value['direct_user_reply'].strip():raise ValueError('Actual fresh-complete-round direct-user reply required')
 if value.get('parent_authority_sha256')!=parent_sha256 or len(parent_sha256)!=64:raise ValueError('Original completion authority differs')
 if any(type(i) is not int for i in value['allowed_indices']):raise ValueError('Integer indices required')
 return 8100
def bounds(policy_whole_seconds,root):
 root=Path(root)
 from shared_gpu_policy import require_authorization
 require_authorization(root)
 if int(policy_whole_seconds)!=7200 or root.name!='v8_20261108_idle_GPU4' or root.parent.name!='revisions':raise ValueError('New B4 exception cannot be transferred')
 data=(root/AUTHORITY_FILE).read_bytes();whole=validate_authority(json.loads(data),hashlib.sha256((root/'AUTHORITY.json').read_bytes()).hexdigest())
 return {'whole_seconds':whole,'runtime_seconds':7860,'authority':{'path':AUTHORITY_FILE,'sha256':hashlib.sha256(data).hexdigest(),'whole_seconds':whole,'runtime_seconds':7860,'allowed_indices':list(range(4))}}
