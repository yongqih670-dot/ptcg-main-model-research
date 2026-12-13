"""Compact read-only snapshots; never controls jobs or displays admission tokens."""
import json,time
from pathlib import Path
import psutil
V3=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def main():
    continuation=read(V3/'reports/CONTINUATION.json');receipt=continuation.get('active_finite_job_receipt');owner=read(V3/'reports/owner.json')
    result=dict(phase=continuation['phase'],controller=owner['phase'],RAM_GiB=round(psutil.virtual_memory().available/2**30,2),reservation_remaining_hours=round((read(V3/'reports/LOCAL_BUDGET.json')['local_cap_seconds']-(time.time()-read(V3/'AUTHORITY.json')['at'])-read(V3/'reports/SUPPORT_LEDGER.json')['records'][0]['wall_seconds'])/3600,3))
    if receipt:
        r=read(V3/receipt);label=r['command'][4];job=V3/'work'/label/('job-'+label if label.startswith('D-') else 'job')
        result.update(case=label,job_status=r['status'],mode=r['context']['stage'],elapsed=round(r.get('seconds',time.time()-r['started_at']),1),returncode=r.get('returncode'))
        if job.exists():
            result.update(ready_BO3=len(list((job/'series').glob('[0-9]'*6+'.json'))),ACKs=len(list((job/'archive-acks').glob('*.json'))),queued=len(list((job/'archive-outbox').glob('*.json'))))
            if (job/'progress.json').exists():result['progress']=read(job/'progress.json')
            if (job/'recovery-v2.json').exists():
                points=read(job/'recovery-v2.json')['points'];result['generations']=[p['generation'] for p in points];result['commit_age']=round(time.time()-points[-1]['committed_unix'],1)
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
