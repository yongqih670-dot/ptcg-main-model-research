"""Record directly confirmed self-play/new-framework scope and preserve history."""
from pathlib import Path
import shutil,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=ROOT/'research/autonomy/activations/TR15-selfplay-100000-20261101';D.mkdir(parents=True,exist_ok=False)
for name in ['AGENTS.md','research/autonomy/CURRENT_GOAL.md','research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_VOLUME.json']:
 p=D/'before'/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,p)
auth=ROOT/'research/autonomy/authorizations/TR15-selfplay-v3-100000-20261101.json'
atomic_json(auth,{'at':utcnow(),'source':'Direct human confirmation in the original sole controller thread',
 'answer':'\u786e\u8ba4\u6267\u884c\u4e0a\u8ff0 TR15','phase':'TR15','parent':'complete TR14 version41',
 'parent_unique':307037,'additional_effective_unique_first_epoch_decisions':100000,'absolute_target':407037,
 'opponent':'latest frozen own policy; refresh only after full PPO commit; fixed throughout complete BO3',
 'new_framework':'the hash-bound locally accepted framework v3; mandatory necessary server/native/GPU/partial recovery/selfplay snapshot difference acceptance before science',
 'GPU_hours_max':20,'CPU_hours_max':8,'combined_hours_max':28,'original_project_totals_and_final_reserves_unchanged':True,
 'GPU_indices':[4,5,6,7],'GPU_count_max':1,'CPU_choices':[4,2,1],'memory_GiB_max':48,
 'local_capacity':{'hard_GiB':200,'warning_GiB':160,'free_GiB_min':20},'server_capacity':{'hard_GiB':80,'warning_GiB':64,'free_GiB_min':20},
 'AMP_or_precision_change_allowed':False,'PPO_deck_and_remaining_scientific_settings_unchanged':True,
 'stop_after_target_and_fixed_endpoint_evaluation':True,'no_additional_fixed_opponent_training_control':True,
 'no_GitHub_full_data_upload_no_promotion_submission_or_final_pool':True,'no_Goal_chat_agent_heartbeat_creation_or_original_Goal_resume':True})
reference={'path':auth.relative_to(ROOT).as_posix(),'sha256':sha256(auth)};atomic_json(D/'authority-reference.json',reference)
s=read_json(ROOT/'research/autonomy/state.json');p=s['forward_phases']['TR14'];assert p['status']=='complete' and p['actual_unique']==307037 and p['latest_pending_decisions']==0
assert not s.get('active_job') and not s.get('active_run_id')
v=ROOT/'research/framework_optimization/v3_tr13';delivery=read_json(v/'DELIVERY.json');manifest=read_json(v/'reports/framework-v3-manifest.json')
for name,digest in manifest['runtime_sources'].items():
 if sha256(v/'candidate'/name)!=digest:raise ValueError('Delivered candidate changed '+name)
for n in ['candidate/ptcg_lab/archive_outbox.py','candidate/ptcg_lab/framework_v2_training.py','candidate/ptcg_lab/training_control.py','reports/FINAL.json','reports/PERFORMANCE.json','reports/PERFORMANCE_PROTOCOL.json','REPORT.md']:
 row=delivery['files'][n];assert sha256(v/n)==row['sha256']
atomic_json(D/'DELIVERY_VERIFIED.json',{'at':utcnow(),'complete':True,'delivery':{'path':(v/'DELIVERY.json').relative_to(ROOT).as_posix(),'sha256':sha256(v/'DELIVERY.json')},
 'candidate_manifest':{'path':(v/'reports/framework-v3-manifest.json').relative_to(ROOT).as_posix(),'sha256':sha256(v/'reports/framework-v3-manifest.json')},
 'candidate_sources_count':len(manifest['runtime_sources']),'candidate_switches':read_json(v/'reports/PERFORMANCE_PROTOCOL.json')['candidate_switches'],
 'CPU_local_only_no_native_GPU_acceptance_claim':True})
print(reference)
