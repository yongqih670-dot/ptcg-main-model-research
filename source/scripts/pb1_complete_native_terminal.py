"""Fetch already finished original C outputs within its same1800s case."""
from pathlib import Path
import base64,hashlib,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

def main():
    began=time.monotonic();run=ROOT/'runs/20261110T063350Z_pb1-C-native-PPO-002_2d1e3a'
    sp=ROOT/'research/autonomy/state.json';state=read_json(sp)
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Original wrapper must be terminal')
    lease=read_json(run/'remote-job.json');config=read_json(run/'config.json')
    spent=sum(x.get('counted_execution_seconds',x['seconds']) for x in read_json(run/'attempts.json'))+read_json(run/'controller-preparation-CPU.json')['CPU_seconds']
    if spent+60>1800:raise ValueError('No same-original-raw support remainder')
    folder=run/'CPU-original-terminal-fetch-003';folder.mkdir(exist_ok=False)
    remote=r'''import os,json,base64,hashlib,subprocess,signal
from pathlib import Path
signal.alarm(35)
lease=LEASE
job=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/lease['run_id']
assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==lease['identity']['host_boot_id']
p=subprocess.run(['systemctl','--user','show',lease['unit'],'--property=InvocationID,ExecMainStartTimestampMonotonic,ActiveState,SubState,ControlGroup,Result,ExecMainStatus'],text=True,capture_output=True,check=True,timeout=10)
props=dict(line.split('=',1) for line in p.stdout.splitlines() if '=' in line)
assert props['InvocationID']==lease['identity']['invocation_id'] and props['ExecMainStartTimestampMonotonic']==lease['identity']['start_monotonic']
assert props['Result']=='success' and props['ControlGroup']=='' and props['ExecMainStatus']=='0' and props['SubState']=='exited'
names=['trial-metrics.json','metrics.json','framework-v2-cold-recovery.json','progress.json','payload-config.json','derived-inheritance.json','latest-exact-GPU-restore.json','complete-inherited-state-restore.json','recovery-v2.json','PB1-frozen-start-index.json','PB1-frozen-start.json','PB1-new-GPU-stream-origin.json','framework-v2-cadence.jsonl','phase-timing-train.json','training-updates.json','league.json','logs/payload.log','PB1-real-input-parity.json','PB1-real-full-BPTT.json','PB1-next-step-reference.json','PB1-cold-next-step-comparison.json','framework-v3-native-manifest.json','checkpoint-commits/index.json','resource-training-control.json']
files={}
for name in names:
 path=job/name
 assert path.exists() and not path.is_symlink() and path.stat().st_size<=8*2**20,name
 data=path.read_bytes();files[name]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'base64':base64.b64encode(data).decode()}
assert not (job/'PB1-selfplay-snapshot-audit.json').exists()
print(json.dumps({'service':props,'files':files,'read_only':True,'obsolete_selfplay_report_absent':True}))
'''.replace('LEASE',repr(lease),1)
    response=subprocess.run(ssh_command(config),input=remote,text=True,capture_output=True,timeout=45)
    if response.returncode:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'CPU_seconds':time.monotonic()-began,'error':response.stderr[-2000:]})
        raise RuntimeError('Original finite terminal read failed; preserve this receipt')
    result=json.loads(response.stdout)
    for name,row in result['files'].items():
        data=base64.b64decode(row['base64'],validate=True)
        if len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('Original bytes changed')
        path=folder/'originals'/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        if name!='metrics.json':
            target=run/'remote-results'/('payload.log' if name=='logs/payload.log' else name)
            if target.exists():
                if sha256(target)!=row['sha256']:raise ValueError('An original terminal object conflicts')
            else:target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    actual=read_json(folder/'originals/trial-metrics.json')
    if not actual['complete'] or actual['model_revision']!=1 or actual['scientific_decision_credit']!=0:
        raise ValueError('Only an actual successful disposable C procedure may be reconciled')
    path=run/'metrics.json'
    if path.exists():(folder/'metrics.before.bin').write_bytes(path.read_bytes())
    atomic_json(path,{**actual,'complete':True,'final_service_identity':lease['identity'],
        'original_wrapper_exit1_and_failure_receipt_preserved':True,'original_terminal_fetch':{'path':folder.relative_to(ROOT).as_posix()},
        'engineering_procedure_result':'Actual server procedure passed; original local wrapper failed on an obsolete fixed-panel selfplay-report collection name; no GPU repeat or new raw'})
    prior_failures=list(run.glob('CPU-original-terminal-fetch-*/FAILED.json'))
    cost=time.monotonic()-began+2+sum(read_json(p)['CPU_seconds'] for p in prior_failures);fee=folder/'CPU_ACCOUNTING.json'
    atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'same_original_raw':run.name,'new_raw':0,
        'read_only':True,'exact_successful_empty_service':result['service'],'original_exit1_and_all_costs_preserved':True,
        'no_missing_report_fabricated':True,'prior_read_failures_charged':[p.relative_to(ROOT).as_posix() for p in prior_failures],
        'actual_original_files':{k:{n:v[n] for n in ['sha256','bytes']} for k,v in result['files'].items()}})
    ph=state['forward_phases']['PB1'];ph['CPU_seconds_charged']+=cost;state['budget_used']['cpu_job_wall_hours']+=cost/3600
    ph['support_CPU_receipts'].append({'path':fee.relative_to(ROOT).as_posix(),'sha256':sha256(fee)})
    state.update(updated_at=utcnow(),last_completed_action='Original successful C server outputs collected after local obsolete-report failure; full CPU archive and binder still required')
    atomic_json(sp,state);print({'files':len(result['files']),'actual_worker_complete':True,'original_wrapper_exit1_preserved':True,'CPU_seconds':cost,'new_raw':0})

if __name__=='__main__':main()
