from pathlib import Path
import datetime,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101'
state=read_json(R/'research/autonomy/state.json')
if state.get('active_job') or state.get('active_run_id'):raise RuntimeError('Controlled job still active')
phase=state['forward_phases']['TR15'];capacity=read_json(D/'readonly-capacity.json')
assert capacity['server_fits_engineering_plus_science_forecast_18GiB']
archive=R/'runs/20261101T142355Z_tr15-closed-server-trajectory-gzip-256_2e1017'
metrics=read_json(archive/'metrics.json');assert metrics['complete'] and metrics['files']==256
assert metrics['all_current_recovery_indices_unchanged'] and metrics['all_original_encoded_and_reconstructed_full_SHA256_verified']
assert read_json(D/'ADAPTER_PREFLIGHT.json')['complete'] and read_json(D/'PAYLOAD_PREFLIGHT.json')['complete']
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
phase.update(capacity_preparation_pending=False,capacity_preparation=ref(archive/'metrics.json'),
    latest_capacity=ref(D/'readonly-capacity.json'),remote_configuration_template=ref(D/'native-template.json'),
    actual_GPU_native_gate_pending=True,scientific_training_started=False)
receipt=D/'SECOND_PREPARATION_CPU_ACCOUNTING.json'
if receipt.exists():raise RuntimeError('Preparation already booked; verify before launching again')
start=datetime.datetime.fromisoformat(read_json(D/'ACTIVATION_RECEIPT.json')['at'])
now=datetime.datetime.now(datetime.timezone.utc)
controlled=sum(a['seconds'] for a in read_json(archive/'attempts.json'))
seconds=max(0,(now-start).total_seconds()-controlled)
atomic_json(receipt,{'at':utcnow(),'CPU_seconds':seconds,'interval_start':start.isoformat(),
    'controlled_archive_seconds_excluded':controlled,'method':'all postactivation preparation wall minus already charged controlled archival',
    'charged_once':True})
state['budget_used']['cpu_job_wall_hours']+=seconds/3600
phase['second_preparation_CPU_accounting']=ref(receipt)
state['updated_at']=utcnow();state['next_action']='Finite TR15 latest-parent/native/GPU/selfplay difference gate, then pristine TR14 v41 +100000 and fixed endpoint evaluation.'
atomic_json(R/'research/autonomy/state.json',state)
cont=read_json(R/'research/autonomy/latest-continuation.json')
cont.update(at=utcnow(),TR15=phase,budget_snapshot=state['budget_used'],next_action=state['next_action'])
atomic_json(R/'research/autonomy/latest-continuation.json',cont)
files=list((R/'ptcg_lab').rglob('*.py'))+[R/'scripts'/n for n in ['run_experiment.py','run_controlled_job.py','execute_TR15.py',
     'TR15_detached_executor.py','TR15_launch_entry.py','launch_TR15_finite.py'] if (R/'scripts'/n).exists()]
files+=[D/'native-template.json',D/'framework-v3-native-manifest.json']
atomic_json(D/'executor-source-manifest.json',{'at':utcnow(),'authority':phase['authority'],'finite_TR15_only':True,
    'files':{p.relative_to(R).as_posix():sha256(p) for p in files if '__pycache__' not in p.parts}})
atomic_json(D/'PRELAUNCH_READY.json',{'at':utcnow(),'latest_scientific_parent':phase['latest_full_state_source'],
    'framework_v3_manifest':ref(D/'framework-v3-native-manifest.json'),'GPU_native_pending':True,
    'capacity_forecast_passed':True,'server_GiB':sum(capacity['server']['project_logical_bytes'].values())/2**30,
    'archive_actual_net_released_GiB':metrics['actual_net_logical_bytes_released']/2**30,
    'additional_preparation_CPU_seconds':seconds,'final_reserves_unchanged':True})
print({'frozen':True,'extra_CPU_seconds_charged':seconds,'source_files':len(files)})
