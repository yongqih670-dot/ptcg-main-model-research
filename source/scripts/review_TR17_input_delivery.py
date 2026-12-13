"""Verify the delivered design/input hashes without activating TR17."""
from pathlib import Path
import hashlib,json,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
PLAN=ROOT/'research/proposals/TR17_full_scheme_AB_20261104'
live=['research/autonomy/policy.json','research/autonomy/state.json','research/autonomy/latest-continuation.json']
before={name:sha256(ROOT/name) for name in live};began=time.monotonic()
manifest=read_json(PLAN/'PLAN_MANIFEST.json');assert sha256(PLAN/'PLAN_MANIFEST.json')=='f868b8639777d20d66cbb188965ce8b97fafdbaa51dad6c3ef0ec37de4f41b60'
bindings=read_json(PLAN/'INPUT_BINDINGS.json');records=list(manifest['files'])+bindings['artifacts']+bindings['accepted_TR16_source_files']+bindings['frozen_opponent_files']
records+=[bindings['parent']['export_file'],bindings['teacher']['source_zip']]
records += [x['encoded_file_verified'] for x in bindings['parent']['latest_compressed_objects_checked_now']]
seen={};checked_bytes=0
for row in records:
 path=(ROOT/row['path']).resolve();assert path.is_relative_to(ROOT) and path.is_file()
 if row['path'] in seen:assert seen[row['path']]==row['sha256'];continue
 assert path.stat().st_size==row['bytes'] and sha256(path)==row['sha256']
 checked_bytes+=row['bytes'];seen[row['path']]=row['sha256']
protocol=read_json(PLAN/'protocol.json');a=read_json(PLAN/'arm_A.json');b=read_json(PLAN/'arm_B.json')
assert a['ppo']==b['ppo'] and a['parent_full_model_sha256']==b['parent_full_model_sha256']
assert a['target_new_effective_unique']==b['target_new_effective_unique']==100000
assert a['nominal_lineage_endpoint']==b['nominal_lineage_endpoint']==939120
assert a['excluded_pending']==b['excluded_pending']==4174
assert sum(x['series_count'] for x in protocol['cells'])==9750
assert protocol['bootstrap']['samples']==20000 and not protocol['automatic_champion_or_submission']
source_zip=ROOT/bindings['teacher']['source_zip']['path'];teacher=zipfile.ZipFile(source_zip)
teacher_files={name:hashlib.sha256(teacher.read(name)).hexdigest() for name in teacher.namelist()
 if name.endswith('.py') and any(word in name for word in ('zone_memory','rl_core','rl_collector','ppo_transaction'))}
s=read_json(ROOT/'research/autonomy/state.json');policy=read_json(ROOT/'research/autonomy/policy.json')
assert not s.get('active_job') and not s.get('active_run_id')
after={name:sha256(ROOT/name) for name in live};assert before==after
dest=ROOT/'research/autonomy/preparations/TR17-authority-review-20261104';dest.mkdir(exist_ok=True)
path=dest/'DESIGN_INPUT_REVIEW.json';assert not path.exists()
import math
caps={'GPU_hours':math.ceil(max(policy['budget']['gpu_job_wall_hours_max'],s['budget_used']['gpu_job_wall_hours']+72+8)),
 'CPU_hours':math.ceil(max(policy['budget']['cpu_job_wall_hours_max'],s['budget_used']['cpu_job_wall_hours']+24+12)),
 'project_raw_prepared':max(policy['budget']['executed_research_experiments_max'],s['budget_used']['executed_research_experiments']+28+6)}
atomic_json(path,{'at':utcnow(),'status':'DESIGN_INPUTS_VERIFIED_AWAITING_DIRECT_TR17_AUTHORITY',
 'plan_manifest':{'path':str((PLAN/'PLAN_MANIFEST.json').relative_to(ROOT)).replace('\\','/'),'sha256':sha256(PLAN/'PLAN_MANIFEST.json')},
 'verified_unique_input_files':len(seen),'bytes_hashed':checked_bytes,
 'accepted_source_files':len(bindings['accepted_TR16_source_files']),'opponent_files':len(bindings['frozen_opponent_files']),
 'encoded_latest_recovery_objects':len(bindings['parent']['latest_compressed_objects_checked_now']),
 'teacher_selected_source_hashes':teacher_files,'protocol_cells':len(protocol['cells']),'new_BO3_total':9750,
 'new_effective_unique_per_arm':100000,'candidate_initial_project_caps_unactivated':caps,
 'direct_authority_read_result':'ephemeral threads do not support thread/turns/list',
 'forwarded_assistant_quote_is_not_platform_verified_human_transcript':True,
 'original_full_recovery_proof_reused':True,'new_CPU_GPU_sequence_PPO_recovery_acceptance_not_performed':True,
 'mandatory_engineering_findings':['Resolve the known TR16 startup archival cadence overrun without relaxing800second completed-commit protection',
 'Integrate teacher architecture opt-in instead of replacing the accepted transactional driver',
 'Bind recurrent hidden/schema/action identities, full-game BPTT and partial-PPO exact restore before either scientific arm starts',
 'Keep A/B separate branches with discarded-but-preserved old pending, separate RNG/namespaced IDs and no lineage sum',
 'Check new storage ticket differences; do not misread historical storage_capacity_difference_passed=false as a new pass'],
 'live_control_hashes_before':before,'live_control_hashes_after':after,
 'no_activation_new_Goal_chat_agent_heartbeat_or_heavy_job':True,
 'read_only_review_process_seconds':time.monotonic()-began})
print(json.dumps({'review_path':path.relative_to(ROOT).as_posix(),'review_sha256':sha256(path),
 'files_verified':len(seen),'candidate_initial_caps_unactivated':caps,'live_controls_unchanged':True},ensure_ascii=False))
