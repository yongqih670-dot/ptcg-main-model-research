"""Register and start one authorized HS3 fixed-pool background training job."""
from datetime import datetime
from pathlib import Path
import json
import os
import shutil
import sys
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]
import psutil
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs3_training_contract import WORKLOAD
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from pb2_remote_transport import bounded_rpc, render, upload_inputs, download_archive

AUTONOMY = ROOT/'research/autonomy'
BASE = AUTONOMY/'activations/HS3-hand-reset-20261121'
LOCK = AUTONOMY/'job.lock'
AUTH = AUTONOMY/'authorizations/HS3-parallel-first-ticket-confirmed-20261121.json'
QUAL = ROOT/'runs/20261120T084120Z_pf1-parallel-pool-repair_842df2/PARALLEL_FUNCTIONAL_QUALIFICATION.json'
TICKET = 1200
GROWTH = 512*2**20


def ref(path):
    return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def save(state):
    state['updated_at'] = utcnow()
    atomic_json(AUTONOMY/'state.json',state)
    latest = read_json(AUTONOMY/'latest-continuation.json')
    latest.update(at=utcnow(), current_phase=state['current_phase'], active_run_id=state['active_run_id'],
        active_job_identity=state['active_job'], HS3=state['forward_phases']['HS3'],
        active_cost_not_finalized=bool(state['active_run_id']), budget_snapshot=state['budget_used'],
        next_action=state['next_action'])
    if 'HS3_CPLUS' in state['forward_phases']:
        latest['HS3_CPLUS']=state['forward_phases']['HS3_CPLUS']
    if 'AC1' in state['forward_phases']:
        latest['AC1']=state['forward_phases']['AC1']
    atomic_json(AUTONOMY/'latest-continuation.json',latest)


def main():
    authority = read_json(AUTH)
    bounds = authority['forward_bounds']
    assert authority['phase']=='HS3' and authority['direct_human_message_id']
    assert bounds['hard_server_bytes']==400*2**30 and bounds['max_training_ticket_seconds']==TICKET
    assert bounds['training_GPU_device_seconds']==2*TICKET
    s = read_json(AUTONOMY/'state.json'); policy = read_json(AUTONOMY/'policy.json')['budget']
    assert s['controller_thread_id']=='00000000-0000-0000-0000-30dcab3ff823'
    assert not s['active_run_id'] and not s['active_job'] and not LOCK.exists()
    assert 'HS3' not in s['forward_phases'] and s['forward_phases']['PF1']['status'].startswith('complete_')
    assert s['budget_used']['executed_research_experiments']+1 <= policy['executed_research_experiments_max']-6
    assert s['budget_used']['gpu_job_wall_hours']+2*TICKET/3600 <= policy['gpu_job_wall_hours_max']-policy['gpu_job_wall_hours_reserved_final']
    assert s['budget_used']['cpu_job_wall_hours']+TICKET/3600 <= policy['cpu_job_wall_hours_max']-policy['cpu_job_wall_hours_reserved_final']
    assert s['budget_used']['new_workspace_artifacts_gib']+GROWTH/2**30 < policy['new_workspace_artifacts_gib_max']
    assert shutil.disk_usage(ROOT).free >= 20*2**30+GROWTH
    cpu_proof = read_json(BASE/'REAL_BRANCH_CPU_PARITY.json')
    assert cpu_proof['passed']
    protocol = ref(BASE/'TRAINING_PROTOCOL_FROZEN.json')
    dataset = read_json(BASE/'TRAIN_BRANCH_DATASET.json')['data']
    assert sha256(ROOT/dataset['path']) == dataset['sha256']
    qualification = read_json(QUAL)
    assert qualification['accepted'] and [c['index'] for c in qualification['parallel_gpus']]==[4,5]
    arena = qualification['parallel_arena_library']
    earlier = s['forward_phases']['PF1']
    profile = read_json(ROOT/earlier['prediction_storage_profile']['path'])
    profile.update(authority=ref(AUTH), allowed_cases=['HS3_branch_training'], scope='One authorized HS3 background GPU4/5 branch-value job')
    profile['authority_canonical_sha256'] = __import__('hashlib').sha256(json.dumps(authority,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    assert profile['hard_max_bytes']==bounds['hard_server_bytes']
    config = {**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True}

    run_id = time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs3-train_'+uuid.uuid4().hex[:6]
    run = ROOT/'runs'/run_id; run.mkdir()
    job = ACTIVE+'/jobs/'+run_id
    deadline = time.time()+TICKET
    os.environ['PTCG_PB2_DEADLINE'] = str(deadline)
    subject = f'{ACTIVE}/jobs/{earlier["last_evaluation_run_id"]}/control'
    arena_source = f'{ACTIVE}/jobs/{QUAL.parent.name}/control/{arena["path"]}'

    def rpc(code, timeout=45, retry_safe=False):
        return bounded_rpc(config,code,run,deadline,timeout,retry_safe)

    check = render('''import json,pathlib,os,shutil,subprocess,sys,hashlib
root=pathlib.Path(ROOT_PATH);assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
sys.path.insert(0,CONTROL)
from ptcg_lab.server_workspace import observed_bytes
used,retained,_=observed_bytes(root,PROFILE,completion_cache=True)
assert used+int(1.3*GROWTH_BYTES)<=PROFILE['hard_max_bytes'] and shutil.disk_usage(root).free-GROWTH_BYTES>=20*2**30
arena=pathlib.Path(ARENA);assert arena.resolve()==arena and arena.stat().st_uid==1005
with arena.open('rb') as handle:assert hashlib.file_digest(handle,'sha256').hexdigest()==ARENA_SHA
services=subprocess.run(['systemctl','--user','list-units','--state=running,activating,deactivating','--no-legend','--plain'],check=True,capture_output=True,text=True,timeout=12)
assert not any('ptcg-' in row for row in services.stdout.splitlines())
print(json.dumps({'used_bytes':used,'free_bytes':shutil.disk_usage(root).free,'retained_bytes':retained,'arena_verified':True}))
''',ROOT_PATH=ACTIVE, CONTROL=subject, PROFILE=profile, GROWTH_BYTES=GROWTH, ARENA=arena_source, ARENA_SHA=arena['sha256'])
    atomic_json(run/'PREPARE_ADMISSION.json',rpc(check,65,True))

    paths = [*sorted((ROOT/'ptcg_lab').rglob('*.py')), ROOT/'scripts/hs1_prediction_worker.py',
             ROOT/'scripts/hs3_branch_training_worker.py']
    hashes = [ref(path) for path in paths]
    parameters = {'job':job, 'project_root':ACTIVE,'project_id':PROJECT,'workload':WORKLOAD,'case':'HS3_branch_training',
                  'engineering_only':False,'parallel_gpus':qualification['parallel_gpus'],
                  'gpu_uuid':qualification['parallel_gpus'][0]['uuid'],'CPU_cores':2,'job_seconds_max':TICKET,
                  'deadline_unix':deadline,'work_deadline_unix':deadline-300,'reserved_future_bytes':GROWTH,
                  'parallel_arena_library':arena,'hs1_storage_profile':profile,'protocol':protocol,'dataset':dataset,
                  'source_hashes':hashes,'parallel_selection':'explicit_cost_tradeoff'}
    scope = {'schema':'HS3_parallel_training_admission_v1','parameters':parameters,'authority':ref(AUTH),
             'source_qualification':ref(QUAL),'reserved_GPU_device_seconds':2*TICKET,
             'parallel_selection':'explicit_cost_tradeoff'}
    scope_file = run/'HS3_ADMISSION.json';atomic_json(scope_file,scope)
    parameters = {**parameters,'hs3_contract':ref(scope_file)}
    archive = run/'frozen-inputs.zip'
    all_files = [*paths,AUTH,QUAL,scope_file,ROOT/protocol['path'],ROOT/dataset['path']]
    as_map = {f.relative_to(ROOT).as_posix():{'sha256':sha256(f),'bytes':f.stat().st_size} for f in all_files}
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for f in all_files:z.write(f, f.relative_to(ROOT).as_posix())
    atomic_json(run/'SOURCE_INPUTS.json',{'at':utcnow(),'parameters':parameters,'files':as_map,'zip_sha256':sha256(archive)})

    local = {'run_id':run_id,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'gpu','limit_seconds':TICKET}
    with LOCK.open('x') as stream:json.dump(local,stream)
    phase = {'status':'registered','authority':ref(AUTH),'training_run_ids':[run_id],'protocol':protocol,
             'source_qualification':ref(QUAL),'controller_thread_id':s['controller_thread_id']}
    s['forward_phases']['HS3'] = phase
    s['budget_used']['executed_research_experiments'] += 1
    s['research_stage']['regular_raw_runs'] += 1
    s.update(current_phase='HS3_BRANCH_TRAINING',active_run_id=run_id,active_job=local,next_action='Return verified HS3 branch-head checkpoints and prepare its frozen BO3 comparison.')
    atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'local':local,'original_deadline_unix':deadline,'parameters':parameters})
    save(s)
    upload_inputs(config,run,archive,ACTIVE,PROJECT,rpc)
    stage = render('''import hashlib,json,os,pathlib,sys,zipfile
job=pathlib.Path(JOB);assert job.resolve()==job and job.stat().st_uid==os.getuid()==1005
control=job/'control';control.mkdir();(job/'tmp/home').mkdir(parents=True)
with (job/'inputs.zip').open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==ZIP_SHA
with zipfile.ZipFile(job/'inputs.zip') as z:
 assert set(z.namelist())==set(FILES)
 for name,value in FILES.items():
  rel=pathlib.PurePosixPath(name);assert not rel.is_absolute() and '..' not in rel.parts
  raw=z.read(name);assert len(raw)==value['bytes'] and hashlib.sha256(raw).hexdigest()==value['sha256']
  f=control/name;f.parent.mkdir(parents=True,exist_ok=True)
  with f.open('xb') as stream:stream.write(raw)
os.link(ARENA,control/PARAMETERS['parallel_arena_library']['path'])
with (job/'parameters.json').open('x') as stream:json.dump(PARAMETERS,stream);stream.flush();os.fsync(stream.fileno())
sys.path[:0]=[str(control),str(control/'scripts')]
from ptcg_lab.pf1_parallel_service import start_prepared
result=start_prepared(PARAMETERS,current_dispatch_run_id=job.name)
print(json.dumps(result))
''',JOB=job,ZIP_SHA=sha256(archive),FILES=as_map,ARENA=arena_source,PARAMETERS=parameters)
    # Run the approved project Python so torch, NumPy and the fixed arena bindings
    # use the same environment as the sealed background service.
    wrapper = render('''import subprocess
result=subprocess.run([PYTHON,'-B','-'],input=SOURCE,text=True,capture_output=True,timeout=115)
if result.returncode:
 import sys;sys.stderr.write(result.stderr);sys.exit(result.returncode)
print(result.stdout.strip())
''',PYTHON=ACTIVE+'/.venv/bin/python',SOURCE=stage)
    handle = rpc(wrapper,125)
    atomic_json(run/'SERVER_JOB_IDENTITY.json',handle)
    phase['status']='background_training';phase['service']=handle['identity'];save(s)
    print(json.dumps({'run_id':run_id,'service':handle['identity'],'GPUs':[c['index'] for c in parameters['parallel_gpus']]}),flush=True)
    attach(run,s,parameters,handle['identity'],rpc,config,deadline)


def attach(run,s,parameters,identity,rpc,config,deadline):
    job=parameters['job']
    status=render('''import hashlib,json,pathlib,sys
job=pathlib.Path(JOB);control=job/'control';sys.path[:0]=[str(control),str(control/'scripts')]
from ptcg_lab.pf1_parallel_service import reattach
from ptcg_lab.systemd_job import terminal
state=reattach(job,IDENTITY);progress=job/'HS3_PROGRESS.json'
if progress.exists():state['progress']=json.loads(progress.read_bytes())
if state['terminal_and_empty'] and (job/'artifacts.zip').is_file():
 p=job/'artifacts.zip'
 with p.open('rb') as stream:state['artifact']={'bytes':p.stat().st_size,'sha256':hashlib.file_digest(stream,'sha256').hexdigest()}
print(json.dumps(state))
''',JOB=job,IDENTITY=identity)
    while True:
        row=rpc(render('''import subprocess
p=subprocess.run([PYTHON,'-B','-'],input=SOURCE,text=True,capture_output=True,timeout=35)
if p.returncode:
 import sys;sys.stderr.write(p.stderr);sys.exit(p.returncode)
print(p.stdout.strip())
''',PYTHON=ACTIVE+'/.venv/bin/python',SOURCE=status),45,True)
        atomic_json(run/'progress.json',row)
        if (row.get('progress') or {}).get('optimizer_steps',0) and not (run/'FIRST_POSITIVE_STEP_OBSERVED.json').exists():
            atomic_json(run/'FIRST_POSITIVE_STEP_OBSERVED.json',row['progress'])
            print(json.dumps(row['progress']),flush=True)
        if row['terminal_and_empty']:break
        time.sleep(15)
    terminal = run/'SERVER_TERMINAL.json'
    if not terminal.exists():
        atomic_json(terminal,row)
    props=row['properties']
    if props['Result']!='success' or props['ExecMainStatus']!='0':
        raise RuntimeError('Original HS3 service exited without a successful archive')
    path=run/'artifacts.zip'
    download_archive(config,ROOT,run,job+'/artifacts.zip',path,row['artifact'],deadline,int(deadline-time.time()-70))
    with zipfile.ZipFile(path) as z:
        result=json.loads(z.read('HS3_COMPLETE.json'))
        for info in z.infolist():
            if not info.filename.endswith('.json') or not info.filename.startswith('hs3-checkpoints/'):continue
            snapshot=json.loads(z.read(info))
            raw=z.read('hs3-checkpoints/'+snapshot['state_file'])
            assert len(raw)==snapshot['bytes'] and __import__('hashlib').sha256(raw).hexdigest()==snapshot['SHA256']
        deployment = BASE/'SHARED_BRANCH_HEAD.pt'
        with deployment.open('xb') as stream:stream.write(z.read('HS3_DEPLOYMENT.pt'))
    atomic_json(run/'COMPLETE_RETURN_ACCEPTED.json',{'at':utcnow(),'result':result,'original_archive':ref(path),
                                                    'same_service':identity,'frozen_shared_head':ref(deployment)})
    start=int(props['ExecMainStartTimestampMonotonic']);end=int(props['ExecMainExitTimestampMonotonic'])
    gpu_seconds=(end-start)/1e6*len(parameters['parallel_gpus'])
    registered=datetime.fromisoformat(read_json(run/'REGISTRATION.json')['at']).timestamp()
    outside_gpu_wall=max(0,time.time()-registered-(end-start)/1e6)
    s['budget_used']['gpu_job_wall_hours']+=gpu_seconds/3600
    s['budget_used']['cpu_job_wall_hours']+=outside_gpu_wall/3600
    s['forward_phases']['HS3'].update(status='training_complete',result=ref(run/'COMPLETE_RETURN_ACCEPTED.json'),
                                      GPU_device_seconds=gpu_seconds, CPU_support_seconds=outside_gpu_wall)
    s.update(active_run_id=None,active_job=None,current_phase='HS3_TRAINING_COMPLETE')
    save(s);assert read_json(LOCK)['run_id']==run.name;LOCK.unlink()


def reattach_local():
    with exclusive(AUTONOMY/'hs3-training-reattach.lock'):
        s = read_json(AUTONOMY/'state.json')
        rid = s['active_run_id']
        phase = s['forward_phases']['HS3']
        assert rid in phase['training_run_ids'] and read_json(LOCK)['run_id']==rid
        original = s['active_job']
        try:
            if abs(psutil.Process(original['pid']).create_time()-original['created']) < .01:
                raise RuntimeError('The original HS3 controller is still active')
        except psutil.NoSuchProcess:
            pass
        run = ROOT/'runs'/rid
        source = read_json(run/'SOURCE_INPUTS.json')
        assert sha256(run/'frozen-inputs.zip')==source['zip_sha256']
        p = source['parameters']
        handle = read_json(run/'SERVER_JOB_IDENTITY.json')['identity']
        assert phase['service']==handle and p['job']==ACTIVE+'/jobs/'+rid
        deadline = p['deadline_unix']
        config = {**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True}

        def rpc(code, timeout=45, retry_safe=False):
            return bounded_rpc(config,code,run,deadline,timeout,retry_safe)

        owner = {**original,'pid':os.getpid(),'created':psutil.Process().create_time()}
        evidence = run/f'CONTROLLER_REATTACH_{time.time_ns()}.json'
        atomic_json(evidence,{'at':utcnow(),'same_service':handle,'previous_local_owner':original,
                              'new_local_owner':owner,'same_original_deadline_unix':deadline,
                              'new_service_launched':False})
        s['active_job'] = owner
        phase.setdefault('controller_reattachments',[]).append(ref(evidence))
        save(s)
        atomic_json(LOCK,owner)
        attach(run,s,p,handle,rpc,config,deadline)


if __name__ == '__main__':
    if sys.argv[1:] == ['--reattach']:
        reattach_local()
    elif not sys.argv[1:]:
        main()
    else:
        raise SystemExit('Usage: hs3_launch_branch_training.py [--reattach]')
