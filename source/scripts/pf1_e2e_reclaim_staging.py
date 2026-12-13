"""Retire only reconstructible input links in the first failed timing capsule."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]

from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from scripts.pb2_remote_transport import render
from scripts.pf1_e2e_pilot import FIRST_STARTUP_FAILURE, SRC_RUN
from scripts.ptcg_ssh_transfer import approved_ssh_command

FAILED = FIRST_STARTUP_FAILURE.parent
PREPARED = ROOT / 'runs/20261120T102924Z_pf1-native-timing_2cd752'


REMOTE = r'''
import json,os,pathlib,subprocess,sys
root=pathlib.Path(ROOT_PATH); uid=os.getuid(); assert root.resolve()==root and root.stat().st_uid==uid==1005
source=root/'jobs'/SOURCE_RUN; common=root/'jobs'/FAILED_RUN; worker=root/'jobs'/FAILED_JOB
for p in (source,common,worker):assert p.resolve()==p and p.stat().st_uid==uid
started=subprocess.run(['systemctl','--user','list-units','ptcg-*.service','--state=active,activating,deactivating','--plain','--no-legend'],check=True,capture_output=True,text=True,timeout=10).stdout.splitlines()
assert all(len(row.split())<4 or row.split()[3]=='exited' for row in started)
shown=subprocess.run(['systemctl','--user','show',HANDLE['unit'],'-pInvocationID','-pActiveState','-pSubState','-pControlGroup','-pExecMainExitTimestampMonotonic'],check=True,capture_output=True,text=True,timeout=10).stdout.splitlines()
props=dict(row.split('=',1) for row in shown if '=' in row); assert props['InvocationID']==HANDLE['invocation_id']
assert (props['ActiveState']=='failed' or props['SubState']=='exited') and int(props['ExecMainExitTimestampMonotonic'])>0
group=props['ControlGroup']
if group:
    assert group.rsplit('/',1)[-1]==HANDLE['unit'] and '..' not in group.split('/')
    events=pathlib.Path('/sys/fs/cgroup')/group.lstrip('/')/'cgroup.events'
    if events.exists():assert dict(row.split() for row in events.read_text().splitlines())['populated']=='0'
pending=[]
for directory in (common/'control',worker/'control'):
    for row in ROWS:
        target=directory/row['path']; original=source/row['source_path']
        assert target.resolve()==target and original.resolve()==original
        t=target.stat();o=original.stat()
        assert t.st_uid==o.st_uid==uid and (t.st_dev,t.st_ino,t.st_size)==(o.st_dev,o.st_ino,row['bytes']) and t.st_nlink>=3
        pending.append((target,original,row))
receipt=common/'STAGING_LINK_RETIREMENT.json'
assert not receipt.exists()
with receipt.open('x') as f:
    json.dump({'status':'planned','source_preserved':str(source),'links':[str(i[0]) for i in pending]},f)
    f.flush();os.fsync(f.fileno())
parents=set()
for target,original,row in pending:
    t=target.stat();o=original.stat()
    assert (t.st_dev,t.st_ino,t.st_size)==(o.st_dev,o.st_ino,row['bytes']) and t.st_nlink>=2
    target.unlink();parents.add(target.parent)
for directory in parents:
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY);os.fsync(fd);os.close(fd)
assert all(original.exists() and not target.exists() for target,original,_ in pending)
print(json.dumps({'status':'RECONSTRUCTIBLE_STAGING_LINKS_RETIRED','retained_source_files':len(ROWS),
    'removed_link_names':len(pending),'logical_bytes_reclaimed':sum(i[2]['bytes'] for i in pending),
    'unique_checkpoint_and_result_files_removed':0,'source_terminal':props}))
'''


def main():
    result = read_json(FIRST_STARTUP_FAILURE)
    intent = read_json(FAILED / 'LAUNCH_INTENT.json')
    terminal = result['terminal']
    assert terminal['terminal_and_empty'] and terminal['properties']['ExecMainStatus'] != '0'
    assert sha256(FAILED/'acceptance-return.zip') == read_json(FAILED/'REMOTE_RETURN_IDENTITY.json')['sha256']
    stopped = read_json(PREPARED/'POSTFAIL_CAPACITY_AND_LAUNCH_RECONCILIATION.json')
    assert stopped['job_exists'] is False and 'LoadState=not-found' in stopped['unit_properties']
    rows = read_json(FAILED/'PROTOCOL.json')['rows_from_original_capsule']
    config = read_json(ROOT/'configs/pb2-opponent-bc-science-012.json')
    code = render(REMOTE, ROOT_PATH=intent['parameters']['project_root'], SOURCE_RUN=SRC_RUN.name,
                  FAILED_RUN=FAILED.name, FAILED_JOB=intent['job'], HANDLE=terminal['identity'], ROWS=rows)
    response = subprocess.run(approved_ssh_command(config), input=code, text=True, encoding='utf-8',
                              capture_output=True, timeout=75)
    if response.returncode:
        print(response.stderr, file=sys.stderr)
        raise SystemExit(response.returncode)
    value=json.loads(response.stdout)
    atomic_json(FAILED/'STAGING_LINK_RETIREMENT.json',dict(value,at=utcnow(),original_frozen_protocol_sha256=sha256(FAILED/'PROTOCOL.json')))
    print(json.dumps(value))


if __name__ == '__main__':
    main()
