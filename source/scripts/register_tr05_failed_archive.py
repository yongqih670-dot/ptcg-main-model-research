"""Preserve the exhausted TR05 source, without creating a training attempt."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state)
source=root/'runs/20261025T182519Z_tr05-original-second-attempt_e484cb'
observation=read_json(source/'terminal-metadata-observation.json')
if not observation['archive_terminal_admissible_now']:raise RuntimeError('Source not currently terminal')
identity='TR05_FAILED_ATTEMPT_ARCHIVE'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Recover existing registered archive')
base=read_json(source/'config.json');index=observation['files']['checkpoint-commits/index.json']['data'];point=index['commits'][-1]
if point['cursor']!={'version':1,'trained_decisions':8283,'next_series_id':56}:raise ValueError('Reinspect unexpected committed progress')
config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file']}
config.update(job_kind='server_artifact_archive',hypothesis_id=identity,source_run_id=source.name,
    server_read_only=True,workers=1,maximum_attempts=1,archive_source_sha256=sha256(root/'ptcg_lab/server_archive.py'),
    source_terminal_evidence={'path':(source/'remote-terminal.json').relative_to(root).as_posix(),'sha256':sha256(source/'remote-terminal.json')},
    lossless_wire_compression=True,
    required_hashes={'checkpoint-commits/index.json':observation['files']['checkpoint-commits/index.json']['sha256'],
        point['checkpoint']['path']:point['checkpoint']['sha256'],
        'failure.json':observation['files']['failure.json']['sha256'],
        'training-manifest.raw.json':sha256(source/'remote-training-manifest.json')},
    primary_change='Read-only full preservation of failed TR05 source: committed model, both recovery points, all complete/incomplete trajectories, partial writes, monitor/control logs and metadata. No new training or source cleanup.',
    success_criteria='Every terminal owned source output returned with full raw SHA and local fsync; preserve published v1/8283 and all56 BO3. Stop remains failure, no TR05 attempt renewal or strength qualification.')
cp=root/'configs/tr05-failed-attempt-archive.json';atomic_json(cp,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['server_artifact_archive'],'maximum_attempts':1,'requested_wall_seconds_max':900,
    'config_hashes':[canonical_hash(config)],'no_training_attempt_or_source_cleanup':True}
pr=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(pr,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
row=state['research_stage']['hypotheses']['TR05'];row.update(remaining_original_training_attempts=0,original_training_attempts_consumed=2)
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
validate_shared_server_job(root,config,state)
state.update(updated_at=utcnow(),current_phase='TR05_TERMINAL_FAILURE_FULL_ARCHIVE_REGISTERED',
    next_action='Run900s CPU read-only full source archive. Analyze publishedv1/8283 versus32768target and512KiB log exhaustion, then closeTR05invalid preserving2attempts/4894s and validstreak3. Fix future journal capacity and actualIO before a genuinely distinct hypothesis; no thirdTR05/relabel.')
state['hybrid_execution']['remote_training_active']=False
atomic_json(sp,state)
c=read_json(root/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),goal_status='active',goal_complete=False,
    current_phase=state['current_phase'],active_run_id=None,active_exec_session_id=None,active_job_identity=None,gpu_training_currently_active=False,
    TR05_original_attempts_exhausted=True,TR05_third_attempt_allowed=False,TR05_actual_failure=observation['files']['failure.json'],
    next_action=[state['next_action']],budgets_as_of=state['budget_used'])
atomic_json(root/'research/autonomy/latest-continuation.json',c)
print({'config':str(cp),'archive_wall_seconds_max':900,'source':source.name,'training_attempts_remaining':0,'no_GPU_or_new_scientific_run':True})
