"""Register the one bounded local audit only after the original first is terminal."""
import argparse,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.tr09_recovery_analysis import FIRST
from ptcg_lab.stage_control import validate_stage_job,validate_activation
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--archive-run',required=True);args=parser.parse_args()
    p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp);policy=read_json(p/'research/autonomy/policy.json')
    if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current heavy job first')
    validate_activation(p,policy,s);validate_no_unreconciled_remote(p,s)
    h=s['research_stage']['hypotheses']['TR09'];first=p/'runs'/FIRST
    if h['status']!='started' or h['run_ids']!=[FIRST]:raise ValueError('Only original first TR09 with its unspent second attempt may be audited')
    plan=read_json(p/h['preregistration_path'])
    if (plan['training_attempts_max'],plan['training_wall_seconds_max'])!=(2,14400):raise ValueError('Original attempt scope changed')
    attempts=read_json(first/'attempts.json')
    if len(attempts)!=1 or attempts[0]['status']!='checkpointed' or attempts[0]['exit_code']!=0:raise ValueError('One actual clean first attempt required; no failure reinterpretation')
    archive=(p/'runs'/args.archive_run).resolve()
    if archive.parent!=p/'runs':raise ValueError('Archive outside project')
    m=read_json(archive/'metrics.json')
    if not m.get('complete') or not m.get('all_files_hash_verified_and_fsynced_locally') or m['source_run_id']!=FIRST:raise ValueError('Complete original coldarchive required')
    identity='TR09_FIRST_CLEAN_RECOVERY_AUDIT'
    if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('Recover the existing audit; no extra allowance')
    c={'job_kind':'compact_audit','audit_variant':'tr09_clean_checkpoint_recovery','hypothesis_id':identity,
        'project_path':str(p),'workers':1,'maximum_attempts':1,'engineering_only':True,'model_selection_forbidden':True,
        'archive_run_id':archive.name,'archive_receipts_sha256':sha256(archive/'file-receipts.json'),
        'primary_change':'Read-only full originalTR09 clean checkpoint/cold+onlinearchive/model/optimizer/RNG/pending/history audit. Numeric fixture onlyforrecovery, nevernewtrainingdata.',
        'success_criteria':'Actual alloriginalSHA,127tensor/optimizer/RNG,completepending/consumedBO3,allhistory,240smax. Preserve originalspenttime andone unstarted second; nofreshinitializer/third/rename orstrengthclaim.'}
    cp=p/'configs/tr09-first-clean-recovery-audit.json';atomic_json(cp,c);pr=p/f'research/autonomy/preregistrations/{identity}.json'
    atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
        'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':['compact_audit'],'requested_wall_seconds_max':240,'config_hashes':[canonical_hash(c)]})
    s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
        'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
    validate_stage_job(p,c,policy,s,False,False)
    s.update(updated_at=utcnow(),current_phase='TR09_ORIGINAL_CLEAN_RECOVERY_AUDIT_REGISTERED',next_action='Runone240s localfullcoldaudit. Onlyifcomplete actualfullstate/pending/reference proof passes, prepareidentityboundoriginalsecondTR09. Never repeatfreshinitializer or restartclosedTR04-08.')
    atomic_json(sp,s);print({'config':str(cp),'original_first_seconds':attempts[0]['seconds'],'actual_recovery_audit_executed':False})


if __name__=='__main__':main()
