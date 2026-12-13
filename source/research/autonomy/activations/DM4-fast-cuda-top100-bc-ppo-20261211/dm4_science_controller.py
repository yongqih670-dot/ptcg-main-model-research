"""Admit and account serial BC/PPO tickets after archived DM4 engineering acceptance."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
import shutil
import subprocess
import time
import uuid

from dm4_activate import AUTONOMY, ROOT, STAGE, exclusive, idle, load, ref, save, utcnow, verify
from dm4_engineering_controller import LOCK, archive, lease_fields, observe, publish, rpc
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


GIB=2**30


def engineering_proof(state):
    phase=state['forward_phases']['DM4']
    if not phase.get('accepted_engineering_run'):
        if phase['status']!='engineering_accepted':
            raise ValueError('The exact engineering receipt is not available')
        run=state['last_run_id']
        base=ROOT/'runs'/run/'remote-results'
        acceptance=load(base/'DM4_ENGINEERING_RESULT.json')
        if (not acceptance['passed'] or acceptance['BO3_per_hour']<250 or acceptance['measured_interval_seconds']!=900
                or not acceptance['cold_recovery']['passed'] or not any(
                    (base/name).is_file() for name in ('DM4_ARCHIVE_ACK.json','DM4_RETAINED_ARCHIVE.json'))
                or not any(x['unique_PPO_trained_decisions']==x['decisions'] for x in acceptance['updates'])
                or any(x['sampler_learner']['first_batch_ratio_max_abs']>1e-6 for x in acceptance['updates'])):
            raise ValueError('The actual DM4 engineering update, ratio, archive or throughput evidence is insufficient')
        phase['accepted_engineering_run']=run
        phase['engineering_acceptance']=ref(base/'DM4_ENGINEERING_RESULT.json')
        publish(state,'DM4 engineering archive verified for use by the original frozen scientific protocol.')
    return load(verify(phase['engineering_acceptance']))


def forecast(state,kind,estimate,growth,source_measurement):
    phase=state['forward_phases']['DM4']
    policy_file=AUTONOMY/'policy.json'
    policy=load(policy_file)
    budget=policy['budget']; used=state['budget_used']; initial=phase['baseline_budget_used']
    stage_used=used['gpu_job_wall_hours']-initial['gpu_job_wall_hours']
    initial_stage_cap=phase['GPU_hours_max']
    supplement=STAGE/'DM4_ACTUAL_NEED_TIME_EXTENSION_AUTHORITY.json'
    if not 0<estimate or used['cpu_job_wall_hours']-initial['cpu_job_wall_hours']>=phase['CPU_hours_max']:
        raise RuntimeError('Invalid measured training forecast or exhausted preparation CPU allowance')
    if stage_used+estimate>initial_stage_cap:
        if not supplement.exists() or load(supplement)['controller_chat']!=state['controller_thread_id']:
            raise RuntimeError('Measured GPU forecast exceeds the authorized stage hours')
        phase['GPU_hours_max']=math.ceil(stage_used+estimate)
    left=phase['GPU_hours_max']-stage_used
    if used['executed_research_experiments']>=budget['executed_research_experiments_max']-6:
        raise RuntimeError('The final six raw tickets are protected')
    local_free=shutil.disk_usage(ROOT).free
    if local_free< (20+growth)*GIB:
        raise OSError('Reserved job return would cut through the physical free-space floor')
    old={key:budget[key] for key in ('gpu_job_wall_hours_max','new_workspace_artifacts_gib_max')}
    changes={**old,'gpu_job_wall_hours_max':max(old['gpu_job_wall_hours_max'],math.ceil(used['gpu_job_wall_hours']+8+estimate)),
             'new_workspace_artifacts_gib_max':max(old['new_workspace_artifacts_gib_max'],
                                                     math.ceil(used['new_workspace_artifacts_gib']+1.3*growth))}
    if changes['new_workspace_artifacts_gib_max']>440:
        raise OSError('Measured local project growth exceeds the authorized forward 440 GiB limit')
    if changes!=old or phase['GPU_hours_max']!=initial_stage_cap:
        receipt=STAGE/f'BUDGET_AMENDMENT_{kind}_{len(phase["training_run_ids"])+1:02d}.json'
        save(receipt,{'at':utcnow(),'before':old,'after':changes,'used':used.copy(),'authority':phase['authority'],
                      'engineering_evidence':phase['engineering_acceptance'],'estimated_remaining_GPU_hours_with_30pct':estimate,
                      'measurement':source_measurement,'before_stage_GPU_hours_max':initial_stage_cap,
                      'after_stage_GPU_hours_max':phase['GPU_hours_max'],'latest_time_authority':ref(supplement) if supplement.exists() else None,
                      'forecast_return_GiB':growth,'reserves':[8,12,6,20]})
        phase.setdefault('budget_amendments',[]).append(ref(receipt))
        budget.update(changes)
        if changes['new_workspace_artifacts_gib_max']>415:
            budget['new_workspace_artifacts_warning_gib']=min(420,changes['new_workspace_artifacts_gib_max'])
        policy['updated_at']=utcnow()
        save(policy_file,policy)
        publish(state,'Record measured prospective DM4 budget with protected final reserves.')
    return min(left,estimate,8.)


def plan(state,kind):
    validate_no_unreconciled_remote(ROOT,state)
    phase=state['forward_phases']['DM4']
    acceptance=engineering_proof(state)
    permitted={'BC':('BC_server_data_ready','BC_continuation_ready'),'PPO':('PPO_start_ready','PPO_continuation_ready')}
    if phase['status'] not in permitted[kind] or len(phase['training_run_ids'])>=8:
        raise RuntimeError('The original serial science gate or stage training raw ceiling is closed')
    base=load(ROOT/'runs'/phase['accepted_engineering_run']/'DM4_ENGINEERING_PLAN.json')
    protocol=load(verify(phase['protocol']))
    elapsed=acceptance['timings']
    updates=acceptance['updates']
    pure_step=elapsed['GPU_PPO_forward_backward']/sum(x['unique_PPO_trained_decisions'] for x in updates)/2
    options={}
    measurement=phase['engineering_acceptance']
    if kind=='BC':
        server=load(verify(phase['BC_server_data_ack']))
        compiled=load(verify(phase['BC_compilation']))
        last=phase.get('BC_resume')
        if last:
            options['BC_resume']=last
        options.update(dataset_root=server['dataset_root'],dataset_SHA256=server['dataset_SHA256'],passes=2,seed=2026121104)
        validation=compiled['totals']['validation']['nonforced']
        total=compiled['totals']['train']['nonforced']*2
        # Measure the admitted per-decision CUDA time and allow for separate
        # whole-game teacher forward/backward and three full validation passes.
        forecast_hours=max(.6,1.3*(2.5*pure_step*(total+3*validation)+600)/3600)
        max_growth=4.
    else:
        gate=load(verify(phase['BC_gate']))
        if gate['BO3']!=200 or not gate['zero_illegal_actions_errors_random_fallbacks']:
            raise ValueError('PPO startup must use the exact independently evaluated 200-BO3 gate')
        start=load(verify(phase['PPO_start_binding']))
        remaining_BO3=3000
        remaining_unique=700000
        if phase.get('PPO_resume'):
            resume=phase['PPO_resume']
            options.update(PPO_resume=resume,inherited_objects=resume['objects'])
            remaining_BO3=max(0,3000-resume['new_complete_BO3'])
            remaining_unique=max(0,700000-resume['new_effective_unique'])
        case=acceptance['measured_complete_BO3']
        decisions_per_series=sum(row['decisions'] for row in updates)/sum(len(row['series_ids']) for row in updates)
        seconds_per_series=900/case
        if phase.get('PPO_resume'):
            prior=ROOT/'runs'/phase['PPO_resume']['source']
            account=prior/'DM4_SCIENCE_ACCOUNTING.json'
            if account.exists():
                previous=load(prior/'DM4_SCIENCE_PLAN.json').get('PPO_resume') or {}
                real_BO3=resume['new_complete_BO3']-previous.get('new_complete_BO3',0)
                real_decisions=resume['new_effective_unique']-previous.get('new_effective_unique',0)
                if real_BO3>=150 and real_decisions>0:
                    measurement=ref(account)
                    seconds_per_series=load(account)['GPU_seconds']/real_BO3
                    decisions_per_series=real_decisions/real_BO3
        projected_BO3=max(remaining_BO3,remaining_unique/decisions_per_series)
        forecast_hours=max(.6,1.30*(projected_BO3*seconds_per_series+420)/3600)
        max_growth=12.
        options.update(scientific_start_model_SHA256=start['model_SHA256'],scientific_start_model=start['remote_endpoint'],
                       new_effective_unique_goal=700000,new_BO3_goal=3000)
    # Raw checkpoints and generated trajectories stay under the server's
    # measured full-custody envelope. The local return is immutable endpoints.
    ticket=forecast(state,kind,forecast_hours,1.0,measurement)
    allowance=math.floor(ticket*3600)
    number=len(phase['training_run_ids'])+1
    suffix=uuid.uuid4().hex[:6]
    run=f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_dm4-{kind.lower()}-{number:02d}_{suffix}"
    epoch=state['remote_lease_epoch']+1
    return {**base,**options,'run_id':run,'attempt':1,'lease_epoch':epoch,'host':base['host'],
            'unit':f'ptcg-hybrid-dm4-{kind.lower()}-{suffix}-{epoch}.service','deadline_unix':time.time()+allowance,
            'allowance_seconds':allowance,'engineering_only':False,'job_kind':kind,
            'accepted_engineering_run':phase['accepted_engineering_run'],'new_artifacts_max_bytes':int(max_growth*GIB),
            'archive_CPU_seconds_max':5400,'protocol':{**base['protocol'],'heldout_exact_sha256':protocol['heldout_exact_sha256']}}


def stop_receipt(p,directory,state,row,group):
    if row.get('no_service_started'):
        return 0.,{}
    props=row['service_properties']
    seconds=(int(props['ExecMainExitTimestampMonotonic'])-int(props['ExecMainStartTimestampMonotonic']))/1e6
    if not 0<=seconds<=p['allowance_seconds'] or not row['empty_cgroup'] or row['own_running_services']:
        raise RuntimeError('Unsigned terminal time or nonempty scientific cgroup')
    lease={**lease_fields(p),'identity':p['identity']}
    terminal=directory/'remote-terminal.json'
    save(terminal,{**lease,'host_boot_id':row['host_boot_id'],'server_unix':row['server_unix'],
                   'service_properties':props,'empty_cgroup':True,'accepted_control_group':group,'actual_GPU_seconds':seconds})
    lease.update(terminal_receipt_path=ref(terminal)['path'],terminal_receipt_sha256=ref(terminal)['sha256'])
    state['remote_job']=lease
    save(directory/'remote-job.json',lease)
    validate_no_unreconciled_remote(ROOT,state)
    return seconds,props


def settle(p,directory,state,row,group,prepare_cpu):
    before=time.monotonic()
    phase=state['forward_phases']['DM4']; kind=p['job_kind']
    seconds,properties=stop_receipt(p,directory,state,row,group)
    reports=row.get('reports',{})
    for name,document in reports.items():
        save(directory/'remote-results'/name,document)
    if row.get('stderr_tail'):
        (directory/'remote-stderr.log').write_text(row['stderr_tail'],encoding='utf-8')
    index=reports.get('DM4_OBJECT_INDEX.json',{})
    entries=index.get('objects',[])
    exported=[entry for entry in entries if entry['kind'] in ('BC_endpoint','scientific_endpoint')]
    returned=archive(p,directory,exported)
    if entries:
        result=rpc(p,'retain',entries=entries,timeout=180)
        name='DM4_RETAINED_ARCHIVE.json'
        save(directory/'remote-results'/name,result['reports'][name])
    name='DM4_BC_RESULT.json' if kind=='BC' else 'DM4_PPO_RESULT.json'
    output=reports.get(name,{})
    good=properties.get('ExecMainStatus')=='0'
    if good and output.get('complete'):
        phase['status']='BC_training_complete' if kind=='BC' else 'PPO_training_complete'
        phase[kind+'_endpoint_result']=ref(directory/'remote-results'/name)
    elif good and len(index.get('recovery_points',[]))==2 and (kind=='BC' or output.get('status')=='finite_ticket_boundary'):
        point=index['recovery_points'][-1]
        resume={'source':p['run_id'],'point':point}
        if kind=='PPO':
            resume.update(new_complete_BO3=output['new_complete_BO3'],new_effective_unique=output['new_effective_unique'],
                          objects=[*output['history_models'],*output['pending_objects']])
        phase[kind+'_resume']=resume
        phase['status']=kind+'_continuation_ready'
    elif row.get('no_service_started') and phase.get(kind+'_resume'):
        phase['status']=kind+'_continuation_ready'
    else:
        phase['status']=kind+'_health_or_runtime_stop'
    cpu=prepare_cpu+time.monotonic()-before
    wall_seconds=seconds
    wait=reports.get('DM4_SHARED_WAIT_ACCOUNTING.json',{})
    wait_seconds=0.
    if wait:
        if (wait['run_id']!=p['run_id'] or wait['unit']!=p['unit'] or not wait['only_idle_sleep_exempt']
                or not 0<=wait['shared_capacity_only_wait_seconds']<=wall_seconds):
            raise ValueError('Same-invocation shared waiting ledger differs')
        wait_seconds=wait['shared_capacity_only_wait_seconds']
        seconds-=wait_seconds
    used=state['budget_used']
    used['gpu_job_wall_hours']+=seconds/3600
    used['cpu_job_wall_hours']+=cpu/3600
    used['new_workspace_artifacts_gib']+=returned/GIB
    receipt=directory/'DM4_SCIENCE_ACCOUNTING.json'
    save(receipt,{'at':utcnow(),'run_id':p['run_id'],'kind':kind,'status':phase['status'],'GPU_seconds':seconds,
                  'GPU_wall_seconds':wall_seconds,'shared_wait_seconds_exempt':wait_seconds,
                  'CPU_seconds':cpu,'archive_bytes':returned,'two_recovery_points':index.get('recovery_points',[]),
                  'full_remote_archive_retained_and_verified':bool(entries),
                  'GPU_cgroup_empty':row.get('empty_cgroup',True),'remaining_server_free_bytes':row.get('owned_free_bytes'),
                  'scientific_unique':output.get('new_effective_unique',0)})
    phase.setdefault('science_receipts',[]).append(ref(receipt))
    state.update(active_run_id=None,active_job=None,last_run_id=p['run_id'])
    publish(state,'Read the exact sealed DM4 stage result and execute the next frozen gate when admitted.')
    if load(LOCK)['run_id']!=p['run_id']:
        raise RuntimeError('Local DM4 scientific job lock ownership changed')
    LOCK.unlink()
    print(load(receipt),flush=True)


def register_resource_recovery(state):
    phase=state['forward_phases']['DM4']
    if phase['status']!='PPO_health_or_runtime_stop':
        raise ValueError('Only the verified zero-credit owned resource-reselection stop can use this recovery')
    validate_no_unreconciled_remote(ROOT,state)
    directory=ROOT/'runs'/state['last_run_id']
    stop=load(directory/'DM4_OWNED_RESOURCE_RESELECTION_STOP.json')
    saved=load(directory/'remote-results/DM4_RETAINED_ARCHIVE.json')
    closure=load(directory/'DM4_SCIENCE_ACCOUNTING.json')
    point=stop['last_two_checkpoints'][-1]
    if (not stop['empty_cgroup'] or not closure['GPU_cgroup_empty'] or closure['scientific_unique']!=0
            or stop['run_id']!=directory.name or saved['run_id']!=directory.name or stop['identity']!=saved['identity']
            or stop['resource']['command']!='pause' or closure['two_recovery_points']!=stop['last_two_checkpoints']
            or point['unique']!=0 or point['complete_BO3']!=0 or point not in saved['objects']):
        raise ValueError('Signed zero-credit resource stop, original point, or cgroup identity changed')
    objects=[entry for entry in saved['objects'] if entry['kind']=='snapshot']
    if len(objects)!=1:
        raise ValueError('A resource restart cannot select another scientific initial snapshot')
    phase['PPO_resume']={'source':directory.name,'point':point,'objects':objects,
                         'new_effective_unique':0,'new_complete_BO3':0}
    phase['PPO_resource_reselection']=ref(directory/'DM4_OWNED_RESOURCE_RESELECTION_STOP.json')
    phase['status']='PPO_continuation_ready'
    publish(state,'Resume only the latest verified DM4 learner/Adam/all-RNG point on a startup-idle authorized card.')


def register_prestart_recovery(state):
    phase=state['forward_phases']['DM4']
    prior=ROOT/'runs'/state['last_run_id']
    audit=load(prior/'DM4_SCIENCE_ACCOUNTING.json')
    p=load(prior/'DM4_SCIENCE_PLAN.json')
    if (phase['status']!='PPO_health_or_runtime_stop' or audit['GPU_seconds']!=0
            or audit['scientific_unique']!=0 or not phase.get('PPO_resume')
            or p.get('PPO_resume')!=phase['PPO_resume'] or load(prior/'remote-job.json').get('identity')):
        raise ValueError('A prelaunch recovery may only reuse the already sealed scientific state after a ticket with zero GPU work')
    evidence=rpc(p,'query',timeout=40)
    if not evidence.get('no_service_started') or evidence['own_running_services']:
        raise ValueError('Prelaunch admission failure must have no exact-unit service or active owned computation')
    save(prior/'DM4_GPU_START_RACE_RECONCILIATION.json',evidence)
    phase['status']='PPO_continuation_ready'
    publish(state,'The original continuation remains sealed. Prepare all immutable inputs ahead of the next startup-idle GPU detection.')


def main():
    options=argparse.ArgumentParser(description=__doc__)
    options.add_argument('kind',choices=('BC','PPO','bind-engineering'))
    options.add_argument('--resume',action='store_true')
    options.add_argument('--resource-recovery',action='store_true')
    options.add_argument('--prestart-recovery',action='store_true')
    args=options.parse_args()
    started=time.monotonic()
    prelaunch_idle_seconds=0.
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        if args.kind=='bind-engineering':
            engineering_proof(idle())
            return
        if args.resume:
            state=load(AUTONOMY/'state.json')
            active=state.get('active_job') or {}
            if active.get('phase')!='DM4' or active.get('kind')!=args.kind or not LOCK.exists():
                raise RuntimeError('No exact DM4 scientific ticket to reconcile')
            directory=ROOT/'runs'/active['run_id']
            p=load(directory/'DM4_SCIENCE_PLAN.json')
            lease=load(directory/'remote-job.json')
            if lease.get('identity'):
                p['identity']=lease['identity']
        else:
            state=idle()
            if args.resource_recovery and state['forward_phases']['DM4']['status']=='PPO_health_or_runtime_stop':
                register_resource_recovery(state)
            if args.prestart_recovery and state['forward_phases']['DM4']['status']=='PPO_health_or_runtime_stop':
                register_prestart_recovery(state)
            engineering=state['forward_phases']['DM4']['accepted_engineering_run']
            base=load(ROOT/'runs'/engineering/'DM4_ENGINEERING_PLAN.json')
            p=plan(state,args.kind)
            directory=ROOT/'runs'/p['run_id'];directory.mkdir()
            save(directory/'DM4_SCIENCE_PREPARATION_PLAN.json',p)
            prepared=rpc(p,'prepare',timeout=240)
            if prepared['run_id']!=p['run_id'] or not prepared['full_initial_inputs_verified']:
                raise ValueError('DM4 isolated CPU preparation lacks exact verified inputs')
            save(directory/'DM4_SERVER_PREPARED_CAPSULE.json',prepared)
            deadline=time.monotonic()+8*3600
            waits=0
            while True:
                capacity=rpc({key:base[key] for key in ('root','project_id','parent_source')},'idle_probe',timeout=40)
                save(STAGE/'DM4_SCIENCE_LATEST_CAPACITY.json',capacity)
                if capacity['ready']:
                    break
                if capacity['owned_running_jobs'] or time.monotonic()>deadline:
                    raise RuntimeError('No verified startup-idle authorized capacity for this finite DM4 controller')
                since=time.monotonic()
                time.sleep(20)
                prelaunch_idle_seconds+=time.monotonic()-since
                waits+=1
            p['deadline_unix']=time.time()+p['allowance_seconds']
            save(directory/'DM4_SCIENCE_PLAN.json',p)
            if waits:
                save(directory/'DM4_PRELAUNCH_SHARED_WAIT.json',{'run_id':p['run_id'],'shared_capacity_wait_observations':waits,
                     'measured_idle_seconds_exempt':prelaunch_idle_seconds,'start_capacity':capacity})
            save(directory/'remote-job.json',lease_fields(p))
            with LOCK.open('x',encoding='utf-8') as stream:
                json.dump({'run_id':p['run_id'],'controller_pid':os.getpid(),'phase':'DM4'},stream)
            phase=state['forward_phases']['DM4']
            phase['training_run_ids'].append(p['run_id'])
            phase['status']=args.kind+'_running'
            phase['scientific_training_admitted']=True
            state.update(active_run_id=p['run_id'],active_job={'phase':'DM4','kind':args.kind,'run_id':p['run_id']},
                         remote_lease_epoch=p['lease_epoch'])
            state['budget_used']['executed_research_experiments']+=1
            state['remote_job_history'].append(state['remote_job'])
            publish(state,'Run the exact phase-bound DM4 scientific ticket in one authorized GPU service.')
            try:
                while True:
                    first=rpc(p,'start',timeout=45)
                    save(directory/'server-start-observation.json',first)
                    if not first.get('deferred_start') or p['deadline_unix']-time.time()<1100:
                        break
                    since=time.monotonic()
                    time.sleep(15)
                    prelaunch_idle_seconds+=time.monotonic()-since
            except (RuntimeError,subprocess.TimeoutExpired) as exc:
                (directory/'start-error.log').write_text(str(exc),encoding='utf-8')
        prepare_cpu=max(0.,time.monotonic()-started-prelaunch_idle_seconds)
        row,group,_,_=observe(p,directory,state)
        settle(p,directory,state,row,group,prepare_cpu)


if __name__=='__main__':
    main()
