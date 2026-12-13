"""Inventory retired engineering input aliases and verified transport bundles."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.storage_profile import ACTIVE, NEW, OLD, PROJECT
from scripts.ptcg_ssh_transfer import approved_ssh_command, fatal_ssh_kind


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def bundle(folder, name, receipt, identity, common=None):
    intent = read(folder / 'LAUNCH_INTENT.json')
    archive = folder / name
    assert archive.stat().st_size == receipt['bytes'] and sha(archive) == receipt['sha256']
    with zipfile.ZipFile(archive) as package:
        assert package.namelist() == receipt['files'] and package.testzip() is None
    assert re.fullmatch(r'[A-Za-z0-9_-]+_[a-f0-9]{6}', intent['job'])
    assert identity['unit'] == intent['unit'] == f"ptcg-hybrid-prepare-cpu-{intent['job'].rsplit('_', 1)[1]}.service"
    assert name in ('acceptance-return.zip', 'acceptance-return-reconciled.zip')
    path = receipt.get('remote_path', f"{ACTIVE}/jobs/{intent['job']}/{name}")
    assert path == f"{ACTIVE}/jobs/{intent['job']}/{name}"
    return {'job': intent['job'], 'identity': identity, 'archive_name': name,
            'bundle_bytes': receipt['bytes'], 'bundle_sha256': receipt['sha256'], 'common': common}


def inputs():
    completed = []
    common = '20261120T102924Z_pf1-native-timing_2cd752'
    current = read(ROOT / 'research/autonomy/state.json')
    assert not current['active_job'] and not current['active_run_id'] and current['current_phase'] == 'PF1_COMPLETE'
    assert not (ROOT / 'research/autonomy/job.lock').exists()
    assert read(HERE / 'RESULT.json')['status'] == 'COMPLETE_ENGINEERING_EVIDENCE'
    for prefix in ('01-baseline', '02-candidate', '03-candidate', '04-baseline'):
        folder = HERE / prefix
        terminal = read(folder / 'COST.json')['terminal']
        assert terminal['terminal_and_empty'] and terminal['properties']['Result'] == 'success'
        completed.append(bundle(folder, 'acceptance-return.zip', read(folder / 'REMOTE_RETURN_IDENTITY.json'),
                                terminal['identity'], common))
    pilot = ROOT / 'runs/20261120T103213Z_pf1-native-timing_55074a'
    recovered = read(pilot / 'TERMINAL_ARCHIVE_RECOVERED.json')
    assert recovered['checkpoint_and_rollout_full_SHA_verified'] and recovered['status'] == 'NATIVE_PILOT_TRAINING_PASSED_ARCHIVE_RECOVERED'
    assert read(pilot / 'SOURCE_BINDINGS.json')['capsule'] == common
    completed.append(bundle(pilot, 'acceptance-return-reconciled.zip',
                            read(pilot / 'REMOTE_RETURN_IDENTITY_RECONCILED.json'),
                            read(pilot / 'SERVICE_IDENTITY.json')['identity'], common))
    for name, arms in {
        '20261120T081750Z_pf1-parallel-check_91ca23': ('single', 'dual'),
        '20261120T084120Z_pf1-parallel-pool-repair_842df2': ('single', 'dual', 'smoke'),
        '20261120T091820Z_pf1-cpu-topology_056111': ('dual8', 'triple12'),
    }.items():
        for arm in arms:
            folder = ROOT / 'runs' / name / arm
            terminal = read(folder / 'COST.json')['terminal']
            assert terminal['terminal_and_empty']
            completed.append(bundle(folder, 'acceptance-return.zip', read(folder / 'REMOTE_RETURN_IDENTITY.json'),
                                    terminal['identity']))
    protocol_path = ROOT / 'runs' / common / 'PROTOCOL.json'
    rows = read(protocol_path)['rows_from_original_capsule']
    assert len(rows) == 550 and len({row['path'] for row in rows}) == len(rows)
    return {'root': ACTIVE, 'project': PROJECT, 'retained': [OLD, NEW], 'cases': completed, 'common': common,
            'common_protocol_sha256': sha(protocol_path)}


REMOTE = r'''
import hashlib,json,os,pathlib,shutil,stat,subprocess,time
root=pathlib.Path(DATA['root']); uid=os.getuid()
def own(p):
    assert p.is_relative_to(root) and p.resolve()==p and p.stat().st_uid==uid
    return p
assert root.resolve()==root and root.stat().st_uid==uid==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':DATA['project'],'uid':uid,'root':str(root)}
def call(*args):
    return subprocess.run(args,check=True,text=True,capture_output=True,timeout=12).stdout
def check_idle():
    active=call('systemctl','--user','list-units','ptcg-*.service','--state=active,activating,deactivating','--no-legend','--plain')
    assert not [r for r in active.splitlines() if len(r.split())>=4 and r.split()[3]!='exited']
def file_sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def logical_bytes(path):
    total=0
    for directory,names,files in os.walk(path,followlinks=False):
        for name in (*names,*files):
            item=pathlib.Path(directory)/name
            info=item.lstat()
            if stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):total+=info.st_size
    return total
check_idle()
assert shutil.disk_usage(root).free>=20*2**30
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
control=own(root/'jobs'/DATA['common']/'control')
protocol=own(control/'PROTOCOL.json')
assert file_sha(protocol)==DATA['common_protocol_sha256']
rows=json.loads(protocol.read_text())['rows_from_original_capsule']; assert len(rows)==550
items=[]; groups=[]
for case in DATA['cases']:
    identity=case['identity']
    props=dict(x.split('=',1) for x in call('systemctl','--user','show',identity['unit'],'-pInvocationID','-pActiveState','-pSubState','-pExecMainStartTimestampMonotonic','-pExecMainExitTimestampMonotonic','-pControlGroup','-pMainPID').splitlines())
    assert (props['InvocationID']==identity['invocation_id'] and props['MainPID']=='0' and props['ControlGroup']==''
            and (props['SubState']=='exited' or props['ActiveState']=='failed') and int(props['ExecMainExitTimestampMonotonic'])>0)
    if 'boot_id' in identity:assert identity['boot_id']==boot
    if 'start_monotonic' in identity:assert props['ExecMainStartTimestampMonotonic']==identity['start_monotonic']
    job=own(root/'jobs'/case['job']); start=len(items)
    for row in rows if case['common']==DATA['common'] else []:
        rel=pathlib.Path(row['path']); assert not rel.is_absolute() and '..' not in rel.parts
        target=own(job/'control'/rel); keeper=own(control/rel)
        dest=target.lstat(); src=keeper.lstat()
        assert stat.S_ISREG(dest.st_mode) and stat.S_ISREG(src.st_mode) and dest.st_nlink>=2
        assert (dest.st_dev,dest.st_ino,dest.st_size)==(src.st_dev,src.st_ino,row['bytes'])
        items.append({'kind':'staged_input_alias','path':target.relative_to(root).as_posix(),
            'keeper':keeper.relative_to(root).as_posix(),'device':dest.st_dev,'inode':dest.st_ino,'bytes':dest.st_size})
    pack=own(job/case['archive_name']); st=pack.lstat()
    assert stat.S_ISREG(st.st_mode) and st.st_size==case['bundle_bytes'] and file_sha(pack)==case['bundle_sha256']
    items.append({'kind':'transport_bundle','path':pack.relative_to(root).as_posix(),'device':st.st_dev,
           'inode':st.st_ino,'bytes':st.st_size,'sha256':case['bundle_sha256']})
    groups.append({'job':case['job'],'entries':len(items)-start,'logical_bytes':sum(x['bytes'] for x in items[start:])})
retained=sum(logical_bytes(pathlib.Path(path)) for path in DATA['retained'])
current=logical_bytes(root)+retained+256*2**20
check_idle()
print(json.dumps({'active':[], 'root':str(root),'boot_id':boot,'groups':groups,'items':items,
    'project_conservative_before_bytes':current,'physical_free_before_bytes':shutil.disk_usage(root).free,
    'removable_logical_bytes':sum(row['bytes'] for row in items),'standard_cap_bytes':400*2**30}))
'''


def main():
    planned = inputs()
    config = read(ROOT / 'configs/pb2-opponent-bc-science-012.json')
    response = subprocess.run(approved_ssh_command(config), input='DATA='+repr(planned)+'\n'+REMOTE,
                              text=True, encoding='utf-8', capture_output=True, timeout=110)
    if response.returncode:
        raise RuntimeError(f'Remote read-only inventory failed: {fatal_ssh_kind(response.stderr) or response.stderr[-1200:]}')
    result = json.loads(response.stdout)
    output = HERE / 'CAPACITY_RECLAIM_PRECHECK.json'
    with output.open('x', encoding='utf-8') as stream:
        json.dump({'provenance': planned, 'verified_server_inventory': result}, stream, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k != 'items'}, indent=2))


if __name__ == '__main__':
    main()
