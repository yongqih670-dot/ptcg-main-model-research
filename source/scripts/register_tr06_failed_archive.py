"""Preserve the exhausted entropy experiment's exact terminal artifacts."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,s)
source=root/'runs/20261025T205753Z_tr06-original-second-entropy001_9dc27b';obs=read_json(source/'terminal-metadata-observation.json')
if not obs['archive_terminal_admissible_now']:raise RuntimeError('Same-source terminal proof is required')
identity='TR06_FAILED_ATTEMPT_ARCHIVE'
if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('Recover existing archive, no duplicated task')
base=read_json(source/'config.json');config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file']}
required={name:obs['files'][name]['sha256'] for name in ['failure.json','progress.json','checkpoint-commits/index.json']}
required['training-manifest.raw.json']=sha256(source/'remote-training-manifest.json')
config.update(job_kind='server_artifact_archive',hypothesis_id=identity,source_run_id=source.name,
    server_read_only=True,workers=1,maximum_attempts=1,archive_source_sha256=sha256(root/'ptcg_lab/server_archive.py'),
    source_terminal_evidence={'path':(source/'remote-terminal.json').relative_to(root).as_posix(),'sha256':sha256(source/'remote-terminal.json')},
    lossless_wire_compression=True,required_hashes=required,
    primary_change='Read-only full preservation after local Windows archive long-path failure: source127tensors/RNG, complete and incomplete trajectories, checkpoints, monitor/control/engine logs. No training or cleanup.',
    success_criteria='All terminal own source outputs returned with full rawSHA and fsync; TR06 remains incomplete with two attempts consumed; preserve full initialactor and real first4BO3; never treat as entropy-strength evidence.')
cp=root/'configs/tr06-failed-archive.json';atomic_json(cp,config)
pr=root/'research/autonomy/preregistrations'/f'{identity}.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['server_artifact_archive'],'maximum_attempts':1,'requested_wall_seconds_max':900,
    'config_hashes':[canonical_hash(config)],'no_training_attempt_renewal':True})
s['research_stage']['engineering_tasks'][identity]={'status':'registered','run_ids':[],'diagnostic':False,
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),s,False,False);validate_shared_server_job(root,config,s)
s.update(updated_at=utcnow(),current_phase='TR06_FULL_FAILURE_ARCHIVE_REGISTERED',next_action='Run read-only full TR06 archive; then actual longest-path archive publication/ACK check, close invalidTR06 with unchangedstreak3, choose distinct science. No thirdTR06attempt.')
atomic_json(sp,s);print({'config':str(cp),'wall_seconds_max':900,'training':False})
