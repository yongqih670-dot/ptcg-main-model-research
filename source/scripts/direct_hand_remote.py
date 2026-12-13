"""Stage DH1 through the accepted owned HDD4 PF1 archive and job boundary."""
import argparse
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from scripts.direct_hand_local import load,publish
from scripts.direct_hand_setup import GIB,MODES,STUDY
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import JOB_LOCK,LOCK
from pb2_hdd4_artifact_job import collect,execute,inspect_existing_job
from pb2_remote_transport import bounded_rpc,render
from pf1_recovery import callback

SCIENTIFIC_DIR=STUDY/'training'
ENGINEERING_DIR=STUDY/'gpu-fixture'


def observed_raw_growth(phase):
    snapshots=[]
    for entry in phase['runs']:
        path=ROOT/'runs'/entry['run_id']/'PREUPLOAD_CAPACITY_ADMISSION.json'
        if path.is_file() and entry['mode']=='train':
            snapshots.append(read_json(path)['workspace_bytes'])
    deltas=[after-before for before,after in zip(snapshots,snapshots[1:])]
    return max([5*GIB,*[math.ceil(1.3*x) for x in deltas[-3:]]])


def refresh_storage():
    started=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status'] not in ('train_partial','gpu_accepted'):
            raise ValueError('A forward storage receipt binds only an idle training boundary')
        old=read_json(verify(phase['server_storage_profile']))
        audit=STUDY/f'SERVER_STORAGE_FORWARD_{len(phase["runs"]):03d}_{uuid4().hex[:6]}'
        audit.mkdir()
        config=read_json(ROOT/'configs/pb2-opponent-bc-science-012.json')
        accepted=state['forward_phases']['PB2']['HDD4_migration']['environment_work_run_id']
        view=render(r'''import hashlib,json,pathlib,shutil,subprocess,sys
sys.path.insert(0,CONTROL)
from ptcg_lab.server_workspace import owned_root,observed_bytes
root=owned_root(ROOT_PATH,PROJECT_ID)
assert str(root)==ROOT_PATH
base=json.loads((root/'.ptcg-storage.json').read_text())
fingerprint=hashlib.sha256(json.dumps(base,sort_keys=True,separators=(',',':')).encode()).hexdigest()
assert fingerprint==BASE and base['free_reserve_bytes']==20*2**30 and base['retained_roots']==RETAINED
active=subprocess.check_output(['systemctl','--user','list-units','--type=service','--state=running,activating,deactivating','--all','--no-legend','--plain','--no-pager','ptcg-*'],text=True,timeout=10).splitlines()
assert not active
used,retained,_=observed_bytes(root,base)
print(json.dumps({'logical_bytes':used,'retained_bytes':retained,'free_bytes':shutil.disk_usage(root).free,
                 'base_profile_canonical_sha256':fingerprint,'owned_heavy_services':len(active)}))
''',CONTROL=ACTIVE+'/jobs/'+accepted+'/control',ROOT_PATH=ACTIVE,PROJECT_ID=PROJECT,
                    BASE=old['base_profile_canonical_sha256'],RETAINED=old['retained_roots'])
        measured=bounded_rpc(config,view,audit,time.time()+130,60,True)
        remaining=3072-phase['training_cursor']
        growth=observed_raw_growth(phase)
        future=max(growth, math.ceil(remaining/350)*growth)
        if measured['free_bytes']-future<old['free_reserve_bytes']:
            raise OSError('Insufficient measured physical storage for projected original-byte growth')
        maximum=max(old['hard_max_bytes'],math.ceil((measured['logical_bytes']+future)/(8*GIB))*8*GIB)
        profile=audit/'PROFILE.json'; binding={**old,'hard_max_bytes':maximum,'warning_bytes':maximum-8*GIB}
        atomic_json(profile,binding)
        receipt=audit/'RECEIPT.json'
        atomic_json(receipt,{'at':utcnow(),'authority':phase['authority'],'prior_binding':phase['server_storage_profile'],
            'forward_binding':ref(profile),'probe':measured,'cursor':phase['training_cursor'],'remaining_BO3':remaining,
            'growth_per_raw_forecast_bytes':growth,'prospective_growth_bytes':future,
            'old_global_profile_unchanged':True,'unchanged_physical_reserve':old['free_reserve_bytes']})
        phase.update(server_storage_profile=ref(profile),server_storage_receipt=ref(receipt))
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in audit.rglob('*') if f.is_file())/GIB
        publish(state,phase,phase['status'],'Resume the fixed training with the verified forward capacity receipt')
        print(json.dumps({'receipt':phase['server_storage_receipt'],'hard_max_GiB':maximum/GIB}),flush=True)


def prepare():
    with exclusive(LOCK):
        s,h=load()
        if h['status'] not in ('cpu_fixture_accepted','gpu_fixture_failed'):raise ValueError('Local six-mode fixture is required')
        repair=h['status']=='gpu_fixture_failed'
        prep=read_json(verify(h['cpu_acceptance']))
        probe_path=STUDY/'REMOTE_READONLY_PROBE.json';probe=read_json(probe_path)
        if not probe['owner_verified'] or probe['real_root']!=ACTIVE or probe['owned_active_units']:
            raise ValueError('HDD4 ownership or sole running job did not verify')
        protocol=read_json(verify(h['protocol']));train=read_json(verify(protocol['training_schedule']))
        cards=read_json(verify(protocol['card_metadata']))['cards'];ids=sorted({x['cardId'] for x in cards if x['cardId']>0})
        if len(ids)+4!=prep['model_width']:raise ValueError('CPU fixture used a different count map')
        schema=STUDY/'FEATURE_SCHEMA.json'
        if not repair:atomic_json(schema,{'at':utcnow(),'width':len(ids)+4,'card_ids':ids,'common_scaling':1/60,
            'unknown_bucket':len(ids),'public_hand_size_index':len(ids)+1,'enabled_index':len(ids)+2,
            'available_index':len(ids)+3,'head_type':'PF1 shared S4-layout residual with public value input',
            'no_search':True,'base':protocol['D_model'],'predictor':protocol['predictor'],'native_CPU_proof':h['cpu_acceptance']})
        tasks=[]
        for seat in (0,1):
            for mode in MODES:
                a=next(r for r in train['tasks'] if r['seat']==seat and r['mode']==mode)
                tasks.append({**a,'series_id':len(tasks),'policy_seed':202611290090+2*len(tasks)})
        test=STUDY/'GPU_FIXTURE_SCHEDULE.json'
        if not repair:atomic_json(test,{'at':utcnow(),'tasks':tasks,'scientific_credit':0,'different_games_from_CPU_fixture':True})
        # 38 GiB prospective growth covers original train rollouts, immutable
        # checkpoint archives, one raw's staging and a bounded recovery tail.
        growth=38*GIB
        if probe['physical_free_bytes']-growth<20*GIB:raise OSError('Protected HDD4 physical reserve')
        hard=math.ceil((probe['logical_bytes']+growth)/(8*GIB))*8*GIB
        suffix=f'_R{len(h["runs"]):02}' if repair else ''
        profile=STUDY/f'SERVER_STORAGE_PROFILE{suffix}.json'
        authority_payload=read_json(verify(h['authority']))
        atomic_json(profile,{'schema':'ptcg_HS1_CPU_data_storage_v1','root':ACTIVE,'project_id':PROJECT,
            'hard_max_bytes':hard,'warning_bytes':hard-8*GIB,'retained_roots':probe['retained_roots'],
            'base_profile_canonical_sha256':probe['base_storage_sha256'],'free_reserve_bytes':20*GIB,
            'authority':h['authority'],
            'authority_canonical_sha256':hashlib.sha256(json.dumps(authority_payload,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            'allowed_cases':['DH1_GPU_fixture','DH1_train']})
        storage=STUDY/f'SERVER_STORAGE_RECEIPT{suffix}.json'
        atomic_json(storage,{'at':utcnow(),'measurement':ref(probe_path),'old_general_cap':probe['base_cap_bytes'],
            'DH1_specific_profile':ref(profile),'planned_growth_bytes':growth,'unchanged_physical_reserve':20*GIB,
            'scope':'Owned HDD4 train and recovery only; live storage admission is reapplied per job'})
        files=('scripts/direct_hand_train.py','scripts/pf1_train_worker.py','scripts/hs1_prediction_worker.py',
               'ptcg_lab/direct_hand_features.py','ptcg_lab/direct_hand_truth.py','ptcg_lab/pf1_features.py',
               'ptcg_lab/pf1_policy.py','ptcg_lab/rl_engine_worker.py','ptcg_lab/tr17_collector.py','ptcg_lab/hs2_gpu_control.py',
               'ptcg_lab/pf1_checkpoint.py','ptcg_lab/pf1_rollouts.py','ptcg_lab/pf1_io.py','ptcg_lab/tr17_rl_core.py')
        h.update(feature_schema=ref(schema),engineering_schedule=ref(test),server_storage_profile=ref(profile),
                 server_storage_receipt=ref(storage),runtime=[ref(ROOT/f) for f in files])
        new_files=(profile,storage) if repair else (schema,test,profile,storage)
        s['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in new_files)/GIB
        publish(s,h,'gpu_fixture_ready','Run the bounded six-BO3 cold GPU and optimizer acceptance')
        print(json.dumps({'schema':ref(schema),'server_profile':ref(profile),'logical_cap_GiB':hard/GIB}),flush=True)


def native_checkpoint_callback(config,run,binding,deadline):
    accepted=callback(config,run,binding,deadline)

    def receive(status,job,handle,rpc):
        accepted(status,job,handle,rpc)
        parents=sorted((run/'prediction-recovery').glob('[0-9]*'))
        for folder in parents[:-2]:
            raw=folder/'state.pt';bundle=folder/'bundle.zip';local=folder/'LOCAL_FULL_ACK.json'
            if not (raw.is_file() and (folder/'SERVER_FULL_ACK.json').is_file() and local.is_file() and bundle.is_file()):
                continue
            receipt=read_json(local)['checkpoint_bundle']
            verify({'path':bundle.relative_to(ROOT).as_posix(),'sha256':receipt['sha256']})
            if not raw.resolve().is_relative_to((run/'prediction-recovery').resolve()):
                raise ValueError('Unexpected decoded checkpoint path')
            raw.unlink()
    return receive


def checkpoint_origin(phase,run,reported=None):
    receipt=read_json(run/'prediction-recovery/latest.json')
    bundle=receipt['checkpoint_bundle'];descriptor=bundle['descriptor'];source=receipt['full_state']
    verify(source)
    folder=(ROOT/source['path']).parent
    server=read_json(folder/'SERVER_FULL_ACK.json');local=ref(folder/'LOCAL_FULL_ACK.json')
    if (server['checkpoint_bundle']!=bundle or server['local_ack_sha256']!=local['sha256']
            or receipt['handle']!=read_json(run/'remote-job.json') or descriptor['binding']['engineering_only']
            or descriptor['binding']['protocol']!=phase['protocol'] or descriptor['cursor']<phase['training_cursor']
            or (reported is not None and bundle!=reported)):
        raise ValueError('Recovery is missing the exact corrected run origin')
    rows=read_json(SCIENTIFIC_DIR/'ROLLOUT_MANIFEST.json')['objects'] if descriptor['cursor'] else []
    if [row['series_id'] for row in rows[:descriptor['cursor']]]!=list(range(descriptor['cursor'])):
        raise ValueError('The exact checkpoint prefix does not have all original BO3 archives')
    phase.update(latest_complete_checkpoint=source,training_latest_run=run.name,training_cursor=descriptor['cursor'])
    return descriptor


def bind_bookkeeping_fix():
    """Exercise the CPU bookkeeping change before scientific admission."""
    import ast
    import copy

    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='gpu_accepted' or phase['training_cursor'] or phase.get('latest_complete_checkpoint'):
            raise ValueError('The commit-order fix is a prospective zero-science change')
        path=ROOT/'scripts/direct_hand_train.py'
        original=next(item for item in phase['runtime'] if item['path']==path.relative_to(ROOT).as_posix())
        live=ref(path)
        if original==live:
            raise ValueError('No outstanding runtime delta')
        source=ast.parse(path.read_text(encoding='utf-8'))
        names=('empty_state','commit_minibatch')
        small=ast.Module(body=[node for node in source.body if isinstance(node,ast.FunctionDef) and node.name in names],type_ignores=[])
        namespace={'sequence_order':lambda items,rng:list(reversed(range(len(items)))),'np':type('FixtureNP',(),{'random':None})}
        exec(compile(small,str(path),'exec'),namespace)
        fresh=namespace['empty_state'];commit=namespace['commit_minibatch']

        def initial(modes):
            output=fresh(1); output['cursor']=1
            output['pending']=[{'DH1_unique':f'0:1:{i}','DH1_mode':mode} for i,mode in enumerate(modes)]
            output['partial_PPO']={'epoch':0,'offset':0,'order':list(range(len(modes))),'covered':[],'logs':[]}
            return output

        positive={'skipped_for_kl':False};skip={'skipped_for_kl':True}
        running=initial(('off','truth'))
        assert commit(running,[0],positive)==(True,False)
        assert (running['partial_PPO']['offset'],running['optimizer_steps'])==(1,1)
        resumed=copy.deepcopy(running)
        assert commit(resumed,[1],positive)==(False,False)
        assert (resumed['partial_PPO']['epoch'],resumed['partial_PPO']['offset'])==(1,0)
        resumed=copy.deepcopy(resumed)
        assert commit(resumed,[1,0],positive)==(False,True)
        assert resumed['partial_PPO'] is None and not resumed['pending'] and resumed['optimizer_steps']==3
        assert resumed['effective_by_mode']=={'off':1,'truth':1}
        cutoff=initial(('prediction','off'))
        assert commit(cutoff,[0],positive)==(True,False)
        assert commit(copy.deepcopy(cutoff),[1],skip)==(False,True)
        single=initial(('truth',))
        assert commit(single,[0],positive)==(True,False) and (single['partial_PPO']['epoch'],single['partial_PPO']['offset'])==(1,0)
        worker=next(node for node in source.body if isinstance(node,ast.FunctionDef) and node.name=='run')
        calls={node.func.attr:node.lineno for node in ast.walk(worker) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='yield_after'}
        commit_line=next(node.lineno for node in ast.walk(worker) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='commit_minibatch')
        assert commit_line<calls['yield_after']
        receipt=STUDY/'PPO_CHECKPOINT_COMMIT_ORDER.json'
        atomic_json(receipt,{'at':utcnow(),'before':original,'after':live,'unchanged_native_GPU_proof':phase['gpu_acceptance'],
            'checks':['resume in first epoch','resume across epoch boundary','complete second epoch once',
                      'KL stop has no extra optimizer credit','single-minibatch tail normalized before first ACK',
                      'shared-device yield follows committed cursor'],
            'scope':'Move bookkeeping and cursor publication only. Same PPO tensors, gradients, candidate scorer, RNG and native engine.',
            'scientific_BO3':0})
        phase['runtime']=[live if item==original else item for item in phase['runtime']]
        phase['checkpoint_order_receipt']=ref(receipt)
        state['budget_used']['new_workspace_artifacts_gib']+=receipt.stat().st_size/GIB
        publish(state,phase,'gpu_accepted','Launch the fixed 3,072-BO3 scientific training from frozen A')
        print(json.dumps(phase['checkpoint_order_receipt']),flush=True)


def accept_result(phase,record,run,engineering):
    metric=ref(run/'metrics.json'); result=read_json(verify(metric))
    terminal=read_json(run/'remote-terminal.json'); handle=read_json(run/'remote-job.json')
    if not terminal['terminal'] or terminal['properties']['InvocationID']!=handle['invocation_id']:
        raise ValueError('The result did not come from the completed owned invocation')
    if engineering:
        if not result['accepted'] or result['BO3_cursor']!=6 or len(result['cold_GPU_points'])!=2 or result['scientific_credit']:
            raise ValueError('Real six-series GPU acceptance not established')
        phase['gpu_acceptance']=metric
    else:
        recovered=checkpoint_origin(phase,run,result['checkpoint_bundle'])
        if recovered['cursor']!=result['BO3_cursor']:
            raise ValueError('Latest exact recovery cursor differs from the worker receipt')
        if result['complete']:
            if result['BO3_cursor']!=3072 or result['pending_decisions'] or result['partial_PPO']:
                raise ValueError('Tail or endpoint is incomplete')
            phase['endpoint']=ref(SCIENTIFIC_DIR/'model.pt')
    record['result']=metric


def stage(run):
    config={**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True}
    s=read_json(AUTONOMY/'state.json'); h=s['forward_phases']['DH1']
    registration=read_json(run/'REGISTRATION.json'); engineering=registration['mode']=='gpu-fixture'
    deadline=float(os.environ['PTCG_PB2_DEADLINE']);seconds=registration['identity']['limit_seconds']
    protocol=read_json(verify(h['protocol'])); profile=read_json(verify(h['server_storage_profile']))
    probe=bounded_rpc(config,'''import json,subprocess
def run(args):return subprocess.check_output(args,text=True,timeout=12).splitlines()
x=run(['nvidia-smi','--query-gpu=index,uuid,name,memory.free,memory.total','--format=csv,noheader,nounits'])
y=run(['nvidia-smi','--query-compute-apps=gpu_uuid','--format=csv,noheader'])
z=run(['systemctl','--user','list-units','--type=service','--state=running,activating,deactivating','--all','--no-legend','--plain','--no-pager','ptcg-*'])
print(json.dumps({'device_rows':x,'occupied_device_UUIDs':y,'active_owned_services':len(z)}))''',run,deadline,40,True)
    if probe['active_owned_services']:
        raise ValueError('An existing owned heavy service is active')
    choices={}
    busy=set(x.strip() for x in probe['occupied_device_UUIDs'])
    for line in probe['device_rows']:
        index,gpu,name,free,total=[x.strip() for x in line.split(',')]
        if int(index) in (4,5,6,7) and int(free)>=4096:
            choices[int(index)]=(gpu,name,int(free))
    index=next((i for i in (7,6,5,4) if i in choices and choices[i][0] not in busy),None)
    if index is None:
        index=next((i for i in (7,6,5,4) if i in choices),None)
    if index is None:raise ValueError('No authorized shared card with capacity for the bounded run')
    gpu,name,free=choices[index]
    atomic_json(run/'GPU_ADMISSION.json',{'at':utcnow(),'index':index,'uuid':gpu,'device':name,'free_MiB':free,
                                        'shared_capacity_rechecked_inside_service':True})
    output=ENGINEERING_DIR/run.name if engineering else SCIENTIFIC_DIR
    frozen=read_json(verify(protocol['training_schedule'])); panel=read_json(verify(frozen['original_PF1_opponents']))['opponents']
    files={f.relative_to(ROOT).as_posix():f for f in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
    refs=[h['protocol'],h['authority'],h['feature_schema'],h['server_storage_profile'],h['engineering_schedule'],
          protocol['training_schedule'],protocol['engine_manifest'],protocol['card_metadata'],protocol['D_model'],protocol['predictor'],
          protocol['training_prior'],protocol['predictor_card_protocol'],protocol['fixed_projections'],frozen['original_PF1_opponents'],*h['runtime']]
    for spec in [protocol['A'],*panel]:
        refs.extend({'path':f'{spec["path"]}/{relative}','sha256':digest} for relative,digest in spec['files'].items())
    if not engineering:
        refs.append(h['gpu_acceptance'])
        if h.get('checkpoint_order_receipt'):
            refs.append(h['checkpoint_order_receipt'])
    resume=registration.get('resume')
    if resume:refs.append(resume)
    for item in refs:
        files[item['path']]=verify(item)
    for item in output.rglob('*'):
        if item.is_file():files[item.relative_to(ROOT).as_posix()]=item
    caches=[]
    for source_id in [*s['forward_phases']['PF1']['engineering_run_ids'][-3:],*s['forward_phases']['PF1']['training_run_ids'][-3:],
                      *(r['run_id'] for r in h['runs'] if r.get('result') and r['mode'] in ('gpu-fixture','train'))]:
        source=ROOT/'runs'/source_id/'SOURCE_INPUTS.json'
        if source.is_file() and (source.parent/'remote-job.json').is_file():
            known=[r for r in read_json(source)['files'] if Path(r['path']).name not in ('metrics.json','model.pt','ROLLOUT_MANIFEST.json','recovery-timeline.json')]
            caches.append({'run_id':source_id,'file_map':known})
    if resume:
        prev=registration['previous_run']; manifest=read_json(output/'ROLLOUT_MANIFEST.json')
        caches.append({'run_id':prev,'file_map':[{'path':row['canonical_path'],'sha256':row['encoded_sha256'],'bytes':row['encoded_bytes']}
                                                for row in manifest['objects']]})
    binding={'protocol':h['protocol'],'feature_schema':h['feature_schema'],'runtime':h['runtime'],'arm':'DH1','engineering_only':engineering}
    growth=GIB if engineering else observed_raw_growth(h)
    p={'forward_phase':'DH1','case':'DH1_GPU_fixture' if engineering else 'DH1_train','engineering_only':engineering,'compute_kind':'gpu',
       'gpu_uuid':gpu,'project_root':ACTIVE,'project_id':PROJECT,'protocol':h['protocol'],'feature_schema':h['feature_schema'],
       'checkpoint_binding':binding,'engine_manifest':protocol['engine_manifest'],'hs1_storage_profile':profile,'CPU_cores':2,
       'engineering_schedule':h['engineering_schedule'],'runtime':h['runtime'],'output_folder':output.relative_to(ROOT).as_posix(),
       'job_seconds_max':seconds,'work_deadline_unix':deadline-(180 if engineering else 420),'download_seconds_max':150 if engineering else 330,
       'artifact_bytes_max':256*2**20,'total_staging_growth_bytes':growth,
       'reserved_future_bytes':growth,'poll_seconds':15,'allow_partial_evaluation':not engineering,
       'allow_existing_output_prefix':True,'mutable_output_filenames':['metrics.json','model.pt','recovery-timeline.json','ROLLOUT_MANIFEST.json'],
       'gpu_acceptance':h.get('gpu_acceptance'),'resume':resume}
    m=execute(ROOT,run,config,p,files,'scripts/direct_hand_train.py',[p['output_folder']],caches,
              progress_callback=native_checkpoint_callback(config,run,binding,deadline))
    print(json.dumps({k:m.get(k) for k in ('BO3_cursor','mode_counts','optimizer_steps','complete','accepted')}),flush=True)


def ticket(mode):
    began=time.monotonic()
    with exclusive(LOCK):
        s,h=load(); eng=mode=='gpu-fixture'
        if h['status'] not in (('gpu_fixture_ready','gpu_fixture_failed') if eng else ('gpu_accepted','train_partial')):
            raise ValueError('Registered job mode is not admitted')
        for entry in h['runtime']:
            verify(entry)
        limit=1800 if eng else 28800
        policy=read_json(AUTONOMY/'policy.json'); budget=policy['budget'];used=s['budget_used']
        if used['gpu_job_wall_hours']+limit/3600>budget['gpu_job_wall_hours_max']-budget['gpu_job_wall_hours_reserved_final']:
            extra=math.ceil(used['gpu_job_wall_hours']+limit/3600+budget['gpu_job_wall_hours_reserved_final'])
            prior=budget['gpu_job_wall_hours_max'];budget['gpu_job_wall_hours_max']=extra
            receipt=STUDY/f'BOUNDED_GPU_EXTENSION_{len(h["runs"]):02}.json'
            atomic_json(receipt,{'at':utcnow(),'before':prior,'after':extra,'authority':h['authority'],
                                 'BO3_cursor':h['training_cursor'],'remaining_source_BO3':3072-h['training_cursor'],'ticket_seconds':limit})
            atomic_json(AUTONOMY/'policy.json',policy)
        if used['executed_research_experiments']+1+policy['stopping']['new_raw_research_runs_reserved_final']>budget['executed_research_experiments_max']:
            raise ValueError('Research job count cannot fit the stage envelope')
        local_growth=1 if eng else 6
        if shutil.disk_usage(ROOT).free/GIB<budget['disk_free_gib_min']+local_growth:
            raise ValueError('No protected local archive capacity')
        need=used['new_workspace_artifacts_gib']+1.3*local_growth
        if need>budget['new_workspace_artifacts_gib_max']:
            old=budget['new_workspace_artifacts_gib_max']; cap=math.ceil(need/8)*8
            budget['new_workspace_artifacts_gib_max']=cap
            receipt=STUDY/f'LOCAL_FORWARD_CAPACITY_{len(h["runs"]):02}.json'
            atomic_json(receipt,{'at':utcnow(),'previous_GiB':old,'new_GiB':cap,'forecast_forward_GiB':local_growth,
                                 'free_bytes_checked':shutil.disk_usage(ROOT).free,'authority':h['authority']})
            atomic_json(AUTONOMY/'policy.json',policy)
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh1-'+mode+'_'+uuid4().hex[:6]
        d=ROOT/'runs'/rid;d.mkdir()
        identity={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'gpu',
            'job_kind':'DH1_'+mode,'limit_seconds':limit}
        resume=h.get('latest_complete_checkpoint') if not eng else None
        if resume:verify(resume)
        atomic_json(d/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'mode':mode,'protocol':h['protocol'],
            'resume':resume,'previous_run':h.get('training_latest_run'),'scientific_cursor_before':h['training_cursor']})
        with JOB_LOCK.open('x',encoding='utf-8') as f:json.dump(identity,f)
        record={'run_id':rid,'mode':mode,'origin':resume};h['runs'].append(record)
        s.update(active_job=identity,active_run_id=rid);used['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
        publish(s,h,'gpu_fixture_active' if eng else 'train_active','Read real owned GPU checkpoint and cursor evidence')
        print(json.dumps(identity),flush=True)
        guard=KillOnCloseJob();child=None;failure=None
        try:
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PTCG_PB2_DEADLINE':str(time.time()+limit-15)}
            with (d/'stdout.log').open('xb') as stdout,(d/'stderr.log').open('xb') as stderr:
                child=subprocess.Popen([sys.executable,'-X','utf8','-B',__file__,'stage',rid],cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                try:guard.assign(child.pid)
                except BaseException:child.terminate();child.wait(timeout=20);raise
                atomic_json(d/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
                if child.wait(timeout=max(1,limit-(time.monotonic()-began))):raise RuntimeError(f'Staging worker exit {child.returncode}')
            accept_result(h,record,d,eng)
        except Exception as exc:
            failure=str(exc)
        finally:
            guard.close()
            if child is not None and child.poll() is None:child.wait(timeout=20)
            elapsed=time.monotonic()-began
            marker=d/'remote-terminal.json'
            authenticated_terminal=marker.is_file()
            before_launch=not (d/'remote-job.json').exists() and not (d/'PREUPLOAD_CAPACITY_ADMISSION.json').exists()
            needs_recovery=bool(failure and not before_launch and (not authenticated_terminal or not eng))
            evidence=read_json(d/'progress.json') if (d/'progress.json').is_file() else {}
            p=evidence.get('metrics') or evidence.get('progress') or {}
            wait=float(p.get('verified_shared_wait_seconds_this_raw',0));wait=wait if 0<=wait<=elapsed else 0.
            a=d/'attempts.json';atomic_json(a,[{'attempt':1,'status':'failed' if failure else 'complete','error':failure,
                'counted_execution_seconds':elapsed-wait,'raw_wall_seconds':elapsed,'verified_shared_wait_seconds':wait,
                'needs_terminal_reconciliation':needs_recovery}]);record['attempt']=ref(a)
            used['gpu_job_wall_hours']+=(elapsed-wait)/3600
            booked=h.get('output_bytes_booked',0)
            total=sum(f.stat().st_size for base in (SCIENTIFIC_DIR,ENGINEERING_DIR) if base.exists() for f in base.rglob('*') if f.is_file())
            used['new_workspace_artifacts_gib']+=(sum(f.stat().st_size for f in d.rglob('*') if f.is_file())+total-booked)/GIB
            h['output_bytes_booked']=total
            if read_json(JOB_LOCK)!=identity:raise ValueError('The single job lock changed')
            if needs_recovery:
                publish(s,h,'terminal_reconciliation_required','Inspect the registered remote invocation before any retry')
            else:
                s.update(active_job=None,active_run_id=None,last_run_id=rid)
                if eng:
                    status='gpu_fixture_failed' if failure else 'gpu_accepted'
                elif failure:
                    status='train_partial' if h.get('latest_complete_checkpoint') else 'gpu_accepted'
                else:
                    status='train_complete' if h.get('endpoint') else 'train_partial'
                publish(s,h,status,'Read the verified real GPU result and latest recovery source')
                JOB_LOCK.unlink()
        if failure:raise RuntimeError(failure)
        print(json.dumps(record),flush=True)
        return status


def reconcile():
    """Recover an original terminated ticket without starting a second service."""
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json');phase=state['forward_phases']['DH1']
        if phase['status'] not in ('terminal_reconciliation_required','gpu_fixture_active','train_active'):
            raise ValueError('No DH1 ticket requires reconciliation')
        who=read_json(JOB_LOCK)
        if who!=state['active_job'] or who['job_kind'] not in ('DH1_gpu-fixture','DH1_train'):
            raise ValueError('The active job lock does not identify a DH1 service')
        if psutil.pid_exists(who['pid']) and psutil.Process(who['pid']).create_time()==who['created']:
            raise ValueError('Original finite controller still owns the job')
        run=ROOT/'runs'/who['run_id'];record=phase['runs'][-1]
        child=run/'PROCESS.json'
        if child.is_file():
            original_child=read_json(child)
            if (psutil.pid_exists(original_child['pid'])
                    and psutil.Process(original_child['pid']).create_time()==original_child['created']):
                raise ValueError('Original local handler is still attached')
        p=read_json(run/'SOURCE_INPUTS.json')['parameters'];engineering=p['engineering_only']
        if record['run_id']!=run.name or p['job']!=ACTIVE+'/jobs/'+run.name:
            raise ValueError('Recovery cannot borrow a different run ticket')
        status_path=run/'remote-terminal.json';handle_path=run/'remote-job.json'
        namespace=run/f'terminal-support-{uuid4().hex[:6]}';namespace.mkdir()
        config={**read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),'PF1_live_control_retry':True}
        p={**p,'deadline_unix':time.time()+900}
        deadline=p['deadline_unix']

        def rpc(code,timeout=45,retry_safe=False):
            return bounded_rpc(config,code,namespace,deadline,timeout,retry_safe)

        unit='ptcg-hybrid-prepare-cpu-'+run.name.rsplit('_',1)[-1]+'.service'
        observed=rpc(render(r'''import json,os,pathlib,subprocess,time
job=pathlib.Path(JOB);root=job.parent.parent
assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
if job.exists(): assert job.resolve()==job and job.stat().st_uid==1005
keys=['Id','InvocationID','ExecMainStartTimestampMonotonic','ExecMainExitTimestampMonotonic','LoadState','ActiveState','SubState']
value=subprocess.run(['systemctl','--user','show',UNIT,*[f'--property={k}' for k in keys]],text=True,capture_output=True,timeout=10)
props=dict(x.split('=',1) for x in value.stdout.splitlines() if '=' in x)
if props.get('InvocationID'):
 p=json.loads((job/'parameters.json').read_text())
 assert p['job']==str(job) and p['case']==CASE and p['protocol']==PROTOCOL
print(json.dumps({'properties':props,'server_wall':time.time(),'server_mono':time.monotonic()}))
''',JOB=p['job'],UNIT=unit,CASE=p['case'],PROTOCOL=p['protocol']))
        props=observed['properties'];inactive=props.get('LoadState')=='not-found'
        verified=None
        if not inactive:
            handle={'unit':unit,'invocation_id':props['InvocationID'],'start_monotonic':props['ExecMainStartTimestampMonotonic']}
            if handle_path.exists() and read_json(handle_path)!=handle:raise ValueError('Remote invocation identity changed')
            if not handle_path.exists():atomic_json(handle_path,handle)
            terminal=read_json(status_path) if status_path.exists() else inspect_existing_job(config,namespace,p,handle)
            if not terminal['terminal']:
                raise RuntimeError('Original owned service still has live processes')
            native=terminal.get('metrics') or terminal.get('progress') or {}
            callback=native_checkpoint_callback(config,run,p['checkpoint_binding'],deadline)
            if terminal['properties']['Result']=='success' and terminal.get('metrics'):
                if not (run/'metrics.json').exists():
                    collect(ROOT,run,config,p,handle,[p['output_folder']],callback,audit=namespace)
                accept_result(phase,record,run,engineering)
                verified='official_metrics'
            else:
                if not status_path.exists():atomic_json(status_path,terminal)
                if native.get('checkpoint_bundle') and not engineering:
                    callback(terminal,p['job'],handle,rpc)
                    expected=len(native.get('rollout_objects',[]))
                    while expected and time.time()+150<deadline:
                        delivered=read_json(run/'ROLLOUT_ARCHIVE_PROGRESS.json')['verified_BO3']
                        if delivered==expected:break
                        callback(terminal,p['job'],handle,rpc)
                    descriptor=checkpoint_origin(phase,run,native['checkpoint_bundle'])
                    verified={'original_recovery':phase['latest_complete_checkpoint'],'cursor':descriptor['cursor'],
                              'optimizer_steps':descriptor['optimizer_steps']}
        elif handle_path.exists():
            raise ValueError('Cannot clear a previously registered service without its terminal identity')
        elapsed=time.monotonic()-began
        exit_mark=float(props.get('ExecMainExitTimestampMonotonic') or 0)/1e6
        exit_wall=observed['server_wall']-(observed['server_mono']-exit_mark) if exit_mark else 0.
        original_attempt=run/'attempts.json'
        if original_attempt.is_file():
            original=read_json(original_attempt)[-1]
            extra=max(0.,exit_wall-original_attempt.stat().st_mtime)
        else:
            start_wall=datetime.fromisoformat(read_json(run/'REGISTRATION.json')['at']).timestamp()
            extra=min(who['limit_seconds'],max(0.,(exit_wall or observed['server_wall'])-start_wall))
            original={'attempt':1,'status':'controller_lost','original_exit_code':None,
                'counted_execution_seconds':extra,'raw_wall_seconds':extra,'verified_shared_wait_seconds':0,
                'accounting_basis':'Owned invocation exit or conservative finite cap where unavailable'}
            atomic_json(original_attempt,[original]);record['attempt']=ref(original_attempt)
        state['budget_used']['gpu_job_wall_hours']+=extra/3600
        state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
        receipt=namespace/'RECONCILIATION.json'
        atomic_json(receipt,{'at':utcnow(),'job':who,'original_failed_attempt':record['attempt'],'original_cost':original,
                            'observed_owned_terminal':observed,'adopted':verified,'additional_GPU_seconds':extra,
                            'support_CPU_seconds':elapsed,'launched_service':False})
        record['terminal_support']=ref(receipt)
        state['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in namespace.rglob('*') if f.is_file())/GIB
        if engineering:next_status='gpu_accepted' if verified=='official_metrics' else 'gpu_fixture_failed'
        elif phase.get('endpoint'):next_status='train_complete'
        else:next_status='train_partial' if phase.get('latest_complete_checkpoint') else 'gpu_accepted'
        state.update(active_job=None,active_run_id=None,last_run_id=run.name)
        publish(state,phase,next_status,'Resume only the verified original scientific checkpoint if one exists')
        JOB_LOCK.unlink()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('prepare','gpu-fixture','bind-checkpoint-order','train','stage','train-all','pipeline','reconcile','refresh-storage'))
    parser.add_argument('run_id',nargs='?')
    args=parser.parse_args()
    if args.mode=='prepare':prepare()
    elif args.mode=='refresh-storage':refresh_storage()
    elif args.mode=='bind-checkpoint-order':bind_bookkeeping_fix()
    elif args.mode=='reconcile':reconcile()
    elif args.mode=='stage':stage(ROOT/'runs'/args.run_id)
    elif args.mode in ('train-all','pipeline'):
        while load()[1]['status'] in ('gpu_accepted','train_partial'):
            if ticket('train')=='train_complete':break
        if args.mode=='pipeline':
            from scripts.direct_hand_formal import evaluate,finish
            if load()[1]['status'] in ('train_complete','development_partial'):
                evaluate('development')
            while load()[1]['status'] in ('formal_ready','formal_partial'):
                evaluate('formal')
            if load()[1]['status']=='formal_raw_complete':finish()
    else:ticket(args.mode)
