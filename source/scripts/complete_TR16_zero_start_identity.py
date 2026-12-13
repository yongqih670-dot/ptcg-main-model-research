"""Fill missing identity metadata only from the already verified kernel receipt."""
from pathlib import Path
import json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.server_boundary_audit import ssh_command
RID='20261103T045209Z_tr16-s003_7bd118';run=R/'runs'/RID;lease=read_json(run/'remote-job.json');cfg=read_json(run/'config.json')
validate_no_unreconciled_remote(R,{'remote_job':lease})
p={'lease':lease,'manifest_sha256':sha256(run/'remote-training-manifest.json'),'checker_sha256':read_json(run/'remote-source.json')['ptcg_lab/systemd_job.py']}
code='P='+repr(p)+r'''
import os,json,sys,hashlib,time
from pathlib import Path
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/P['lease']['run_id'];target=j/'identity.json'
assert r.resolve()==r and j.resolve()==j and r.stat().st_uid==j.stat().st_uid==os.getuid()==1005
assert not target.exists() and not target.is_symlink()
assert hashlib.sha256((j/'training-manifest.raw.json').read_bytes()).hexdigest()==P['manifest_sha256']
assert hashlib.sha256((j/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()==P['checker_sha256']
ticket=json.loads((j/'ticket.json').read_text());assert (ticket['run_id'],ticket['unit'],ticket['lease_epoch'])==(P['lease']['run_id'],P['lease']['unit'],P['lease']['lease_epoch'])
sys.path.insert(0,str(j/'control'));from ptcg_lab import systemd_job
boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(ticket['unit'])
assert systemd_job.identity(props,boot)==P['lease']['identity'] and systemd_job.terminal(props) and not props['ControlGroup']
raw=(json.dumps(P['lease']['identity'],indent=2)+'\n').encode();temporary=j/'identity.reconciled.partial'
with temporary.open('xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
os.link(temporary,target);temporary.unlink();fd=os.open(str(j),os.O_RDONLY|os.O_DIRECTORY);os.fsync(fd);os.close(fd)
print(json.dumps({'complete':True,'previously_missing':True,'identity':P['lease']['identity'],'identity_file_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'at_unix':time.time(),'same_failed_terminal_service':True,'service_started_or_signaled':False,'original_source_bytes_unchanged':True}))
'''
x=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=35)
if x.returncode:raise RuntimeError(x.stderr[-1500:])
d=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103/zero-start';path=d/'IDENTITY_METADATA_COMPLETED.json';assert not path.exists();atomic_json(path,dict(json.loads(x.stdout),observed_at=utcnow()))
print(json.dumps({'identity_metadata_completed':True,'new_training_raw_or_attempt':False,'new_service_started':False}))
