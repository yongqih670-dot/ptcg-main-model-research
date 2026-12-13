"""One explicitly authorized, six-hour server execution delegate."""
from pathlib import Path
import copy,fcntl,json,math,os,shutil,signal,subprocess,sys,time,uuid
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.hs2_offline_receipts import durable_json,lease_value,receive_server_point
from ptcg_lab.server_workspace import owned_root,observed_bytes
from scripts.hs2_prediction_sequence import state,save,ref,amend,ref_bytes
BASE=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116'
LEASE=None;WINDOW=None;STOP=False;LAST=None


class WindowClosing(RuntimeError):pass


def properties(unit):
    names=['InvocationID','ExecMainStartTimestampMonotonic','ActiveState','SubState','Result','ExecMainStatus','ExecMainCode','ExecMainExitTimestampMonotonic','ControlGroup','MainPID']
    args=['systemctl','--user','show',unit]
    for name in names:args+=['-p',name]
    result=subprocess.run(args,text=True,capture_output=True,check=True,timeout=15)
    return dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)


def status(value):durable_json(WINDOW/'STATUS.json',{'at':utcnow(),'offline_lease':LEASE,**value})


def stage(control,output,resume=None):
    manifest=read_json(WINDOW/'INPUT_MANIFEST.json');paths={v['path'] for v in manifest['files']}
    for file in BASE.rglob('*'):
        if file.is_file():paths.add(file.relative_to(ROOT).as_posix())
    for name in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json']:paths.add(name)
    for name in sorted(paths):
        source=ROOT/name
        if not source.exists():continue
        target=control/name;target.parent.mkdir(parents=True,exist_ok=True)
        if name.startswith(output.rstrip('/')+'/') or name.endswith('.jsonl'):shutil.copyfile(source,target)
        else:os.link(source,target)
    if resume:
        source=ROOT/resume['path'];assert sha256(source)==resume['sha256'];target=control/resume['path'];target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():os.link(source,target)


def collect(control,output):
    source=control/output;target=ROOT/output
    for path in source.rglob('*'):
        if not path.is_file():continue
        destination=target/path.relative_to(source);destination.parent.mkdir(parents=True,exist_ok=True)
        temporary=destination.with_name(destination.name+'.offline-return-'+uuid.uuid4().hex)
        shutil.copyfile(path,temporary)
        with temporary.open('rb') as stream:os.fsync(stream.fileno())
        os.replace(temporary,destination)


def run_script(folder,index,script,args,seconds,end):
    global LAST
    lease=lease_value(LEASE)
    if STOP or (WINDOW/'REQUEST_RETURN.json').exists():raise WindowClosing('Return requested; no new job admitted')
    if script=='scripts/hs2_post_prediction.py':
        from scripts import hs2_post_prediction as post
        post.run_script=run_script;post.main();return
    gpu=script=='scripts/hs2_model_job.py';assert gpu or script=='scripts/hs2_evaluation_job.py'
    operation=args[0];s,h=state();assert not s['active_run_id'] and not s['active_job']
    cfg=copy.deepcopy(h['model_job_configurations'][operation] if gpu else h['evaluation_job_configurations'][operation])
    remaining=lease['deadline_unix']-time.time()-240
    if remaining<(1500 if gpu else 2040 if operation=='search_profile' else 600):raise WindowClosing('Offline window cannot safely admit another bounded job')
    ticket=min(seconds,int(remaining));assert 60<=ticket<=(28800 if gpu else 1800 if operation=='search_profile' else 21600)
    role='training' if gpu else 'engineering' if operation=='search_profile' else 'evaluation';kind='gpu' if gpu else 'cpu';cap='GPU' if gpu else 'CPU'
    policy=read_json(ROOT/'research/autonomy/policy.json');assert len(h[role+'_run_ids'])<h['raw_limits'][role]
    assert h[cap+'_seconds_charged']+ticket<=h[cap+'_hours_max']*3600
    assert s['budget_used'][kind+'_job_wall_hours']+ticket/3600<=policy['budget'][kind+'_job_wall_hours_max']-(8 if gpu else 12)
    if role!='engineering':assert s['budget_used']['executed_research_experiments']<policy['budget']['executed_research_experiments_max']-6
    project=owned_root(lease['project_root'],lease['project_id']);profile=read_json(ROOT/h['prediction_storage_profile']['path']);used,_,_=observed_bytes(project,profile)
    growth=cfg.get('expected_growth_bytes',2*2**30);assert shutil.disk_usage(project).free-growth>=20*2**30
    if used+growth>profile['hard_max_bytes']:
        needed=math.ceil((used+growth*1.3)/(8*2**30))*8*2**30
        profile={**profile,'hard_max_bytes':needed,'warning_bytes':needed-8*2**30}
        path=BASE/'offline-storage-amendments'/('profile-'+uuid.uuid4().hex[:8]+'.json');atomic_json(path,profile)
        h['prediction_storage_profile']=ref(path);save(s)
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs2-offline-'+operation+'_'+uuid.uuid4().hex[:6]
    job=project/'jobs'/rid;job.mkdir(mode=0o700);control=job/'control';control.mkdir(mode=0o700);(ROOT/'runs'/rid).mkdir(parents=True)
    started=time.monotonic();started_wall=time.time();deadline=started_wall+ticket-15;reserve=600 if gpu else 180
    stage(control,cfg['output_folder'],cfg.get('resume'))
    p={**cfg,'job':str(job),'project_root':str(project),'project_id':lease['project_id'],'forward_phase':'HS2','CPU_cores':2,
        'deadline_unix':deadline,'work_deadline_unix':deadline-reserve,'job_seconds_max':ticket,'offline_lease':LEASE,
        'offline_control_sources':lease['offline_control_sources'],'hs1_storage_profile':profile,
        'protocol':h['protocol'],'data_index':h['complete_data_index'],'training_deck_prior':h['training_deck_prior'],'model_protocol':h['model_protocol']}
    if gpu:
        p.update(case='HS2_train_'+operation,variant=operation,gpu_uuid=h['GPU_uuid'],recovery_control=h['recovery_control'])
        worker='scripts/hs2_offline_prediction_worker.py'
    else:
        selection=read_json(ROOT/h['prediction_selection']['path']);p.update(case='HS2_'+operation,selection=h['prediction_selection'],models=selection['models'],test_protocol=h['test_protocol'],
            roster=h['data_roster'],packages=h['packages'],template=h.get('search_template'));worker='scripts/hs2_offline_cpu_worker.py'
    durable_json(job/'parameters.json',p)
    (job/'tmp/home').mkdir(parents=True,exist_ok=True)
    unit='ptcg-hybrid-prepare-cpu-'+rid.rsplit('_',1)[-1]+'.service';runtime=int(deadline-time.time())-30;assert 60<runtime<=ticket
    command=['systemd-run','--user','--quiet','--unit='+unit,'--slice='+lease['slice'],'--service-type=exec','--expand-environment=no','--remain-after-exit',
        '--working-directory='+str(control),'--property=RuntimeMaxSec='+str(runtime),'--property=TimeoutStopSec=45s','--property=KillMode=control-group',
        '--property=SendSIGKILL=yes','--property=MemoryMax='+str(8*2**30),'--property=MemorySwapMax=0','--property=TasksMax=128','--property=CPUQuota=200%',
        '--property=CPUWeight=20','--property=Nice=10','--property=UMask=0077','--property=StandardOutput=append:'+str(job/'stdout.log'),'--property=StandardError=append:'+str(job/'stderr.log'),
        '--setenv=CUDA_VISIBLE_DEVICES='+(h['GPU_uuid'] if gpu else ''),'--setenv=CUBLAS_WORKSPACE_CONFIG=:4096:8','--setenv=PYTHONDONTWRITEBYTECODE=1',
        '--setenv=PYTHONNOUSERSITE=1','--setenv=OMP_NUM_THREADS=1','--setenv=MKL_NUM_THREADS=1','--setenv=OPENBLAS_NUM_THREADS=1',
        '--setenv=HOME='+str(job/'tmp/home'),'--setenv=TMPDIR='+str(job/'tmp'),'--setenv=XDG_CACHE_HOME='+str(job/'tmp/cache'),str(project/'.venv/bin/python'),'-B',str(control/worker),str(job/'parameters.json')]
    h[role+'_run_ids'].append(rid)
    if role!='engineering':s['budget_used']['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
    s.update(active_run_id=rid,active_job={'run_id':rid,'execution_location':'server','unit':unit,'limit_seconds':ticket,'compute_kind':kind});save(s)
    atomic_json(ROOT/'runs'/rid/'config.json',{'at':utcnow(),'phase':'HS2','role':role,'operation':operation,'operation_config':cfg,'offline_lease':LEASE,'new_ticket_seconds':ticket,'deadline_unix':deadline})
    subprocess.run(command,capture_output=True,text=True,check=True,timeout=20);first=properties(unit);handle={'unit':unit,'invocation_id':first['InvocationID'],'start_monotonic':first['ExecMainStartTimestampMonotonic']}
    durable_json(job/'remote-job.json',handle);atomic_json(ROOT/'runs'/rid/'remote-job.json',handle);seen=set();returned=False;last_status=0.
    while True:
        props=properties(unit);assert props['InvocationID']==handle['invocation_id'] and props['ExecMainStartTimestampMonotonic']==handle['start_monotonic']
        terminal=props['ActiveState'] in ('inactive','failed') or props['ActiveState']=='active' and props['SubState']=='exited'
        progress=read_json(job/'progress.json') if (job/'progress.json').exists() else {}
        bundle=progress.get('checkpoint_bundle')
        if gpu and bundle and bundle['generation'] not in seen:
            receipt=receive_server_point(job,bundle,LEASE,handle);generation=bundle['generation'];seen.add(generation)
            mirror=ROOT/'runs'/rid/'prediction-recovery'/f'{generation:06}';mirror.mkdir(parents=True,exist_ok=True);full=mirror/'state.pt';os.link(job/'prediction-checkpoints'/f'{generation:06}.pt',full)
            local={'at':utcnow(),'checkpoint_bundle':bundle,'full_state':ref(full),'handle':handle,'local_archive_pending':True,'SERVER_DURABLE_receipt':str(job/'prediction-server-receipts'/f'{generation:06}.json')}
            atomic_json(ROOT/'runs'/rid/'prediction-recovery/latest.json',local)
            durable_json(WINDOW/'LATEST_SERVER_POINT.json',{'at':utcnow(),'run_id':rid,'receipt':receipt,'full_state_path':str(full),'local_archive_pending':True})
        if terminal or time.monotonic()-last_status>=15:
            status({'status':'running_job' if not terminal else 'collecting_terminal','active_run_id':rid,'handle':handle,'progress':progress,'local_archive_pending':True});last_status=time.monotonic()
        if (STOP or (WINDOW/'REQUEST_RETURN.json').exists() or time.time()>lease['deadline_unix']-180) and not returned and not terminal:
            subprocess.run(['systemctl','--user','kill','--signal=SIGINT','--kill-whom=main',unit],capture_output=True,text=True,check=True,timeout=10);returned=True
        if terminal:
            if props['ControlGroup']:
                group=Path('/sys/fs/cgroup')/props['ControlGroup'].lstrip('/');assert not group.exists() or not (group/'cgroup.procs').read_text().strip()
            break
        time.sleep(1)
    terminal_record={'at':utcnow(),'terminal':True,'properties':props,'progress':progress,'offline_lease':LEASE};atomic_json(ROOT/'runs'/rid/'remote-terminal.json',terminal_record)
    success=props['Result']=='success' and props['ExecMainStatus']=='0' and (job/'metrics.json').exists()
    if success:
        result=read_json(job/'metrics.json');collect(control,cfg['output_folder']);atomic_json(ROOT/'runs'/rid/'metrics.json',result)
    elapsed=time.monotonic()-started;wait=0.
    for path in (job/'HS2-wait-counters').glob('*.json'):
        value=read_json(path);assert value['invocation_id']==handle['invocation_id'];wait+=value['verified_shared_wait_seconds']
    assert 0<=wait<=elapsed;net=elapsed-wait
    atomic_json(ROOT/'runs'/rid/'attempts.json',[{'attempt':1,'seconds':elapsed,'verified_shared_wait_seconds':wait,'counted_execution_seconds':net,'exit_code':int(props['ExecMainStatus']),'result':'completed' if success else 'failed','offline_lease':LEASE}])
    s,h=state();assert s['active_run_id']==rid;s['budget_used'][kind+'_job_wall_hours']+=net/3600;h[cap+'_seconds_charged']+=net;h['last_'+role+'_run_id']=rid
    h.setdefault('offline_run_manifest',[]).append({'run_id':rid,'job':str(job),'role':role,'compute_kind':kind,'source_metrics':ref(ROOT/'runs'/rid/'metrics.json') if success else None,'local_archive_pending':True})
    s.update(active_run_id=None,active_job=None);save(s);LAST={'run_id':rid,'success':success};assert success,'Original offline job failed; retain latest state, all fees and original outcomes'


def main():
    global LEASE,WINDOW,STOP
    config=read_json(sys.argv[1]);LEASE=config['offline_lease'];lease=lease_value(LEASE);WINDOW=Path(LEASE['path']).parent
    for binding in lease['offline_control_sources']:assert sha256(ROOT/binding['path'])==binding['sha256']
    assert sha256(Path(lease['local_dispatch_release']['path']))==lease['local_dispatch_release']['sha256']
    assert os.environ['INVOCATION_ID'];lock=(WINDOW/'EXECUTOR.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    project=owned_root(lease['project_root'],lease['project_id']);global_lock=(project/'.HS2-controller-execution.lock').open('a');fcntl.flock(global_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    s,h=state();assert not s['active_run_id'] and not s['active_job'];h['finite_prediction_sequence']={'pid':os.getpid(),'execution_location':'server','unit':lease['controller_unit'],'invocation_id':os.environ['INVOCATION_ID'],'deadline_unix':lease['deadline_unix'],'offline_lease':LEASE};save(s)
    def stop(*_):
        global STOP
        STOP=True
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    folder=BASE/'offline-finite';folder.mkdir(exist_ok=True);end=lease['deadline_unix'];index=0
    profile=read_json(ROOT/h['real_GPU_difference_acceptance']['metrics']['path']);assert profile['accepted'];began=time.monotonic();outcome='completed_route'
    try:
        continue_route(folder,end,index,profile)
    except WindowClosing as exc:outcome='bounded_window_awaiting_return';atomic_json(folder/'WINDOW_BOUNDARY.json',{'at':utcnow(),'reason':str(exc),'last_job':LAST})
    except BaseException as exc:outcome='failed_needs_recovery';atomic_json(folder/'FAILED.json',{'at':utcnow(),'type':type(exc).__name__,'reason':str(exc)[:1500],'last_job':LAST})
    finally:
        s,h=state();h['offline_delegate_outcome']=outcome;h['offline_local_archive_pending']=True;h['offline_delegate_finished_at']=utcnow();save(s)
        status({'status':outcome,'active_run_id':s.get('active_run_id'),'server_state':str(ROOT/'research/autonomy/state.json'),'last_job':LAST,'local_archive_pending':True})
        durable_json(WINDOW/'RELEASED.json',{'at':utcnow(),'outcome':outcome,'server_state':str(ROOT/'research/autonomy/state.json'),'offline_lease':LEASE,'native_active_run_id':s.get('active_run_id'),'local_archive_pending':True})


# The frozen continuation/model-selection body is appended verbatim below.


def continue_route(folder,end,index,profile):
    for kind in ('large','small'):
        s,h=state()
        if kind in h.get('models',{}):continue
        for segment in range(8):
            s,h=state();assert not s['active_run_id'];protocol=read_json(ROOT/h['model_protocol']['path']);timing=profile['models'][kind];n=protocol['training_BO3'];v=protocol['validation_BO3'];steps=h.get('model_progress',{}).get(kind,{}).get('optimizer_steps',0)
            frames=read_json(ROOT/h['complete_data_index']['path'])['sources'];mean_frames=sum(x['summary']['training_frames'] for x in frames if x['status']=='aligned' and x['partition']=='train')/n;ratio=mean_frames/timing['actual_frames']
            cold_prepare=profile['models']['large']['prepare_seconds'] if kind=='large' else timing['prepare_seconds'];remaining=max(0,5*n-steps)*max(timing['train_BO3_seconds'])*ratio+max(0,n-steps)*cold_prepare*ratio+5*v*timing['evaluation_BO3_seconds']*ratio
            remaining=remaining*1.10+1200;ticket=min(28800,max(3600,math.ceil(remaining*1.3/300)*300));s,h=state();h['raw_limits']['training']=max(h['raw_limits']['training'],len(h['training_run_ids'])+1+(1 if kind=='large' else 0));save(s)
            amend(folder,'gpu',remaining,math.ceil(remaining/28800)+2,ticket,h['real_GPU_difference_acceptance']);s,h=state()
            cfg={'variant':kind,'gpu_uuid':h['GPU_uuid'],'ticket_seconds':ticket,'return_reserve_seconds':600,'output_folder':BASE.relative_to(ROOT).as_posix()+'/prediction/'+kind,'training_source_hashes':h['training_source_hashes'],'cache_binding':h['cache_binding'],'expected_growth_bytes':int(ref_bytes(h))}
            prior=h.get('model_progress',{}).get(kind)
            if prior:
                local=read_json(ROOT/'runs'/prior['run_id']/'prediction-recovery/latest.json');bundle=local['checkpoint_bundle'];full=local['full_state'];source=ROOT/full['path'];assert sha256(source)==full['sha256'];remote=h['GPU_uuid']
                cfg.update(previous_run=prior['run_id'],resume=full,HS2_resident_inputs=[{'kind':'latest_original_scientific_predictor_state','path':full['path'],'source':'/srv/storage4/project_user/ptcg-hybrid-v3/jobs/'+prior['run_id']+'/prediction-checkpoints/'+f"{bundle['generation']:06}.pt",'bytes':source.stat().st_size,'sha256':full['sha256']}])
            h['model_job_configurations'][kind]=cfg;h.update(status='prediction_training',active_stage='train_'+kind,next_action='Finish exactlyfiveepochs for both matched big-data models; validate/select before any test targets');s['current_phase']='HS2_PREDICTION_'+kind.upper();save(s)
            index+=1;run_script(folder,index,'scripts/hs2_model_job.py',[kind],ticket,end);s,h=state();rid=h['last_training_run_id'];metrics=read_json(ROOT/'runs'/rid/'metrics.json');assert metrics['variant']==kind and metrics['optimizer_steps']>steps and metrics['two_complete_recovery_points_preserved'];h.setdefault('model_progress',{})[kind]={'run_id':rid,'optimizer_steps':metrics['optimizer_steps'],'metrics':ref(ROOT/'runs'/rid/'metrics.json')}
            if metrics['complete']:
                assert metrics['epochs_completed']==5 and metrics['optimizer_steps']==5*n and metrics['distinct_successfully_optimized_training_BO3']==n
                assert min(metrics['distinct_hand_gradient_training_BO3'],metrics['distinct_value_gradient_training_BO3'])>=10000,'Actual per-head gradient source count below10000; keep heldout labels sealed and expand legal training data'
                out=ROOT/cfg['output_folder'];h['models'][kind]={'run_id':rid,'model':ref(out/'selected-model.pt'),'complete_selected_state':ref(out/'selected-complete-state.pt'),'metrics':ref(out/'metrics.json'),'selected_epoch':metrics['selected_epoch'],'composite':metrics['selected_validation_composite'],'training_class_prior':metrics['BO3_balanced_training_class_prior']};save(s);break
            save(s)
        else:raise RuntimeError('Fixed fiveepochs incomplete after eight bounded same-model segments; original positive state preserved')
    s,h=state();assert h['models']['small']['training_class_prior']==h['models']['large']['training_class_prior'];chosen=min(('small','large'),key=lambda k:(h['models'][k]['composite'],0 if k=='small' else 1));selection={'at':utcnow(),'selected_variant':chosen,'models':{k:h['models'][k]['model'] for k in ('small','large')},'historical_model':read_json(ROOT/h['model_protocol']['path'])['historical_reference_model'],'model_choice':'Validation composite only, smaller variant tie; no test targets opened','training_class_prior':h['models'][chosen]['training_class_prior'],'model_protocol':h['model_protocol']};selected_path=BASE/'MODEL_SELECTION_BEFORE_TEST.json';atomic_json(selected_path,selection);h['prediction_selection']=ref(selected_path);h.update(status='models_complete_awaiting_frozen_test',active_stage='both_fiveepoch_models_complete',next_action='Run original frozen800BO3 blind predictor test after validation selection; new search only if selected predictor passes unchanged quality and timing gates');save(s)
    atomic_json(folder/'MODELS_COMPLETE.json',{'at':utcnow(),'selection':h['prediction_selection'],'models':h['models'],'no_PPO_or_champion_or_submission':True})
    post=BASE/'POST_PREDICTION_PROGRAM_READY.json'
    if post.exists():
        binding=read_json(post)['program'];assert sha256(ROOT/binding['path'])==binding['sha256'];index+=1;run_script(folder,index,binding['path'],[],int(max(60,end-time.time()-120)),end)
    else:atomic_json(folder/'NEXT_STAGE_PENDING.json',{'at':utcnow(),'reason':'Frozen test driver not yet registered; preserve both completed models and do not open heldout targets implicitly'})

if __name__=='__main__':main()
