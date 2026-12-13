"""Read the failed PF1 D setup and locate its original archived BO3 files."""
from pathlib import Path
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.storage_profile import ACTIVE
from pb2_remote_transport import bounded_rpc, render

RUN = '20261119T074044Z_pf1-eval_D_001_d039ac'
BASE = ROOT / 'research/autonomy/activations/PF1-prediction-input-20261118'
DEST = BASE / 'D-001-staging-recovery-20261119'


def main():
    run = ROOT / 'runs' / RUN
    state = read_json(ROOT / 'research/autonomy/state.json')
    phase = state['forward_phases']['PF1']
    assert not state['active_run_id'] and not phase['finite_executor']
    assert not (ROOT / 'research/autonomy/job.lock').exists()
    assert not (run / 'remote-job.json').exists()
    files = read_json(run / 'SOURCE_INPUTS.json')
    prefix = Path(files['parameters']['output_folder'])
    d410 = read_json(BASE / 'D410_EXACT_REUSE_ACCEPTED.json')['source']
    old_prefix = Path(d410['series']['path']).parent
    prior = []
    for row in files['files']:
        rel = Path(row['path'])
        if not rel.is_relative_to(prefix):
            continue
        prior.append({**row, 'original': (old_prefix / rel.relative_to(prefix)).as_posix()})
    code = render('''import hashlib,json,os,pathlib,subprocess
root=pathlib.Path(ACTIVE_ROOT);job=root/'jobs'/RUN_ID;old=root/'jobs'/PRIOR_RUN/'control'
for p in (root,job,old):assert p.resolve()==p and p.stat().st_uid==os.getuid()==1005
def call(args):return subprocess.run(args,capture_output=True,text=True,timeout=15)
unit='ptcg-hybrid-prepare-cpu-'+RUN_ID.rsplit('_',1)[-1]+'.service'
fields=['LoadState','ActiveState','InvocationID','MainPID','ControlGroup','WorkingDirectory','ExecMainStartTimestampMonotonic']
u=call(['systemctl','--user','show',unit]+[v for f in fields for v in ('-p',f)])
props=dict(s.split('=',1) for s in u.stdout.splitlines() if '=' in s);assert props['LoadState']=='not-found' and props['MainPID']=='0' and not props['ControlGroup']
running=call(['systemctl','--user','list-units','--state=running,activating,deactivating','--no-legend','--plain']);assert running.returncode==0
services=[line for line in running.stdout.splitlines() if 'ptcg-' in line];assert not services
workers=[]
for proc in pathlib.Path('/proc').glob('[0-9]*'):
 try:
  if proc.stat().st_uid!=os.getuid():continue
  # This read-only probe's Python source is stdin, not a command-line argument.
  cmd=(proc/'cmdline').read_bytes()
  if str(root).encode() in cmd and RUN_ID.encode() in cmd:workers.append(proc.name)
 except (FileNotFoundError,PermissionError,ProcessLookupError):pass
assert not workers
for name in ('parameters.json','capacity-admission.json','progress.json','metrics.json','artifacts.zip','stdout.log','stderr.log'):assert not (job/name).exists(),name
out=job/'control'/REL_OUTPUT;assert not list(out.rglob('*'))
with (job/'inputs.zip').open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==ZIP_SHA
verified=[];mismatches=[]
for row in PRIOR_FILES:
 if pathlib.Path(row['path']).name=='series.jsonl':continue
 p=old/row['original']
 if not p.is_file() or p.resolve()!=p or p.stat().st_uid!=1005 or p.stat().st_size!=row['bytes']:
  mismatches.append(row['original']);continue
 with p.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
 if digest!=row['sha256']:mismatches.append(row['original']);continue
 verified.append({'path':row['original'],'bytes':row['bytes'],'sha256':digest})
print(json.dumps({'service':props,'active_project_services':services,'stale_local_process_lock_absent':True,'matching_project_workers':workers,'failed_job_directory_entries':sorted(x.name for x in job.iterdir()),'failed_input_capsule_sha256':ZIP_SHA,'new_original_BO3':0,'verified_original_remote_files':verified,'missing_or_different_files':mismatches}))
''', ACTIVE_ROOT=ACTIVE, RUN_ID=RUN, PRIOR_RUN=d410['run_id'], REL_OUTPUT=prefix.as_posix(), ZIP_SHA=files['zip_sha256'], PRIOR_FILES=prior)
    DEST.mkdir(exist_ok=True)
    config = {**read_json(ROOT / 'configs/pb2-opponent-bc-science-012.json'), 'PF1_live_control_retry': True}
    result = bounded_rpc(config, code, DEST, time.time() + 180, 65, True)
    result.update(at=utcnow(), run_id=RUN, original_archive_run_id=d410['run_id'], original_series=d410['series'], failed_attempt_sha256=sha256(run / 'attempts.json'))
    path = DEST / 'ACTUAL_FAILED_SETUP_AND_REMOTE_INPUTS.json'
    assert not path.exists()
    atomic_json(path, result)
    print(json.dumps({**result, 'verified_original_remote_files': len(result['verified_original_remote_files']), 'missing_or_different_files': len(result['missing_or_different_files'])}))


if __name__ == '__main__':
    main()
