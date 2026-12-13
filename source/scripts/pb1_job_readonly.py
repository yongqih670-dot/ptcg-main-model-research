"""Inspect one existing exact owned PB1 invocation, without any remote write."""
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow,sha256
from ptcg_lab.server_boundary_audit import ssh_command


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',required=True)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    if not re.fullmatch(r'[0-9]{8}T[0-9]{6}Z_pb1-[A-Za-z0-9-]+_[a-f0-9]{6}',args.run) or args.output.exists():
        raise ValueError('Existing PB1 run and new immutable output only')
    run=ROOT/'runs'/args.run
    config=read_json(run/'config.json')
    lease=read_json(run/'remote-job.json')
    if config['forward_phase']!='PB1' or not lease['identity']:raise ValueError('Exact owned invocation required')
    remote=r'''import json,os,subprocess
from pathlib import Path
lease=LEASE
job=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/lease['run_id']
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
identity=lease['identity']
assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==identity['host_boot_id']
p=subprocess.run(['systemctl','--user','show',lease['unit'],'--property=InvocationID,ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic,MainPID,ControlGroup,ActiveState,SubState,Result,ExecMainCode,ExecMainStatus'],text=True,capture_output=True,check=True,timeout=15)
props=dict(line.split('=',1) for line in p.stdout.splitlines() if '=' in line)
assert props['InvocationID']==identity['invocation_id'] and props['ExecMainStartTimestampMonotonic']==identity['start_monotonic']
group=props['ControlGroup'];path=Path('/sys/fs/cgroup'+group)/'cgroup.procs'
procs=path.read_text().split() if group and path.exists() else []
result={'service':props,'observed_cgroup_PIDs':procs,'read_only_no_server_write':True}
processes=[]
for pid in procs:
 process=Path('/proc')/pid
 try:
  stat=(process/'stat').read_text().rsplit(')',1)[1].split()
  command=(process/'cmdline').read_bytes().split(b'\0')[:5]
  processes.append({'pid':pid,'state':stat[0],'CPU_user_ticks':stat[11],'CPU_system_ticks':stat[12],
    'wait_channel':(process/'wchan').read_text().strip(),
    'command_prefix':[part.decode(errors='replace') for part in command]})
 except FileNotFoundError:pass
result['owned_process_readonly']=processes
result['preparation_files_present']={name:(job/name).exists() for name in
 ['checkpoint.pt','payload-config.json','derived-inheritance.json','active-clock-server.json','environment-metrics.json','hard-protection.json']}
arrays=job/'control/inputs/pb1-supervision'
if arrays.exists():result['materialized_supervised_arrays']=len(list(arrays.glob('*.npz')))
for name in ['progress.json','metrics.json','failure.json','latest-exact-GPU-restore.json','recovery-v2.json','PB1-BC-cold-next-step-comparison.json','PB1-BC-next-step-timing.json']:
 path=job/name
 if path.exists():
  assert not path.is_symlink() and path.stat().st_size<=8*2**20
  value=json.loads(path.read_text())
  if name=='metrics.json':
   original=value
   value={k:original.get(k) for k in ['complete','learning_role','engineering_only','complete_training_BO3','positive_supervised_optimizer_steps','PPO_effective_unique_credit','wall_seconds_this_attempt','model_sha256']}
   for key in ['validation_before','validation_after']:
    metrics=original.get(key)
    value[key]=None if not metrics else {k:metrics.get(k) for k in
      ['counts','joint_action_NLL_per_nonforced_decision','joint_action_class_accuracy','conditional_class_accuracy','source_model_revision','teacher_forcing_only_not_strength_evidence']}
  if name=='recovery-v2.json':value={'run_id':value['run_id'],'epoch':value['epoch'],'points':[{'generation':p['generation'],'cursor':p['cursor'],'model_revision':p['model'].get('state_revision'),'commit_id':p['commit_id']} for p in value['points']]}
  result[name]=value
log=job/'logs/payload.log'
cadence=job/'framework-v2-cadence.jsonl'
if cadence.exists():
 assert not cadence.is_symlink() and cadence.stat().st_size<=4*2**20
 rows=[json.loads(line) for line in cadence.read_text().splitlines() if line.strip()]
 result['cadence_readonly']={'records':len(rows),'last':rows[-1] if rows else None,
  'maximum_observed_reliable_gap_seconds':max((r['reliable_commit_gap_seconds'] for r in rows if r.get('reliable_commit_gap_seconds') is not None),default=0)}
outbox=job/'archive-outbox'
if outbox.exists():
 paths=sorted(outbox.glob('[0-9]'*8+'.json'))
 assert len(paths)<=4096
 pending=[]
 for path in paths:
  assert not path.is_symlink() and path.stat().st_size<=64*1024
  row=json.loads(path.read_text())
  if not (job/'archive-acks'/path.name).exists():pending.append(row)
 result['archive_queue_readonly']={'total_objects':len(paths),'pending_objects':len(pending),
  'pending_bytes':sum(row['bytes'] for row in pending)}
if log.exists():
 with log.open('rb') as stream:
  stream.seek(max(0,log.stat().st_size-4500));result['payload_log_tail']=stream.read().decode(errors='replace')
print(json.dumps(result))
'''.replace('LEASE',repr(lease),1)
    began=time.monotonic()
    response=subprocess.run(ssh_command(config),input=remote,text=True,capture_output=True,timeout=45)
    elapsed=time.monotonic()-began
    if response.returncode:
        atomic_json(args.output,{'at':utcnow(),'complete':False,'source_run_id':args.run,
            'read_only_no_server_write':True,'CPU_seconds':elapsed,'exit_code':response.returncode,
            'error':response.stderr[-1500:],'accounting_pending_until_active_original_raw_closes':True,
            'script_sha256':sha256(__file__)})
        raise RuntimeError('Read-only identity probe failed: '+response.stderr[-1500:])
    result=json.loads(response.stdout)
    result.update(at=utcnow(),CPU_seconds=elapsed,source_run_id=args.run,
        accounting_pending_until_active_original_raw_closes=True,script_sha256=sha256(__file__))
    atomic_json(args.output,result)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
