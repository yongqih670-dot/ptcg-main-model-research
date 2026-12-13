"""Sole tracked controller. One service per ticket. Immutable plans and reconcilable leases."""
from dm5_build import *
import uuid,math
from datetime import datetime,timezone
from dm4_engineering_controller import lease_fields,archive
from dm4_science_controller import stop_receipt
from ptcg_lab.resource_profile import validate_local_authority
def announce(s,action):
    publish(s,action)
    latest=load(LP)
    latest['remote_job']=s.get('remote_job')
    latest['remote_job_status']='DM5_in_progress' if s.get('active_run_id') else 'success_exited_empty_cgroup'
    latest['active_cost_not_finalized']=bool(s.get('active_run_id'))
    save(LP,latest)
def plan(s,branch):
    h=phase(s);protocol=load(verify(h['protocol']))
    base=load(R/'DM4_CONFIG.json')
    original=load(ROOT/'runs'/base['parent_source']['run_id']/'config.json')
    validate_local_authority(ROOT,original['server_resource_profile'],s)
    verify(h['parent']);verify(h['frozen_C']);verify(h['schedule'])
    kind='BC' if branch in GROUPS else 'engineering' if branch=='eng' else 'PPO'
    check(branch in [*GROUPS,'eng','A','B'],'branch')
    category='engineering' if kind=='engineering' else 'training'
    prior=h[category+'_run_ids']
    check(len(prior)<h['raw_limits'][category] and branch not in h.get('finished',{}),'ticket state')
    history=h.get('by_branch',{}).get(branch,[])
    resume=h.get('resumes',{}).get(branch)
    if history and not resume:
        check(all(load(ROOT/'runs'/rid/'ACCOUNTING.json')['zero_start'] or (
            branch=='eng' and rid in h.get('disposable_eng_repair',{}) and load(verify(h['disposable_eng_repair'][rid]))['disposable_only']) for rid in history),'Prior launched service requires actual latest recovery')
    if kind=='BC':
        check(h['status'] in ('BC_ready','BC_running') and (not history or not h.get('health_stop')),'BC preparation')
        index=list(GROUPS).index(branch)
        check(all(v in h.get('finished',{}) for v in list(GROUPS)[:index]),'serial BC order')
    else:
        check(h.get('leagues') and h['admission'],'frozen league required')
        if kind=='PPO':
            check(h['scientific_training_admitted'] and load(verify(h['engineering_acceptance']))['passed'],'delta test required')
            check(branch=='A' or 'A' in h['finished'],'A before B')
    seconds=5400 if kind=='engineering' else 28800 if kind=='PPO' else [14400,10800,7200][index]
    budgetcheck(s,gpu=seconds/3600,cpu=2,raw=1,local=.5)
    suffix=uuid.uuid4().hex[:6];epoch=s['remote_lease_epoch']+1
    rid=f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_dm5-{kind.lower()}-{len(prior)+1:02d}_{suffix}"
    folder=ROOT/'runs'/rid;folder.mkdir(exist_ok=False)
    files,signature=build(folder/'sources',kind)
    p={k:copy.deepcopy(base[k]) for k in ('root','project_id','host','parent_source','parent_index_SHA256','engine_manifest_sha256','CPU_cores','hardware','model_extensions','protocol','accepted_engineering_run')}
    p.update(lease_epoch=epoch,run_id=rid,job_kind=kind,dm5_branch=branch,unit=f'ptcg-hybrid-dm5-{kind.lower()}-{suffix}-{epoch}.service',attempt=1,allowance_seconds=seconds,engineering_only=kind=='engineering',archive_CPU_seconds_max=5400,
       plan_sha256=h['protocol']['sha256'],previous_storage_max_bytes=max(base['server_logical_hard_max_bytes'],h.get('last_server_cap',0)),
       new_artifacts_max_bytes={'BC':4,'engineering':8,'PPO':19}[kind]*GIB,science_parent_run=RUN,runtime_files=files,capsule_sha256=signature)
    check(p['protocol']['PPO_settings']==protocol['PPO_settings'] and p['protocol']['self_weights']==protocol['self_weights'],'PPO settings')
    if kind=='BC':
        data=load(verify(h['datasets'][branch]))
        opp=next(x for x in p['protocol']['fixed_opponents'] if x['exact_deck_sha256'].startswith(branch))
        check(opp['model_sha256']==SHARED and data['all_file_SHA256_verified'] and data['dataset_SHA256']==h['compiled'][branch]['dataset']['sha256'],'BC bytes')
        p.update(bundle_path=opp['path'],parent_model_sha256=SHARED,dataset_root=data['dataset_root'],dataset_SHA256=data['dataset_SHA256'],passes=2,seed=protocol['seed_BC'],specialist_deck=opp['exact_deck_sha256'])
    else:
        from dm5_ppo_delta import prepare
        prepare(p,h,branch)
    if resume:
        p[kind+'_resume']=resume
        p['inherited_objects']=resume.get('objects',[])
    p['endpoint_model']=dict(path=p['bundle_path']+'/model.pt',sha256=p['parent_model_sha256'])
    put(folder/'PLAN_BEFORE_START.json',p)
    return p,folder,category
def observe(p,folder,s):
    delays=0
    while True:
        try:row=rpc(p,'query',timeout=75)
        except (RuntimeError,subprocess.TimeoutExpired) as ex:
            delays+=1
            save(folder/f'poll-{delays:04d}.json',dict(at=utcnow(),detail=str(ex)[-700:]))
            if time.time()>p['deadline_unix']+180 or any(v in str(ex).lower() for v in ['permission denied','host key','identity changed']):raise
            time.sleep(15);continue
        if row.get('no_service_started'):
            check(not p.get('identity') and not row['own_running_services'],'ambiguous service');return row
        if not p.get('identity'):
            p['identity']=row['identity']
            lease={**lease_fields(p),'identity':p['identity']}
            save(folder/'remote-job.json',lease)
            s['remote_job']=lease
            announce(s,'Observe finite DM5 '+p['dm5_branch']+' and reconcile before any next ticket.')
        check(p['identity']==row['identity'],'service mismatch')
        if row['control_group']:p['control_group']=row['control_group']
        save(folder/'server-observation.json',row)
        if row['terminal']:
            check(row['empty_cgroup'] and not row['own_running_services'],'nonempty service')
            return row
        time.sleep(25)
def settle(s,p,folder,row,prepare_cpu,began):
    h=phase(s);branch=p['dm5_branch'];kind=p['job_kind'];rid=p['run_id']
    returned=0;wait=0;wall=0;zero=bool(row.get('no_service_started'))
    reports=row.get('reports',{});out=folder/'remote-results'
    index=reports.get('DM4_OBJECT_INDEX.json',{})
    points=index.get('recovery_points',[]);entries=index.get('objects',[])
    name={'BC':'DM4_BC_RESULT.json','PPO':'DM4_PPO_RESULT.json','engineering':'DM4_ENGINEERING_RESULT.json'}[kind]
    result=reports.get(name,{})
    accepted=False;continuation=False
    if not zero:
        wall,props=stop_receipt(p,folder,s,row,p.get('control_group',''))
        for k,doc in reports.items():save(out/k,doc)
        if row['stderr_tail']:(folder/'remote-stderr.log').write_bytes(row['stderr_tail'].encode())
        w=reports.get('DM4_SHARED_WAIT_ACCOUNTING.json')
        if w and w['run_id']==rid and w['unit']==p['unit'] and w['only_idle_sleep_exempt'] and w['checkpoint_and_observation_time_excluded_from_wait']:
            wait=w['shared_capacity_only_wait_seconds']
            check(0<=wait<=wall,'wait accounting')
        if entries:
            ack=rpc(p,'retain',entries=entries,timeout=420)['reports']['DM4_RETAINED_ARCHIVE.json']
            check(ack['objects']==entries and ack['file_and_full_SHA256_verified'] and ack['identity']==row['identity'],'retained mismatch')
            save(out/'DM4_RETAINED_ARCHIVE.json',ack)
            returned=archive(p,folder,[v for v in entries if v['kind'] in ('BC_endpoint','scientific_endpoint')])
        clean=(props.get('ExecMainStatus')=='0' and len(points)==2 and max(index['reliable_checkpoint_gaps_seconds'] or [0])<=800 and all(x in entries for x in points))
        if clean and (result.get('complete') if kind!='engineering' else result.get('passed')):
            accepted=True
            if kind=='BC':
                chosen=result['selected_endpoint']
                check(result['branch']==branch and result['PPO_effective_unique_credit']==0 and len(result['passes'])==2,'BC accounting')
                check(digest(ROOT/'runs'/chosen['run_id']/'archive'/chosen['path'])==chosen['sha256'],'BC returned model')
            elif kind=='PPO':
                check(reports['DM5_FINAL_COLD.json']['passed'] and not result['pending_objects'] and result['new_complete_BO3']>=3000 and result['new_effective_unique']>=700000,'PPO completion')
                put(M/('PPO_RESULT_'+branch+'.json'),result)
            elif kind=='engineering':
                check(result['scientific_unique_credit']==0 and result['cold_recovery']['passed'] and reports['DM5_BINDINGS.json']['verified'],'engineering validation')
                h['engineering_acceptance']=put(M/'DM5_ENGINEERING_ACCEPTANCE.json',dict(passed=True,report=ref(out/name),bindings=reports['DM5_BINDINGS.json'],restored=reports['DM4_ORIGINAL_RESTORE.json'],cold=result['cold_recovery'],run=rid,archive=ref(out/'DM4_RETAINED_ARCHIVE.json'),scientific_credit=0))
                h['scientific_training_admitted']=True
            h.setdefault('finished',{})[branch]=dict(run=rid,result=ref(out/name),archive=ref(out/'DM4_RETAINED_ARCHIVE.json'),point=points[-1])
            h.setdefault('resumes',{}).pop(branch,None)
        elif clean and ((kind=='BC' and not result) or (kind=='PPO' and result['status']=='finite_ticket_boundary')):
            resume=dict(source=rid,point=points[-1])
            if kind=='PPO':resume.update(objects=[*result['history_models'],*result['pending_objects']])
            h.setdefault('resumes',{})[branch]=resume;continuation=True
        else:h['health_stop']=rid
    duration=prepare_cpu+time.monotonic()-began
    used=s['budget_used'];used['gpu_job_wall_hours']+=(wall-wait)/3600;used['cpu_job_wall_hours']+=duration/3600
    local_bytes=sum(x.stat().st_size for x in folder.rglob('*') if x.is_file())
    used['new_workspace_artifacts_gib']+=local_bytes/GIB
    accounting=dict(at=utcnow(),run_id=rid,branch=branch,accepted=accepted,continuation=continuation,kind=kind,zero_start=zero,GPU_wall_seconds=wall,shared_wait=wait,GPU_seconds=wall-wait,CPU_seconds=duration,returned=returned,local_bytes=local_bytes,
        max_gap=max(index.get('reliable_checkpoint_gaps_seconds',[]) or [0]),points=points,terminal=ref(folder/'remote-terminal.json') if not zero else None,retained=bool(entries),free=row.get('owned_free_bytes'),archive_seconds=time.monotonic()-began)
    h.setdefault('receipts',[]).append(put(folder/'ACCOUNTING.json',accounting))
    if accepted:h['status']='BC_running' if kind=='BC' else ('PPO_ready' if kind=='engineering' else branch+'_archived')
    if h.get('health_stop'):h['status']='health_stop'
    check(load(A/'job.lock')['run_id']==rid and load(SP)['active_run_id']==rid,'job owner')
    if zero and s.get('remote_job',{}).get('run_id')==rid:s['remote_job']=s['remote_job_history'][-1]
    (A/'job.lock').unlink()
    s.update(active_job=None,active_run_id=None,last_run_id=rid,last_completed_action=rid+' settled')
    announce(s,'DM5 '+branch+' settled. Check receipts before continuing.')
    print(rid,branch,'accepted',accepted,'resume',continuation,'zero',zero,'wall',wall,'wait',wait,'CPU',duration,'tail',row.get('stderr_tail','')[-620:],flush=True)
    check(accepted or continuation,'DM5 service did not complete or checkpoint normally')
    return accepted
def ticket(s,branch):
    h=phase(s);validate_no_unreconciled_remote(ROOT,s)
    check(not h.get('health_stop'),'health stop')
    began=time.monotonic();p,folder,cat=plan(s,branch)
    rid=p['run_id'];print('Preparing',rid,branch,flush=True)
    record=dict(run_id=rid,branch=branch,pid=os.getpid(),at=utcnow(),phase='prepare')
    with (A/'job.lock').open('x') as stream:json.dump(record,stream)
    s.update(active_run_id=rid,active_job=record,remote_lease_epoch=p['lease_epoch'])
    s['budget_used']['executed_research_experiments']+=1
    h[cat+'_run_ids'].append(rid);h.setdefault('by_branch',{}).setdefault(branch,[]).append(rid)
    announce(s,'Prepare DM5 '+rid)
    try:
        pre=rpc(p,'prepare',timeout=240);put(folder/'PREPARED.json',pre)
        h['last_server_cap']=pre['capacity']['server_logical_hard_max_bytes']
        put(folder/'STORAGE_AUTHORITY.json',dict(basis=pre['capacity'],old=p['previous_storage_max_bytes'],after=h['last_server_cap'],authority=h['authority']))
    except Exception as ex:
        put(folder/'PREP_FAILURE.json',dict(at=utcnow(),error=str(ex)[-2500:]))
        print(str(ex)[-1500:],flush=True)
        return settle(s,p,folder,{'no_service_started':True},time.monotonic()-began,time.monotonic())
    prep=time.monotonic()-began
    waiting=time.monotonic();n=0;exempt=0.
    while True:
        probe=rpc(basics(),'idle_probe',timeout=50);n+=1
        evidence=dict(run_id=rid,lease_epoch=p['lease_epoch'],unit=p['unit'],at=utcnow(),probe=probe,attempt=n,elapsed=time.monotonic()-waiting,exempt_seconds=exempt)
        save(folder/'CAPACITY.json',evidence)
        if probe['ready']:break
        check(not probe['owned_running_jobs'],'unexpected owned job during prelaunch wait')
        if time.monotonic()-waiting>85000:return settle(s,p,folder,{'no_service_started':True},time.monotonic()-began-exempt,time.monotonic())
        wait_start=time.monotonic();time.sleep(45);slept=time.monotonic()-wait_start
        exempt+=slept
        put(folder/'admission-wait'/f'{n:05d}.json',dict(**evidence,verified_shared_sleep=slept))
    prep=time.monotonic()-began-exempt
    p['deadline_unix']=time.time()+p['allowance_seconds']-3
    p['preparation_cpu_seconds']=prep
    put(folder/'PLAN.json',p)
    p.pop('preparation_cpu_seconds')
    if s.get('remote_job'):s['remote_job_history'].append(s['remote_job'])
    s['remote_job']=lease_fields(p);record['phase']='launch'
    announce(s,'Track DM5 '+rid+' by exact systemd invocation')
    dispatch=time.monotonic();deferred_wait=0.
    try:
        while True:
            row=rpc(p,'start',timeout=110)
            if not row.get('deferred_start'):break
            check(row.get('no_service_started') and row['run_id']==rid and 'identity' not in p,'exact prelaunch denial')
            if time.time()+1200>=p['deadline_unix']:break
            since=time.monotonic();time.sleep(45);duration=time.monotonic()-since
            deferred_wait+=duration
            put(folder/'admission-wait'/f'deferred-{time.time_ns()}.json',dict(lease=lease_fields(p),refusal=row,verified_shared_sleep=duration))
        prep+=max(0,time.monotonic()-dispatch-deferred_wait)
        put(folder/'START.json',row)
        print('Start',rid,row.get('identity'),row.get('deferred_start'),flush=True)
        if row.get('no_service_started'):return settle(s,p,folder,row,prep,time.monotonic())
        p['identity']=row['identity'];p['control_group']=row.get('control_group','')
        s['remote_job']['identity']=p['identity'];save(folder/'remote-job.json',s['remote_job']);announce(s,'Monitor '+rid)
    except (subprocess.TimeoutExpired,RuntimeError) as ex:
        put(folder/'START_EXCEPTION.json',dict(detail=str(ex)[-1200:]))
        if any(v in str(ex).lower() for v in ['permission denied','host key']):raise
    row=observe(p,folder,s)
    return settle(s,p,folder,row,prep,time.monotonic())
def main():
    with exclusive(LOCK):
        if sys.argv[1]=='reconcile':
            s=load(SP);folder=ROOT/'runs'/s['active_run_id']
            check(s['controller_thread_id']==OWNER and load(A/'job.lock')['run_id']==folder.name,'exact owner')
            p=load(folder/'PLAN.json');prep=p.pop('preparation_cpu_seconds')
            if s['remote_job'].get('identity'):p['identity']=s['remote_job']['identity']
            if (folder/'server-observation.json').exists():p['control_group']=load(folder/'server-observation.json')['control_group']
            row=observe(p,folder,s);settle(s,p,folder,row,prep,time.monotonic())
            return
        todo=list(GROUPS) if sys.argv[1]=='BC' else sys.argv[1:]
        for branch in todo:
            while True:
                s=idle()
                if branch in phase(s).get('finished',{}):break
                if ticket(s,branch):break
if __name__=='__main__':main()
