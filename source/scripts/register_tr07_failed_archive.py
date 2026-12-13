"""Preserve both exhausted TR07 attempts without renewing training."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current job first')
validate_no_unreconciled_remote(p,s)
identity='TR07_FAILED_ATTEMPT_ARCHIVE'
if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('Recover existing scope; never reset it')
h=s['research_stage']['hypotheses']['TR07']
if h.get('remaining_original_training_attempts')!=0 or len(h['run_ids'])!=2:raise ValueError('Both original scientific attempts must be consumed')
source=p/'runs'/h['run_ids'][-1];terminal=read_json(source/'remote-terminal.json')
if terminal.get('terminal_proof_kind')!='exact_invocation_systemd_journal' or terminal['journal_terminal_proof']['Result']!='exit-code':raise ValueError('Exact positive failed terminal proof required')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
base=read_json(source/'config.json');c={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file']}
c.update(job_kind='server_artifact_archive',hypothesis_id=identity,source_run_id=source.name,
    server_read_only=True,workers=1,maximum_attempts=1,archive_source_sha256=sha256(p/'ptcg_lab/server_archive.py'),
    source_terminal_evidence=ev(source/'remote-terminal.json'),lossless_wire_compression=True,
    required_hashes={'training-manifest.raw.json':sha256(source/'remote-training-manifest.json')},
    primary_change='Read-only full TR07 terminal output archive after exact invocation journal closure. No new PPO, sampling, cleanup or scientific attempt.',
    success_criteria='Full raw SHA, fsync and immutable inventory of checkpoint, orphan/pending complete BO3, resource logs and recovery history. No strength claim or attempt reset.')
cp=p/'configs/tr07-failed-archive.json';atomic_json(cp,c)
pr=p/'research/autonomy/preregistrations'/f'{identity}.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'allowed_job_kinds':['server_artifact_archive'],'maximum_attempts':1,'requested_wall_seconds_max':1800,
    'config_hashes':[canonical_hash(c)],'no_training_attempt_renewal':True,'positive_terminal_evidence':ev(source/'remote-terminal.json')})
s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
for key in ['LOCAL_FORENSIC_REPLICA_TIERING','LOCAL_PUBLIC_DOWNLOAD_PREFIX_RETIREMENT']:
    task=s['research_stage']['engineering_tasks'][key];out=p/'runs'/task['run_ids'][-1]/'metrics.json'
    if not read_json(out).get('complete'):raise ValueError('Actual completed local maintenance required')
    task.update(status='completed',completed_at=utcnow(),result_evidence=ev(out))
validate_stage_job(p,c,read_json(p/'research/autonomy/policy.json'),s,False,False);validate_shared_server_job(p,c,s)
s.update(updated_at=utcnow(),current_phase='TR07_FULL_FAILURE_ARCHIVE_REGISTERED',
    next_action='Run bounded read-only1800s terminal TR07 archive; audit actual checkpoint and full trajectories; close invalid with two attempts consumed, then select a genuinely different hypothesis.')
atomic_json(sp,s)
latest=p/'research/autonomy/latest-continuation.json';old=read_json(latest)
history=p/'research/autonomy/continuation-history'/('20261026-before-TR07-terminal-archive.'+sha256(latest)[:16]+'.json');atomic_json(history,old)
atomic_json(latest,{'at':utcnow(),'goal_status':'active','goal_complete':False,'authoritative_state':'research/autonomy/state.json',
    'history_preserved':ev(history),'current_phase':s['current_phase'],'active_run_id':None,'active_exec_session_id':None,
    'TR07_terminal_evidence':ev(source/'remote-terminal.json'),'TR07_remaining_original_attempts':0,
    'conservative_full_authorized_cap_charged':True,'budget_snapshot':s['budget_used'],
    'all_107_tiered_forensic_files_full_SHA_readback':ev(p/'research/autonomy/engineering/lossless-tiering-actual-full-readback-20261026.json'),
    'next_action':s['next_action'],'champion_unchanged':s['champion_run_id']})
print({'config':str(cp),'seconds_max':1800,'server_read_only':True,'new_scientific_attempt':False})
