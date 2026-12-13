"""One finite read-only measurement of the current invocation's existing capacity scan."""
from pathlib import Path
import argparse
import json
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args()
    run=ROOT/'runs'/a.run
    output=run/'PENDING_CONTROLLER_CAPACITY_TIMING_CPU.json'
    if output.exists():raise FileExistsError('One original finite read-only measurement')
    lease=read_json(run/'remote-job.json');config=read_json(run/'config.json')
    remote=r'''import json,os,sys,signal,time,subprocess,resource
from pathlib import Path
signal.alarm(30)
resource.setrlimit(resource.RLIMIT_CPU,(15,15))
lease=LEASE
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3')
job=root/'jobs'/lease['run_id']
assert root.stat().st_uid==job.stat().st_uid==os.getuid()==1005
def identity():
 result=subprocess.run(['systemctl','--user','show',lease['unit'],'--property=InvocationID,ExecMainStartTimestampMonotonic,ActiveState,ControlGroup'],text=True,capture_output=True,check=True,timeout=8)
 props=dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
 assert props['InvocationID']==lease['identity']['invocation_id']
 assert props['ExecMainStartTimestampMonotonic']==lease['identity']['start_monotonic']
 assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==lease['identity']['host_boot_id']
 return props
before=identity()
sys.path.insert(0,str(job/'control'))
from ptcg_lab.server_workspace import admit
from ptcg_lab.pb1_scope import SERVER_PHASE_HARD_BYTES
began=time.monotonic();capacity=admit(root,0,hard_max=SERVER_PHASE_HARD_BYTES);seconds=time.monotonic()-began
from ptcg_lab.pb1_live_clock import read_live_record
began=time.monotonic();clock=read_live_record(job,job.name,lease['lease_epoch']);clock_seconds=time.monotonic()-began
after=identity()
assert before['InvocationID']==after['InvocationID']
print(json.dumps({'same_owned_service':after,'existing_full_capacity_scan_seconds':seconds,
 'existing_live_clock_read_seconds':clock_seconds,'capacity':capacity,
 'live_clock_identity':{'run_id':clock['run_id'],'lease_epoch':clock['lease_epoch']},
 'no_server_file_write':True,'no_model_or_optimizer_access':True}))
'''.replace('LEASE',repr(lease),1)
    began=time.monotonic()
    result=subprocess.run(ssh_command(config),input=remote,text=True,capture_output=True,timeout=40)
    cost=time.monotonic()-began
    row=json.loads(result.stdout) if result.returncode==0 else {'complete':False,'error':result.stderr[-2000:]}
    row.update(at=utcnow(),source_run_id=run.name,CPU_seconds=cost,
               accounting_pending_until_active_original_raw_closes=True,script_sha256=sha256(__file__))
    atomic_json(output,row)
    print(json.dumps(row,ensure_ascii=False))
    if result.returncode:raise RuntimeError('Read-only measurement failed; original cost retained')


if __name__=='__main__':main()
