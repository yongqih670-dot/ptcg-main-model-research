"""Bind exact lossless local maintenance after the sole live heavy job finishes."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

ap=argparse.ArgumentParser();ap.add_argument('kind',choices=['forensic','prefixes']);a=ap.parse_args()
p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current heavy job first; no parallel maintenance')
validate_no_unreconciled_remote(p,s)
variant='forensic_replicas' if a.kind=='forensic' else 'public_download_prefixes'
identity='LOCAL_FORENSIC_REPLICA_TIERING' if a.kind=='forensic' else 'LOCAL_PUBLIC_DOWNLOAD_PREFIX_RETIREMENT'
if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('An existing maintenance scope must be recovered, never reset')
inspection=p/'research/autonomy/engineering'/('local-forensic-replica-readonly-20261026.json' if a.kind=='forensic' else 'local-public-prefix-readonly-20261026.json')
proof=read_json(inspection)
if proof.get('any_file_removed') is not False or not proof.get('inspection_only'):raise ValueError('Actual read-only inspection evidence is required')
module='ptcg_lab/local_forensic_retirement.py' if a.kind=='forensic' else 'ptcg_lab/local_fragment_retirement.py'
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
names=['ptcg_lab/local_cache_retirement.py',module,'ptcg_lab/evidence_tiering.py','ptcg_lab/tensor_io.py',
       'ptcg_lab/archive_ack.py','ptcg_lab/archive_compressed.py','ptcg_lab/io.py','scripts/run_experiment.py']
c={'project_path':str(p),'job_kind':'local_cache_retirement','retirement_variant':variant,'hypothesis_id':identity,
   'workers':1,'maximum_attempts':1,'engineering_only':True,'model_selection_forbidden':True,
   'retirement_module_sha256':sha256(p/module),'execution_sources':{n:sha256(p/n) for n in names},
   'inspection_evidence':ev(inspection),'primary_change':('Tier only fully redundant tensor copies inside three closed invalid forensic archives; retain primary raw/gzip originals and publish strict read-through index before retirement.' if a.kind=='forensic' else 'Retire only two obsolete public download prefixes after full retained-wheel and complete-prefix equality and real OS owner/canonicalpath verification.'),
   'success_criteria':'Every original byte remains reconstructible exactly; whole hashes, original metadata, cost/attempt/stop records, full source code and primary model weights unchanged; no budget ceiling/meter revision or scientific run.'}
if a.kind=='forensic':
    expected=proof['exact_reconstructible_logical_bytes'];count=len(proof['rows']);seconds=600
    for old in ['TR04','TR05','TR06']:
        row=s['research_stage']['hypotheses'][old]
        if row['status']!='invalid' or row.get('remaining_original_training_attempts')!=0:raise ValueError('All three source hypotheses must remain closed')
else:
    if not all(r['prefix_equal'] for r in proof['rows']):raise ValueError('Every prefix must have exact retained bytes')
    expected=sum(r['bytes'] for r in proof['rows']);count=len(proof['rows']);seconds=180
cp=p/'configs'/('local-forensic-replica-tiering.json' if a.kind=='forensic' else 'local-public-prefix-retirement.json');atomic_json(cp,c)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,
   'max_raw_runs':1,'allowed_job_kinds':['local_cache_retirement'],'maximum_attempts':1,'requested_wall_seconds_max':seconds,
   'config_hashes':[canonical_hash(c)],'expected_files':count,'expected_redundant_logical_bytes':expected,
   'inspection_evidence':ev(inspection),'actual_identity_and_lossless_readback_tests':ev(p/'research/autonomy/engineering/lossless-local-tiering-tests-20261026.log'),
   'source_snapshot':'Complete executed controller code; unused agent model assets omitted only for this exact maintenance role.',
   'scientific_raw_runs_added':0,'all_sources_verified_before_first_unlink':True,
   'no_directory_deletion_or_permission_changes':True,'old_budget_usage_and_stop_decisions_preserved':True}
pr=p/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(pr,plan)
s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(p,c,read_json(p/'research/autonomy/policy.json'),s,False,False)
s.update(updated_at=utcnow(),current_phase=identity+'_REGISTERED',
    next_action=f'Run only the registered single{seconds}s localCPU maintenance through controlledrunner, after terminal remote proof. Preserve all original bytes, scientific data and fixed artifact accounting.')
atomic_json(sp,s);print({'config':str(cp),'wall_seconds':seconds,'files':count,'redundant_logical_bytes':expected,'research_runs_added':0})
