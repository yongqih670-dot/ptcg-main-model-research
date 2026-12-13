"""Finite representative PF1 controller. Requires new direct user authorization."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pf1_parallel_service import representative_limits
from ptcg_lab.pf1_regular_return import COMPACT_PROTOCOL
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from scripts.pb2_remote_transport import download_archive, render
from scripts.pf1_compare_regular import ORDER, summarize, verify_case
from scripts.pf1_e2e_pilot import PREPARED, STATE, LOCK, SERVICE_SOURCE, need, prepare_inputs, verify_regular_return
from scripts.pf1_parallel_acceptance import PREVIOUS, REMOTE_CONTROL
from scripts.ptcg_ssh_transfer import approved_ssh_command, fatal_ssh_kind


VERIFY_SOURCES = r'''
import hashlib,json,os,pathlib,shutil,time
root=pathlib.Path(SERVER); common=root/'jobs'/COMMON/'control'
assert root.resolve()==root and common.resolve()==common and root.stat().st_uid==common.stat().st_uid==os.getuid()==1005
from sys import path
path.insert(0,str(common))
from ptcg_lab.server_workspace import owned_root,observed_bytes
root=owned_root(root,PROFILE['project_id'])
plan=common/'PROTOCOL.json';raw=plan.read_bytes();assert hashlib.sha256(raw).hexdigest()==ORIGINAL_PROTOCOL_SHA
saved=json.loads(raw)
for relative,entry in saved['sources'].items():
    source=common/relative
    assert source.resolve()==source and source.stat().st_uid==os.getuid() and source.stat().st_size==entry['bytes']
    with source.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==entry['sha256']
for entry in saved['rows_from_original_capsule']:
    source=common/entry['path']
    assert source.resolve()==source and source.stat().st_uid==os.getuid() and source.stat().st_size==entry['bytes']
    with source.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==entry['sha256']
arena=common/'fixed_cuda_arena.so'
assert hashlib.sha256(arena.read_bytes()).hexdigest()==ARENA_SHA
used,retained,_=observed_bytes(root,PROFILE,completion_cache=True)
free=shutil.disk_usage(root).free
assert used+GROWTH<=PROFILE['hard_max_bytes'] and free-GROWTH>=PROFILE['free_reserve_bytes']
print(json.dumps({'source_hashes_verified':True,'used_bytes':used,'retained_bytes':retained,'physical_free_bytes':free,
                  'server_preparation_CPU_seconds':time.process_time()}))
'''


def approved_configuration(plan_path, bounds_path, authorization_path, card):
    plan, bounds, authority = map(read_json, (plan_path,bounds_path,authorization_path))
    need(authorization_path.resolve().parent == STATE.parent/'authorizations', 'Missing independent authorization receipt')
    need(authority.get('bounds_sha256') == sha256(bounds_path) and authority.get('plan_sha256') == sha256(plan_path)
         and tuple(plan['cases']) == tuple(bounds['proposed_cases']) == ORDER, 'Approval does not bind the frozen plan and bounds')
    closure = plan_path.with_name('REPRESENTATIVE_EFFECTIVE_EXECUTOR_SOURCE_CLOSURE.json')
    need(authority.get('executor_closure_sha256') == sha256(closure), 'Approval does not bind the execution sources')
    source_receipt = read_json(closure)
    need(source_receipt['plan_sha256'] == authority['plan_sha256'] and source_receipt['bounds_sha256'] == authority['bounds_sha256']
         and all(sha256(ROOT/item['path']) == item['sha256'] for item in source_receipt['sources']), 'Execution source bytes changed')
    need(authority.get('GPU_index') == card.get('index') and authority.get('GPU_uuid') == card.get('uuid')
         and card.get('arena_mib') == 4096 and card['index'] in (4,5,6,7), 'Approval does not bind the fixed card')
    state = read_json(STATE)
    need(state['current_phase']=='PF1_COMPLETE' and not state['active_run_id'] and not state['active_job'], 'Project is currently active')
    policy = read_json(STATE.parent/'policy.json')['budget']
    prior_engineering = bounds['current_ordinary_project_GPU_hours_after_prior_receipts']
    need(prior_engineering >= 12000/3600 and
         state['budget_used']['gpu_job_wall_hours']+12000/3600 <= policy['gpu_job_wall_hours_max']-policy['gpu_job_wall_hours_reserved_final'] and
         state['budget_used']['cpu_job_wall_hours']+3900/3600 <= policy['cpu_job_wall_hours_max']-policy['cpu_job_wall_hours_reserved_final'],
         'Ordinary project compute allowance is unavailable')
    base = read_json(ROOT/state['forward_phases']['PF1']['prediction_storage_profile']['path'])
    need(base['root']==ACTIVE and base['project_id']==PROJECT and base['hard_max_bytes']==400*2**30, 'Unexpected original server storage profile')
    profile = {**base, 'hard_max_bytes': 409*2**30}
    inputs = read_json(PREPARED/'LAUNCH_INTENT.json')['parameters']
    digest = hashlib.sha256(json.dumps(authority, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()
    return plan, bounds, state, profile, inputs['parallel_arena_library'], authority, digest


def extract_return(bundle, output, receipt):
    need(bundle.stat().st_size == receipt['bytes'] and sha256(bundle) == receipt['sha256'], 'Remote envelope does not match downloaded bytes')
    with zipfile.ZipFile(bundle) as package:
        names = package.namelist()
        need(names == receipt['files'] and len(set(names)) == len(names), 'Compact inventory differs')
        need(sum(x.file_size for x in package.infolist()) <= receipt['bytes'], 'Unexpected outer expansion in ZIP_STORED package')
        for entry in package.infolist():
            name = PurePosixPath(entry.filename)
            need(entry.compress_type == zipfile.ZIP_STORED and not name.is_absolute() and '..' not in name.parts
                 and '\\' not in entry.filename and ':' not in entry.filename and not entry.is_dir(), 'Unsafe archive member')
            destination = output.joinpath(*name.parts)
            destination.parent.mkdir(parents=True,exist_ok=True)
            with package.open(entry) as source, destination.open('xb') as target:
                shutil.copyfileobj(source,target,262144)
                target.flush()
                os.fsync(target.fileno())


def case_charge(terminal):
    p = terminal['properties']
    need(terminal['terminal_and_empty'], 'Charge must use the empty terminal cgroup')
    elapsed = (int(p['ExecMainExitTimestampMonotonic'])-int(p['ExecMainStartTimestampMonotonic'])) / 1e6
    need(0 < elapsed <= 3000, 'Service exited outside its approved bound')
    return {'terminal':terminal,'GPU_device_seconds':elapsed}


def run_cases(output, plan, plan_sha, cases, connection, fetch, *, deadline, clock_domain, compare=verify_case):
    completed = []
    for ordinal,(variant,parameters) in enumerate(zip(ORDER,cases,strict=True),1):
        need(deadline-time.time()>=3900, 'Insufficient reserved case time')
        directory = output/f'{ordinal:02}-{variant}'
        directory.mkdir()
        case_id = f'{output.name}_{ordinal}_{uuid.uuid4().hex[:6]}'
        unit = 'ptcg-hybrid-prepare-cpu-' + case_id.rsplit('_',1)[-1] + '.service'
        gpu_cutoff = min(deadline,time.time()+3000)
        case_deadline = min(deadline,gpu_cutoff+900)
        parameters = {**parameters, 'representative_case_id':case_id,'representative_deadline_unix':gpu_cutoff}
        atomic_json(directory/'LAUNCH_INTENT.json', {'job':case_id,'unit':unit,'plan_sha256':plan_sha,
                    'parameters':{key:value for key,value in parameters.items() if key!='native_timing_overlays'}})
        handle = None
        started = time.monotonic_ns()
        started_cpu = time.process_time()
        charge = None
        archive_started = False
        try:
            handoff = connection('launch',case_id,unit,parameters,handle,directory,60,gpu_cutoff)
            handle = handoff['identity']
            atomic_json(directory/'SERVICE_IDENTITY.json',handle)
            wait = connection('wait',case_id,unit,parameters,handle,directory,3000,gpu_cutoff)
            terminal = wait['observation']
            atomic_json(directory/'WAIT_TERMINAL.json',wait)
            need(terminal['identity']==handle, 'Wait observed a different service')
            charge = case_charge(terminal)
            atomic_json(directory/'COST.json',charge)
            need(terminal['properties']['Result']=='success' and terminal['properties']['ExecMainStatus']=='0', 'Owned service failed')
            archive_deadline = min(case_deadline,time.time()+900)
            archive_started = True
            receipt = connection('archive',case_id,unit,parameters,handle,directory,70,archive_deadline)
            need(receipt['terminal']==terminal and receipt['archive_protocol']==COMPACT_PROTOCOL
                 and 0<receipt['bytes']<=parameters['return_archive_max_bytes'],'Compact receipt does not match terminal service and cap')
            atomic_json(directory/'REMOTE_RETURN_IDENTITY.json',receipt)
            atomic_json(directory/'SERVER_ARCHIVE_COST.json', {'CPU_seconds':receipt['server_archive_CPU_seconds']})
            bundle = directory/'acceptance-return.zip'
            fetch(case_id,directory,bundle,receipt,archive_deadline)
            originals = directory/'originals'
            extract_return(bundle,originals,receipt)
            verified = verify_regular_return(originals,handle,maximum_service_seconds=3000)
            timing = {'ordinal':ordinal,'variant':variant,'clock_domain':clock_domain,'plan_sha256':plan_sha,
                      'service_identity':handle,'launch_ns':started,'archive_verified_ns':time.monotonic_ns(),
                      'terminal_sha256':sha256(originals/'terminal-return.json'),'metrics_sha256':sha256(originals/'metrics.json'),
                      'controller_CPU_seconds':time.process_time()-started_cpu,
                      'server_archive_CPU_seconds':receipt['server_archive_CPU_seconds'], 'server_wait_CPU_seconds':wait['wait_CPU_seconds'],
                      'archive_protocol':receipt['archive_protocol']}
            need(time.time()<=archive_deadline, 'Local original verification exceeded the authorized case time')
            atomic_json(directory/'CASE_TIMING.json',timing)
            row = compare(directory,ordinal,variant,plan,plan_sha,verified_result=verified)
            need(time.time()<=archive_deadline, 'Case exceeded the original archive or verification ticket')
            completed.append(row)
        except BaseException as error:
            outcome = {'failure':f'{type(error).__name__}: {error}', 'GPU_charge_pending':charge is None,
                       'reserved_unresolved_GPU_device_seconds':3000 if charge is None else 0,
                       'server_archive_CPU_charge_pending':archive_started and not (directory/'SERVER_ARCHIVE_COST.json').exists(),
                       'local_controller_CPU_seconds':time.process_time()-started_cpu,
                       'case_wall_seconds':(time.monotonic_ns()-started)/1e9}
            if charge is None:
                try:
                    observed = connection('reconcile',case_id,unit,parameters,handle,directory,45,case_deadline)
                    atomic_json(directory/'RECONCILIATION_OBSERVATION.json',observed)
                    if observed.get('unit_not_found') and not observed.get('job_exists'):
                        charge={'GPU_device_seconds':0,'proved_no_job_or_unit':True}
                    elif observed.get('observation',{}).get('terminal_and_empty'):
                        charge=case_charge(observed['observation'])
                    elif observed.get('identity_receipt_exists') and observed.get('observation',{}).get('identity'):
                        owned=observed['observation']['identity']
                        need(handle is None or handle==owned, 'Reconciled service identity changed')
                        stopped=connection('stop',case_id,unit,parameters,owned,directory,65,case_deadline)
                        atomic_json(directory/'STOP_RECEIPT.json',stopped)
                        settled=connection('reconcile',case_id,unit,parameters,owned,directory,40,case_deadline)
                        atomic_json(directory/'STOP_TERMINAL_OBSERVATION.json',settled)
                        if settled.get('observation',{}).get('terminal_and_empty'):
                            charge=case_charge(settled['observation'])
                    if charge is not None:
                        atomic_json(directory/'COST.json',charge)
                        outcome.update(GPU_charge_pending=False,reserved_unresolved_GPU_device_seconds=0)
                except Exception as reconcile_error:
                    outcome['reconciliation_error']=f'{type(reconcile_error).__name__}: {reconcile_error}'
            atomic_json(directory/'FAILED_STOPPED.json',outcome)
            raise
    return completed


def main(plan_path,bounds_path,authorization_path,card_path):
    start = time.time()
    local_preparation_cpu = time.process_time()
    card = read_json(card_path)
    plan,bounds,state,profile,arena,authority,digest = approved_configuration(plan_path,bounds_path,authorization_path,card)
    cases = []
    for ordinal,variant in enumerate(ORDER,1):
        expected = plan['profiles'][variant]
        census = expected['parameters']['capacity_census_profile']
        _,source,proof = prepare_inputs(state,reuse_prepared=True,census_profile=census)
        need(proof['sources']==expected['protocol']['sources'],'Capsule bytes changed after freezing')
        parameters = {**expected['parameters'],'native_timing_overlays':source['native_timing_overlays'],
                      'project_root':ACTIVE,'project_id':PROJECT,'arm':'S4','forward_phase':'PF1','case':'PF1_GPU_difference',
                      'engineering_only':True,'comparison_mode':'native_e2e','CPU_cores':2,'job_seconds_max':3000,
                      'parallel_gpus':[card],'gpu_uuid':card['uuid'],'parallel_arena_library':arena,'hs1_storage_profile':profile,
                      'representative_authorization':authority,'representative_authorization_digest':digest,'representative_ordinal':ordinal,
                      'representative_case_growth_bytes':bounds['capacity_per_case_total_growth_forecast_bytes'],
                      'representative_runtime_service_sha256':proof['sources'][SERVICE_SOURCE]['sha256']}
        representative_limits(parameters)
        cases.append(parameters)
    need(shutil.disk_usage(ROOT).free>=21*2**30, 'Local disk reserve is unavailable')
    config = read_json(ROOT/'configs/pb2-opponent-bc-science-012.json')
    previous = read_json(PREVIOUS)
    message = uuid.UUID(authority['direct_message_id']).hex
    output = ROOT/'runs'/('pf1-regular-abba_'+message)
    output.mkdir()
    with LOCK.open('x') as stream:
        json.dump({'run_id':output.name,'pid':os.getpid(),'role':'bounded_representative_abba'},stream)
    final = {'at':utcnow(),'status':'FAILED_STOP_LOSS','no_automatic_restart':True,'formal_enablement':False}
    plan_sha = sha256(plan_path)

    def rpc(code, directory, timeout, cutoff):
        remaining = cutoff-time.time()
        need(remaining>3, 'Original RPC ticket expired')
        # Stream authenticated stdin directly to the project interpreter. Large
        # frozen Python sources never become an execve argument.
        command = approved_ssh_command(config)[:-3]+[ACTIVE+'/.venv/bin/python','-I','-B','-']
        result = subprocess.run(command,input=code,text=True,encoding='utf-8',capture_output=True,timeout=min(timeout,remaining-2))
        if result.returncode:
            with (directory/'RPC_ERRORS.log').open('a',encoding='utf-8') as log:
                log.write(result.stderr+'\n')
            raise RuntimeError(f'Remote representative control failed: {fatal_ssh_kind(result.stderr) or result.returncode}')
        return json.loads(result.stdout)

    def connection(mode,case_id,unit,parameters,handle,directory,timeout,cutoff):
        data = parameters if mode=='launch' else {'representative_case_id':case_id}
        code = render(REMOTE_CONTROL,SERVER=ACTIVE,PROJECT_ID=PROJECT,RUN=PREPARED.name,ARM=case_id,UNIT=unit,
                      MODE=mode,PARAMETERS=data,EXPECTED_IDENTITY=handle,PREVIOUS_HANDLE=previous)
        return rpc(code,directory,timeout,cutoff)

    def fetch(case_id,directory,bundle,receipt,cutoff):
        deadline = cutoff+60  # resume_archive preserves its own 60s term margin
        seconds = max(1,cutoff-time.time()-20)
        download_archive(config,ROOT,directory,f'{ACTIVE}/jobs/{case_id}/acceptance-return.zip',bundle,receipt,
                         deadline,seconds,attempts_max=3)

    try:
        atomic_json(output/'BOUND_AUTHORIZATION.json',{'receipt_path':str(authorization_path),'receipt_sha256':sha256(authorization_path),
                    'plan_sha256':plan_sha,'bounds_sha256':sha256(bounds_path)})
        script = render(VERIFY_SOURCES,SERVER=ACTIVE,COMMON=PREPARED.name,PROFILE=profile,ARENA_SHA=arena['sha256'],
                        ORIGINAL_PROTOCOL_SHA=sha256(PREPARED/'PROTOCOL.json'),
                        GROWTH=4*bounds['capacity_per_case_total_growth_forecast_bytes'])
        prepared = rpc(script,output,270,start+300)
        need(prepared['source_hashes_verified'], 'Reused input sources are not verified')
        atomic_json(output/'REAL_PREPARATION.json', {**prepared,'controller_CPU_seconds':time.process_time()-local_preparation_cpu,
                    'preparation_wall_seconds':time.time()-start})
        rows = run_cases(output,plan,plan_sha,cases,connection,fetch,deadline=start+15900,clock_domain=output.name)
        need(all(row['device']==card for row in rows), 'Device changed across the comparison')
        final.update(status='COMPLETE_ENGINEERING_EVIDENCE',**summarize(rows))
    except BaseException as error:
        final['failure'] = f'{type(error).__name__}: {error}'
        raise
    finally:
        known = [read_json(path) for path in output.glob('*/COST.json')]
        failed = [read_json(path) for path in output.glob('*/FAILED_STOPPED.json')]
        final.update(wall_seconds=time.time()-start,GPU_device_seconds_booked=sum(x['GPU_device_seconds'] for x in known),
                     controller_CPU_seconds_total=time.process_time()-local_preparation_cpu,
                     server_archive_CPU_seconds_booked=sum(read_json(path)['CPU_seconds'] for path in output.glob('*/SERVER_ARCHIVE_COST.json')),
                     failed_cases=failed, archive_or_launch_remains_pending=any(x['GPU_charge_pending'] for x in failed))
        atomic_json(output/'RESULT.json',final)
        if not final['archive_or_launch_remains_pending'] and read_json(LOCK)['run_id']==output.name:
            LOCK.unlink()


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
