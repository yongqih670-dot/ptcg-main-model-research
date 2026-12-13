"""Retire only retransmission ZIPs whose originals still exist on both sides."""
import base64
import gzip
import hashlib
import json
import os
from pathlib import PurePosixPath
import subprocess
import sys
import zipfile

from verify_retirable_capacity import ACTIVE, HERE, NEW, OLD, PROJECT, ROOT, read, sha
from scripts.ptcg_ssh_transfer import approved_ssh_command, fatal_ssh_kind

JOBS = (
    '20261119T222207Z_pf1-eval_S4_001_110e4f',
    '20261119T135018Z_pf1-eval_S3_001_2bf75f',
    '20261119T103421Z_pf1-eval_D_003_229bd9',
    '20261119T192848Z_pf1-eval_S3_002_997e7d',
    '20261120T040158Z_pf1-eval_S4_002_faa754',
)
PLAN = HERE / 'EVAL_DUPLICATE_TRANSPORT_PLAN.json'
RESULT = HERE / 'EVAL_DUPLICATE_TRANSPORT_RECLAIM.json'
LOCK = ROOT / 'research/autonomy/job.lock'


def ensure_idle():
    state = read(ROOT / 'research/autonomy/state.json')
    assert not (state['active_job'] or state['active_run_id'] or LOCK.exists())
    assert state['current_phase'] == 'PF1_COMPLETE'
    assert read(HERE / 'CAPACITY_RECLAIM_RESULT.json')['status'] == 'PASS'


def make_plan():
    cases = []
    for name in JOBS:
        directory = ROOT / 'runs' / name
        zipped = directory / 'artifacts.zip'
        expected = read(directory / 'ARTIFACT_SOURCE_IDENTITY.json')
        identity = read(directory / 'remote-job.json')
        terminal = read(directory / 'remote-terminal.json')
        assert terminal['terminal'] and identity['unit'] == f"ptcg-hybrid-prepare-cpu-{name.rsplit('_',1)[1]}.service"
        assert zipped.stat().st_size == expected['bytes'] and sha(zipped) == expected['sha256']
        scope = 'eval-' + name.split('_')[2]
        prefix = PurePosixPath('research/autonomy/activations/PF1-prediction-input-20261118') / scope
        with zipfile.ZipFile(zipped) as archive:
            entries = []
            for entry in archive.infolist():
                path = PurePosixPath(entry.filename)
                assert (not path.is_absolute() and '..' not in path.parts and '\\' not in entry.filename
                        and path.is_relative_to(prefix) and path != prefix and not entry.is_dir())
                with archive.open(entry) as source:
                    entries.append([path.as_posix(), entry.file_size, hashlib.file_digest(source, 'sha256').hexdigest()])
        assert entries and len({row[0] for row in entries}) == len(entries)
        cases.append({'job': name, 'identity': identity, 'bytes': expected['bytes'], 'sha256': expected['sha256'], 'entries': entries})
    report = {'root': ACTIVE, 'project': PROJECT, 'retained': [OLD, NEW], 'cases': cases}
    with PLAN.open('x', encoding='utf-8') as out:
        json.dump(report, out, separators=(',', ':'))
    print(json.dumps({'validated_local_transport_bytes': sum(x['bytes'] for x in cases),
                      'local_zip_entries_hashed': sum(len(x['entries']) for x in cases), 'plan_sha256': sha(PLAN)}))


REMOTE = r'''
import base64,gzip,hashlib,json,os,pathlib,shutil,stat,subprocess,time
data=json.loads(gzip.decompress(base64.b64decode(PACK))); began=time.monotonic(); cpu=time.process_time(); os.nice(10)
root=pathlib.Path(data['root']); uid=os.getuid()
assert root.resolve()==root and root.stat().st_uid==uid==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':data['project'],'uid':uid,'root':str(root)}
def idle():
    result=subprocess.run(['systemctl','--user','list-units','ptcg-*.service','--state=active,activating,deactivating','--no-legend','--plain'],text=True,capture_output=True,check=True,timeout=12)
    assert not [x for x in result.stdout.splitlines() if len(x.split())>=4 and x.split()[3]!='exited']
def own(p):
    assert p.is_relative_to(root) and p.resolve()==p and p.lstat().st_uid==uid and stat.S_ISREG(p.lstat().st_mode)
    return p
def footprint():
    size=0
    for folder in [root,*map(pathlib.Path,data['retained'])]:
        for directory,names,files in os.walk(folder,followlinks=False):
            for name in (*names,*files):
                st=(pathlib.Path(directory)/name).lstat()
                if stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):size+=st.st_size
    return size+256*2**20
bytes_read=0; last_idle=began
def digest(p):
    global bytes_read,last_idle
    result=hashlib.sha256()
    with p.open('rb') as stream:
        while block:=stream.read(2**20):
            result.update(block); bytes_read+=len(block)
            now=time.monotonic()
            assert now-began<360,'Bounded archive read expired'
            if now-last_idle>=12:idle(); last_idle=now
            delay=bytes_read/(28*2**20)-(now-began)
            if delay>0:time.sleep(min(delay,.075))
    return result.hexdigest()
idle(); before=footprint(); free=shutil.disk_usage(root).free; assert free>=20*2**30
journal_parent=root/'jobs'/data['cases'][0]['job']
assert journal_parent.resolve()==journal_parent and journal_parent.stat().st_uid==uid
journal=journal_parent/f'verified-transport-retirement-{DIGEST[:16]}.jsonl'
passed=[]; rejected=[]
with journal.open('x') as out:
    def note(row):
        out.write(json.dumps(row)+'\n');out.flush();os.fsync(out.fileno())
    note({'phase':'started','plan_sha256':DIGEST,'project_before_bytes':before})
    for case in data['cases']:
        job=root/'jobs'/case['job']; identity=case['identity']
        try:
            idle()
            response=subprocess.run(['systemctl','--user','show',identity['unit'],'-pInvocationID','-pExecMainStartTimestampMonotonic','-pExecMainExitTimestampMonotonic','-pMainPID','-pControlGroup','-pActiveState','-pSubState'],text=True,capture_output=True,check=True,timeout=12)
            props=dict(row.split('=',1) for row in response.stdout.splitlines())
            assert props['InvocationID']==identity['invocation_id'] and props['ExecMainStartTimestampMonotonic']==identity['start_monotonic']
            assert props['MainPID']=='0' and props['ControlGroup']=='' and int(props['ExecMainExitTimestampMonotonic'])>0
            assert props['SubState']=='exited' or props['ActiveState']=='failed'
            target=own(job/'artifacts.zip'); info=target.lstat()
            assert info.st_size==case['bytes'] and digest(target)==case['sha256']
            for name,size,expected in case['entries']:
                relative=pathlib.Path(name)
                assert not relative.is_absolute() and '..' not in relative.parts
                source=own(job/'control'/relative)
                assert source.stat().st_size==size and digest(source)==expected, name
            idle(); current=own(target).lstat()
            assert (current.st_dev,current.st_ino,current.st_ctime_ns)==(info.st_dev,info.st_ino,info.st_ctime_ns)
            target.unlink()
            fd=os.open(job,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
            verified={'job':case['job'],'transport_bytes_removed':info.st_size,'original_server_files_full_SHA_verified':len(case['entries'])}
            passed.append(verified);note({'phase':'duplicate_removed',**verified})
        except Exception as error:
            rejected.append({'job':case['job'],'reason':str(error) or type(error).__name__})
            note({'phase':'stop','reason':rejected[-1]['reason']});break
    after=footprint()
    outcome={'phase':'terminal','status':'PASS' if not rejected else 'PARTIAL_STOP','plan_sha256':DIGEST,
             'verified_and_removed':passed,'unverified_or_failed':rejected,'project_before_bytes':before,
             'project_after_bytes':after,'normal_cap_remaining_bytes':400*2**30-after,
             'physical_free_before_bytes':free,'physical_free_after_bytes':shutil.disk_usage(root).free,
             'GPU_device_seconds':0,'server_wall_seconds':time.monotonic()-began,'server_CPU_seconds':time.process_time()-cpu}
    note(outcome)
print(json.dumps(outcome))
'''


def apply():
    assert not RESULT.exists()
    plan = read(PLAN)
    assert [x['job'] for x in plan['cases']] == list(JOBS)
    assert [plan[k] for k in ('root', 'project', 'retained')] == [ACTIVE, PROJECT, [OLD, NEW]]
    for case in plan['cases']:
        folder = ROOT / 'runs' / case['job']
        assert read(folder / 'remote-job.json') == case['identity']
        assert sha(folder / 'artifacts.zip') == case['sha256']
    digest = sha(PLAN)
    packet = base64.b64encode(gzip.compress(PLAN.read_bytes())).decode('ascii')
    code = f'PACK={packet!r}\nDIGEST={digest!r}\n' + REMOTE
    compile(code, '<verified evaluation transport retirement>', 'exec')
    ssh = approved_ssh_command(read(ROOT / 'configs/pb2-opponent-bc-science-012.json'))
    marker = {'run_id': HERE.name, 'role': 'verified_eval_transport_reclaim', 'pid': os.getpid()}
    with LOCK.open('x', encoding='utf-8') as out:
        json.dump(marker, out)
    terminal = False
    try:
        result = subprocess.run(ssh, input=code, text=True, encoding='utf-8', capture_output=True, timeout=420)
        if result.returncode:
            raise RuntimeError(f'Inspect the original journal before retrying: {fatal_ssh_kind(result.stderr) or result.stderr[-500:]}')
        observed = json.loads(result.stdout)
        assert observed['phase'] == 'terminal' and observed['plan_sha256'] == digest
        with RESULT.open('x', encoding='utf-8') as out:
            json.dump(observed, out, indent=2)
            out.flush(); os.fsync(out.fileno())
        terminal = True
        print(json.dumps(observed, indent=2))
    finally:
        if terminal and read(LOCK) == marker:
            LOCK.unlink()


if __name__ == '__main__':
    ensure_idle()
    {'plan': make_plan, 'apply': apply}[sys.argv[1]]()
