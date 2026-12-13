"""Read and reconcile only the exact stopped B003 invocation; never start/stop it."""
import json, pathlib, subprocess, sys, time

root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import sync_remote_intent, validate_no_unreconciled_remote

RID = '20261105T132740Z_tr17-b-science-003_ddb4ab'
run = root / 'runs' / RID
dest = root / 'research/autonomy/activations/TR17-full-scheme-AB-20261104/science-b003-recovery-20261106'

def main():
    state = read_json(root / 'research/autonomy/state.json')
    if state.get('active_job') or state.get('active_run_id'):
        raise ValueError('Reconcile only at an idle controller boundary')
    cfg = read_json(run / 'config.json'); lease = read_json(run / 'remote-job.json')
    params = {'lease': lease, 'manifest': sha256(run / 'remote-training-manifest.json'),
              'checker': read_json(run / 'remote-source.json')['ptcg_lab/systemd_job.py']}
    code = 'P=' + repr(params) + r'''
import os,sys,json,time,hashlib
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/P['lease']['run_id']
for x in [p,p/'control',p/'control/ptcg_lab/systemd_job.py']:
 if x.is_symlink() or x.resolve()!=x or x.stat().st_uid!=os.getuid():raise ValueError('Owner/path differs')
sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
if sha(p/'training-manifest.raw.json')!=P['manifest'] or sha(p/'control/ptcg_lab/systemd_job.py')!=P['checker']:raise ValueError('Checker/manifest changed')
if json.loads((p/'identity.json').read_bytes())!=P['lease']['identity']:raise ValueError('Source identity differs')
sys.path.insert(0,str(p/'control'))
from ptcg_lab import systemd_job
props=systemd_job.inspect_service(P['lease']['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if systemd_job.identity(props,boot)!=P['lease']['identity'] or not systemd_job.terminal(props) or props.get('ControlGroup'):raise ValueError('Source not exact terminal/empty')
files={}
for name in ['active-clock-server.json','manual-training-control.json','transport-attachment.json','resource-training-control.json','framework-v3-exit-summary.json']:
 x=p/name
 if x.exists():
  if x.is_symlink() or x.stat().st_uid!=os.getuid() or x.stat().st_size>512*1024:raise ValueError('Small owned metadata only')
  raw=x.read_bytes();files[name]={'sha256':hashlib.sha256(raw).hexdigest(),'data':json.loads(raw)}
print(json.dumps({'service_properties':props,'host_boot_id':boot,'server_unix':time.time(),'files':files}))
'''
    result = subprocess.run(ssh_command(cfg), input=code, text=True, capture_output=True, encoding='utf-8', timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr[-2000:])
    actual = json.loads(result.stdout)
    dest.mkdir(exist_ok=True)
    evidence = dest / 'READONLY_TERMINAL_AND_CLOCK.json'
    if evidence.exists(): raise ValueError('Preserve previous terminal evidence')
    atomic_json(evidence, {'at':utcnow(), 'run_id':RID, 'read_only_server':True, **actual})
    terminal = run / 'remote-terminal.json'
    if terminal.exists(): raise ValueError('Never overwrite terminal receipt')
    atomic_json(terminal, {**lease, 'at':utcnow(), **{k:actual[k] for k in ['service_properties','host_boot_id','server_unix']}})
    lease.update(terminal_receipt_path=terminal.relative_to(root).as_posix(), terminal_receipt_sha256=sha256(terminal))
    atomic_json(run / 'remote-job.json', lease)
    sync_remote_intent(root,state,RID);validate_no_unreconciled_remote(root,state)
    state.update(status='recovering', current_phase='TR17_B_v115_TRANSPORT_RECOVERY', updated_at=utcnow(),
                 next_action='Verify latest B003 v115 full archives/accounting; same accepted runtime latest-only continuation, no parent restart.')
    atomic_json(root/'research/autonomy/state.json',state)
    props=actual['service_properties'];clock=actual['files'].get('active-clock-server.json',{}).get('data',{})
    print(json.dumps({'terminal_empty':True,'service_seconds':(int(props['ExecMainExitTimestampMonotonic'])-int(props['ExecMainStartTimestampMonotonic']))/1e6,
                      'clock':clock,'manual_control':actual['files'].get('manual-training-control.json'),'proof':str(evidence)},ensure_ascii=False))

if __name__=='__main__': main()
