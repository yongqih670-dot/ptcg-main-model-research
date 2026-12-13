"""Finite read-only check of the exact future clock helper on the original owned unit."""
from pathlib import Path
import argparse
import base64
import json
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True)
    p.add_argument('--label',choices=['001','002','003'],default='001');a=p.parse_args()
    run=ROOT/'runs'/a.run
    output=run/('PENDING_CONTROLLER_LIGHT_CLOCK_PROOF_CPU.json' if a.label=='001' else 'PENDING_CONTROLLER_LIGHT_CLOCK_PROOF_'+a.label+'_CPU.json')
    if output.exists():raise FileExistsError('One immutable original-unit read-only proof')
    lease=read_json(run/'remote-job.json');config=read_json(run/'config.json')
    source=ROOT/'scripts/pb1_light_clock_candidate.py'
    remote=r'''import sys,os,json,signal,time,base64,resource
from pathlib import Path
from types import SimpleNamespace
sys.dont_write_bytecode=True
signal.alarm(25);resource.setrlimit(resource.RLIMIT_CPU,(10,10))
lease=LEASE
job=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/lease['run_id']
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
sys.path.insert(0,str(job/'control'))
from ptcg_lab import systemd_job
ticket=json.loads((job/'ticket.json').read_text())
assert ticket['run_id']==lease['run_id'] and ticket['lease_epoch']==lease['lease_epoch']
code=base64.b64decode(SOURCE)
namespace={};exec(compile(code,'PB1_readonly_clock_candidate','exec'),namespace)
def forbidden(*args,**kwargs):raise AssertionError('Candidate attempted a capacity scan')
agent=SimpleNamespace(ticket=ticket,job=job,handle=lease['identity'],started=True,systemd=systemd_job,admit=forbidden)
began=time.monotonic();result=namespace['clock_status_without_capacity'](agent);elapsed=time.monotonic()-began
assert result['identity']==lease['identity']
clock=result.get('active-clock-server.json')
assert clock and (clock['run_id'],clock['lease_epoch'])==(lease['run_id'],lease['lease_epoch'])
print(json.dumps({'complete':True,'exact_original_unit_identity':result['identity'],
 'terminal':result['terminal'],'service_properties':result['service_properties'],
 'same_actual_clock_record_run_id':clock['run_id'],'same_actual_clock_record_lease_epoch':clock['lease_epoch'],
 'clock_read_seconds':elapsed,'no_capacity_scan':True,'no_server_file_write':True,
 'no_model_or_optimizer_access':True,'new_GPU_or_scientific_credit':0}))
'''.replace('LEASE',repr(lease),1).replace('SOURCE',repr(base64.b64encode(source.read_bytes()).decode()),1)
    began=time.monotonic()
    result=subprocess.run(ssh_command(config),input=remote,text=True,capture_output=True,timeout=35)
    cost=time.monotonic()-began
    row=json.loads(result.stdout) if result.returncode==0 else {'complete':False,'error':result.stderr[-2000:]}
    row.update(at=utcnow(),source_run_id=run.name,CPU_seconds=cost,
        exact_candidate_source={'path':source.relative_to(ROOT).as_posix(),'sha256':sha256(source)},
        accounting_pending_until_active_original_raw_closes=True,script_sha256=sha256(__file__))
    atomic_json(output,row)
    print(json.dumps(row,ensure_ascii=False))
    if result.returncode:raise RuntimeError('Read-only future clock proof failed; cost and error retained')


if __name__=='__main__':main()
