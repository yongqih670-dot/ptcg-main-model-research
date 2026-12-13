"""Read-only ABBA measurement of the original and guarded logical census."""
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]

from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from scripts.pb2_remote_transport import render
from scripts.ptcg_ssh_transfer import approved_ssh_command

PROBE = ROOT / 'runs/20261120T103213Z_pf1-native-timing_55074a'


REMOTE = r'''
import hashlib,json,os,pathlib,resource,signal,subprocess,sys,time
signal.alarm(110)
root=pathlib.Path(ROOT_PATH);control=root/'jobs'/PREPARED/'control'
assert root.resolve()==root and control.resolve()==control and root.stat().st_uid==control.stat().st_uid==os.getuid()==1005
module=control/'ptcg_lab/server_workspace.py'
assert hashlib.sha256(module.read_bytes()).hexdigest()==EXPECTED_BASELINE
sys.path.insert(0,str(control))
from ptcg_lab.server_workspace import logical_bytes,owned_root
scope=[owned_root(root,PROJECT),*[owned_root(p,PROJECT) for p in RETAINED]]
source={};exec(compile(CANDIDATE,'<candidate-capacity-census>','exec'),source);candidate=source['scan_logical_bytes']
def idle():
    units=subprocess.run(['systemctl','--user','list-units','ptcg-*.service','--state=active,activating,deactivating','--no-legend','--plain'],check=True,capture_output=True,text=True,timeout=8).stdout.splitlines()
    assert not any(len(line.split())>=4 and line.split()[3]!='exited' for line in units)
idle();affinity=os.sched_getaffinity(0);os.sched_setaffinity(0,{min(affinity)});os.nice(10)
results=[]
for label in ['legacy','guarded','guarded','legacy']:
    idle(); fn=logical_bytes if label=='legacy' else candidate
    cpu=time.process_time();wall=time.monotonic(); sizes=[fn(p) for p in scope]
    results.append({'mode':label,'wall_seconds':time.monotonic()-wall,'CPU_seconds':time.process_time()-cpu,'bytes_each_root':sizes})
print(json.dumps({'cases':results,'cpu_affinity':len(os.sched_getaffinity(0)),'all_logical_byte_counts_equal':all(i['bytes_each_root']==results[0]['bytes_each_root'] for i in results)}))
'''


def main():
    state = read_json(ROOT/'research/autonomy/state.json')
    assert not (state['active_run_id'] or state['active_job'] or (ROOT/'research/autonomy/job.lock').exists())
    run = read_json(PROBE/'TERMINAL_ARCHIVE_RECOVERED.json')
    assert run['checkpoint_and_rollout_full_SHA_verified']
    intent = read_json(PROBE/'LAUNCH_INTENT.json')['parameters']
    frozen = read_json(PROBE/'PROTOCOL.json')
    target = ROOT/'ptcg_lab/pf1_capacity_scan.py'
    script = render(REMOTE, ROOT_PATH=intent['project_root'], PROJECT=intent['project_id'],
                    PREPARED=frozen['reused_prepared_inputs']['capsule'],
                    EXPECTED_BASELINE=frozen['sources']['ptcg_lab/server_workspace.py']['sha256'],
                    RETAINED=intent['hs1_storage_profile']['retained_roots'], CANDIDATE=target.read_text(encoding='utf-8'))
    cfg = read_json(ROOT/'configs/pb2-opponent-bc-science-012.json')
    began = time.monotonic()
    response = subprocess.run(approved_ssh_command(cfg), input=script, text=True, encoding='utf-8',
                              capture_output=True, timeout=135)
    if response.returncode:
        atomic_json(PROBE/'CENSUS_MEASUREMENT_FAILED.json',{'at':utcnow(),'returncode':response.returncode,
                    'stderr':response.stderr[-4000:],'support_wall_seconds':time.monotonic()-began,'GPU_seconds':0})
        raise SystemExit(response.returncode)
    value = json.loads(response.stdout)
    grouped = {k: [r['wall_seconds'] for r in value['cases'] if r['mode']==k] for k in ('legacy','guarded')}
    value.update(at=utcnow(),candidate_SHA=sha256(target),baseline_SHA=frozen['sources']['ptcg_lab/server_workspace.py']['sha256'],
                 scope='real_active_and_retained_workspaces_read_only_ABBA',GPU_seconds=0,
                 whole_training_speed_claim=False,support_wall_seconds=time.monotonic()-began,
                 median_seconds={k:statistics.median(v) for k,v in grouped.items()})
    atomic_json(PROBE/'CENSUS_READ_ONLY_COMPARISON.json',value)
    print(json.dumps(value,ensure_ascii=False))
    assert value['all_logical_byte_counts_equal']


if __name__ == '__main__':
    main()
