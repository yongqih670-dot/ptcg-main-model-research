"""Read-only continuation snapshot; no process control or admission tokens."""
import json,time
from pathlib import Path
import psutil
HERE=Path(__file__).resolve().parent;V3=HERE.parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def live(pid,created):
    try:return psutil.Process(pid).create_time()==created
    except (psutil.NoSuchProcess,psutil.AccessDenied):return False
a=read(HERE/'RESUME_ACTIVATION.json');owner=read(V3/'reports/owner.json');c=read(V3/'reports/CONTINUATION.json')
charged=a['previous_closed_CPU_seconds']+a['preflight_CPU_seconds']+time.time()-a['active_window_started_at'] if owner['phase']=='running' else read(HERE/'RESUME_COSTS.json')['cumulative_CPU_seconds']
r=dict(phase=c['phase'],controller=owner['phase'],controller_identity_live=live(owner['pid'],owner['created']),RAM_GiB=round(psutil.virtual_memory().available/2**30,2),remaining_CPU_hours=round((43200-charged)/3600,3))
if c.get('resource_admission'):
    w=c['resource_admission'];r.update(wait_phase=w['target_phase'],required_RAM_GiB=round(w['required_RAM_bytes']/2**30,3),wait_seconds=round(w['elapsed'],1))
if c.get('active_finite_job_receipt'):
    p=read(V3/c['active_finite_job_receipt']);label=p['command'][5] if '--child' in p['command'] else p['command'][4];job=V3/'work'/label/('job-'+label)
    r.update(case=label,mode=p['context']['stage'],status=p['status'],worker_identity_live=live(p.get('PID',-1),p.get('created')),elapsed=round(p.get('seconds',time.time()-p['started_at']),1),returncode=p.get('returncode'))
    if job.exists():
        r.update(ready_BO3=len(list((job/'series').glob('[0-9]'*6+'.json'))),ACKs=len(list((job/'archive-acks').glob('*.json'))),queued=len(list((job/'archive-outbox').glob('*.json'))))
        if (job/'progress.json').exists():r['progress']=read(job/'progress.json')
        if (job/'recovery-v2.json').exists():
            points=read(job/'recovery-v2.json')['points'];r['generations']=[p['generation'] for p in points]
            if p['context']['stage']=='perf':r['commit_age']=round(time.time()-points[-1]['committed_unix'],1)
    if p['context']['stage']=='retention':
        bundle=V3/'retained'/f'{label}.tar.gz';r['bundle_MiB']=round(bundle.stat().st_size/2**20,1) if bundle.exists() else None
if (HERE/'TERMINAL.json').exists():r['terminal']=read(HERE/'TERMINAL.json')
print(json.dumps(r,ensure_ascii=False))
