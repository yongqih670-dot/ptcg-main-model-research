"""Reconcile failed pre-READY service from exact namespace/source evidence."""
from pathlib import Path
import base64,hashlib,json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
RID='20261103T045209Z_tr16-s003_7bd118';run=R/'runs'/RID;D=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103/zero-start'
D.mkdir(exist_ok=True);lease=read_json(run/'remote-job.json');cfg=read_json(run/'config.json')
params={'lease':lease,'manifest':sha256(run/'remote-training-manifest.json'),'checker':read_json(run/'remote-source.json')['ptcg_lab/systemd_job.py']}
code='P='+repr(params)+r'''
import os,json,sys,hashlib,base64,time
from pathlib import Path
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/P['lease']['run_id']
for f in [r,j,j/'control',j/'control/ptcg_lab/systemd_job.py']:assert f.resolve()==f and not f.is_symlink() and f.stat().st_uid==os.getuid()==1005
assert hashlib.sha256((j/'training-manifest.raw.json').read_bytes()).hexdigest()==P['manifest']
assert hashlib.sha256((j/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()==P['checker']
ticket=json.loads((j/'ticket.json').read_text());assert (ticket['run_id'],ticket['unit'],ticket['lease_epoch'])==(P['lease']['run_id'],P['lease']['unit'],P['lease']['lease_epoch'])
sys.path.insert(0,str(j/'control'));from ptcg_lab import systemd_job,terminal_journal
props=systemd_job.inspect_service(ticket['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
assert props['LoadState']=='loaded' and props['ActiveState']=='failed' and not props['ControlGroup']
identity=systemd_job.identity(props,boot);assert identity['invocation_id'] and int(identity['start_monotonic'])>0
files={}
for name in ['stderr.log','stdout.log','failure.json','progress.json','active-clock-server.json','active-clock-settings.json']:
 f=j/name
 if f.exists():
  assert f.stat().st_uid==1005 and not f.is_symlink() and f.stat().st_size<=2**20
  raw=f.read_bytes();files[name]={'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest()}
print(json.dumps({'service_properties':props,'identity':identity,'host_boot_id':boot,'server_unix':time.time(),'files':files,
 'no_training_payload_config':not (j/'payload-config.json').exists(),'no_recovery_checkpoint':not (j/'recovery-v2.json').exists(),
 'no_collected_series':not any((j/'series').glob('*.json')),'journal':terminal_journal.read_journal(identity)}))
'''
x=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=35)
if x.returncode:raise RuntimeError(x.stderr[-1800:])
actual=json.loads(x.stdout);assert not (D/'EVIDENCE.json').exists();atomic_json(D/'EVIDENCE.json',actual)
for name,row in actual['files'].items():
 raw=base64.b64decode(row['base64'],validate=True);assert hashlib.sha256(raw).hexdigest()==row['sha256'];target=D/name;target.write_bytes(raw)
assert actual['no_training_payload_config'] and actual['no_recovery_checkpoint'] and actual['no_collected_series']
lease['identity']=actual['identity'];path=run/'remote-terminal-pre-READY.json';atomic_json(path,dict(lease,at=utcnow(),**{k:actual[k] for k in ['host_boot_id','server_unix','service_properties']}))
lease.update(terminal_receipt_path=path.relative_to(R).as_posix(),terminal_receipt_sha256=sha256(path));atomic_json(run/'remote-job.json',lease)
s=read_json(R/'research/autonomy/state.json');assert not s.get('active_job') and not s.get('active_run_id');sync_remote_intent(R,s,RID);validate_no_unreconciled_remote(R,s)
s.update(current_phase='TR16_zero_start_capacity_difference',updated_at=utcnow(),next_action='Zero science before READY confirmed. Align fixed clock mailbox with signed240GiB profile; retain raw003 fee/count. Latest science remains v68; re-evaluate remaining6 raw capacity/throughput before another launch.')
atomic_json(R/'research/autonomy/state.json',s);c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],budget_snapshot=s['budget_used'],TR16=s['forward_phases']['TR16'],remote_job=s['remote_job'],active_run_id=None);atomic_json(R/'research/autonomy/latest-continuation.json',c)
print(json.dumps({'same_terminal_unit':True,'zero_science_verified':True,'stderr':(D/'stderr.log').read_text()[-1600:]}))
