"""Bind one real CPU sampler acceptance to the terminal original TR07 model."""
from pathlib import Path
import json,subprocess,sys,base64,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.server_trial import trial_source_files,input_objects

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active controller first')
validate_no_unreconciled_remote(p,s)
identity='TR07_SERVER_CPU_SAMPLER_ACCEPTANCE'
if identity in s['research_stage']['engineering_tasks']:raise RuntimeError('Recover existing finite acceptance scope; never reset it')
rid='20261025T212721Z_tr07-v01_2f8e6f';parent=p/'runs'/rid;base=read_json(parent/'config.json');lease=read_json(parent/'remote-job.json')
validate_no_unreconciled_remote(p,{'remote_job':lease})
params={'run_id':rid,'manifest_sha256':sha256(parent/'remote-training-manifest.json'),'identity':lease['identity'],'lease_epoch':lease['lease_epoch']}
code='P='+repr(params)+r'''
import os,pathlib,json,sys,hashlib
r=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3');job=r/'jobs'/P['run_id']
for path in [r,r/'jobs',job]:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid():raise ValueError('Unowned read-only metadata path')
sys.path.insert(0,str(job/'control'))
from ptcg_lab.retained_source import resolve
resolve(r,'00000000-0000-0000-0000-4000ec5b6d9f',P)
files={}
for name in ['checkpoint-commits/index.json','league.json','progress.json','trial-metrics.json','inflight.json']:
 path=job/name
 if not path.exists():continue
 if path.is_symlink() or path.stat().st_uid!=os.getuid() or path.stat().st_size>512*1024:raise ValueError('Metadata envelope differs')
 raw=path.read_bytes();files[name]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'data':json.loads(raw)}
print(json.dumps({'files':files,'read_only':True}))
'''
result=subprocess.run(ssh_command(base),input=code,text=True,capture_output=True,timeout=35)
if result.returncode:raise RuntimeError('Read-only terminal metadata failed: '+result.stderr[-500:])
metadata=json.loads(result.stdout);files=metadata['files'];point=files['checkpoint-commits/index.json']['data']['commits'][-1]
if files['progress.json']['data']['stage'] not in {'checkpointed_for_control','checkpointed_at_soft_deadline','checkpointed_before_update_at_soft_deadline'}:
    raise ValueError('First original training did not stop at a clean complete checkpoint')
if files['trial-metrics.json']['data'].get('complete'):raise ValueError('Complete training should be evaluated directly')
if canonical_hash({k:v for k,v in point.items() if k!='commit_id'})!=point['commit_id']:raise ValueError('Recovery point seal differs')
acks={}
for path in (parent/'online-archive'/rid/'acks').glob('*.json'):
    ack=read_json(path);verify_archive(parent/'online-archive',ack);acks[ack['object']]=ack
for ref in [point['checkpoint'],point['prefix'],*point['pending']]:
    ack=acks.get(ref['path'])
    if not ack or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('A source recovery byte lacks full durable local proof')
mp=parent/'cpu-bridge-source-metadata.json';atomic_json(mp,{'at':utcnow(),**metadata,'source_point':point,'all_local_ACKs_cold_verified':len(acks)})
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
archives=s['research_stage']['engineering_tasks']['TR07_BRIDGE_ENGINEERING_FIXTURE_ARCHIVE']['run_ids']
if len(archives)!=1:raise ValueError('Exactly one preregistered fixture archive required')
archive=p/'runs'/archives[0];am=read_json(archive/'metrics.json')
if not am.get('complete') or not am.get('all_files_hash_verified_and_fsynced_locally'):raise ValueError('Full fixture archive did not finish')
fixture_rid='20261025T195918Z_post-tr05-journal-io-acceptance_b09c17';fr=p/'runs'/fixture_rid;fl=read_json(fr/'remote-job.json')
objects=[]
for row in read_json(archive/'file-receipts.json'):
    if row['path'].startswith('serialization-probe/') and row['path'].endswith('.pt'):
        raw=archive/'archive'/row['path']
        if raw.stat().st_size!=row['bytes'] or sha256(raw)!=row['sha256']:raise ValueError('Fixture raw durable bytes differ')
        objects.append({k:row[k] for k in ['path','sha256','bytes','file_identity']})
if not objects:raise ValueError('Expected obsolete serialization fixtures absent')
retirement=[{'source':{'run_id':fixture_rid,'manifest_sha256':sha256(fr/'remote-training-manifest.json'),
    'identity':fl['identity'],'lease_epoch':fl['lease_epoch']},'objects':objects,
    'durable_local_archive':{'run_id':archive.name,'receipts_sha256':sha256(archive/'file-receipts.json'),'metrics_sha256':sha256(archive/'metrics.json')}}]
staged=p/'research/proposals/transformer_rl_v3/cpu_sampling_runtime/source/ptcg_lab'
overrides=[{'target':'ptcg_lab/'+name,'path':(staged/name).relative_to(p).as_posix(),'sha256':sha256(staged/name)}
    for name in ['training_control.py','rl_sampling.py','rl_league.py','rl_collector.py','rl_resume.py']]
c={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file','input_capsule',
    'audit_config_template','audit_config_template_sha256','training_config_template','training_config_template_sha256']}
c.update(job_kind='remote_training_check',check_variant='cpu_sampler',hypothesis_id=identity,workers=1,maximum_attempts=1,
    check_wall_seconds=900,engineering_only=True,model_selection_forbidden=True,no_training_updates=True,
    existing_restore_source={**params,'checkpoint_reference':point['checkpoint'],'cursor':point['cursor']},
    source_league_sha256=files['league.json']['sha256'],parent_terminal_evidence=ev(parent/'remote-terminal.json'),
    prototype_source_overrides=overrides,terminal_cache_retirement=retirement,
    public_fragment_retirement=read_json(p/'research/autonomy/engineering/TR07-public-prefix-plan-20261026.json')['rows'],
    primary_change='Actual server CPU-only completeBO3, full127model/97optimizer/RNG preservation, dedicated CPU stream and fresh process recovery; no PPO or strength conclusion.',
    success_criteria='Full CPU recovery/manual stop and realBO3. Original1e-4logp/2e-4value parity against actual GPU data, or current-model CPU fixtures requiring actual sameGPU pre-optimizer parity later. No admission to PPO solely from CPU tests.')
sources={f.relative_to(p).as_posix():sha256(f) for f in (p/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
sources['scripts/run_experiment.py']=sha256(p/'scripts/run_experiment.py')
environment=s['hybrid_execution']['remote_environment_evidence']
review={'at':utcnow(),'sources':sources,'prototype_source_overrides':overrides,'actual_environment_evidence':environment,
    'source_terminal_evidence':ev(parent/'remote-terminal.json'),'full_original_CPUsampling_proposal':ev(p/'research/proposals/transformer_rl_v3/cpu_sampling_runtime/proposal.v2.json'),
    'tests':ev(p/'research/autonomy/engineering/TR07-bridge-new-contract-tests-20261026.log'),
    'retirement_only_fully_recoverable_owned_terminal_caches':True,'no_new_scientific_attempt_or_parameter_change':True}
rp=p/'research/autonomy/engineering/TR07-CPU-sampler-route-20261026.json';atomic_json(rp,review)
s['shared_server_safety']['CPU_sampler_entrypoint_review']=ev(rp)
cp=p/'configs/tr07-cpu-sampler-check.json';atomic_json(cp,c)
pr=p/'research/autonomy/preregistrations'/f'{identity}.json'
atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'maximum_attempts':1,'requested_wall_seconds_max':900,'allowed_job_kinds':['remote_training_check'],'config_hashes':[canonical_hash(c)],
    'no_scientific_attempt_or_training_step':True})
s['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(p,c,read_json(p/'research/autonomy/policy.json'),s,False,False);validate_shared_server_job(p,c,s)
# Use a generous metadata allowance. The endpoint rejects >1MiB before writing.
payload=trial_source_files(p,p,c)
frame=sum(len(base64.b64encode(v))+len(k)+100 for k,v in payload.items())+len(json.dumps(c))*2+32768
if frame>1024**2:raise ValueError('CPU acceptance source frame forecast exceeds protocol bound')
s.update(updated_at=utcnow(),current_phase='TR07_CPU_SAMPLER_ACTUAL_ACCEPTANCE_REGISTERED',
    next_action='Run exactly one controlled900s CPU-only sampler acceptance. OriginalTR07 has only its original second scientific attempt left; no fresh initialization or automatic backend activation.')
atomic_json(sp,s)
print({'config':str(cp),'source_cursor':point['cursor'],'recoverable_cache_bytes':sum(r['bytes'] for r in objects)+sum(r['bytes'] for r in c['public_fragment_retirement']),
    'source_frame_upper_bytes':frame,'GPU':0,'PPO':0})
