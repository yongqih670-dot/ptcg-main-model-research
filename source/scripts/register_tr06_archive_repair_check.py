"""One real-data Windows archive/forensic acceptance, without training."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active archive first')
validate_no_unreconciled_remote(root,s)
archive=root/'runs/20261025T211209Z_tr06-archive_5deb4f';metrics=read_json(archive/'metrics.json')
if not metrics.get('complete') or metrics['archived_files']!=58:raise ValueError('Actual full original archive required')
identity='TR06_ACTUAL_WINDOWS_ARCHIVE_REPAIR'
if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('Recover existing real-data check')
index=read_json(archive/'archive/checkpoint-commits/index.json');point=index['commits'][-1]
config={'project_path':str(root),'job_kind':'compact_audit','audit_variant':'windows_archive_paths',
    'hypothesis_id':identity,'workers':1,'maximum_attempts':1,'source_archive_run_id':archive.name,
    'source_archive_receipts_sha256':sha256(archive/'file-receipts.json'),
    'published_recovery_objects':[point['checkpoint'],point['prefix']],
    'primary_change':'ActualWindows longest-path RAW/gzip publication, full originalSHA reconstruction, repeated/conflictingACKs using actualTR06 checkpoint/prefix. Full frozen failedsource forensic read; no PPO.',
    'success_criteria':'Every actuallongpath>300chars roundtrips; validreceipts unchanged on replay and conflictsrejected. Full58rawfiles/full127actor/zerooptimizer/completeBO3/zerooracle verified; originalattemptsnotrenewed.'}
cp=root/'configs/tr06-actual-windows-archive-repair.json';atomic_json(cp,config)
pr=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,
    'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,'allowed_job_kinds':['compact_audit'],
    'maximum_attempts':1,'maximum_total_wall_seconds':180,'config_hashes':[canonical_hash(config)],
    'local_tests':{'path':'research/autonomy/engineering/windows-archive-long-path-tests-20261026.log',
        'sha256':sha256(root/'research/autonomy/engineering/windows-archive-long-path-tests-20261026.log'),'passed':40}})
s['research_stage']['engineering_tasks']['TR06_FAILED_ATTEMPT_ARCHIVE'].update(status='completed',
    result_evidence={'path':(archive/'metrics.json').relative_to(root).as_posix(),'sha256':sha256(archive/'metrics.json')})
s['research_stage']['engineering_tasks'][identity]={'status':'registered','run_ids':[],'diagnostic':False,
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),s,False,False)
s.update(updated_at=utcnow(),current_phase='TR06_REAL_WINDOWS_ARCHIVE_CHECK_REGISTERED')
atomic_json(sp,s);print({'config':str(cp),'wall_seconds_max':180,'training_updates_allowed':0})
