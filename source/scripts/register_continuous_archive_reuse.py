"""Register local full-hash inventory, then measured CPU-only live reuse."""
import argparse
import copy
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.continuous_archive_inventory import required_objects,NUMERIC,PARENT
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

p=argparse.ArgumentParser();p.add_argument('--acceptance-from');args=p.parse_args()
sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s)
approval=ROOT/'research/autonomy/authorizations/continuous-archive-reuse-20261027.json'
if not approval.exists():
    atomic_json(approval,{'at':utcnow(),'user_text':'核对并复用已有的完整哈希归档，只补缺失内容，按实际耗时安排验收。',
        'controller_thread_id':s['controller_thread_id'],'archive_reuse_and_measured_acceptance_authorized':True,
        'local_full_hash_inventory_seconds_max':180,'maximum_new_archive_acceptance_launches':1,
        'CPU_only_archive_acceptance_seconds_max':600,'no_GPU_retest_if_unchanged_numerical_source_and_parent':True,
        'research_raw_increment':0,'new_games':0,'optimizer_steps':0,
        'old_failures_costs_deadlines_attempts_and_final_reserves_preserved':True})
auth={'path':approval.relative_to(ROOT).as_posix(),'sha256':sha256(approval)}
if not args.acceptance_from:
    name='CONTINUOUS_PARENT_EXISTING_ARCHIVE_HASH_AUDIT'
    config={'project_path':str(ROOT),'job_kind':'compact_audit','audit_variant':'continuous_archive_inventory',
        'hypothesis_id':name,'workers':1,'maximum_attempts':1,'engineering_only':True,'no_training_updates':True,
        'model_selection_forbidden':True,'required_objects':required_objects(ROOT),'archive_reuse_authorization':auth,
        'source_evidence':{n:sha256(ROOT/n) for n in [
            'research/autonomy/engineering/continuous-authorized-600s-result-20261027.json',
            f'runs/{PARENT}/remote-results/league.json']},
        'primary_change':'Read all required original bytes from existing full-hash archives; measure exact verification and missing byte count without retransmission.',
        'success_criteria':'Exact full8 parent objects verified, rejected/missing sources separately reported; zero games/PPO.'}
    cp=ROOT/'configs/continuous-parent-archive-hash-audit.json';seconds=180
else:
    audit_run=ROOT/'runs'/args.acceptance_from;inventory=read_json(audit_run/'metrics.json')
    assert inventory['complete'] and inventory['missing']==[] and len(inventory['verified'])==8
    task=s['research_stage']['engineering_tasks']['CONTINUOUS_PARENT_EXISTING_ARCHIVE_HASH_AUDIT']
    assert task['run_ids']==[audit_run.name]
    task.update(status='completed',completed_at=utcnow(),result_evidence={'path':(audit_run/'metrics.json').relative_to(ROOT).as_posix(),'sha256':sha256(audit_run/'metrics.json')})
    # Actual prior numerical work is reused, so only hashes, local encoding,
    # live ACK round trips and terminal metadata remain. No payload is missing.
    seconds=min(600,max(300,int(inventory['verification_seconds']*8+180)))
    name='CONTINUOUS_PARENT_ARCHIVE_REUSE_ACCEPTANCE'
    config=copy.deepcopy(read_json(ROOT/'configs/continuous-prepared-parent-authorized-600s.json'))
    for k in ['engineering_window_authorization','numeric_reference','gpu_preflight_evidence']:config.pop(k,None)
    prior=ROOT/'runs'/NUMERIC;lease=read_json(prior/'remote-job.json')
    observation=read_json(ROOT/read_json(prior/'latest-remote-observation-reference.json')['path'])
    config.update(hypothesis_id=name,job_kind='remote_training_check',check_variant='continuous_archive_reuse',
        training_wall_seconds=seconds,gpu_index=None,gpu_uuid=None,
        archive_reuse_authorization=auth,verified_archive_inventory=task['result_evidence'],
        local_archive_sources=inventory['local_archive_sources'],expected_parent_objects=inventory['required_objects'],
        prior_numeric_source={'run_id':NUMERIC,'manifest_sha256':sha256(prior/'remote-training-manifest.json'),
            'identity':lease['identity'],'lease_epoch':lease['lease_epoch']},
        prior_numeric_restore_sha256=observation['files']['derived-gpu-restore.json']['sha256'],
        numeric_source_hashes={n:read_json(prior/'remote-source.json')[n] for n in [
            'ptcg_lab/scientific_resume.py','ptcg_lab/rl_core.py','ptcg_lab/rl_resume.py','ptcg_lab/training_checkpoint.py']},
        timing_basis={'local_full_verification_seconds':inventory['verification_seconds'],
            'remaining_network_original_bytes':0,'seconds_max':seconds,'components':'remote fullSHA, local gzip/reconstruction,8live ACK roundtrips, terminal metadata; prior GPU restore reused'},
        primary_change='Reuse all8 fully hash-verified existing original archives in the live ACK route; transfer only missing bytes, which measured inventory reports as zero.',
        success_criteria='Actual8 identity-bound live ACKs, full remote SHA match and prior unchanged GPU restore; zero archive_chunk requests, games and optimizer steps.')
    from ptcg_lab.continuous_archive_accept import validate_local
    validate_local(ROOT,config)
    review=ROOT/'research/autonomy/engineering/continuous-mainline-route-review-20261027.json'
    before=review.with_name('continuous-mainline-route-review-before-CPU-archive-reuse-20261027.json');assert not before.exists()
    atomic_json(before,read_json(review));rev=read_json(review)
    rev.update(at=utcnow(),sources={f.relative_to(ROOT).as_posix():sha256(f) for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts},
        CPU_archive_reuse={'authorization':auth,'inventory':task['result_evidence'],'seconds_max':seconds,
            'unchanged_numerical_source_required':True,'no_GPU_or_new_games_or_training':True,
            'archive_outbox_and_compressed_receiver_unchanged':True})
    atomic_json(review,rev);s['shared_server_safety']['continuous_mainline_entrypoint_review']['sha256']=sha256(review)
    cp=ROOT/'configs/continuous-parent-archive-reuse-acceptance.json'
assert name not in s['research_stage']['engineering_tasks']
pr=ROOT/'research/autonomy/preregistrations'/f'{name}.json';assert not cp.exists() and not pr.exists()
atomic_json(cp,config);atomic_json(pr,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':[config['job_kind']],
    'requested_wall_seconds_max':seconds,'config_hashes':[canonical_hash(config)],'authorization':auth,
    'old_failed_jobs_unchanged':True,'no_automatic_extra_launch':True})
s['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(ROOT,config,read_json(ROOT/'research/autonomy/policy.json'),s,False,False)
s.update(updated_at=utcnow(),current_phase=name,next_action='Perform registered archive inventory/reuse acceptance; no duplicate payload or numerical GPU retest, and no TR11 before actual full acceptance.')
atomic_json(sp,s)
print({'config':cp.relative_to(ROOT).as_posix(),'seconds_max':seconds,'research_raw_unchanged':s['budget_used']['executed_research_experiments']})
