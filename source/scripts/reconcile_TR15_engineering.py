"""Identity-bound terminal collection; preserve all original failure accounting."""
from pathlib import Path
import base64,json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
from ptcg_lab.systemd_job import identity,terminal
RID='20261101T150711Z_tr15-native-v41-selfplay-difference-repair-002_3263c0'
run=R/'runs'/RID;D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101/recovery-20261102'
D.mkdir(exist_ok=True);s=read_json(R/'research/autonomy/state.json');lease=read_json(run/'remote-job.json')
assert not s.get('active_job') and not s.get('active_run_id') and not (D.parent/'executor.lock').exists()
params={'run_id':RID,'identity':lease['identity'],'manifest_sha256':sha256(run/'remote-training-manifest.json'),
        'checker_sha256':read_json(run/'remote-source.json')['ptcg_lab/systemd_job.py']}
code='P='+repr(params)+'''
import os,sys,time,json,hashlib,base64
from pathlib import Path
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/P['run_id']
assert j.resolve()==j and j.stat().st_uid==os.getuid()==1005
assert json.loads((j/'identity.json').read_text())==P['identity']
assert hashlib.sha256((j/'training-manifest.raw.json').read_bytes()).hexdigest()==P['manifest_sha256']
assert hashlib.sha256((j/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()==P['checker_sha256']
sys.path.insert(0,str(j/'control'));from ptcg_lab.systemd_job import inspect_service,identity,terminal
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=inspect_service(P['identity']['unit'])
assert identity(props,boot)==P['identity'] and terminal(props) and props['ControlGroup']==''
names=['recovery-v2.json','payload-config.json','league.json','framework-v2-cadence.jsonl','training-updates.json',
 'progress.json','derived-inheritance.json','inflight.json','engine-manifest.json','failure.json','phase-timing-train.json',
 'checkpoint-commits/index.json','logs/payload.log','active-clock-server.json','TR15-exit-observations.json',
 'TR15-native-collect.json','TR15-native-cut.json','TR15-native-cache-control.json','selfplay-snapshot-audit.json',
 'derived-gpu-bootstrap.json','derived-gpu-restore.json','latest-exact-GPU-restore.json','complete-inherited-state-restore.json',
 'framework-v3-native-manifest.json','ticket.json']
names += [str(p.relative_to(j)) for p in (j/'resource-wait').glob('*.json')]
files={}
for name in names:
 p=j/name
 if p.exists():
  assert p.resolve().is_relative_to(j) and not p.is_symlink() and p.stat().st_uid==1005 and p.stat().st_size<4*2**20
  raw=p.read_bytes();files[name]={'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode()}
print(json.dumps({'service_properties':props,'host_boot_id':boot,'server_unix':time.time(),'files':files}))
'''
response=subprocess.run(ssh_command(read_json(run/'config.json')),input=code,text=True,capture_output=True,timeout=45,check=True)
actual=json.loads(response.stdout)
assert identity(actual['service_properties'],actual['host_boot_id'])==lease['identity'] and terminal(actual['service_properties'])
for path in [R/'research/autonomy/state.json',R/'research/autonomy/latest-continuation.json',run/'remote-job.json']:
 dst=D/'before'/path.relative_to(R);dst.parent.mkdir(parents=True,exist_ok=True)
 if not dst.exists():dst.write_bytes(path.read_bytes())
for name,row in actual['files'].items():
 raw=base64.b64decode(row['base64']);assert __import__('hashlib').sha256(raw).hexdigest()==row['sha256']
 p=run/'remote-results'/name;p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():assert p.read_bytes()==raw
 else:p.write_bytes(raw)
rp=run/'remote-terminal.json';receipt={**lease,'at':utcnow(),**{k:actual[k] for k in ['service_properties','host_boot_id','server_unix']}}
if rp.exists():raise RuntimeError('Existing receipt must remain immutable')
atomic_json(rp,receipt);lease.update(terminal_receipt_path=rp.relative_to(R).as_posix(),terminal_receipt_sha256=sha256(rp))
atomic_json(run/'remote-job.json',lease);sync_remote_intent(R,s,RID);validate_no_unreconciled_remote(R,s)
attempt=read_json(run/'attempts.json')[-1];old=read_json(D.parent/'executor-CPU-accounting.json')
assert old['controller_pid']==6168 and old['charged'] and old['CPU_job_seconds']>=attempt['seconds']
correction=attempt['seconds']
fix=D/'CPU_DUPLICATE_CORRECTION.json'
assert not fix.exists()
atomic_json(fix,{'at':utcnow(),'original_receipt':{'path':(D.parent/'executor-CPU-accounting.json').relative_to(R).as_posix(),'sha256':sha256(D.parent/'executor-CPU-accounting.json')},
 'reason':'Failed remote attempt raised before coordinator subtracted controlled gross, charging the same3420.14seconds as both GPU job and CPU coordinator overhead.',
 'CPU_seconds_delta':-correction,'GPU_failed_charge_unchanged':True,'original_failed_raw_attempt_and_receipts_preserved':True,
 'correct_CPU_coordinator_overhead_seconds':old['CPU_job_seconds']-correction,'applied_once':True})
s['budget_used']['cpu_job_wall_hours']-=correction/3600
phase=s['forward_phases']['TR15'];phase['engineering_recovery']={'source_run_id':RID,'status':'terminal_verified_completion_pending',
 'source_v2_index_sha256':sha256(run/'remote-results/recovery-v2.json'),'latest_point':read_json(run/'remote-results/recovery-v2.json')['points'][-1],
 'scientific_credit':0,'scientific_parent_still_original_TR14_v41':True,'no_engineering_parent_for_science':True}
phase['CPU_duplicate_correction']={'path':fix.relative_to(R).as_posix(),'sha256':sha256(fix)}
s.update(status='recovering',updated_at=utcnow(),current_phase='TR15_engineering_clock_recovery',
 next_action='Repair same-process wait-recorder regression, reuse collected zero-update/native BO3 evidence, complete from the exact isolated partial engineering state; then pristine v41 science.')
atomic_json(R/'research/autonomy/state.json',s)
atomic_json(D/'TERMINAL_RECONCILED.json',{'at':utcnow(),'run_id':RID,'same_identity_terminal_and_empty_group':True,
 'failure':read_json(run/'remote-results/active-clock-server.json'),'latest_point':phase['engineering_recovery']['latest_point'],
 'original_GPU_attempt_seconds':attempt['seconds'],'CPU_duplicate_seconds_corrected':correction,'new_scientific_decisions':0})
print(json.dumps({'terminal_reconciled':True,'clock_failure':read_json(run/'remote-results/active-clock-server.json')['failure'],
 'CPU_double_charge_corrected_seconds':correction,'latest_generation':phase['engineering_recovery']['latest_point']['generation']}))
