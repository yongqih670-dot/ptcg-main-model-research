"""Activate an accepted CPU sampler, then bind TR07's one remaining attempt."""
from pathlib import Path
import copy,sys,os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job

p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect actual CPU acceptance first')
validate_no_unreconciled_remote(p,s)
rid='20261025T212721Z_tr07-v01_2f8e6f';first=p/'runs'/rid;base=read_json(first/'config.json');fl=read_json(first/'remote-job.json')
row=s['research_stage']['hypotheses']['TR07'];old_path=p/row['preregistration_path'];old=read_json(old_path)
if row.get('remaining_original_training_attempts')!=1 or old['training_attempts_max']!=2 or old['training_wall_seconds_max']!=14400:
    raise ValueError('Exactly the original second attempt remains')
if any(read_json(p/'runs'/r/'config.json').get('check_variant')=='derived_scientific' for r in row['run_ids']):
    raise ValueError('A second scientific raw attempt already exists; no third')
attempts=read_json(first/'attempts.json')
if len(attempts)!=1 or not 0<attempts[0]['seconds']<=7200:raise ValueError('Original first expenditure differs')
checks=s['research_stage']['engineering_tasks']['TR07_SERVER_CPU_SAMPLER_ACCEPTANCE']['run_ids']
if not 1<=len(checks)<=2:raise ValueError('CPU acceptance and its one bounded unstarted-wrapper repair only')
check=p/'runs'/checks[-1];metrics=read_json(check/'metrics.json');cl=read_json(check/'remote-job.json')
from ptcg_lab.cpu_sampling_scope import validate as validate_CPU_scope
validate_CPU_scope(p,read_json(check/'config.json'))
validate_no_unreconciled_remote(p,{'remote_job':cl})
if not metrics.get('complete') or not metrics.get('CPU_sampler_actual_acceptance_passed'):
    raise ValueError('Server CPU sampling acceptance is not complete')
audit=read_json(check/'remote-results/CPU-sampling-audit.json');fresh=read_json(check/'remote-results/CPU-sampling-fresh.json')
if (not audit.get('passed') or audit['source_run_id']!=rid or audit['full_model_tensors']!=127
    or audit['optimizer_states_preserved']!=97 or audit['PPO_updates']!=0 or audit['GPU_visible_devices']!=0
    or len(audit['complete_CPU_BO3'])!=2 or not fresh.get('same_CPU_next_action_logp_value_and_fixture_exact')
    or not fresh.get('full_source_model_optimizer_and_all_RNG_payloads_exact')):
    raise ValueError('Actual complete BO3/full model/RNG CPU recovery evidence differs')
point=audit['source_point'];metadata=read_json(first/'cpu-bridge-source-metadata.json')
if point!=metadata['source_point']:raise ValueError('CPU acceptance did not use the actual terminal source point')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
acks={}
for path in (first/'online-archive'/rid/'acks').glob('*.json'):
    ack=read_json(path);verify_archive(first/'online-archive',ack);acks[ack['object']]=ack
local=[]
for ref in [point['checkpoint'],point['prefix'],*point['pending']]:
    ack=acks.get(ref['path'])
    if not ack or (ack['bytes'],ack['sha256'])!=(ref['bytes'],ref['sha256']):raise ValueError('Inherited byte lacks a complete local raw archive proof')
    local.append({'storage':'gzip_ack','sha256':ack['sha256'],'archive_root':(first/'online-archive').relative_to(p).as_posix(),'ack':ack})
fixture_acks=[read_json(x) for x in (check/'online-archive'/check.name/'acks').glob('*.json')]
fixture_ack=next((a for a in fixture_acks if a['object']=='CPU-sampling-reference.pt'),None)
if not fixture_ack or fixture_ack['sha256']!=audit['fixture_reference_sha256']:
    raise ValueError('Full actual CPU fixture lacks its immutable durable local proof')
verify_archive(check/'online-archive',fixture_ack)
probe_ref=read_json(p/'research/autonomy/engineering/latest-gpu-probe-reference.json');probe=read_json(p/probe_ref['path']);selected=probe.get('selected')
if not selected:raise RuntimeError('No authorized idle GPU; retain full stopped recovery without allocating a new training run')
if selected['index'] not in [4,5,6,7]:raise ValueError('GPU outside authorization')
# Activation is a forward recorded local source change. Frozen first and CPU
# acceptance sources are never edited; the new scientific raw run snapshots it.
staged=p/'research/proposals/transformer_rl_v3/cpu_sampling_runtime/source/ptcg_lab'
activation=p/'research/autonomy/activations/TR07-CPU-sampling-20261026';receipt=activation/'receipt.json'
names=['training_control.py','train_ppo.py','rl_league.py','rl_sampling.py','rl_collector.py','rl_resume.py']
if receipt.exists():
    previous=read_json(receipt)
    if previous['actual_CPU_acceptance']!=ev(check/'metrics.json'):raise ValueError('Existing CPU activation used a different actual acceptance')
    for name in names:
        if sha256(p/'ptcg_lab'/name)!=previous['after'][name]:raise ValueError('Activated CPU runtime changed')
else:
    activation.mkdir(parents=True,exist_ok=True);before={};after={}
    for name in names:
        dst=p/'ptcg_lab'/name;src=staged/name
        before[name]=sha256(dst) if dst.exists() else None;after[name]=sha256(src)
        if dst.exists():
            history=activation/'before'/name;history.parent.mkdir(exist_ok=True)
            with history.open('xb') as f:f.write(dst.read_bytes());f.flush();os.fsync(f.fileno())
    atomic_json(activation/'intent.json',{'at':utcnow(),'before':before,'after':after,'actual_CPU_acceptance':ev(check/'metrics.json')})
    for name in names:
        dst=p/'ptcg_lab'/name;temporary=dst.with_name(dst.name+'.CPU-activation.tmp')
        with temporary.open('xb') as f:f.write((staged/name).read_bytes());f.flush();os.fsync(f.fileno())
        os.replace(temporary,dst)
    atomic_json(receipt,{'at':utcnow(),'status':'complete','before':before,'after':after,'actual_CPU_acceptance':ev(check/'metrics.json'),
        'GPU_CPU_parity_and_same_GPU_fresh_restore_still_required_before_optimizer':True,
        'unchanged_PPO_recipe_and_32768_target':True,'original_remaining_attempts_only':1,'old_costs_and_failed_first_preserved':True})
c=copy.deepcopy(base)
for key in ['terminal_cache_retirement','post_retirement_forecast_bytes','matched_reference_path','matched_reference_sha256']:
    c.pop(key,None)
c.update(check_variant='derived_scientific',training_attempt_index=2,original_training_run_id=rid,
    prior_training_seconds=attempts[0]['seconds'],gpu_index=selected['index'],gpu_uuid=selected['uuid'],
    source_league_sha256=metadata['files']['league.json']['sha256'],
    source_inflight=None,existing_restore_source={'run_id':rid,'manifest_sha256':sha256(first/'remote-training-manifest.json'),
        'identity':fl['identity'],'lease_epoch':fl['lease_epoch'],'checkpoint_reference':point['checkpoint'],'cursor':point['cursor']},
    source_postcommit_recovery=read_json(check/'config.json').get('source_postcommit_recovery'),
    reserved_future_bytes=768*2**20,parent_terminal_evidence=ev(first/'remote-terminal.json'),local_archive_sources=local,
    sampling_device='cpu',CPU_sampler_acceptance=ev(check/'metrics.json'),
    CPU_backend_source={'run_id':check.name,'manifest_sha256':sha256(check/'remote-training-manifest.json'),'identity':cl['identity'],'lease_epoch':cl['lease_epoch']},
    CPU_backend_fixture_sha256=fixture_ack['sha256'],gpu_preflight_evidence=ev(p/probe_ref['path']))
sources={f.relative_to(p).as_posix():sha256(f) for f in (p/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
sources['scripts/run_experiment.py']=sha256(p/'scripts/run_experiment.py')
review={'at':utcnow(),'hypothesis_id':'TR07','sources':sources,'actual_live_archive_evidence':s['hybrid_execution']['live_archive_evidence'],
    'actual_first_training_stop_evidence':s['research_stage']['hypotheses']['TR07']['first_attempt_postcommit_failure_evidence'],
    'CPU_runtime_activation':ev(receipt),'actual_CPU_acceptance':ev(check/'metrics.json'),
    'actual_GPU_CPU_parity_and_fresh_restore_required_before_optimizer':True,
    'original_attempts_max':2,'original_total_seconds_max':14400,'second_attempt_seconds_max':7200,
    'all_full_CP_trajectory_optimizer_RNG_and_history_bytes_preserved':True,'no_fresh_initializer_or_new_hypothesis':True}
rp=p/'research/autonomy/engineering/TR07-derived-CPU-training-route-20261026.json';atomic_json(rp,review)
s['shared_server_safety']['derived_training_entrypoint_review']=ev(rp)
cp=p/'configs/tr07-derived-cpu-server.json';atomic_json(cp,c)
plan=copy.deepcopy(old);plan['config_hashes'].append(canonical_hash(c))
plan['derived_continuation_binding']={'at':utcnow(),'previous_preregistration':ev(old_path),
    'full_original_source_point':point,'first_failed_attempt_expense_preserved':attempts[0]['seconds'],
    'CPU_sampling_runtime_activation':ev(receipt),'same_scientific_single_variable_and_target':True,
    'actual_pre_optimizer_GPU_CPU_validation_required':True,'no_scope_extension':True}
pr=p/'research/autonomy/preregistrations/TR07-second-attempt.json';atomic_json(pr,plan)
row.update(preregistration_path=pr.relative_to(p).as_posix(),preregistration_sha256=sha256(pr))
validate_stage_job(p,c,read_json(p/'research/autonomy/policy.json'),s,True,False);validate_shared_server_job(p,c,s)
s.update(updated_at=utcnow(),current_phase='TR07_ORIGINAL_SECOND_CPU_SAMPLING_ATTEMPT_REGISTERED',
    next_action='Run originalsecond<=7200s, totalfirst+second<=14400s, source16646/32768. GPU fresh restore and CPU/GPU fixture parity must actually pass before PPO. Fixed authorized idle card, CPU sampler may continue during availability pause, all hard protections/final reserves unchanged.')
atomic_json(sp,s)
print({'config':str(cp),'GPU':selected['index'],'source_decisions':point['cursor']['trained_decisions'],
    'prior_seconds':attempts[0]['seconds'],'attempt_index':2,'maximum_total_training_seconds':14400})
