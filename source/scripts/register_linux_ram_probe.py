"""Activate the never-started local Linux probe within its original scope."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from scripts.run_experiment import artifact_gib
from ptcg_lab.linux_probe import make_payload
root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect current heavy job first')
validate_no_unreconciled_remote(root,state)
identity='LINUX_RUNTIME'
if identity in state['research_stage']['engineering_tasks']:raise RuntimeError('Recover existing original Linux setup; no new allowance')
for run in (root/'runs').iterdir():
    path=run/'config.json'
    if path.exists() and read_json(path).get('hypothesis_id')==identity:raise RuntimeError('An original Linux raw run already exists')
preparation=read_json(root/'research/autonomy/engineering/linux-runtime-preparation.json')
old=root/'research/autonomy/preregistrations/LINUX_RUNTIME.json';old_plan=read_json(old)
if preparation['downloaded_bytes']!=0 or preparation['registered_in_state'] or old_plan['maximum_attempts']!=2 or old_plan['maximum_total_wall_seconds']!=10800:
    raise ValueError('Original unstarted setup allowance differs')
used=artifact_gib()
if used+2.25>60:raise RuntimeError('TwoGiB runtime plus final-output margin does not fit; preserve evidence and resolve cache first')
config=read_json(root/'configs/evaluation/linux_runtime_ram_probe.proposed.json')
if config.get('storage_profile')!='ram_guest_v1' or config['probe']['series_count']!=4 or config['maximum_attempts']!=2:
    raise ValueError('Same realLinux/fourBO3/originalattempt scope is required')
payload,manifest=make_payload(root,config,'preflight-only-not-a-job',0)
if manifest['archive_sha256']!=config['probe']['archive_sha256']:raise ValueError('Actual validation package changed')
config.update(engineering_only=True,model_selection_forbidden=True)
cp=root/'configs/evaluation/linux_runtime_ram_probe.json';atomic_json(cp,config)
plan={'at':utcnow(),'hypothesis_id':identity,'research':False,'final':False,'diagnostic':False,'max_raw_runs':1,
    'allowed_job_kinds':['linux_probe'],'maximum_attempts':2,'first_attempt_seconds_max':7200,
    'second_attempt_seconds_max':3600,'maximum_total_wall_seconds':10800,
    'config_hashes':[canonical_hash(config)],'original_unstarted_preregistration':{'path':old.relative_to(root).as_posix(),'sha256':sha256(old)},
    'scope':'Same original local engineeringLinux probe under controlledQEMU/TCG;2GiB runtimeactualfilecap,12GiB guestRAM and6GiB noswap tmpfs. FourcompleteofficialBO3 inbothseats exactsource-entryactions. No scientificscoreselection, remoteevaluation, credentials, hostsystem/driver/network/WSL changes or new allowance.',
    'source_sha256':sha256(root/'ptcg_lab/linux_probe.py'),'preflight_payload_files':len(manifest['files']),
    'preflight_public_payload_bytes':len(payload),'artifact_GiB_before':used,'reserved_runtime_GiB_max':2,'reserved_final_output_margin_GiB':.25,
    'local_test_log':{'path':'research/autonomy/engineering/linux-ram-preparation-tests-20261026.log','sha256':sha256(root/'research/autonomy/engineering/linux-ram-preparation-tests-20261026.log')}}
pr=root/'research/autonomy/preregistrations/LINUX_RUNTIME_RAM.json';atomic_json(pr,plan)
state['research_stage']['engineering_tasks'][identity]={'status':'registered','run_ids':[],'diagnostic':False,
    'preregistration_path':pr.relative_to(root).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(root,config,read_json(root/'research/autonomy/policy.json'),state,False,False)
state.update(updated_at=utcnow(),current_phase='LOCAL_ACTUAL_LINUX_RAM_PROBE_REGISTERED',
    next_action='Run originalfirst7200s controlledlocalLinuxCPU probe, no otherheavyjob. Runtime/guestdisk/source/nonce/hash/cpu/parity required; if genuine setupfailure atmostoriginalsame-runsecond<=3600s/10800stotal, no scope reset. Results engineer-only, neverfinalKagglequalification alone.')
atomic_json(sp,state)
print({'config':str(cp),'first_wall_seconds_max':7200,'original_attempts_max':2,'total_scope_seconds_max':10800,
    'payload_files':len(manifest['files']),'payload_bytes':len(payload),'current_artifact_GiB':used,'new_training_or_submission':False})
