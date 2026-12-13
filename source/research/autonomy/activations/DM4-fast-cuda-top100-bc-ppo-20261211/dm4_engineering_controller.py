"""Dispatch, observe and seal a bounded disposable DM4 engineering job."""
import argparse
import base64
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time
import uuid

from dm4_activate import AUTONOMY, PARENT_RUN, PARENT_SHA, ROOT, STAGE, exclusive, idle, load, ref, save, utcnow
from ptcg_lab.dm4_io import sha256
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.resource_profile import validate_local_authority
from scripts.ptcg_ssh_transfer import approved_ssh_command, resume_archive


GIB=2**30
PARENT=ROOT/'runs'/PARENT_RUN
MODULES=('checkpoint','fast_math','fast_model','fast_train','io','sampler','server_runtime')
LOCK=AUTONOMY/'job.lock'


def publish(state,message):
    phase=state['forward_phases']['DM4']
    state.update(updated_at=utcnow(),current_phase='DM4_'+phase['status'].upper(),next_action=message)
    latest=load(AUTONOMY/'latest-continuation.json')
    latest.update(at=state['updated_at'],current_phase=state['current_phase'],next_action=message,
                  active_run_id=state['active_run_id'],budget_snapshot=state['budget_used'],remote_job=state['remote_job'],DM4=phase)
    save(AUTONOMY/'state.json',state)
    save(AUTONOMY/'latest-continuation.json',latest)


def plan(state):
    validate_no_unreconciled_remote(ROOT,state)
    phase=state['forward_phases']['DM4']
    used=state['budget_used']
    policy=load(AUTONOMY/'policy.json')
    budget=policy['budget']
    prior=phase['engineering_run_ids']
    if (phase['status'] not in ('engineering_preparation','engineering_repair_needed') or len(prior)>=6
            or used['executed_research_experiments']>=budget['executed_research_experiments_max']-6):
        raise RuntimeError('DM4 disposable engineering admission is closed')
    if used['cpu_job_wall_hours']+.6>budget['cpu_job_wall_hours_max']-12:
        raise RuntimeError('Insufficient ordinary CPU allowance for bounded engineering return')
    remaining=phase['engineering_GPU_seconds_max']-phase.get('engineering_GPU_seconds_charged',0)
    entitled=(budget['gpu_job_wall_hours_max']-8-used['gpu_job_wall_hours'])*3600
    allowance=math.floor(min(remaining,entitled,5400))
    if allowance<1500:
        raise RuntimeError('Remaining engineering allowance cannot cover a safe warm/cold measurement')
    # 15 minutes of real BO3 plus rollout shards and multiple portable full
    # state points. Reserve 30% against the prior actual series byte volume.
    projected=int(3*GIB)
    if (shutil.disk_usage(ROOT).free<20*GIB+projected or
            used['new_workspace_artifacts_gib']+projected/GIB>budget['new_workspace_artifacts_gib_max']):
        raise OSError('DM4 disposable archive admission lacks protected local storage')
    launch=load(PARENT/'config.json')
    validate_local_authority(ROOT,launch['server_resource_profile'],state)
    seal=load(PARENT/'SCIENTIFIC_PPO_STATE_SEALED.json')
    proof=load(ROOT/seal['full_CPU_archive_proof']['path'])
    lease=load(PARENT/'remote-job.json')
    terminal=load(ROOT/lease['terminal_receipt_path'])
    protocol=load(STAGE/'FROZEN_PROTOCOL.json')
    anchor=protocol['fixed_opponents'][0]
    assert anchor['id']=='dm2-D1-selfplay-anchor'
    runtime_protocol={k:protocol[k] for k in ('self_weights','PPO_settings')}
    keys=('id','kind','path','model_sha256','model_extensions','files','weight','exact_deck_sha256')
    runtime_protocol['fixed_opponents']=[{k:s[k] for k in keys} for s in protocol['fixed_opponents']]
    suffix=uuid.uuid4().hex[:6]
    run=f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_dm4-engineering-{len(prior)+1:02d}_{suffix}"
    epoch=state['remote_lease_epoch']+1
    prepared=load(STAGE/'DM4_SERVER_PREFLIGHT.json')
    source={'run_id':PARENT_RUN,'lease_epoch':lease['lease_epoch'],'identity':lease['identity'],
            'manifest_sha256':load(PARENT/'metrics.json')['remote_manifest_sha256'],
            'prior_terminal_properties':terminal['service_properties']}
    return {'root':launch['server_project_root'],'project_id':launch['project_id'],'run_id':run,'attempt':1,
            'lease_epoch':epoch,'host':launch['host'],'unit':f'ptcg-hybrid-dm4-engineering-{suffix}-{epoch}.service',
            'deadline_unix':time.time()+allowance,'allowance_seconds':allowance,
            'parent_source':source,'parent_index_SHA256':proof['source_v2_index_sha256'],'parent_point':proof['latest_point'],
            'parent_full_state_semantic_SHA256':proof['full_state_semantic_sha256'],'parent_model_sha256':PARENT_SHA,
            'endpoint_model':{'path':'agents/learned/dm4-parent/model.pt','sha256':PARENT_SHA},
            'bundle_path':'agents/learned/dm4-parent','bundle_dependencies':{k:v for k,v in anchor['files'].items() if k!='model.pt'},
            'engine_manifest_sha256':prepared['engine_sha256'],'model_extensions':anchor['model_extensions'],
            'plan_sha256':phase['protocol']['sha256'],'protocol':runtime_protocol,'engineering_only':True,
            'CPU_cores':4,'hardware':launch['server_resource_profile'],'new_artifacts_max_bytes':projected,
            'previous_storage_max_bytes':launch['AC1_capacity']['hard_max_bytes']}


def rpc(p,action,timeout=105,**values):
    # The SSH client alone uses its already-authorized identity. Credentials
    # never enter the subprocess input, output or frozen plan.
    config=load(PARENT/'config.json')
    code=(ROOT/'ptcg_lab/dm4_remote_capsule.py').read_text(encoding='utf-8')
    parameters={**p,**values,'action':action}
    if action in ('prepare','start'):
        content={}
        scientific={'BC':('fast_bc',),'PPO':('science_ppo',)}
        for module in (*MODULES,*scientific.get(p.get('job_kind'),())):
            path=ROOT/'ptcg_lab'/f'dm4_{module}.py'
            content[path.name]={'bytes':base64.b64encode(path.read_bytes()).decode(),'sha256':sha256(path)}
        parameters['new_sources']=content
    elif not action.startswith('data_') and action!='idle_probe':
        relevant=('root','project_id','parent_source','run_id','unit','identity','control_group','action','entry','offset','length','entries')
        parameters={k:parameters[k] for k in relevant if k in parameters}
    request=code+'\nmain('+repr(parameters)+')\n'
    result=subprocess.run(approved_ssh_command(config),input=request.encode(),capture_output=True,timeout=timeout,check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors='replace')[-8000:])
    return result.stdout if action=='object' else json.loads(result.stdout)


def lease_fields(p):
    return {k:p[k] for k in ('run_id','attempt','lease_epoch','host','unit','deadline_unix')}


def archive(p,directory,entries):
    started=time.monotonic();total=0
    sec=p.get('archive_CPU_seconds_max',1800)
    local_config=load(PARENT/'config.json')
    if sum(e['bytes'] for e in entries)>p['new_artifacts_max_bytes']:
        raise OSError('Sealed object inventory exceeds the signed local return allotment')
    for entry in entries:
        path=(directory/'archive'/entry['path']).resolve()
        if not path.is_relative_to(directory/'archive'):
            raise ValueError('Archive object escaped the isolated DM4 run')
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():
            partial=path.with_name(path.name+'.partial')
            remaining=sec-(time.monotonic()-started)
            if remaining<45 or shutil.disk_usage(ROOT).free<20*GIB+entry['bytes']:
                raise OSError('Finite DM4 return would exceed CPU time or the physical reserve')
            receipt=directory/'archive-transfer'/f'{path.name}-{entry["sha256"][:12]}'
            receipt.mkdir(parents=True,exist_ok=True)
            original=f"{p['root']}/jobs/{p['run_id']}/{entry['path']}"
            resume_archive(local_config,ROOT,receipt,original,partial,entry,time.time()+remaining+60,
                           min(remaining,1800),attempts_max=3)
            partial.replace(path)
        if path.stat().st_size!=entry['bytes'] or sha256(path)!=entry['sha256']:
            raise ValueError('Prior local full archive bytes differ')
        total+=entry['bytes']
    return total


def observe(p,directory,state):
    network_errors=0
    group=''
    min_free=shutil.disk_usage(ROOT).free
    while True:
        try:
            row=rpc(p,'query',timeout=55)
        except (RuntimeError,subprocess.TimeoutExpired) as exc:
            network_errors+=1
            with (directory/'connection-errors.log').open('a',encoding='utf-8') as stream:
                stream.write(f'{utcnow()} {exc}\n')
            if time.time()>p['deadline_unix']+180:
                raise RuntimeError('The finite remote ticket now requires exact identity reconciliation') from exc
            time.sleep(15)
            continue
        lease=lease_fields(p)
        if row.get('no_service_started'):
            if row['own_running_services'] or p.get('identity'):
                raise RuntimeError('Cannot reconcile absent DM4 service')
            return row,group,network_errors,min_free
        if not p.get('identity'):
            p['identity']=row['identity']
            lease['identity']=p['identity']
            save(directory/'remote-job.json',lease)
            state['remote_job']=lease
            publish(state,'Observe exact owned DM4 warm engineering service and archive its terminal proof.')
        elif row['identity']!=p['identity']:
            raise RuntimeError('Unexpected engineering service identity')
        group=row.get('control_group') or group
        if group:
            p['control_group']=group
        min_free=min(min_free,shutil.disk_usage(ROOT).free)
        save(directory/'server-observation.json',row)
        if row['terminal']:
            if not row['empty_cgroup'] or row['own_running_services']:
                raise RuntimeError('Remote terminal service did not prove an empty owned cgroup')
            return row,group,network_errors,min_free
        time.sleep(20)


def settle(p,directory,state,row,group,errors,min_free):
    phase=state['forward_phases']['DM4']
    if row.get('no_service_started'):
        props={}
        seconds=0.
        returned=0
        report={}
        save(directory/'PRESTART_FAILURE.json',row)
    else:
        props=row['service_properties']
        seconds=(int(props['ExecMainExitTimestampMonotonic'])-int(props['ExecMainStartTimestampMonotonic']))/1e6
        if not 0<=seconds<=p['allowance_seconds']:
            raise RuntimeError('Invalid same-invocation GPU service elapsed time')
        receipt=directory/'remote-terminal.json'
        original_lease=lease_fields(p)
        original_lease['identity']=p['identity']
        save(receipt,{**original_lease,'host_boot_id':row['host_boot_id'],'server_unix':row['server_unix'],
                      'service_properties':props,'empty_cgroup':True,'accepted_control_group':group,'actual_GPU_seconds':seconds})
        lease={**original_lease,'terminal_receipt_path':ref(receipt)['path'],'terminal_receipt_sha256':ref(receipt)['sha256']}
        state['remote_job']=lease
        save(directory/'remote-job.json',lease)
        validate_no_unreconciled_remote(ROOT,state)
        report=row['reports'].get('DM4_ENGINEERING_RESULT.json',{})
        for name,document in row['reports'].items():
            save(directory/'remote-results'/name,document)
        (directory/'remote-stderr.log').write_text(row['stderr_tail'],encoding='utf-8')
        index=row['reports'].get('DM4_OBJECT_INDEX.json',{})
        entries=index.get('objects',[])
        returned=0
        if entries and p.get('retain_remote'):
            custody=rpc(p,'retain',timeout=180,entries=entries)
            name='DM4_RETAINED_ARCHIVE.json'
            save(directory/'remote-results'/name,custody['reports'][name])
        elif entries:
            returned=archive(p,directory,entries)
            ack=rpc(p,'ack',timeout=180,entries=entries)
            save(directory/'remote-results/DM4_ARCHIVE_ACK.json',ack['reports']['DM4_ARCHIVE_ACK.json'])
    complete=bool(report.get('passed') and props.get('ExecMainStatus')=='0' and report['BO3_per_hour']>=250
                  and report['measured_interval_seconds']==900 and report['cold_recovery']['passed']
                  and any(item['unique_PPO_trained_decisions']==item['decisions'] for item in report['updates'])
                  and all(item['sampler_learner']['first_batch_ratio_max_abs']<=1e-6 for item in report['updates']))
    throughput_stop=report.get('status')=='hard_stop_throughput'
    outcome='engineering_accepted' if complete else 'engineering_hard_stop' if throughput_stop else 'engineering_repair_needed'
    totals=state['budget_used']
    totals['gpu_job_wall_hours']+=seconds/3600
    stored=sum(path.stat().st_size for path in (directory/'archive').rglob('*') if path.is_file())
    totals['new_workspace_artifacts_gib']+=stored/GIB
    phase['engineering_GPU_seconds_charged']=phase.get('engineering_GPU_seconds_charged',0)+seconds
    phase['status']=outcome
    observation={'at':utcnow(),'run_id':p['run_id'],'outcome':outcome,'GPU_seconds_charged':seconds,'archive_bytes_verified':returned,
                 'local_archive_growth_bytes':stored,'retained_remote_originals_verified':bool(row.get('reports',{}).get('DM4_OBJECT_INDEX.json') and p.get('retain_remote')),
                 'connections_recovered':errors,'exact_empty_cgroup':row.get('empty_cgroup',True),
                 'minimum_local_free_bytes':min_free,'remaining_server_free_bytes':row.get('owned_free_bytes'),
                 'scientific_unique_credit':0,'engineering_weights_promotable':False}
    save(directory/'DM4_ENGINEERING_ACCOUNTING.json',observation)
    phase.setdefault('engineering_receipts',[]).append(ref(directory/'DM4_ENGINEERING_ACCOUNTING.json'))
    if complete:
        phase['accepted_engineering_run']=p['run_id']
        phase['engineering_acceptance']=ref(directory/'remote-results/DM4_ENGINEERING_RESULT.json')
    state.update(active_run_id=None,active_job=None,last_run_id=p['run_id'])
    publish(state,'DM4 engineering accepted; prepare the frozen BC gate.' if complete else
            'DM4 engineering throughput hard stop; preserve evidence and await direct user steering.' if throughput_stop else
            'Read exact DM4 failure and repair within the original engineering limits.')
    return observation


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume',action='store_true',help='Reconcile the already signed exact ticket without relaunching')
    parser.add_argument('--retain-remote',action='store_true',help='Hash every retained object on the owned server and preserve it there')
    args=parser.parse_args()
    started=time.monotonic()
    owned=exclusive(AUTONOMY/'hs4-controller.lock')
    with owned:
        if args.resume:
            state=load(AUTONOMY/'state.json')
            if not state.get('active_run_id') or state['active_job'].get('phase')!='DM4' or not LOCK.exists():
                raise RuntimeError('No outstanding exact DM4 ticket exists to reconcile')
            directory=ROOT/'runs'/state['active_run_id']
            p=load(directory/'DM4_ENGINEERING_PLAN.json')
            lease=load(directory/'remote-job.json')
            if lease.get('identity'):
                p['identity']=lease['identity']
        else:
            state=idle();p=plan(state)
            directory=ROOT/'runs'/p['run_id'];directory.mkdir()
            save(directory/'DM4_ENGINEERING_PLAN.json',p)
            save(directory/'remote-job.json',lease_fields(p))
            with LOCK.open('x',encoding='utf-8') as stream:
                json.dump({'run_id':p['run_id'],'controller_pid':os.getpid(),'phase':'DM4'},stream)
            phase=state['forward_phases']['DM4']
            phase['engineering_run_ids'].append(p['run_id'])
            phase['status']='engineering_running'
            state.update(active_run_id=p['run_id'],active_job={'phase':'DM4','kind':'engineering','run_id':p['run_id']},
                         remote_lease_epoch=p['lease_epoch'])
            state['budget_used']['executed_research_experiments']+=1
            state['remote_job_history'].append(state['remote_job'])
            publish(state,'Run a single authorized DM4 engineering service with a finite GPU ticket.')
            try:
                first=rpc(p,'start')
                save(directory/'server-start-observation.json',first)
            except (RuntimeError,subprocess.TimeoutExpired) as exc:
                (directory/'start-error.log').write_text(str(exc),encoding='utf-8')
        p['retain_remote']=args.retain_remote
        before_observe=time.monotonic()
        row,group,errors,min_free=observe(p,directory,state)
        before_return=time.monotonic()
        result=settle(p,directory,state,row,group,errors,min_free)
        charged=(before_observe-started)+(time.monotonic()-before_return)
        for name in ('DM4_ARCHIVE_CONTROLLER_HANDOFF.json','DM4_ARCHIVE_STREAM_HANDOFF.json','DM4_ARCHIVE_TIMEOUT_ACCOUNTING.json'):
            handoff=directory/name
            if handoff.exists():
                stopped=load(handoff)
                if stopped['run_id']!=p['run_id'] or not stopped['remote_service_already_terminal']:
                    raise ValueError('Archive controller handoff refers to a different attempt')
                charged+=stopped['transport_elapsed_seconds']
        state['budget_used']['cpu_job_wall_hours']+=charged/3600
        phase=state['forward_phases']['DM4']
        phase['engineering_CPU_seconds_charged']=phase.get('engineering_CPU_seconds_charged',0)+charged
        save(directory/'DM4_CONTROLLER_CPU_ACCOUNTING.json',{'run_id':p['run_id'],'actual_CPU_seconds':charged})
        publish(state,state['next_action'])
        if load(LOCK)['run_id']!=p['run_id']:
            raise RuntimeError('Local job lock ownership changed')
        LOCK.unlink()
        print(json.dumps(result,ensure_ascii=True),flush=True)


if __name__=='__main__':
    main()
