"""Read terminal wait events and post the newly authorized explicit wait credit."""
import base64, hashlib, json, subprocess, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

start=time.monotonic();sp=ROOT/'research/autonomy/state.json';state=read_json(sp)
assert not state.get('active_run_id') and not state.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,state)
rid='20261028T110225Z_tr12-full-tail-GPU-acceptance_f85b47';run=ROOT/'runs'/rid
cfg=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
params={'lease':lease,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
        'module_sha256':read_json(run/'remote-source.json')['ptcg_lab/systemd_job.py']}
code='P='+repr(params)+r'''
import pathlib,os,json,sys,hashlib,base64
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');lease=P['lease'];job=root/'jobs'/lease['run_id']
for path in [root,root/'jobs',job,job/'control/ptcg_lab/systemd_job.py',job/'control-events']:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid():raise ValueError('Unowned source')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256']:raise ValueError('Manifest changed')
if hashlib.sha256((job/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()!=P['module_sha256']:raise ValueError('Runtime source changed')
if json.loads((job/'identity.json').read_text())!=lease['identity']:raise ValueError('Invocation changed')
sys.path.insert(0,str(job/'control'))
from ptcg_lab import systemd_job
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(lease['unit'])
if not systemd_job.terminal(props) or systemd_job.identity(props,boot)!=lease['identity']:raise ValueError('Exact service is not terminal')
rows=[]
for p in sorted((job/'control-events').glob('*.json')):
 if p.is_symlink() or p.stat().st_uid!=os.getuid() or p.stat().st_size>16384:raise ValueError('Event envelope')
 raw=p.read_bytes();rows.append({'path':'control-events/'+p.name,'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode()})
if len(rows)>256:raise ValueError('Event count exceeded')
print(json.dumps({'terminal_identity':lease['identity'],'events':rows}))
'''
result=subprocess.run(ssh_command(cfg),input=code,text=True,encoding='utf-8',capture_output=True,timeout=35)
if result.returncode:raise RuntimeError(result.stderr[-500:])
actual=json.loads(result.stdout);events=[]
for item in actual['events']:
    raw=base64.b64decode(item['base64'],validate=True)
    assert hashlib.sha256(raw).hexdigest()==item['sha256']
    row=json.loads(raw);assert row['run_id']==rid and row['lease_epoch']==lease['lease_epoch']
    assert row['sequence']==len(events)
    path=run/'remote-results'/item['path'];path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():assert path.read_bytes()==raw
    else:
        with path.open('xb') as f:f.write(raw)
    events.append(row)
open_wait={};closed=[]
for row in events:
    pid=row['process_id']
    if row['stage']=='paused_for_resource':
        assert pid not in open_wait
        open_wait[pid]=row
    elif row['stage']=='resumed_after_resource_pause':
        prior=open_wait.pop(pid)
        # The legacy early-pause acceptance is a manual test, not shared waiting.
        if prior['reasons']==['External GPU compute process observed']:
            seconds=float(row['resource_pause_seconds']);assert 0<=seconds<1800
            closed.append({'start_sequence':prior['sequence'],'end_sequence':row['sequence'],
                           'process_id':pid,'seconds':seconds})
assert not open_wait, 'Unclosed waits require separate terminal interval proof'
gross=read_json(run/'attempts.json')[0]['seconds'];credit=sum(x['seconds'] for x in closed)
assert 0<=credit<=gross
auth=ROOT/'research/autonomy/authorizations/TR12-shared-wait-exemption-20261028.json'
ref=lambda p:{'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
out=run/'verified-shared-wait-accounting.json';assert not out.exists()
report={'at':utcnow(),'run_id':rid,'authorization':ref(auth),'terminal_receipt':ref(run/'remote-terminal.json'),
        'gross_wall_seconds_unchanged':gross,'verified_shared_wait_seconds':credit,'counted_execution_seconds':gross-credit,
        'intervals':closed,'events':[ref(run/'remote-results'/x['path']) for x in actual['events']],
        'historical_attempt_seconds_and_deadline_unchanged':True,'unknown_time_not_exempted':True}
atomic_json(out,report)
state['budget_used']['gpu_job_wall_hours']-=credit/3600
elapsed=time.monotonic()-start
state['budget_used']['cpu_job_wall_hours']+=(elapsed+1.6525918)/3600
state.setdefault('resource_wait_accounting',[]).append({'at':utcnow(),'run_id':rid,
    'compute_kind':'gpu','gross_seconds':gross,'exempt_shared_wait_seconds':credit,'evidence':ref(out)})
state.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_WAIT_EXEMPTION_TERMINAL_AUDIT',
    'budget_hypothesis_id':'TR12','CPU_seconds':elapsed+1.6525918,'earlier_GPU_probe_seconds':1.6525918,'evidence':ref(out)})
state['forward_phases']['TR12']['pending_wait_clock_authorization']=ref(auth)
state.update(updated_at=utcnow(),current_phase='TR12_WAIT_CLOCK_DIFFERENCE_PENDING',
    next_action='Validate active-time deadline and wait-accounting controls before the next timed TR12 segment.')
atomic_json(sp,state)
continuation=read_json(ROOT/'research/autonomy/latest-continuation.json')
continuation.update(at=utcnow(),current_phase=state['current_phase'],next_action=state['next_action'],
    budget_snapshot=state['budget_used'],TR12_wait_exemption_authorization=ref(auth),
    TR12_current_wait_accounting=ref(out),TR12_wait_clock_runtime_activation_pending=True)
atomic_json(ROOT/'research/autonomy/latest-continuation.json',continuation)
print({'gross_seconds':gross,'verified_shared_wait_seconds':credit,'counted_seconds':gross-credit,'evidence':ref(out)})
