"""Unlink only the exact previously verified staging aliases and transfer copies."""
import json
import os
from pathlib import Path, PurePosixPath
import subprocess

from verify_retirable_capacity import ACTIVE, HERE, OLD, NEW, PROJECT, ROOT, inputs, read, sha
from scripts.ptcg_ssh_transfer import approved_ssh_command, fatal_ssh_kind


REMOTE = r'''
import hashlib,json,os,pathlib,shutil,stat,subprocess,time
began=time.monotonic(); started_cpu=time.process_time()
root=pathlib.Path(PLAN['root']); uid=os.getuid()
assert root.resolve()==root and root.stat().st_uid==uid==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':PROOF['project'],'uid':uid,'root':str(root)}
assert pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()==PLAN['boot_id']
def call(*args):
    return subprocess.run(args,check=True,text=True,capture_output=True,timeout=12).stdout
def check_idle():
    running=call('systemctl','--user','list-units','ptcg-*.service','--state=active,activating,deactivating','--no-legend','--plain')
    assert not [r for r in running.splitlines() if len(r.split())>=4 and r.split()[3]!='exited']
def owned(relative):
    rel=pathlib.Path(relative)
    assert not rel.is_absolute() and '..' not in rel.parts and rel.parts[0]=='jobs'
    p=root/rel
    assert p.resolve()==p and p.lstat().st_uid==uid and stat.S_ISREG(p.lstat().st_mode)
    return p
def file_sha(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def verify(row, full):
    target=owned(row['path']); st=target.lstat()
    assert (st.st_dev,st.st_ino,st.st_size)==(row['device'],row['inode'],row['bytes'])
    if row['kind']=='staged_input_alias':
        kee=owned(row['keeper']); original=kee.lstat()
        assert st.st_nlink>=2 and (st.st_dev,st.st_ino,st.st_size)==(original.st_dev,original.st_ino,original.st_size)
    else:
        assert row['kind']=='transport_bundle'
        if full:assert file_sha(target)==row['sha256']
    return target
def logical_bytes(path):
    total=0
    for directory,names,files in os.walk(path,followlinks=False):
        for name in (*names,*files):
            item=pathlib.Path(directory)/name
            info=item.lstat()
            if stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):total+=info.st_size
    return total
check_idle()
for case in PROOF['cases']:
    i=case['identity']
    props=dict(s.split('=',1) for s in call('systemctl','--user','show',i['unit'],'-pInvocationID','-pActiveState','-pSubState','-pControlGroup','-pMainPID','-pExecMainExitTimestampMonotonic').splitlines())
    assert props['InvocationID']==i['invocation_id'] and props['ControlGroup']=='' and props['MainPID']=='0'
    assert (props['SubState']=='exited' or props['ActiveState']=='failed') and int(props['ExecMainExitTimestampMonotonic'])>0
assert file_sha(owned(f"jobs/{PROOF['common']}/control/PROTOCOL.json"))==PROOF['common_protocol_sha256']
for row in PLAN['items']:verify(row, True)
assert len({row['path'] for row in PLAN['items']})==len(PLAN['items'])
assert sum(x['bytes'] for x in PLAN['items'])==PLAN['removable_logical_bytes']
retained=sum(logical_bytes(pathlib.Path(p)) for p in PROOF['retained'])
before=logical_bytes(root)+retained+256*2**20
free_before=shutil.disk_usage(root).free
assert free_before>=20*2**30
check_idle()
journal=root/'jobs'/PROOF['common']/f'capacity-reclaim-{DIGEST[:16]}.jsonl'
removed=[]; synced=set(); error=None
with journal.open('x') as stream:
    def record(value):
        stream.write(json.dumps(value,sort_keys=True)+'\n');stream.flush();os.fsync(stream.fileno())
    record({'phase':'started','plan_sha256':DIGEST,'before_bytes':before,'planned_paths':len(PLAN['items'])})
    try:
        for index,row in enumerate(PLAN['items']):
            if index%250==0:check_idle()
            target=verify(row, False)
            target.unlink(); removed.append(row); synced.add(target.parent)
            if (index+1)%250==0:
                record({'phase':'progress','removed_paths':len(removed)})
    except Exception as exc:
        error=f'{type(exc).__name__}: {exc}'
    finally:
        for directory in synced:
            fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
        for rel in {x['keeper'] for x in removed if 'keeper' in x}:owned(rel)
        after=logical_bytes(root)+sum(logical_bytes(pathlib.Path(p)) for p in PROOF['retained'])+256*2**20
        final={'phase':'terminal','status':'PASS' if error is None else 'PARTIAL_STOP','error':error,
              'plan_sha256':DIGEST,'paths_removed':len(removed),
              'logical_duplicate_bytes_unlinked':sum(x['bytes'] for x in removed),
              'staging_aliases_unlinked':sum(x['kind']=='staged_input_alias' for x in removed),
              'transport_bundle_duplicates_unlinked':sum(x['kind']=='transport_bundle' for x in removed),
              'canonical_job_outputs_removed':0,'historical_records_changed':False,'GPU_device_seconds':0,
              'project_before_bytes':before,'project_after_bytes':after,'normal_project_cap_bytes':400*2**30,
              'normal_capacity_remaining_bytes':400*2**30-after,
              'physical_free_before_bytes':free_before,'physical_free_after_bytes':shutil.disk_usage(root).free,
              'server_wall_seconds':time.monotonic()-began,'server_CPU_seconds':time.process_time()-started_cpu,
              'journal':journal.relative_to(root).as_posix()}
        record(final)
print(json.dumps(final))
'''


def load_plan():
    inventory = HERE / 'CAPACITY_RECLAIM_PRECHECK.json'
    snapshot = read(inventory)
    proof, plan = snapshot['provenance'], snapshot['verified_server_inventory']
    assert proof == inputs()
    assert plan['root'] == proof['root'] == ACTIVE and proof['project'] == PROJECT and proof['retained'] == [OLD, NEW]
    assert plan['active'] == [] and plan['standard_cap_bytes'] == 400 * 2**30
    cases = {x['job']: x for x in proof['cases']}
    common = ROOT / 'runs' / proof['common'] / 'PROTOCOL.json'
    rows = {x['path']: x for x in read(common)['rows_from_original_capsule']}
    assert len(plan['items']) == 5 * len(rows) + len(cases)
    for row in plan['items']:
        path = PurePosixPath(row['path'])
        assert not path.is_absolute() and '..' not in path.parts and path.parts[0] == 'jobs'
        case = cases[path.parts[1]]
        if row['kind'] == 'staged_input_alias':
            rel = path.relative_to(f"jobs/{case['job']}/control").as_posix()
            assert case['common'] == proof['common'] and row['bytes'] == rows[rel]['bytes']
            assert row['keeper'] == f"jobs/{proof['common']}/control/{rel}"
        else:
            assert row['kind'] == 'transport_bundle' and path.as_posix() == f"jobs/{case['job']}/{case['archive_name']}"
            assert row['bytes'] == case['bundle_bytes'] and row['sha256'] == case['bundle_sha256']
    targets = {row['path'] for row in plan['items']}
    assert not any(row.get('keeper') in targets for row in plan['items'])
    return proof, plan, sha(inventory)


def main():
    proof, plan, digest = load_plan()
    config = read(ROOT / 'configs/pb2-opponent-bc-science-012.json')
    out = HERE / 'CAPACITY_RECLAIM_RESULT.json'
    assert not out.exists()
    code = f'PROOF={proof!r}\nPLAN={plan!r}\nDIGEST={digest!r}\n' + REMOTE
    compile(code, '<capacity reclaim>', 'exec')
    command = approved_ssh_command(config)
    lock = ROOT / 'research/autonomy/job.lock'
    marker = {'pid': os.getpid(), 'run_id': HERE.name, 'role': 'verified_duplicate_capacity_reclaim'}
    with lock.open('x', encoding='utf-8') as stream:
        json.dump(marker, stream)
    definitive = False
    try:
        response = subprocess.run(command, input=code, text=True, encoding='utf-8', capture_output=True, timeout=180)
        if response.returncode:
            raise RuntimeError(f'Cleanup not reconciled; inspect original remote journal before any retry: {fatal_ssh_kind(response.stderr) or response.stderr[-1200:]}')
        result = json.loads(response.stdout)
        assert result['phase'] == 'terminal' and result['plan_sha256'] == digest
        with out.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        definitive = True
        print(json.dumps(result, indent=2))
    finally:
        if definitive and read(lock) == marker:
            lock.unlink()


if __name__ == '__main__':
    main()
