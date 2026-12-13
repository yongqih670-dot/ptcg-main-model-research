"""Book actual PF1 local artifacts before the next finite controlled job."""
from pathlib import Path
import math,shutil
from .io import read_json,atomic_json,sha256,utcnow

def book_and_admit(root,next_growth_bytes=0):
    root=Path(root);sp=root/'research/autonomy/state.json';pp=root/'research/autonomy/policy.json';s=read_json(sp);p=read_json(pp);h=s['forward_phases']['PF1'];base=(root/h['protocol']['path']).parent
    assert type(next_growth_bytes) is int and next_growth_bytes>=0 and s['controller_thread_id']==h['controller_thread_id']
    folders=[base,*[root/'runs'/rid for role in ('engineering','training','evaluation') for rid in h[role+'_run_ids']]]
    actual=sum(path.stat().st_size for folder in folders for path in folder.rglob('*') if path.is_file())
    old_booked=h.get('local_artifact_bytes_booked',0);baseline=h['baseline_budget_used']['new_workspace_artifacts_gib'];expected=baseline+old_booked/2**30
    assert abs(s['budget_used']['new_workspace_artifacts_gib']-expected)<1e-6,'Unreconciled outside-stage local artifact charge'
    s['budget_used']['new_workspace_artifacts_gib']=baseline+actual/2**30;h['local_artifact_bytes_booked']=actual
    forecast=math.ceil(next_growth_bytes*1.3);free=shutil.disk_usage(root).free
    assert free-forecast>=20*2**30,'Next controlled job would consume the physical20GiB local reserve'
    need=s['budget_used']['new_workspace_artifacts_gib']+forecast/2**30;cap=p['budget']['new_workspace_artifacts_gib_max']
    if need>cap:
        authority=read_json(root/h['authority']['path']);assert authority['applicable_prior_human_budget_instruction']=='明确好方案内容与方向，让主对话推进实验，实验预算按需求自行增加'
        ceiling=math.ceil(need/8)*8;p['budget']['new_workspace_artifacts_gib_max']=ceiling
        path=base/('LOCAL_ARTIFACT_FORWARD_'+str(__import__('time').time_ns())+'.json');atomic_json(path,{'at':utcnow(),'authority':h['authority'],'old_cap_GiB':cap,'new_cap_GiB':ceiling,'actual_current_cumulative_GiB':s['budget_used']['new_workspace_artifacts_gib'],'next_bounded_job_forecast_bytes_plus30pct':forecast,'physical_free_bytes':free,'physical20GiB_final_reserve_unchanged':True,'old_artifacts_and_all_fees_retained':True});h['budget_amendments'].append({'path':path.relative_to(root).as_posix(),'sha256':sha256(path)});atomic_json(pp,p)
    atomic_json(sp,s);lp=root/'research/autonomy/latest-continuation.json';l=read_json(lp);l.update(at=utcnow(),PF1=h,budget_snapshot=s['budget_used']);atomic_json(lp,l)
    return s,p
