"""Bind one actual CPU-only repair acceptance; never renew TR05 research."""
import base64
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state)
identity='POST_TR05_JOURNAL_IO_ACCEPTANCE'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Recover existing acceptance; no duplicate')
if state['research_stage']['hypotheses']['TR05']['status']!='invalid' or state['research_stage']['hypotheses']['TR05']['remaining_original_training_attempts']!=0:
    raise ValueError('Original TR05 must remain closed')
source=root/'runs/20261025T182519Z_tr05-original-second-attempt_e484cb';lease=read_json(source/'remote-job.json')
archive=root/'runs/20261025T192352Z_tr05-failure-archive_c69021';point=read_json(archive/'archive/checkpoint-commits/index.json')['commits'][-1]
if not read_json(archive/'metrics.json').get('complete'):raise RuntimeError('Full source archive required')
base=read_json(source/'config.json');config={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file']}
config.update(job_kind='remote_training_check',check_variant='journal_io',hypothesis_id=identity,workers=1,
    maximum_attempts=1,check_wall_seconds=900,engineering_only=True,no_training_updates=True,
    existing_restore_source={'run_id':source.name,'manifest_sha256':sha256(source/'remote-training-manifest.json'),
        'identity':lease['identity'],'lease_epoch':lease['lease_epoch'],'checkpoint_reference':point['checkpoint'],'cursor':point['cursor']},
    parent_terminal_evidence={'path':(source/'remote-terminal.json').relative_to(root).as_posix(),'sha256':sha256(source/'remote-terminal.json')},
    primary_change='Actual CPU-only724-record bounded journal capacity and full real checkpoint/tail I/O parity. No sampling, PPO step, GPU, strength evaluation, source mutation or scientific attempt.',
    success_criteria='Actual>512KiB full planned-record load retained, same immutable checkpoint/protected sets, fewer duplicate raw hash bytes, full127model/97optimizer/RNG serialization exact, actual changed-own-file rejection, zero GPU/optimizer/sampling, same CPU2/RAM4GiB/project10GiB/free20GiB/4MiB IO profile.')
manifest={'schema_version':1,'mode':'journal_io_check','files':[],'file_map':[],
    'existing_restore_source':config['existing_restore_source'],'engineering_only':True,
    'model_selection_forbidden':True,'no_training_updates':True,'reserved_future_bytes':256*2**20}
files={p.relative_to(root).as_posix():{'sha256':sha256(p),'base64':base64.b64encode(p.read_bytes()).decode()} for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
raw=(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
frame_size=len(json.dumps({'files':files,'manifest_base64':base64.b64encode(raw).decode()}).encode())+4096
if frame_size>=1024**2:raise RuntimeError('Control frame too large before reserving a job')
def evidence(p):return {'path':p.relative_to(root).as_posix(),'sha256':sha256(p)}
old=read_json(root/state['shared_server_safety']['short_training_entrypoint_review']['path'])
review={'at':utcnow(),'sources':{p.relative_to(root).as_posix():sha256(p) for p in (root/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts},
    'actual_environment_evidence':old['actual_environment_evidence'],
    'actual_TR05_forensic_evidence':evidence(root/'runs/20261025T193613Z_tr05-full-forensics_532d03/analysis.json'),
    'local_tests':evidence(root/'research/autonomy/engineering/server-io-check-route-tests-20261026.log'),
    'scope':'One CPU-only900s attempt; no scientific training, optimizer step or source mutation. Hard protections unchanged; forecast256MiB for synthetic journal and same-payload CPU checkpoint copies.',
    'control_frame_bytes_upper':frame_size}
review['sources']['scripts/run_experiment.py']=sha256(root/'scripts/run_experiment.py')
rp=root/'research/autonomy/engineering/post-TR05-journal-IO-route-20261026.json';atomic_json(rp,review)
state['shared_server_safety']['journal_io_entrypoint_review']=evidence(rp)
cp=root/'configs/post-tr05-journal-io-check.json';atomic_json(cp,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['remote_training_check'],'maximum_attempts':1,'requested_wall_seconds_max':900,
    'config_hashes':[canonical_hash(config)],'training_updates_max':0,'GPU_count':0,'no_new_scientific_attempt':True}
pr=root/'research/autonomy/preregistrations'/f'{identity}.json';atomic_json(pr,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
validate_shared_server_job(root,config,state)
state.update(updated_at=utcnow(),current_phase='POST_TR05_JOURNAL_IO_CPU_ACCEPTANCE_REGISTERED',
    next_action='Run900s controlled CPU-only actual journal/full checkpointIO check. Keep long scientific training closed until actual pass, never restart TR05. Then solve local artifact margin/realLinux validation and choose a distinct preregistered hypothesis.')
atomic_json(sp,state)
print({'config':str(cp),'CPU_wall_max':900,'source_frame_bytes_upper':frame_size,'GPU_count':0,'optimizer_steps_max':0})
