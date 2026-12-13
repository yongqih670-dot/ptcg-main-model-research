"""Reuse complete native evidence; authorize no scientific engineering parent."""
from pathlib import Path
import datetime,json,shutil,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101';F=D/'recovery-20261102'
s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR15']
assert not s.get('active_job') and not s.get('active_run_id') and not (D/'executor.lock').exists()
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
validate_no_unreconciled_remote(R,s)
RID=phase['engineering_recovery']['source_run_id'];run=R/'runs'/RID;lease=read_json(run/'remote-job.json')
assert phase['engineering_recovery']['status']=='terminal_verified_completion_pending'
assert len(phase['engineering_run_ids'])==5 and not phase['training_run_ids']
archive=F/'before-next-launch';archive.mkdir(exist_ok=True)
for name in ['executor-source-manifest.json','framework-v3-native-manifest.json','native-template.json',
             'finite-controller.log','executor-progress.json','FINITE_LAUNCH_RECEIPT.json','executor-CPU-accounting.json']:
 p=D/name
 if p.exists() and not (archive/name).exists():shutil.copyfile(p,archive/name)
def ref(path):return {'path':path.relative_to(R).as_posix(),'sha256':sha256(path)}
capacity=read_json(F/'capacity.json');assert capacity['server_fits_engineering_plus_science_forecast_18GiB']
template=read_json(D/'native-template.json')
choices=[]
for row in capacity['server']['GPU']:
 i,uuid,used,free,total,util=map(str.strip,row.split(','));i=int(i)
 if i in (4,5,6,7) and float(free)>=6144:
  idle=float(used)<=64 and float(util)<=1
  choices.append((idle,{6:4,7:3,4:2,5:1}[i] if idle else float(free),i,uuid))
if not choices:raise RuntimeError('No authorized GPU has measured capacity')
_,_,template['gpu_index'],template['gpu_uuid']=max(choices)
template['gpu_preflight_evidence']=ref(F/'capacity.json')
files=trial_source_files(R,R,template);manifest=read_json(archive/'framework-v3-native-manifest.json')
old_sources=manifest['runtime_sources']
manifest.update(at=utcnow(),runtime_sources={name:sha256(R/name) for name in sorted(files)},
                prior_native_manifest=ref(archive/'framework-v3-native-manifest.json'))
atomic_json(D/'framework-v3-native-manifest.json',manifest)
template['framework_v3_manifest']=ref(D/'framework-v3-native-manifest.json');atomic_json(D/'native-template.json',template)
reports={name:sha256(run/'remote-results'/name) for name in ['TR15-native-collect.json','derived-gpu-bootstrap.json','derived-gpu-restore.json']}
collected=read_json(run/'remote-results/TR15-native-collect.json')
assert collected['complete'] and collected['version']==41 and not collected['partial_PPO']
assert collected['zero_update_GPU_comparison']['same_GPU_fresh_process_rng_and_outputs_exact']
old_parent=read_json(R/phase['latest_full_state_audit']['path'])
scope={'source_run_id':RID,'source_index_sha256':phase['engineering_recovery']['source_v2_index_sha256'],
       'source_latest_point':phase['engineering_recovery']['latest_point'],'reused_reports':reports,
       'pristine_parent_semantic_sha256':old_parent['latest_parent_semantic_sha256'],
       'pristine_parent_source_run_id':phase['latest_full_state_source'],'pristine_parent_proof':phase['latest_full_state_audit'],
       'zero_scientific_credit':True,'continue_only_the_disposable_positive_partial_state':True}
diff={'at':utcnow(),'authority':phase['authority'],'source_run_id':RID,'source_v2_index_sha256':scope['source_index_sha256'],
      'latest_point':scope['source_latest_point'],'scientific_credit':0,'scientific_parent_unchanged':phase['latest_full_state_source'],
      'root_cause':'Same PID/start-ticks WaitRecorder recreated by sequential engineering controls reset cumulative credit.',
      'fix':'One identity-bound cumulative WaitRecorder per process/run/epoch; existing fail-closed clock checks remain.',
      'tests':'16 active-clock tests passed, including repeated controls and preserved failure protections.',
      'changed_runtime_sources':sorted(name for name in files if sha256(R/name)!=old_sources.get(name)),
      'reuse_only_completed_zero_update_and_complete_BO3_evidence':scope,
      'remaining_tests':['exact current CUDA model/optimizer/all RNG/permutation','real next PPO batch vs same-state uninterrupted repeat',
       'partial-state frozen opponent preserved','complete update refresh then new whole BO3','two final cold points','full original-byte archive ACKs'],
      'duplicate_full_graph_reads_removed_from_metadata_only_stage_checks':True,
      'finite_engineering_window_seconds':5400,'old_tickets_attempts_and_costs_not_reset':True,
      'same_scientific_raw_charged_local_postflight_avoids_extra_engineering_raws':True}
atomic_json(F/'ENGINEERING_COMPLETION_DIFFERENCE.json',diff)
source_v2={'index_sha256':scope['source_index_sha256'],'point':scope['source_latest_point']}
replacement={'source_run_id':RID,'source_v2':source_v2,'source_point':source_v2['point'],
 'source_state_audit':ref(F/'ENGINEERING_COMPLETION_DIFFERENCE.json'),
 'existing_restore_source':{'run_id':RID,'manifest_sha256':sha256(run/'remote-training-manifest.json'),'identity':lease['identity'],
        'lease_epoch':lease['lease_epoch'],'cursor':source_v2['point']['cursor']},
 'source_remote_evidence':{n:sha256(run/'remote-results'/n) for n in ['recovery-v2.json','payload-config.json','league.json','progress.json']},
 'source_evidence':{n:sha256(run/n) for n in ['metrics.json','attempts.json','remote-training-manifest.json','remote-job.json','remote-terminal.json'] if (run/n).exists()},
 'source_inflight':None,'complete_postcheckpoint_tail':None,'TR15_engineering_recovery':scope,
 'engineering_only':True,'TR15_native_acceptance':True,'training_wall_seconds':5400,'reserved_future_bytes':2*2**30}
atomic_json(F/'engineering-completion-configuration.json',replacement)
phase['engineering_completion_configuration']=ref(F/'engineering-completion-configuration.json')
phase['framework_startup_repair']={'sequence':3,'reference':ref(F/'ENGINEERING_COMPLETION_DIFFERENCE.json')}
phase['remote_configuration_template']=ref(D/'native-template.json');phase['latest_capacity']=ref(F/'capacity.json')
phase['engineering_recovery']['status']='completion_configured_full_native_gate_still_required'
phase['scientific_training_started']=False
# Book current interactive repair work, excluding overnight idle time.
began=datetime.datetime.fromisoformat('2026-11-02T02:23:34+00:00')
seconds=(datetime.datetime.now(datetime.timezone.utc)-began).total_seconds()
charge=F/'PREPARATION_CPU_ACCOUNTING.json';assert not charge.exists()
atomic_json(charge,{'at':utcnow(),'CPU_seconds':seconds,'charged_once':True,'overnight_idle_not_a_job':True,
 'interval_start':began.isoformat(),'method':'current recovery preparation wall; no controlled job overlapped'})
s['budget_used']['cpu_job_wall_hours']+=seconds/3600
phase['current_recovery_preparation_CPU_accounting']=ref(charge);s['updated_at']=utcnow()
atomic_json(R/'research/autonomy/state.json',s)
for name in ['finite-controller.log','FINITE_LAUNCH_RECEIPT.json']:
 p=D/name
 if p.exists():assert p.resolve().is_relative_to(D.resolve());p.unlink()
sources=read_json(archive/'executor-source-manifest.json');sources.update(at=utcnow())
sources['files']={name:sha256(R/name) for name in sources['files']}
sources['files'][(F/'engineering-completion-configuration.json').relative_to(R).as_posix()]=sha256(F/'engineering-completion-configuration.json')
atomic_json(D/'executor-source-manifest.json',sources)
atomic_json(F/'READY.json',{'at':utcnow(),'new_scientific_decisions':0,'engineering_raws_remaining_before_launch':8-len(phase['engineering_run_ids']),
 'GPU_hours_remaining':20-(s['budget_used']['gpu_job_wall_hours']-phase['baseline_budget_used']['gpu_job_wall_hours']),
 'CPU_hours_remaining':8-(s['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours']),
 'old_CPU_receipt_immutable_copy':ref(archive/'executor-CPU-accounting.json'),'selected_GPU':template['gpu_index']})
print(read_json(F/'READY.json'))
