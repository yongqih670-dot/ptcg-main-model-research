"""Explicit additional engineering repair, without renewing any old attempt."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current job first')
validate_no_unreconciled_remote(root,s)
prior=root/'runs/20261025T202234Z_local-install-cache-retirement-repair_a03ae4';a=read_json(prior/'attempts.json')
if len(a)!=1 or a[0]['status']!='failed' or 'Local cache read deadline' not in (prior/'stderr-01.log').read_text():
    raise ValueError('Different failure requires review')
identity='LOCAL_VERIFIED_CACHE_TRANSACTION_FINALIZATION'
if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('Finalization already registered')
old=read_json(prior/'config.json')
config={k:old[k] for k in ['project_path','owner_sid_sha256','runs_container_owner_sid_sha256','wheel_sha256']}
config.update(job_kind='local_cache_finalize',hypothesis_id=identity,workers=1,maximum_attempts=1,
    verified_transaction_run_id=prior.name,prior_evidence_sha256={n:sha256(prior/n) for n in
        ['config.json','attempts.json','verified-retirement-manifest.json','retired-files.jsonl','retirement-intent.json']},
    primary_change='Finalize only817 remaining fully verified publicinstallcache members; reuse frozen complete verification proof, freshly rehash recoverywheel and eachremainingfile before exactunlink.',
    success_criteria='No scientific data, old evidence, directories or foreignfiles deleted; remaining cache exactlyrecoverable from unchanged retainedwheel.')
review=root/'research/autonomy/engineering/local-cache-timeout-root-cause-20261026.json'
atomic_json(review,{'at':utcnow(),'prior_run':prior.name,'prior_seconds_charged':a[0]['seconds'],
    'cause':'Original15min admission underestimated per-file Windows OSownership traversal plus all11842 full member reads and per-file fsync. Complete verification succeeded; commit timed out after11025files/84670858B.',
    'old_original_900s_allocation_closed_failed':True,'old_attempts_and_time_not_renewed_or_credited':True,
    'forward_engineering_allocation_additional_seconds':600,'reason':'Ordinary repair explicitly staged as finalization of already persisted fullproof, rather than rerunning11842member verification. No research hypothesis/sample/attempt/stop/budget limit changes.',
    'remaining_files':817,'remaining_bytes':1541246778,'read_pacing_MiB_per_second_max':16,
    'all_previous_failures_and_scientific_invalid_decisions_remain':True})
cp=root/'configs/local-verified-cache-finalization.json';atomic_json(cp,config)
pr=root/'research/autonomy/preregistrations'/f'{identity}.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'allowed_job_kinds':['local_cache_finalize'],'maximum_attempts':1,'maximum_total_wall_seconds':600,
    'config_hashes':[canonical_hash(config)],'root_cause_review':{'path':review.relative_to(root).as_posix(),'sha256':sha256(review)},
    'separate_forward_engineering_allocation_no_old_scope_reset':True})
s['research_stage']['engineering_tasks'][old['hypothesis_id']].update(status='failed',terminal_failure={'path':str((prior/'attempts.json').relative_to(root)).replace('\\','/'),'sha256':sha256(prior/'attempts.json')})
s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),s,False,False)
s.update(updated_at=utcnow(),current_phase='VERIFIED_LOCAL_CACHE_TRANSACTION_FINALIZATION',
    next_action='Finalize known verified cache transaction in explicitadditional600s engineeringallocation; then newscientificTR06 entropy-only from originalH002. LocalLinux setup deferred until candidate deployment.')
atomic_json(sp,s)
print({'config':str(cp),'additional_engineering_seconds_max':600,'old_scope_remains_failed':True})
