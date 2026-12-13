"""Save the live identity and next action without racing runner state writes."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import psutil
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow

p=Path(__file__).resolve().parents[1];s=read_json(p/'research/autonomy/state.json')
rid='20261026T085757Z_tr08-actor-lr3e6-CPU-sampling_868ff0';run=p/'runs'/rid;a=s.get('active_job')
if s.get('active_run_id')!=rid or not a:raise RuntimeError('Collect terminal job before recording a live continuation')
process=psutil.Process(a['pid'])
if abs(process.create_time()-a['created'])>.01 or not process.is_running():raise RuntimeError('Live process identity changed')
lease=read_json(run/'remote-job.json')
if not lease.get('identity') or lease['lease_epoch']!=44:raise ValueError('Exact original server identity required')
protected={'research/opponents/release_anchor.json':'e50ade72d159608b06745f65c3a9cf3bfbdc321de34654cda4010f48f2ccd2de',
    'research/opponents/final_holdout_v2.json':'d5131485786e65c077c30dcae67f56dc3fec975b5b87b14a99c36fca677bb6f9',
    'research/autonomy/CYCLE_REPORT_2026-10-23.md':'128846c70246094dcc72526f0460b6f0c0f2f685a294c0c2c71b19f9cd34235e'}
for n,d in protected.items():
    if sha256(p/n)!=d:raise ValueError('Protected history changed')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
latest=p/'research/autonomy/latest-continuation.json';digest=sha256(latest)
hist=p/'research/autonomy/continuation-history'/('20261026-before-TR08-live.'+digest[:16]+'.json')
if not hist.exists():hist.write_bytes(latest.read_bytes())
if sha256(hist)!=digest:raise ValueError('Previous continuation history differs')
progress=read_json(run/'progress.json')
atomic_json(latest,{'at':utcnow(),'goal_status':'active','goal_complete':False,'turn_classification':'progress',
    'authoritative_state':'research/autonomy/state.json','history_preserved':ev(hist),
    'current_phase':'TR08_ORIGINAL_FIRST_SERVER_TRAINING_ACTIVE','active_run_id':rid,'active_exec_session_id':59801,
    'active_local_process_identity':a,'actual_local_process_revalidated':True,'active_job_identity':lease,
    'actual_local_progress':progress,'TR08_original_scope':{'training_attempt_index':1,'maximum_training_attempts':2,
        'per_attempt_wall_seconds_max':7200,'total_training_wall_seconds_max':14400,'hypothesis_compute_hours_max':8,
        'full_original_H002_parent':True,'target_decisions':32768,'single_scientific_change':'actor_learning_rate1e-5 ->3e-6',
        'other_settings':'MatchedTR02 value0.5/entropy0.01/lambda0.95, originalseed/deck/fixedleague; CPUrollouts/GPU PPO with48decisionparity before eachoptimizer'},
    'TR07_result':ev(p/'research/autonomy/TR07-result.json'),
    'TR04_TR05_TR06_TR07_remain_invalid_with_zero_attempts':True,
    'actual_full54_original_hashes_readthrough':ev(p/'research/autonomy/engineering/TR07-tiering-actual-full-readback-20261026.json'),
    'actual_readonly_SSH_preinitialize_handshake':ev(p/'research/autonomy/engineering/TR08-readonly-SSH-preinit-20261026/result.json'),
    'budget_snapshot':s['budget_used'],'stage_valid_hypotheses':s['research_stage']['completed_valid_hypotheses'],
    'latest_resource_authorization':ev(p/'research/autonomy/authorizations/per-GPU-CPU-memory-share-20261026.json'),
    'forward_resource_profile_pending_activation':ev(p/'research/autonomy/engineering/per-GPU-resource-share-pending-activation-20261026.json'),
    'actual_current_model_and_recovery_reports':ev(p/'research/autonomy/engineering/per-GPU-resource-share-actual-20261026.json'),
    'future_resource_profile_software_prepared':ev(p/'research/autonomy/engineering/per-GPU-resource-share-software-prepared-20261026.json'),
    'actual_first_PPO_and_CPU_GPU_logp_parity':ev(p/'research/autonomy/engineering/TR08-first-committed-update-actual-20261026.json'),
    'actual_second_PPO_and_nonzero_value_CPU_GPU_parity':ev(p/'research/autonomy/engineering/TR08-second-update-actual-20261026.json'),
    'two_committed_PPO_updates_descriptive_only':ev(p/'research/autonomy/engineering/TR08-two-updates-descriptive-20261026.json'),
    'actual_local_budget_visibility_repair':ev(p/'research/autonomy/engineering/local-budget-read-ACL-repair-20261026/actual-project_host.json'),
    'actual_server_owned_capacity_metadata':ev(p/'research/autonomy/engineering/server-owned-capacity-metadata-only-20261026.json'),
    'stage_no_promotion_streak':s['research_stage']['consecutive_valid_hypotheses_without_promotion'],
    'protected_hashes_verified':protected,'champion_unchanged':s['champion_run_id'],
    'final_reserves_unchanged':{'GPU_hours':8,'CPU_hours':12,'research_raw_runs':6},
    'pending_engineering_accounting':[{'event':'TR08-focused-lossless-storage-and-preinit-acceptance-20261026T0856',
        'CPU_seconds_conservative':60,'apply_only_once_after_current_job_terminal':True,
        'scope':'Focused13+27checks, readonlySSHpreinitialize and owner/fullSHA inspection/readback, actualartifactcounter and configuration preparation; controlledmaintenance/training already billed separately.'},
       {'event':'resource-profile-and-actual-budget-visibility-correction-20261026','CPU_seconds_conservative':120,'apply_only_once_after_current_job_terminal':True,
        'scope':'Actualowner/readACL backup and75fullSHA readbacks, metadata-only counterdifferential and future34checks/resourceprofile software. No server permission/environment/library changes or new scientificraw run.'}],
    'second_original_attempt_if_needed':{'allowed_only_after_first_terminal_and_lease_reconciled':True,'first_run_id':rid,'remaining_after_first':1,'same_hypothesis':'TR08',
        'requirements':'Current scientific_resume whitelist/CPUfixture route only handles TR05/TR07. Implement explicit TR08 originalsecond boundto this firstID, actualpriorseconds, full127model/97optimizer/CPU+CUDA+numpy+pythonRNG plus CPU samplerstream, complete pendingBO3 and frozenhistory. Never rerun freshinitializer or close to rename the samevariable.',
        'new_resource_profile':'After forward policy/state activation, bind2CPU/32GiB profile and require actual kernelcaps at startup. Current first stays2CPU/4GiB.',
        'capacity':'Server7.09GB installedprivatevenv +3.03GB jobs; no .whl or knownTorchdigest cache was found. Never remove installedlibraries or protectedTR04 eeb534 full31history/twoCP. Before derivedpending hardlinks, measure logicalgrowth and reserve192MiB writer margin. If needed, exactfull localarchive +ownUID/realpath/hash proof may permit retiring obsolete CPUengineering serializationfixture replicas in terminal b4d517/b6aa1f/afc365; preserve immutable inputstage blobs and any active fixture references. Metadata inventory alone authorizes no retirement.'},
    'next_action':'Collect SAME exec59801 and exactunit868ff0-44 first. No parallel heavyjob or freshreset. TwoPPO actually16523decisions/104completeBO3/132appliedminibatches/noKLskip; actualCPU/GPUcurrent-policy parity passedbeforebothoptimizers, includingnonzerovalue. At10:19UTC v2pending3948/next130, generation8; target32768 incomplete andno independentstrength evidence. GPU6foreigncontext intermittentlyobserved: CPU continues, GPUoptimizers mustcooperativelywait. Oncleancomplete-target termination materialize/export actualweights,50BO3smoke then fixed240BO3screen and conditional800confirmation onlyunder originalrule. After terminal/leaseclear applypending180CPU seconds onlyonce; forwardactivate latestuser perGPUCPU/RAMprofile with oldreceiptchain andalloldcounters preserved. If firstpartial, only exactoriginalsecond after fullsourcevalidation andsafe capacity; no freshreset/thirdattempt. Keep finalpools/anchor/reserves/thresholds protected; noKaggle until allfinal/LinuxCPU andonlinegates proven.'})
print({'run_id':rid,'actual_local_process_alive':True,'exec_session':59801,'progress':progress})
