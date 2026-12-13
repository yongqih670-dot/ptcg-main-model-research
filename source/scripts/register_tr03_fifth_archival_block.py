"""Exact forward registration of closed TR03 series1024..1279."""
import difflib
import hashlib
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.archive_ack import publication_path
from ptcg_lab.evidence_tiering import TR03_SOURCE,owned_path
from ptcg_lab.local_cache_retirement import windows_security,identity
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job

sp=ROOT/'research/autonomy/state.json';state=read_json(sp)
assert not state.get('active_job') and not state.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
assert state['controller_thread_id']=='00000000-0000-0000-0000-eae5e339ca7f'
validate_no_unreconciled_remote(ROOT,state)
approval=ROOT/'research/autonomy/authorizations/TR03-fifth256-TR11-3CPU-500min-20261027.json'
assert not approval.exists()
atomic_json(approval,{'at':utcnow(),'source':'Direct latest human instruction in this chat',
    'user_text':'归档下一批已关闭的TR03轨迹1024–1279；沿用已验收的逐文件压缩、解压完整哈希、归档索引及可恢复后释放原件流程；模型、优化器、恢复点和实验记录保留。归档后即可开启TR11训练、CPU可占用至少3核、GPU/CPU训练时限可放宽到500分钟。',
    'archive_span_inclusive':[1024,1279],'archive_files_max':256,
    'archiver_unchanged':True,'archive_seconds_max':900,'measured_net_release_required':True,
    'start_existing_TR11_after_all_gates':True,'TR11_CPU_quota_cores':3,
    'TR11_training_wall_seconds_max':30000,'existing_hypothesis_and_cumulative_budget_still_tighten_effective_deadline':True,
    'new_scientific_attempts_added':0,'new_hypotheses_added':0,
    'all_old_failures_fees_raw_attempts_stops_and_final_reserves_preserved':True,
    'single_GPU_from_idle_authorized_4_to_7':True,'server_sole_write_root':'/srv/storage2/project_user/ptcg-hybrid-v3'})
name='TR03_CLOSED_FIFTH_256_TRAJECTORY_LOSSLESS_ARCHIVE'
assert name not in state['research_stage']['engineering_tasks']
source=ROOT/'runs'/TR03_SOURCE
original=read_json(ROOT/'research/autonomy/engineering/TR03-first256-consumed-trajectory-archival-inspection-20261026.json')
config=read_json(ROOT/'configs/tr03-consumed-fourth256-lossless-archive.json')
prior=ROOT/'runs/20261027T121330Z_continuous-capacity-tr03-fourth256_96d87f'
assert read_json(prior/'metrics.json')['actual_production_read_through_all_files_passed']
assert state['research_stage']['hypotheses']['TR03']['status']=='completed'
sid,owner=windows_security();tokens=original['trusted_execution_tokens']
assert hashlib.sha256(sid.encode()).hexdigest()==tokens['desktop']
catalog=read_json(ROOT/'research/autonomy/evidence-locations.json');rows=[]
for number in range(1024,1280):
    summary_path=source/'series'/f'{number:06d}.json';summary=read_json(summary_path)
    path=owned_path(ROOT,source/summary['trajectory_path'],tokens,owner)
    target=path.relative_to(Path(publication_path(ROOT))).as_posix()
    assert summary['series_id']==number and summary['statuses']==['DONE','DONE']
    assert 0<=int(summary['policy_version'])<32 and target not in catalog['objects']
    rows.append({'target':target,'bytes':path.stat().st_size,'sha256':summary['trajectory_sha256'],
        'file_identity':identity(path),'owner_token_sha256':hashlib.sha256(owner(path).encode()).hexdigest(),
        'summary_sha256':sha256(summary_path)})
assert sum(r['bytes'] for r in rows)<=3*2**30
before=(prior/'source/scripts/run_experiment.py').read_text();now=(ROOT/'scripts/run_experiment.py').read_text()
normalized=now.replace("                 or (config.get('job_kind')=='compact_audit' and config.get('audit_variant')=='continuous_archive_inventory')\n",'').replace("'continuous_parent_readiness',",'')
assert normalized==before,'Only the two previously reviewed local snapshot roles may differ'
for relative,digest in config['execution_sources'].items():
    if relative!='scripts/run_experiment.py':assert sha256(ROOT/relative)==digest
config['execution_sources']['scripts/run_experiment.py']=sha256(ROOT/'scripts/run_experiment.py')
proof=ROOT/'research/autonomy/engineering/TR03-fifth256-consumed-trajectory-archival-inspection-20261027.json'
cp=ROOT/'configs/tr03-consumed-fifth256-lossless-archive.json';pr=ROOT/'research/autonomy/preregistrations'/f'{name}.json'
assert not any(p.exists() for p in [proof,cp,pr])
transient=2*max(r['bytes'] for r in rows)+32*2**20
assert state['budget_used']['new_workspace_artifacts_gib']+transient/2**30<60
atomic_json(proof,{'at':utcnow(),'inspection_only':True,'metadata_only':True,'any_file_removed':False,
    'trusted_execution_tokens':tokens,'rows':rows,'protected_evidence':original['protected_evidence'],
    'source_closed_hypothesis':'TR03','raw_files':256,'raw_bytes':sum(r['bytes'] for r in rows),
    'span_inclusive':[1024,1279],'actual_archival_executed':False,'transient_forecast_bytes':transient,
    'reviewed_controller_changes':''.join(difflib.unified_diff(before.splitlines(True),now.splitlines(True)))})
config.update(hypothesis_id=name,inspection_evidence={'path':proof.relative_to(ROOT).as_posix(),'sha256':sha256(proof)},
    user_authorization={'path':approval.relative_to(ROOT).as_posix(),'sha256':sha256(approval)},
    primary_change='Lossless archival of exact closed TR03 consumed series1024-1279; full encoded/original/reconstructed hashes and durable catalog before owned single-file unlink.',
    success_criteria='All256 actual production read-through checks; measured net bytes released; model/optimizer/RNG/checkpoint/league/experiment records unchanged.')
atomic_json(cp,config);atomic_json(pr,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':['local_cache_retirement'],
    'requested_wall_seconds_max':900,'config_hashes':[canonical_hash(config)]})
state['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(ROOT,config,read_json(ROOT/'research/autonomy/policy.json'),state,False,False)
state.update(updated_at=utcnow(),current_phase='TR03_FIFTH256_ARCHIVE_REGISTERED',
    next_action='Run accepted256-file lossless archive<=900s, measure net release, then gate and start soleTR11 with3CPU and separately authorized runtime ceiling.')
atomic_json(sp,state)
print({'config':cp.relative_to(ROOT).as_posix(),'files':len(rows),'original_GiB':sum(r['bytes'] for r in rows)/2**30,
    'transient_MiB':transient/2**20,'archiver_unchanged':True})
