"""Read recent exact owned live progress independently of archive drain."""
import argparse
import json
import subprocess
import sys

from dm3_common import AUTONOMY, KEY, ROOT, load, ref, save, utcnow
from ptcg_lab.pb2_server_agent import DM3_AUTH


REMOTE = r'''
import json
import os
from pathlib import Path
import subprocess

root=Path('/srv/storage4/project_user/ptcg-hybrid-v3')
job=root/'jobs'/LEASE['run_id']
assert job.resolve()==job and job.stat().st_uid==os.getuid()
ticket=json.loads((job/'ticket.json').read_text())
assert (ticket['run_id'],ticket['unit'],ticket['lease_epoch'])==(LEASE['run_id'],LEASE['unit'],LEASE['lease_epoch'])
assert json.loads((job/'identity.json').read_text())==LEASE['identity']
props=subprocess.check_output(['systemctl','--user','show',ticket['unit'],'--no-pager','-p','InvocationID,ActiveState,SubState,ControlGroup'],text=True,timeout=10)
properties=dict(row.split('=',1) for row in props.splitlines() if '=' in row)
assert properties['InvocationID']==LEASE['identity']['invocation_id'] and properties['ActiveState']=='active'
progress_file=job/'progress.json'
progress=json.loads(progress_file.read_text()) if progress_file.exists() else {}
control=None
if CHECKPOINT:
    import hashlib
    manifest=job/'training-manifest.raw.json'
    assert manifest.resolve()==manifest and manifest.stat().st_uid==os.getuid()
    assert hashlib.sha256(manifest.read_bytes()).hexdigest()==MANIFEST_SHA256
    assert json.loads(manifest.read_text())['cooperative_resource_control'] is True
    assert progress['learning_role']=='OPPONENT_BC' and progress['model_state_revision']>0
    path=job/'manual-training-control.json'
    assert not path.is_symlink()
    previous=json.loads(path.read_text()) if path.exists() else None
    if previous:
        assert path.stat().st_uid==os.getuid() and (previous['run_id'],previous['lease_epoch'])==(LEASE['run_id'],LEASE['lease_epoch'])
        assert previous['command']!='stop'
    control={'run_id':LEASE['run_id'],'lease_epoch':LEASE['lease_epoch'],
             'command':'stop','sequence':0 if previous is None else previous['sequence']+1,
             'reason':'DM3 observed repeated full storage scan delay; checkpoint exact positive BC state before engineering change'}
    temporary=path.with_name(path.name+'.'+str(os.getpid())+'.tmp')
    with temporary.open('x') as out:
        json.dump(control,out);out.flush();os.fsync(out.fileno())
    temporary.replace(path)
recent = []
cadence_file=job/'framework-v2-cadence.jsonl'
if cadence_file.exists():
    with cadence_file.open('r') as stream:
        for row in stream:
            recent.append(json.loads(row))
cadence=[]
for row in recent[-4:]:
    cadence.append({key:value for key,value in row.items() if ('seconds' in key or 'generation' in key or key=='event')})
keys=('at','stage','BC_complete_training_BO3','model_state_revision','nonforced_decisions','last_batch_seconds','joint_action_NLL','version','trained_decisions','pending_decisions')
restore={}
for name in ('latest-exact-GPU-restore.json','complete-inherited-state-restore.json'):
    path=job/name
    if path.exists():restore[name]=json.loads(path.read_text())
initialization={name:(job/name).stat().st_size for name in ('checkpoint.pt','checkpoint-commits/index.json',
    'payload-config.json','derived-inheritance.json','framework-v3-native-manifest.json','logs/payload.log','stderr.log')
    if (job/name).is_file()}
print(json.dumps({'run_id':LEASE['run_id'],'progress':{k:progress.get(k) for k in keys},'recent_reliable_cadence':cadence,
                  'restoration':restore,'initialization_files':initialization,'cooperative_control':control}))
'''


def main(checkpoint, stop_ppo=False):
    state=load(AUTONOMY/'state.json')
    run=state['forward_phases'][KEY]['training_run_ids'][-1] if stop_ppo else state['active_run_id']
    if not run or not any(run in state['forward_phases'][KEY][f'{role}_run_ids'] for role in ('training','engineering')):
        raise ValueError('No DM3 remote active job is registered')
    folder=ROOT/'runs'/run
    configuration=load(folder/'config.json')
    if stop_ppo:
        lease=load(folder/'same-invocation-receiver/ATTACHMENT.json')['lease']
        current=load(folder/'remote-job.json')
        if any(lease[k]!=current[k] for k in ('run_id','attempt','lease_epoch','unit','deadline_unix')):
            raise ValueError('Owned PPO reattachment identity differs')
        if configuration['PB2_learning_role']!='D' or configuration['engineering_only']:
            raise ValueError('User stop must target only the original scientific PPO')
    else:
        lease=load(folder/'remote-job.json')
    if configuration['PB2_authorization']!=DM3_AUTH or not lease['identity']:
        raise ValueError('Wait for the exact owned GPU service identity')
    sys.path.insert(0,str(ROOT/'scripts'))
    from ac1_register import approved_ssh_command
    program=REMOTE
    if stop_ppo:
        program=program.replace("assert progress['learning_role']=='OPPONENT_BC' and progress['model_state_revision']>0",
            "assert json.loads(manifest.read_text())['training_config']['PB2_arm']=='D'\n    assert progress['trained_decisions']>=98389")
        program=program.replace('DM3 observed repeated full storage scan delay; checkpoint exact positive BC state before engineering change',
                                'User cleared the DM3 goal; stop this owned PPO and preserve its latest valid state')
    request=('LEASE = '+repr(lease)+'\nCHECKPOINT = '+repr(checkpoint or stop_ppo)+'\nMANIFEST_SHA256 = '+
             repr(ref(folder/'remote-training-manifest.json')['sha256'])+'\n'+program)
    result=subprocess.run(approved_ssh_command(configuration),input=request,text=True,capture_output=True,timeout=35,check=True)
    evidence=json.loads(result.stdout)
    if checkpoint or stop_ppo:
        target=folder/('DM3_USER_CLEAR_COOPERATIVE_STOP.json' if stop_ppo else 'DM3_COOPERATIVE_CAPACITY_PERFORMANCE_CHECKPOINT.json')
        if target.exists():
            raise FileExistsError(target)
        save(target,{'at':utcnow(),'same_run_cooperative_request':evidence,'original_lease':ref(folder/'remote-job.json')})
    print(json.dumps(evidence,ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--checkpoint',action='store_true')
    parser.add_argument('--stop-ppo',action='store_true')
    args=parser.parse_args()
    main(args.checkpoint,args.stop_ppo)
