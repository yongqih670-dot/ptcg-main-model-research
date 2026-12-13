"""Bind the originally allowed second attempt after a clean resource stop."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active controller before registration')
validate_no_unreconciled_remote(root,state)
rid='20261025T174630Z_tr05-value-head-only_0d9af6';run=root/'runs'/rid
lease=read_json(run/'remote-job.json');config=read_json(run/'config.json')
attempts=read_json(run/'attempts.json')
if len(attempts)!=1:raise ValueError('Expected exactly one preserved original attempt')
validate_no_unreconciled_remote(root,{'remote_job':lease})
params={'run_id':rid,'identity':lease['identity'],'manifest_sha256':sha256(run/'remote-training-manifest.json')}
code='P='+repr(params)+r'''
import pathlib,os,json,hashlib,sys
root=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3');job=root/'jobs'/P['run_id']
for path in [root,root/'jobs',job]:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid():raise ValueError('Unowned/linked source')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256'] or json.loads((job/'identity.json').read_text())!=P['identity']:raise ValueError('Source identity changed')
sys.path.insert(0,str(job/'control'))
from ptcg_lab.retained_source import resolve
ticket=json.loads((job/'ticket.json').read_text())
resolve(root,ticket['project_id'],dict(P,lease_epoch=ticket['lease_epoch']))
files={}
for name in ['checkpoint-commits/index.json','league.json','progress.json','trial-metrics.json','inflight.json']:
 path=job/name
 if not path.exists():continue
 if path.is_symlink() or path.stat().st_uid!=os.getuid() or path.stat().st_size>512*1024:raise ValueError('Metadata envelope differs')
 raw=path.read_bytes();files[name]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'data':json.loads(raw)}
print(json.dumps({'files':files,'read_only':True}))
'''
result=subprocess.run(ssh_command(config),input=code,capture_output=True,text=True,timeout=30)
if result.returncode:raise RuntimeError('Read-only terminal source metadata failed: '+result.stderr[-400:])
metadata=json.loads(result.stdout);files=metadata['files'];progress=files['progress.json']['data']
if progress['stage']!='checkpointed_for_control' or progress['pending_decisions']!=3215 or progress['next_series_id']!=23 or progress['version']!=0:
    raise ValueError('Expected actual clean stopped TR05 cursor; do not invent recovery data')
if files['trial-metrics.json']['data'].get('complete'):raise ValueError('Complete training must be evaluated, not continued')
index=files['checkpoint-commits/index.json']['data'];point=index['commits'][-1]
if (index['run_id'],index['lease_epoch'])!=(rid,lease['lease_epoch']):raise ValueError('Source recovery owner differs')
if canonical_hash({k:v for k,v in point.items() if k!='commit_id'})!=point['commit_id']:raise ValueError('Source recovery point seal differs')
archive=run/'online-archive';acks={}
for path in sorted((archive/rid/'acks').glob('*.json')):
    ack=read_json(path);verify_archive(archive,ack);acks[ack['object']]=ack
for ref in [point['checkpoint'],point['prefix'],*point['pending']]:
    ack=acks.get(ref['path'])
    if ack is None or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Full source recovery bytes lack a durable local receipt')
mp=run/'derived-resume-metadata.json';atomic_json(mp,{'at':utcnow(),**metadata,'source_identity':lease['identity'],
    'all_local_archive_receipts_verified':len(acks),'source_point':point,'preserved_attempts':attempts})
ep=root/'research/autonomy/engineering/TR05-first-attempt-stop-20261026.json'
def evidence(path):return {'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
atomic_json(ep,{'at':utcnow(),'classification':'clean_resource_stop_incomplete_training','run_id':rid,
    'source_metadata':evidence(mp),'terminal':evidence(run/'remote-terminal.json'),'attempts':evidence(run/'attempts.json'),
    'source_point':point,'all_complete_BO3':23,'pending_decisions':3215,'trained_decisions':0,
    'same_hypothesis_second_attempt_remaining':1,'prior_training_seconds':attempts[0]['seconds'],
    'no_promotion_or_valid_hypothesis_conclusion':True,'pause_and_fresh_full_GPU_restore_verified':True})
probe_ref=read_json(root/'research/autonomy/engineering/latest-gpu-probe-reference.json');probe=read_json(root/probe_ref['path']);selected=probe.get('selected')
if not selected:raise RuntimeError('No authorized idle card; retain stopped state without reserving another run')
derived=copy.deepcopy(config)
for key in ['terminal_cache_retirement','post_retirement_forecast_bytes','matched_reference_path','matched_reference_sha256']:
    derived.pop(key,None)
derived.update(check_variant='derived_scientific',training_attempt_index=2,original_training_run_id=rid,
    prior_training_seconds=attempts[0]['seconds'],gpu_index=selected['index'],gpu_uuid=selected['uuid'],
    source_league_sha256=files['league.json']['sha256'],source_inflight={k:files['inflight.json'][k] for k in ['sha256','bytes']} if 'inflight.json' in files else None,
    existing_restore_source={'run_id':rid,'manifest_sha256':params['manifest_sha256'],'identity':lease['identity'],
        'lease_epoch':lease['lease_epoch'],'checkpoint_reference':point['checkpoint'],'cursor':point['cursor']},
    reserved_future_bytes=768*2**20,parent_terminal_evidence=evidence(run/'remote-terminal.json'),
    gpu_preflight_evidence=evidence(root/probe_ref['path']))
# Same-project immutable hardlinks avoid another physical tail copy. Logical
# workspace accounting still counts both names. 768MiB covers the350MiB current
# rollout, four47MiB checkpoint allocations, four20MiB history weights and margin.
sources={p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
sources['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py')
review={'at':utcnow(),'sources':sources,'actual_live_archive_evidence':state['hybrid_execution']['live_archive_evidence'],
    'actual_first_training_stop_evidence':evidence(ep),'original_attempts_max':2,'original_total_seconds_max':14400,
    'second_attempt_seconds_max':7200,'fresh_initializer_forbidden':True,'full_model_optimizer_pending_rng_and_history_required':True,
    'actual_fresh_GPU_restore_required_before_optimizer':True,'logical_hardlink_bytes_remain_counted':True,
    'local_tests':evidence(root/'research/autonomy/engineering/TR05-derived-route-tests-20261026.log')}
review_path=root/'research/autonomy/engineering/TR05-derived-training-route-20261026.json';atomic_json(review_path,review)
state['shared_server_safety']['derived_training_entrypoint_review']=evidence(review_path)
cp=root/'configs/tr05-derived-server.json';atomic_json(cp,derived)
row=state['research_stage']['hypotheses']['TR05'];old_path=root/row['preregistration_path'];old=read_json(old_path)
if old['training_attempts_max']!=2 or old['training_wall_seconds_max']!=14400 or 'separately bound derived continuation' not in old['continuation_rule']:
    raise ValueError('Original preregistration does not authorize this continuation')
plan=copy.deepcopy(old);plan['config_hashes'].append(canonical_hash(derived))
plan['derived_continuation_binding']={'at':utcnow(),'previous_preregistration':evidence(old_path),
    'parent_stop_evidence':evidence(ep),'original_algorithm_and_samples_unchanged':True,'no_scope_extension':True,
    'reason':'First actual GPU acquired external users; clean checkpoint preserves23 BO3 and3215 decisions'}
new_path=root/'research/autonomy/preregistrations/TR05-second-attempt.json';atomic_json(new_path,plan)
row.update(preregistration_path=new_path.relative_to(root).as_posix(),preregistration_sha256=sha256(new_path),
    remaining_original_training_attempts=1,first_attempt_stop_evidence=evidence(ep))
validate_stage_job(root,derived,read_json(root/'research/autonomy/policy.json'),state,True,False)
validate_shared_server_job(root,derived,state)
atomic_json(sp,state)
print({'config':str(cp),'prior_training_seconds':attempts[0]['seconds'],'remaining_attempts':1,
    'pending_decisions':3215,'complete_BO3_preserved':23,'second_attempt_seconds_max':7200,'source_bytes_unchanged':True})
