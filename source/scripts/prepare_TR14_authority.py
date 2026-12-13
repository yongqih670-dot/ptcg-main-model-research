"""Record the direct current-thread confirmation and immutable pre-activation bytes."""
from pathlib import Path
import sys,shutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031'
D.mkdir(parents=True,exist_ok=False)
for n in ['AGENTS.md','research/autonomy/CURRENT_GOAL.md','research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_VOLUME.json']:
 p=D/'before'/n;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/n,p)
authority=ROOT/'research/autonomy/authorizations/TR14-volume-100000-local200-20261031.json'
atomic_json(authority,{'at':utcnow(),'source':'Direct human confirmation in the original sole controller thread',
 'question':'From TR13 version28 full state (206957), add100000 effective unique first-epoch-covered decisions to306957, then frozen endpoint evaluation. Local hard200GiB/warning160GiB/free20GiB. Same single-card capacity sharing and original project compute budget.',
 'answer':'\u786e\u8ba4\u6267\u884c\u4e0a\u8ff0 TR14 \u4e0e\u672c\u5730\u5bb9\u91cf\u4fee\u8ba2',
 'phase':'TR14','parent_unique':206957,'additional_unique':100000,'absolute_target':306957,
 'local_capacity':{'hard_GiB':200,'warning_GiB':160,'physical_free_GiB_min':20},
 'server_capacity':{'hard_GiB':80,'warning_GiB':64,'physical_free_GiB_min':20,'only_writable_root':'/srv/storage2/project_user/ptcg-hybrid-v3'},
 'same_PPO_actor_format_seed_opponents_precision_and_accepted_single_GPU_framework':True,
 'GPU_indices':[4,5,6,7],'maximum_concurrent_GPUs':1,'maximum_concurrent_heavy_jobs':1,
 'CPU_quota_choices':[4,2,1],'memory_GiB_max':48,'GPU_target_GiB':10,
 'reuse_unchanged_acceptance_check_latest_state_and_prospective_config_only':True,
 'original_project_compute_raw_limits_and_final_reserves_unchanged':True,
 'same_measured_shared_wait_exemption_and800second_reliable_checkpoint':True,
 'TR13_closed_history_and_original_paused_Goal_preserved':True,'full_data_upload_forbidden':True})
auth={'path':authority.relative_to(ROOT).as_posix(),'sha256':sha256(authority)}
atomic_json(D/'authority-reference.json',auth)
state=read_json(ROOT/'research/autonomy/state.json');phase=state['forward_phases']['TR13']
assert phase['status']=='complete' and phase['actual_unique']==206957 and phase['latest_pending_decisions']==0
proof=phase['latest_full_state_audit'];assert sha256(ROOT/proof['path'])==proof['sha256']
assert read_json(ROOT/proof['path'])['local_and_server_full_recovery_verified']
atomic_json(D/'source-and-budget-before.json',{'at':utcnow(),'authority':auth,'source_run_id':phase['latest_full_state_source'],
 'latest_full_state_audit':proof,'project_budget_before':state['budget_used'],'old_TR13_complete':True})
print(auth)
