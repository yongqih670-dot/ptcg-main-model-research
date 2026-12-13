"""Recover one terminal native timing archive after a lost SSH reply."""
import json
from pathlib import Path
import shutil
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]

from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pf1_background import verify_bundle, verify_rollout
from scripts.pb2_remote_transport import bounded_rpc, download_archive, render


REMOTE = r'''
import hashlib,json,os,pathlib,stat,subprocess,time,zipfile
job=pathlib.Path(JOB); root=pathlib.Path(ROOT); uid=os.getuid(); assert uid==1005 and root.stat().st_uid==job.stat().st_uid==uid
assert root.resolve()==root and job.resolve()==job and job.parent==root/'jobs'
assert json.loads((job/'parallel-service-identity.json').read_text())==HANDLE
props=subprocess.run(['systemctl','--user','show',HANDLE['unit'],'-pInvocationID','-pSubState','-pResult','-pControlGroup'],check=True,capture_output=True,text=True,timeout=10)
status=dict(r.split('=',1) for r in props.stdout.splitlines());assert status=={'Result':'success','SubState':'exited','InvocationID':HANDLE['invocation_id'],'ControlGroup':''}
began=time.monotonic(); files=[]
for path in sorted(job.rglob('*')):
    rel=path.relative_to(job)
    if rel.parts[0]=='tmp' or rel.name in ('acceptance-return.zip','acceptance-return-reconciled.zip'):continue
    if rel.parts[0]=='control' and rel.parts[:2]!=('control','native-pilot-output'):continue
    if not path.is_file():continue
    assert path.resolve()==path and path.stat().st_uid==uid;files.append(rel.as_posix())
assert 'metrics.json' in files and 'phase-timing-main.json' in files
def complete(path):
    if not path.is_file():return False
    try:
        with zipfile.ZipFile(path) as z:return z.namelist()==files and z.testzip() is None
    except (OSError,zipfile.BadZipFile):return False
archive=job/'acceptance-return.zip'
reused=complete(archive)
if not reused:
    archive=job/'acceptance-return-reconciled.zip'
    if not complete(archive):
        with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            for name in files:z.write(job/name,name)
with archive.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
print(json.dumps({'sha256':digest,'bytes':archive.stat().st_size,'remote_path':str(archive),'files':files,'reused_first_archive':reused,'archive_ready_seconds':time.monotonic()-began}))
'''


def main():
    run = ROOT / 'runs/20261120T103213Z_pf1-native-timing_55074a'
    before = read_json(run/'RESULT.json')
    terminal = read_json(run/'OBSERVED_SERVICE.json')
    props = terminal['properties']
    assert terminal['terminal_and_empty'] and props['Result']=='success' and props['ExecMainStatus']=='0'
    elapsed = (int(props['ExecMainExitTimestampMonotonic'])-int(props['ExecMainStartTimestampMonotonic']))/1e6
    assert 0 < elapsed <= 900 and before['GPU_charge_pending']
    assert not (run/'TERMINAL_ARCHIVE_RECOVERED.json').exists()
    atomic_json(run/'ACTUAL_GPU_CHARGE.json',{'terminal':terminal,'GPU_device_seconds':elapsed,'first_failed_control_return_preserved':True})
    intent = read_json(run/'LAUNCH_INTENT.json')
    root = intent['parameters']['project_root']
    cfg = {**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True}
    deadline = time.time()+540
    code = render(REMOTE, ROOT=root, JOB=root+'/jobs/'+intent['job'], HANDLE=terminal['identity'])
    began = time.monotonic()
    # No new GPU work or new stage. Package creation itself is not retried automatically.
    receipt = bounded_rpc(cfg,code,run,deadline,110,False)
    assert 0<receipt['bytes']<256*2**20
    atomic_json(run/'REMOTE_RETURN_IDENTITY_RECONCILED.json',receipt)
    archive=run/'acceptance-return-reconciled.zip'
    transfer=download_archive(cfg,ROOT,run,receipt['remote_path'],archive,receipt,deadline,420)
    assert sha256(archive)==receipt['sha256']
    originals=run/'originals'; originals.mkdir()
    with zipfile.ZipFile(archive) as z:
        assert z.namelist()==receipt['files'] and len(set(z.namelist()))==len(z.namelist())
        for name in z.namelist():
            relative=Path(name);assert not relative.is_absolute() and '..' not in relative.parts
            path=originals/relative;path.parent.mkdir(parents=True,exist_ok=True)
            with z.open(name) as input, path.open('xb') as dest:shutil.copyfileobj(input,dest,262144)
    m=read_json(originals/'metrics.json'); t=read_json(originals/'phase-timing-main.json')
    assert m['complete'] and m['science_credit']==0 and m['unique_first_epoch_decisions']==m['complete_decisions']>0
    assert m['service_identity']==terminal['identity'] and m['completed_BO3']==6 and m['checkpoint_generations']>=2
    for n in range(1,m['checkpoint_generations']+1):
        report=read_json(originals/'prediction-server-receipts'/f'{n:06}.json')
        package=originals/report['bundle']['relative_path']
        assert report['identity']==terminal['identity'] and report['local_ACK_created'] is False
        verify_bundle(package,report['bundle'],package.with_suffix('.pt'))
    for row in m['archive_rows']:
        verify_rollout(originals/row['relative_path'],row,originals/row['original_source_relative_path'])
    assert abs(t['exclusive_partition_residual_seconds']) < 1e-4
    out={'status':'NATIVE_PILOT_TRAINING_PASSED_ARCHIVE_RECOVERED','at':utcnow(),'GPU_device_seconds':elapsed,
         'original_end_to_end_failed_due_to_SSH':True,'stable_end_to_end_claim':False,
         'checkpoint_and_rollout_full_SHA_verified':True,'metrics':m,'phase_timing':t,'original_failure_SHA':sha256(run/'RESULT.json'),
         'archive_recovery_wall_seconds':time.monotonic()-began,'archive_transfer_seconds':transfer['seconds'],
         'archive_bytes':receipt['bytes'],'previous_artifacts_and_fees_retained':True,'zero_new_GPU_work':True}
    atomic_json(run/'TERMINAL_ARCHIVE_RECOVERED.json',out)
    print(json.dumps({'status':out['status'],'BO3':m['completed_BO3'],'effective_unique':m['unique_first_epoch_decisions'],
          'GPU_device_seconds':elapsed,'archive_transfer_seconds':transfer['seconds']},ensure_ascii=False))


if __name__=='__main__':
    main()
