"""Check the active AC1 restore and sampling on its exact owned invocation."""
import json
import subprocess

from ac1_prepare import AUTONOMY, BASE, ROOT, ref
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.ptcg_ssh_transfer import approved_ssh_command


def main():
    state = read_json(AUTONOMY/'state.json')
    phase = state['forward_phases']['AC1']
    run_id = state['active_run_id']
    assert run_id in phase['training_run_ids']
    run = ROOT/'runs'/run_id
    lease = read_json(run/'remote-job.json')
    assert lease['run_id']==run_id and lease['identity']
    config = read_json(run/'config.json')
    query = 'RUN, UNIT, EPOCH = '+repr((run_id,lease['unit'],lease['lease_epoch']))+'\n'+r'''
from pathlib import Path
import json, os, subprocess, time
root=Path('/srv/storage4/project_user/ptcg-hybrid-v3')
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
job=root/'jobs'/RUN
assert job.resolve()==job and job.stat().st_uid==1005
ticket=json.loads((job/'ticket.json').read_text())
assert (ticket['run_id'],ticket['unit'],ticket['lease_epoch'])==(RUN,UNIT,EPOCH)
raw=subprocess.check_output(['systemctl','--user','show',UNIT,'--no-pager','-p','LoadState,ActiveState,SubState,MainPID,ControlGroup,Result,ExecMainStatus,InvocationID,ExecMainStartTimestampMonotonic'],text=True,timeout=8)
props=dict(line.split('=',1) for line in raw.splitlines() if '=' in line);props['unit']=UNIT
files={name:json.loads((job/name).read_text()) for name in ('latest-exact-GPU-restore.json','derived-inheritance.json','progress.json','inflight.json','failure.json') if (job/name).exists()}
logs={}
for name in ('stderr.log','logs/payload.log'):
 path=job/name
 if path.is_file():
  with path.open('rb') as handle:
   handle.seek(max(0,path.stat().st_size-1800));logs[name]=handle.read().decode(errors='replace')
print(json.dumps({'props':props,'boot':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
  'files':files,'logs':logs,'gpu':ticket['gpu_index'],'server_unix':time.time(),
  'latest_files':sorted(x.name for x in job.iterdir()),
  'series_files':len(list((job/'series').glob('*.json')))}))
'''
    raw = subprocess.run(approved_ssh_command(config), input=query, text=True, capture_output=True,
                         timeout=25, check=True)
    result = json.loads(raw.stdout)
    from ptcg_lab.systemd_job import identity
    assert identity(result['props'],result['boot'])==lease['identity']
    print(json.dumps(result,ensure_ascii=False),flush=True)
    restore = result['files'].get('latest-exact-GPU-restore.json')
    progress = result['files'].get('progress.json') or {}
    first_proof = BASE/'LIVE_RESTORE_AND_SAMPLING.json'
    if (not first_proof.exists() and restore and restore['model_optimizer_all_RNG_exact'] and
            progress.get('stage') in ('collecting','series_committed','optimizing','update_committed') and
            result['props']['SubState']=='running'):
        atomic_json(first_proof,{'at':utcnow(),'run_id':run_id,'lease_epoch':lease['lease_epoch'],
            'identity':lease['identity'],'gpu':result['gpu'],'restore':restore,'progress':progress,
            'completed_series_files':result['series_files'],'inflight':result['files'].get('inflight.json')})
        latest_path=AUTONOMY/'latest-continuation.json'
        latest=read_json(latest_path)
        latest.update(at=utcnow(),current_phase='AC1_NATIVE_PPO',active_run_id=run_id,
                      active_job_identity=state['active_job'],active_cost_not_finalized=True,
                      AC1={**phase,'live_restore_and_sampling':ref(first_proof)},
                      next_action='Complete the fixed native PPO continuation, then the frozen A/AC1 comparison.')
        atomic_json(latest_path,latest)


if __name__=='__main__':
    main()
