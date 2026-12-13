"""Close local resource books after the last controlled audit and verify process identities."""
from dm5_base import *
from dm5_freeze import locked
def local_processes(s,h):
    import psutil
    now=psutil.Process(os.getpid())
    ignored={now.pid,*[r.pid for r in now.parents()]}
    job_pids=set()
    for path in (M/'local').glob('*/ticket.json'):job_pids.add(load(path)['pid'])
    workers=set()
    for lbl in 'GABCDE':
        for row in load(verify(h['indices'][lbl])):
            workers.add(load(verify(row['series']))['worker_pid'])
    target=job_pids|workers
    live=[]
    for pr in psutil.process_iter(['pid','name','ppid']):
        if pr.pid in ignored:continue
        name=(pr.info['name'] or '').lower()
        if not (name.startswith(('python','cabt','ptcg','ssh.')) or pr.info['ppid'] in target):continue
        try:
            command=' '.join(pr.cmdline()).lower()
            cwd=Path(pr.cwd()).resolve()
            if (M.name.lower() in command or 'dm5_' in command or ('ptcg' in command and ('worker' in command or 'train' in command))
                or (name.startswith(('python','ptcg','cabt')) and (cwd==ROOT or ROOT in cwd.parents))):
                live.append(dict(pid=pr.pid,name=name))
        except psutil.NoSuchProcess:pass
        except psutil.AccessDenied:
            if pr.pid in target or pr.info['ppid'] in target:raise
    check(not live and not now.children(recursive=True) and not (A/'job.lock').exists(),'local workers still active '+str(live))
    check(shutil.disk_usage(ROOT).free>=20*GIB,'physical reserve')
    return dict(active_local_worker_count=len(live),workers=live,local_tickets_checked=len(job_pids),distinct_series_worker_pids_checked=len(workers),job_lock_absent=True,
                local_free_bytes=shutil.disk_usage(ROOT).free,controller_OS_lock_successfully_acquired=True,
                sole_controller=OWNER,excluded_own_verifier_pid=now.pid,stage_active_run=s['active_run_id'],at=utcnow())
def ledger(s,h):
    used=s['budget_used'];before=h['baseline_budget_used'];limits=load(PP)['budget']
    reserves={'gpu_job_wall_hours':8,'cpu_job_wall_hours':12,'executed_research_experiments':6}
    caps={'gpu_job_wall_hours':h['GPU_hours_max'],'cpu_job_wall_hours':h['CPU_hours_max'],'executed_research_experiments':h['total_raw_max']}
    consumption={k:used[k]-before[k] for k in (*caps,'new_workspace_artifacts_gib')}
    stage_left={k:cap-consumption[k] for k,cap in caps.items()}
    project_left={k:limits[k+'_max']-used[k]-reserve for k,reserve in reserves.items()}
    check(min(*stage_left.values(),*project_left.values())>=0 and used['new_workspace_artifacts_gib']<=limits['new_workspace_artifacts_gib_max'],'capacity')
    classes={k:len(h[k+'_run_ids']) for k in h['raw_limits']}
    all_runs={rid for k in classes for rid in h[k+'_run_ids']}
    rows={};waits=0;pre=0;archive=0
    for link in h['receipts']:
        item=load(verify(link));rid=item.get('run_id',item.get('run'))
        check(rid and rid not in rows,'duplicate charge '+str(rid))
        row={k:item[k] for k in ('GPU_seconds','GPU_wall_seconds','CPU_seconds','at','kind','status','error','archive_seconds','returned','max_gap','shared_wait','continuation','zero_start','accepted','branch') if k in item}
        if 'zero_start' in item:
            folder=ROOT/'runs'/rid;paths=list((folder/'admission-wait').glob('*.json'))
            seconds=0.
            for path in paths:
                observation=load(path)
                identity=observation.get('lease',observation)
                check(identity['run_id']==rid and identity['unit']==load(folder/'PLAN_BEFORE_START.json')['unit'],'shared wait binding')
                check((observation.get('refusal',{}).get('no_service_started') and observation['refusal']['deferred_start']) or
                      ('probe' in observation and not observation['probe']['ready'] and not observation['probe']['owned_running_jobs']),'missing wait observation')
                seconds+=observation['verified_shared_sleep']
            row['pre_start_shared_sleep_s']=seconds;row['admission_evidence_count']=len(paths)
            pre+=seconds;waits+=row['shared_wait'];archive+=row['archive_seconds']
            row['server_capacity_authority']=ref(folder/'STORAGE_AUTHORITY.json') if (folder/'STORAGE_AUTHORITY.json').exists() else None
        row['receipt']=link;rows[rid]=row
    check(all_runs==set(rows) and len(rows)==sum(classes.values())==consumption['executed_research_experiments'],'ticket ledger')
    check(all(classes[k]<=h['raw_limits'][k] for k in classes),'ticket type cap')
    for label in ('gpu','cpu'):
        value=sum(x.get(label.upper()+'_seconds',0) for x in rows.values())/3600
        check(abs(value-consumption[label+'_job_wall_hours'])<1e-7,'cost mismatch '+label)
    remote=load(verify(h['server_idle']))
    return dict(raw_by_kind=classes,raw_limits=h['raw_limits'],entries=rows,pre_start_capacity_wait_s=pre,service_observed_wait_s=waits,
              terminal_archive_support_CPU_seconds=archive,accounting='Net GPU service clock less measured in-service waits. Pre-start probe time booked on CPU, identity-bound blocked sleeps separate. CPU time uses job wall clock, including preparation and archive. Archive support already included.',
              original=before,totals=used,stage_cost=consumption,stage_left=stage_left,project_ordinary_left=project_left,protected_reserves=reserves,
              project_limits={k:limits[k+'_max'] for k in (*caps,'new_workspace_artifacts_gib')},stage_limits=caps,
              physical_floor_GiB=20,local_free_bytes=shutil.disk_usage(ROOT).free,server_free_bytes=remote['owned_free_bytes'],server_logical_bytes=remote['owned_logical_bytes'],server_logical_cap=h['last_server_cap'],
              amendments=h['budget_amendments'],preparation_restart_receipt=ref(M/'CONTROLLER_REATTACH_198.json'),initial_authority=h['authority'],failures_retained=True)
def rollup():
    with exclusive(LOCK):
        s=idle();h=phase(s);validate_no_unreconciled_remote(ROOT,s)
        check(h['status']=='verified_shutdown','must verify remote first')
        for f in h['budget_amendments']:verify(f)
        baseline=load(M/'before_activation/state.json')
        check(s['goal_status']==baseline['goal_status']=='paused' and s['controller_thread_id']==OWNER and h['uploads']==0,'old authority')
        proof=local_processes(s,h)
        h['local_idle']=put(M/'LOCAL_FINAL_IDLE.json',proof)
        data=ledger(s,h)
        h['budget_report']=put(M/'BUDGET_ACCOUNTING.json',data)
        h['status']='reporting'
        publish(s,'DM5 computation and independent stop checks complete. Final report and closure only.')
        print(data['raw_by_kind'],data['stage_cost'],data['project_ordinary_left'],data['stage_left'],proof)
if __name__=='__main__':rollup()
