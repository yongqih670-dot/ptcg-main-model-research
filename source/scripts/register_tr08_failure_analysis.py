"""Register one read-only complete TR08 postmortem after its cold archive."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect live archive first')
validate_no_unreconciled_remote(p,s)
h=s['research_stage']['hypotheses']['TR08']
if len(h['run_ids'])!=2 or h.get('remaining_original_training_attempts')!=0:raise ValueError('Both original attempts must remain exhausted')
archive_task=s['research_stage']['engineering_tasks']['TR08_SECOND_TERMINAL_FULL_ARCHIVE'];archive=p/'runs'/archive_task['run_ids'][-1]
m=read_json(archive/'metrics.json')
if not m.get('complete') or not m.get('all_files_hash_verified_and_fsynced_locally') or m.get('archived_files')!=432:raise ValueError('Actual complete coldarchive required')
identity='TR08_FULL_FAILURE_ANALYSIS'
if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('Existing postmortem scope must be recovered')
c={'job_kind':'compact_audit','audit_variant':'tr08_failed_training_analysis','hypothesis_id':identity,'project_path':str(p),'workers':1,'maximum_attempts':1,'engineering_only':True,'model_selection_forbidden':True,
    'archive_run_id':archive.name,'archive_receipts_sha256':sha256(archive/'file-receipts.json'),'original_training_run_ids':h['run_ids'],
    'primary_change':'Readonly full432file sourceSHA; full127model97optimizer/RNG/3PPO24837; consumed51v2BO3,12committedv3pending and orphan167fulltrajectory. ActualCPU48decisionparity and previous/latestcheckpointreference mechanism.','success_criteria':'Classifyinvalid target32768notcompleted and2attemptsconsumed; preserveeverycompleteorphanbyte andallcosts; no modelselection, third or renamedcontinuation.'}
cp=p/'configs/tr08-full-failure-analysis.json';atomic_json(cp,c);pr=p/f'research/autonomy/preregistrations/{identity}.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,'allowed_job_kinds':['compact_audit'],'maximum_attempts':1,'requested_wall_seconds_max':180,'config_hashes':[canonical_hash(c)]})
s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
archive_task.update(status='completed',completed_at=utcnow(),result_evidence={'path':(archive/'metrics.json').relative_to(p).as_posix(),'sha256':sha256(archive/'metrics.json')})
validate_stage_job(p,c,read_json(p/'research/autonomy/policy.json'),s,False,False);s.update(updated_at=utcnow(),current_phase='TR08_FULL_FAILURE_FORENSICS_REGISTERED',next_action='Run180s localcoldpostmortem then closeinvalidTR08; no3rd. RepairACKlagtwo-pointreferencebarrier andactualacceptance before trulynewH002hypothesis.')
atomic_json(sp,s);print(cp)
