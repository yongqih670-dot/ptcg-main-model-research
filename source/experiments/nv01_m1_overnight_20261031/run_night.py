"""NV01 night driver: prep, freeze, paired-seed science loop, delivery audits.

Called only by the current controller chat. No scheduler, no remote action,
no mainline state mutation. One training job at a time; independent CPU
evaluation pool overlaps it.
"""
import json,subprocess,sys,threading,time
from collections import deque
from datetime import datetime
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,atomic,sha,authority
import analyze_nv

VENV=str(ROOT/'.venv/Scripts/python.exe')
LM02=ROOT.parent/'local_modeling_20261029'/'LM02_fieldwise'
OPPONENTS=('lucario','alakazam','archaludon')


def log(event,**kw):
    entry={'at':time.time(),'clock':datetime.now().isoformat(timespec='seconds'),'event':event,**kw}
    with (ROOT/'control'/'driver.log').open('a',encoding='utf-8') as s:s.write(json.dumps(entry,ensure_ascii=False)+'\n')
    print(json.dumps(entry,ensure_ascii=False),flush=True)


def progress_file(**kw):
    try:current=read(ROOT/'control'/'night-progress.json')
    except Exception:current={}
    current.update({'at':time.time(),'clock':datetime.now().isoformat(timespec='seconds')},**kw)
    atomic(ROOT/'control'/'night-progress.json',current)


def job(config,seconds,label,threads,memory_gib,cpu_start):
    """Synchronously run one identity-bound job; returns (run, terminal, metrics)."""
    config_path=ROOT/'configs'/f'{label}.json';atomic(config_path,config)
    command=[VENV,'-B',str(ROOT/'run_local.py'),'--config',str(config_path),'--seconds',str(seconds),
        '--threads',str(threads),'--memory-gib',str(memory_gib),'--cpu-start',str(cpu_start)]
    completed=subprocess.run(command,cwd=str(ROOT),capture_output=True,text=True,encoding='utf-8',creationflags=0x08000000)
    printed=[l for l in completed.stdout.splitlines() if l.startswith('{"ticket"')]
    if not printed:raise RuntimeError(f'No ticket printed by run_local: {label}: {completed.stdout[-800:]} | {completed.stderr[-800:]}')
    run=Path(json.loads(printed[-1])['run'])
    (run/'controller-launch.stdout').write_text(completed.stdout,encoding='utf-8')
    (run/'controller-launch.stderr').write_text(completed.stderr,encoding='utf-8')
    if completed.returncode or not (run/'terminal.json').exists():raise RuntimeError(f'Launch failed: {run.name}: {completed.stderr[-800:]}')
    terminal=read(run/'terminal.json');metrics=read(run/'metrics.json') if (run/'metrics.json').exists() else {}
    log('job_done',label=label,run=run.name,reason=terminal['reason'],seconds=round(terminal['job_seconds'],1),
        new_unique=metrics.get('new_unique'),BO3=metrics.get('BO3'),stopped=metrics.get('stopped'))
    return run,terminal,metrics


# ---------------------------------------------------------------- prep

def prep():
    started=time.time();auth=authority()
    # 1) frozen-input hashes vs LM02 registered values
    manifest={p.relative_to(ROOT/'source').as_posix():sha(p) for p in (ROOT/'source').rglob('*') if p.is_file()}
    lm02_manifest=read(LM02/'control'/'source_manifest.json')
    # The four runtime modules intentionally differ tonight (scope identity,
    # measured-throughput resource profile, revised local safety gates); every
    # other file must remain byte-identical to the LM02 frozen source.
    nv_modified={'lm/control.py','lm/supervisor.py','lm/worker.py','lm/kernel_limits.py'}
    src_diff=[k for k in lm02_manifest if k not in nv_modified and manifest.get(k)!=lm02_manifest[k]]+[k for k in manifest if k not in lm02_manifest]
    if src_diff:raise RuntimeError('NV01 source diverges from LM02 frozen source beyond the accepted runtime diff: '+str(src_diff))
    atomic(ROOT/'reports'/'SOURCE_DIFF_ACCEPTANCE.json',
        {'unchanged_files_verified':len(lm02_manifest)-len(nv_modified),
         'intentionally_modified':{k:{'lm02_sha256':lm02_manifest[k],'nv01_sha256':manifest[k]} for k in sorted(nv_modified)},
         'scope':'runtime resource profile and identity only; features/model/verification/PPO arithmetic untouched'})
    parent_sha=sha(ROOT/'checkpoints'/'TR11_parent.pt')
    if parent_sha!=auth['parent_checkpoint_sha256']:raise RuntimeError('TR11 parent bytes changed')
    league_sha=sha(ROOT/'checkpoints'/'TR11_parent_league.json')
    opponents_sha=sha(ROOT/'configs'/'opponents.json')
    log('hash_verification_ok',files=len(manifest),parent=parent_sha[:16],league=league_sha[:16])
    # 2) correctness for both arms (fast fixture+engineering BO3 gates)
    for arm in ('B0','M1'):
        cfg=dict(mode='correctness',arm=arm,engineering_only=True,minibatch=256,parent_league_sha256=league_sha)
        run,terminal,metrics=job(cfg,600,f'prep-correctness-{arm}',threads=4,memory_gib=8,cpu_start=0)
        if terminal['reason']!='complete' or not metrics.get('passed'):raise RuntimeError(f'Correctness failed for {arm}: {run.name}')
    atomic(ROOT/'reports'/'CORRECTNESS_NV01.json',{'passed':True,'arms':['B0','M1'],'note':'rerun on NV01 modified runtime paths (threads/device/identity); feature and model code byte-identical to LM02'})
    return league_sha

def restore_proof():
    # LM02 pattern: restore mode requires a checkpoint with numeric fixture.
    # We first run a minimal engineering train to produce a checkpoint with a
    # numeric fixture, then run restore against it.
    league=read(ROOT/'authorization.json')['parent_league_sha256']
    cfg=dict(mode='train',arm='M1',engineering_only=True,minibatch=256,parent_league_sha256=league,
        target_new_unique=1024,replication_seed=990001)
    run,terminal,metrics=job(cfg,900,'prep-fixture-train',threads=8,memory_gib=12,cpu_start=0)
    if not metrics.get('latest_checkpoint'):raise RuntimeError('Fixture train produced no checkpoint')
    ref=metrics['latest_checkpoint']
    cfg2=dict(mode='restore',arm='M1',engineering_only=True,minibatch=256,parent_league_sha256=league,resume_checkpoint=ref)
    run2,terminal2,metrics2=job(cfg2,600,'prep-restore-proof',threads=8,memory_gib=12,cpu_start=0)
    if terminal2['reason']!='complete' or not metrics2.get('actual_CUDA_fresh_process_restore'):raise RuntimeError('CUDA restore proof failed')
    atomic(ROOT/'reports'/'CUDA_RESTORE.json',{'passed':True,'run':run2.name,'fixture_checkpoint':ref,
        'actual_CUDA_fresh_process_restore':True,'all_RNG_roundtrip':metrics2.get('all_RNG_roundtrip')})
    return ref


def eval_calib(procs,chunk=12,tag='cal'):
    league=read(ROOT/'authorization.json')['parent_league_sha256']
    ref=read(ROOT/'reports'/'CUDA_RESTORE.json')['fixture_checkpoint']
    ths=[];t0=time.time()
    for p in range(procs):
        assignments=[{'opponent':OPPONENTS[(i//4)%3],'seat':i%2,'seed':910000+p*1000+i,'sample_index':i} for i in range(chunk)]
        cfg=dict(mode='evaluate',arm='M1',engineering_only=True,minibatch=256,parent_league_sha256=league,
            resume_checkpoint=ref,assignments=assignments,replicate=0)
        th=threading.Thread(target=_cal_eval_worker,args=(cfg,f'{tag}-eval-{p}',3,16+p*3))
        ths.append(th);th.start();time.sleep(1.0)
    for th in ths:th.join()
    return {'wall_seconds':time.time()-t0,'jobs':dict(CAL_RESULTS)}

CAL_RESULTS={}
def _cal_eval_worker(cfg,label,threads,cpu_start):
    try:
        run,terminal,metrics=job(cfg,900,label,threads=threads,memory_gib=4,cpu_start=cpu_start)
        CAL_RESULTS[label]=[{'BO3':metrics.get('BO3'),'seconds':terminal['job_seconds']}]
    except Exception as exc:
        CAL_RESULTS[label]=[{'error':repr(exc)}]


def prep_measure():
    """Thread/concurrency calibration, production-coexistence measurement."""
    league=read(ROOT/'authorization.json')['parent_league_sha256']
    # Step 1: coexistence measurement — 12-thread training while 5x3-thread evals run.
    train_cfg=dict(mode='train',arm='B0',engineering_only=True,minibatch=256,parent_league_sha256=league,
        target_new_unique=4096,replication_seed=990002)
    box={}
    th=threading.Thread(target=lambda:box.update(t=_t(train_cfg,'cal-train-12t',12,0)))
    th.start();time.sleep(2)
    cal=eval_calib(5,chunk=12,tag='calA')
    th.join()
    rate12=box['t']['unique_per_s'];eval_rateA=cal
    # Step 2: solo 16-thread training rate
    train_cfg2=dict(train_cfg,replication_seed=990003)
    box2={}
    th2=threading.Thread(target=lambda:box2.update(t=_t(train_cfg2,'cal-train-16t',16,0)))
    th2.start();th2.join()
    rate16=box2['t']['unique_per_s']
    profile={'train_rate_12t_unique_per_s':rate12,'train_rate_16t_unique_per_s':rate16,
        'eval_calA':eval_rateA,
        'gpu_used_for_optimization_only':True}
    # choose training threads (>=15% faster wins; else keep 12 to leave eval headroom)
    profile['train_threads']=16 if rate16>=1.15*rate12 else 12
    profile['eval_threads']=3
    remaining=32-profile['train_threads']
    profile['eval_concurrency']=max(2,min(7,remaining//profile['eval_threads']))
    atomic(ROOT/'control'/'profile.json',profile)
    log('profile',**{k:v for k,v in profile.items() if not isinstance(v,dict)})
    return profile

def _t(cfg,label,threads,cpu_start):
    began=time.time()
    run,terminal,metrics=job(cfg,1200,label,threads=threads,memory_gib=16,cpu_start=cpu_start)
    secs=terminal['job_seconds'];u=metrics.get('new_unique',0)
    return {'run':run.name,'unique':u,'seconds':secs,'unique_per_s':u/max(secs,1e-9),
        'sample_only_seconds':metrics.get('seconds'),'rate_note':'includes PPO optimization phases'}


# ---------------------------------------------------------------- freeze

def freeze():
    profile=read(ROOT/'control'/'profile.json');auth=read(ROOT/'authorization.json')
    rate=profile['train_rate_12t_unique_per_s'] if profile['train_threads']==12 else profile['train_rate_16t_unique_per_s']
    evals=profile['eval_calA']['jobs'];chunks=[v[0] for v in evals.values() if isinstance(v,list) and v and 'BO3' in v[0]]
    bo3=sum(c['BO3'] for c in chunks);secs=sum(c['seconds'] for c in chunks)
    per_bo3=secs/max(bo3,1)
    conc_throughput=bo3/secs*profile['eval_concurrency']*(3/profile['eval_threads'] if profile['eval_threads']!=3 else 1)
    margin=1.2
    now=time.time()
    formal_deadline=auth['formal_sample_completion_deadline_unix']
    eval_seconds_total=3600*per_bo3*margin
    def predicted(N):
        train_total=12*N/rate*margin
        eval_during=evals_capacity(conc_throughput,train_total)
        tail=max(0.,eval_seconds_total-eval_during)/conc_throughput
        return now+train_total+tail,train_total,tail
    p_time,p_train,p_tail=predicted(32768)
    f_time,f_train,f_tail=predicted(16384)
    if p_time<=formal_deadline:scale,scale_time='preferred_32768',p_time
    elif f_time<=formal_deadline:scale,scale_time='fallback_16384',f_time
    else:scale,scale_time='reduced_plan_required',min(p_time,f_time)
    protocol={'scope_id':'NV01-m1-overnight-20261031','frozen_at':datetime.now().isoformat(timespec='seconds'),
        'question':'Is fieldwise attachment-consequence modeling (M1) worth integrating into the next main training comparison, versus B0 residual-disabled baseline?',
        'arms':{'B0':'TR11 parent + same interface/parameter count, residual head disabled (never applied in forward)',
                'M1':'TR11 parent + verified fieldwise attachment-consequence features (lm02-fieldwise-attach-v1) + trainable zero-init residual head'},
        'confound_limitation':'This test evaluates the M1 implementation as a whole; it cannot separate feature-semantics contribution from added-trainable-branch contribution.',
        'seeds':[2026103101,2026103102,2026103103,2026103104,2026103105,2026103106],
        'seed_order_rule':'paired seed blocks; within odd seed_index train B0 first, even seed_index M1 first',
        'N_per_model':32768 if scale=='preferred_32768' else 16384,
        'scale_decision':{'chosen':scale,'predicted_completion':scale_time,'rule':'measured-throughput with >=20% margin must complete all formal samples before 07:15 local; measured rates '+json.dumps({k:v for k,v in profile.items() if not isinstance(v,dict)},ensure_ascii=False),
            'preferred_predicted':p_time,'fallback_predicted':f_time,'margin':margin,
            'eval_conc_throughput_BO3_per_s':conc_throughput,'train_rate_unique_per_s':rate,'train_threads':profile['train_threads'],
            'eval_threads':profile['eval_threads'],'eval_concurrency':profile['eval_concurrency']},
        'effective_decision_counting':'unique_PPO_trained_decisions: real unique first-epoch successfully optimized coverage, from ppo_accounting.update_decisions; complete-BO3/minibatch overruns recorded honestly from updates.json',
        'PPO':{'gamma':1.0,'lambda':1.0,'actor_lr':1e-05,'value_lr':0.0001,'clip':0.2,'epochs':2,'entropy':0.01,
               'value_coef':0.5,'max_grad_norm':0.5,'target_kl':0.02,'rollout':2048,'minibatch':256},
        'head_init_seed':2026102901,'initial_policy_parity':'residual final layer zero-initialized; B0/M1 identical initial policy outputs',
        'parent':{'checkpoint_sha256':auth['parent_checkpoint_sha256'],'league_sha256':auth['parent_league_sha256'],
                  'unique_decisions':49173,'version':8},
        'training_opponent':'fixed public rule agent id=ppo (dipam_unown_gradiant_ppo), weights fixed_diverse=1.0, opponent seeds 230101+series_id, seats alternate series_id%2',
        'evaluation':{'per_model_BO3':300,'allocation':{'lucario':100,'alakazam':100,'archaludon':100},'seats_per_opponent':{'0':50,'1':50},
            'seed_formula':'2026110000 + seed_index*100000 + opponent_index*1000 + sample_index',
            'evaluation_order':'seed block, arm, opponent, chunk; seats alternate sample_index%2',
            'native_seed_exposed':False,'paired_game_claim':False,
            'frozen_opponent_weights':'all 0.25 in configs/opponents.json (sha at control/OPPONENTS_SHA256.txt)',
            'only_training_endpoints':'no intermediate checkpoint selection',
            'all_failed_BO3_retained':True,'program_exceptions':'recorded as reliability issues, never replaced'},
        'lm02_results_background_only':{'path':'experiments/local_modeling_20261029/LM02_fieldwise/reports/REPORT.md','note':'LM02 inconclusive (+0.0365 [-0.0104,+0.0833] round2); not merged into NV01 statistics'},
        'analysis':{'primary':'equal-weight six-seed mean M1-B0 BO3 score difference',
            'also_reported':['per-seed diffs','per-opponent diffs','per-seat diffs','stratified bootstrap CI (seed/opponent/seat strata, complete BO3 unit, 20000 resamples, seed 20261031)','t-interval on six seed diffs (df=5)'],
            'decision_rules_frozen':{
                'positive_confirmed_recommend_integration':'both CI lower bounds > 0 AND >=5/6 seeds positive AND reliability checks pass; recommend integration into next main training comparison even if gain < 5 points',
                'regression_do_not_integrate':'both interval upper bounds < 0',
                'not_established_do_not_integrate_tomorrow':'intervals cross 0 OR seed direction clearly unstable (>=2 negative seeds with both CIs crossing 0)',
                'experiment_incomplete_or_invalid_no_valid_conclusion':'samples incomplete or correctness problems affecting comparison'},
            'detection_target':'aiming to reliably detect >=2-3 percentage points; smaller effects may pass but one night cannot guarantee detecting arbitrary small gains'},
        'resource_profile':'local artificial quotas lifted for this night (user instruction); threads/concurrency from measured throughput; hardware protection (GPU temp 87C hard, disk 20GiB, own OOM, 1800s no-progress watchdog, user stop) retained',
        'deadlines':{'formal_samples_complete':auth['formal_sample_completion_deadline_unix'],'stop_new_jobs':auth['stop_new_unix'],'report':auth['report_deadline_unix']},
        'source_manifest_sha256':sha(ROOT/'control'/'source_manifest.json') if (ROOT/'control'/'source_manifest.json').exists() else None,
        'promotion':False,'kaggle_submission':False,'final_pool_access':False,'charge_mainline':False,
        'intermediate_checkpoint_evaluation':False}
    atomic(ROOT/'PROTOCOL.json',protocol)
    (ROOT/'control'/'OPPONENTS_SHA256.txt').write_text(sha(ROOT/'configs'/'opponents.json'),encoding='utf-8')
    atomic(ROOT/'reports'/'FREEZE_RECEIPT.json',{'protocol_sha256':sha(ROOT/'PROTOCOL.json'),'at':time.time(),
        'scale':scale,'N':protocol['N_per_model'],'predicted_completion':scale_time})
    log('frozen',scale=scale,N=protocol['N_per_model'],predicted=datetime.fromtimestamp(scale_time).isoformat(timespec='seconds'))
    return protocol

def evals_capacity(throughput,seconds):return throughput*seconds


# ---------------------------------------------------------------- science

def train_model(arm,seed_index,seed,protocol):
    N=protocol['N_per_model'];league=protocol['parent']['league_sha256']
    profile=read(ROOT/'control'/'profile.json')
    endpoint_path=ROOT/'control'/f'nv-s{seed_index}-{arm}-endpoint.json'
    if endpoint_path.exists():
        ref=read(endpoint_path)
        if sha(ROOT/ref['path'])==ref['sha256']:return ref
        raise RuntimeError('Frozen endpoint changed: '+str(endpoint_path))
    config=dict(mode='train',arm=arm,target_new_unique=N,minibatch=256,parent_league_sha256=league,
        replicate=seed_index,replication_seed=seed)
    prior=None
    for previous in sorted((ROOT/'runs').iterdir()):
        cp=previous/'config.json'
        if not cp.exists():continue
        cfg=read(cp)
        if cfg.get('mode')=='train' and cfg.get('arm')==arm and cfg.get('replicate')==seed_index and not cfg.get('engineering_only'):
            if not (previous/'terminal.json').exists():raise RuntimeError('Prior scientific training identity not terminal')
            m=read(previous/'metrics.json') if (previous/'metrics.json').exists() else {}
            if m.get('complete') and m.get('new_unique',0)>=N:
                ref=m['latest_checkpoint'];atomic(endpoint_path,ref);return ref
            prior=(previous,m)
    if time.time()>read(ROOT/'authorization.json')['stop_new_unix']:
        raise RuntimeError(f'No-new-work boundary passed before starting fresh model s{seed_index}/{arm}')
    for previous in sorted((ROOT/'runs').iterdir()):
        cp=previous/'config.json'
        if not cp.exists():continue
        cfg=read(cp)
        if cfg.get('mode')=='train' and cfg.get('arm')==arm and cfg.get('replicate')==seed_index and not cfg.get('engineering_only'):
            if not (previous/'terminal.json').exists():raise RuntimeError('Prior scientific training identity not terminal')
            m=read(previous/'metrics.json') if (previous/'metrics.json').exists() else {}
            if m.get('complete') and m.get('new_unique',0)>=N:
                ref=m['latest_checkpoint'];atomic(endpoint_path,ref);return ref
            prior=(previous,m)
    for segment in range(6):
        if prior:
            _,m=prior;config['resume_checkpoint']=m['latest_checkpoint'];prior=None
        run,terminal,metrics=job(config,3600,f's{seed_index}-{arm}-train-{segment}',
            threads=profile['train_threads'],memory_gib=16,cpu_start=0)
        if terminal['reason']=='complete' and metrics.get('complete') and metrics.get('new_unique',0)>=N:
            ref=metrics['latest_checkpoint'];atomic(endpoint_path,ref)
            log('endpoint',arm=arm,seed_index=seed_index,new_unique=metrics['new_unique'],updates=len(read(run/'updates.json')) if (run/'updates.json').exists() else None)
            return ref
        if metrics.get('stopped')!='soft_deadline_checkpoint_reserve':
            raise RuntimeError(f'Training health stop; no automatic restart: {run.name}: {metrics.get("stopped")}')
        ref=metrics.get('latest_checkpoint')
        if not ref:raise RuntimeError('Incomplete train lacks a full checkpoint')
        config['resume_checkpoint']=ref
    raise RuntimeError('Six bounded segments did not complete the fixed dose; retain evidence')


def eval_assignments(seed_index,arm):
    chunks=[]
    for opp_index,opponent in enumerate(OPPONENTS):
        for half in (0,1):
            assignments=[{'opponent':opponent,'seat':i%2,'seed':2026110000+seed_index*100000+opp_index*1000+half*50+i,
                'sample_index':half*50+i} for i in range(50)]
            chunks.append(assignments)
    return chunks


class EvalPool:
    def __init__(self,protocol):
        self.protocol=protocol;self.profile=read(ROOT/'control'/'profile.json')
        self.queue=deque();self.threads=[];self.lock=threading.Lock();self.failures=[]
    def enqueue(self,seed_index,arm,endpoint_ref):
        done=self._done_indices(seed_index,arm)
        for ci,assignments in enumerate(eval_assignments(seed_index,arm)):
            remaining=[a for a in assignments if (a['opponent'],a['sample_index']) not in done]
            if not remaining:continue
            self.queue.append({'seed_index':seed_index,'arm':arm,'endpoint':endpoint_ref,'assignments':remaining,'attempt':1,'chunk':ci})
    def _done_indices(self,seed_index,arm):
        done=set()
        for previous in sorted((ROOT/'runs').iterdir()):
            cp=previous/'config.json'
            if not cp.exists():continue
            try:cfg=read(cp)
            except Exception:continue
            if cfg.get('mode')!='evaluate' or cfg.get('replicate')!=seed_index or cfg.get('arm')!=arm or cfg.get('engineering_only'):continue
            if not (previous/'terminal.json').exists():raise RuntimeError('Evaluation predecessor not terminal')
            if (previous/'outcomes.json').exists():
                for row in read(previous/'outcomes.json'):
                    a=row['assignment'];done.add((a['opponent'],a['sample_index']))
        return done
    def pump(self):
        started=[]
        with self.lock:
            self.threads=[t for t in self.threads if t.is_alive()]
            while self.queue and len(self.threads)<self.profile['eval_concurrency']:
                item=self.queue.popleft()
                t=threading.Thread(target=self._run,args=(item,),daemon=True)
                self.threads.append(t);started.append(t)
        # Stagger launches: concurrent run_local invocations snapshot the runs/
        # directory and could otherwise admit two runs at once.
        for t in started:
            t.start();time.sleep(1.0)
    def _run(self,item):
        league=self.protocol['parent']['league_sha256']
        label=f"s{item['seed_index']}-{item['arm']}-eval-{item['chunk']}-a{item['attempt']}"
        cfg=dict(mode='evaluate',arm=item['arm'],minibatch=256,parent_league_sha256=league,
            resume_checkpoint=item['endpoint'],assignments=item['assignments'],replicate=item['seed_index'],
            chunk=item['chunk'],attempt=item['attempt'])
        try:
            run,terminal,metrics=job(cfg,1800,label,threads=self.profile['eval_threads'],memory_gib=4,
                cpu_start=16+(item['chunk']%5)*3)
            if terminal['reason']!='complete' or not metrics.get('complete') or metrics.get('BO3')!=len(item['assignments']):
                raise RuntimeError(f'Eval chunk incomplete: {run.name}: {terminal["reason"]} BO3={metrics.get("BO3")}/{len(item["assignments"])}')
        except Exception as exc:
            log('eval_chunk_failed',label=label,error=repr(exc),attempt=item['attempt'])
            with self.lock:
                if item['attempt']<2:
                    done=self._done_indices(item['seed_index'],item['arm'])
                    remaining=[a for a in item['assignments'] if (a['opponent'],a['sample_index']) not in done]
                    if remaining:self.queue.append({**item,'assignments':remaining,'attempt':item['attempt']+1})
                else:self.failures.append({'label':label,'error':repr(exc)})
    def wait(self):
        while True:
            self.pump()
            with self.lock:
                if not self.threads and not self.queue:return
            time.sleep(10)


def science(protocol):
    started=time.time()
    pool=EvalPool(protocol)
    for si,seed in enumerate(protocol['seeds'],1):
        order=('B0','M1') if si%2==1 else ('M1','B0')
        for arm in order:
            progress_file(stage='train',seed_index=si,arm=arm)
            endpoint=train_model(arm,si,seed,protocol)
            pool.enqueue(si,arm,endpoint)
            pool.pump()
        progress_file(stage='seed_done',seed_index=si)
    progress_file(stage='draining_evals')
    pool.wait()
    atomic(ROOT/'reports'/'SCIENCE_COMPLETE.json',{'complete':True,'seconds':time.time()-started,
        'eval_failures':pool.failures,'at':datetime.now().isoformat(timespec='seconds')})
    log('science_complete',eval_failures=len(pool.failures))


# ---------------------------------------------------------------- delivery

def deliver(protocol):
    # endpoint load + identity audit
    audit=[]
    for si,seed in enumerate(protocol['seeds'],1):
        for arm in ('B0','M1'):
            ref=read(ROOT/'control'/f'nv-s{si}-{arm}-endpoint.json')
            import torch
            path=ROOT/ref['path']
            ok_sha=sha(path)==ref['sha256']
            saved=torch.load(path,map_location='cpu',weights_only=False) if ok_sha else None
            audit.append({'seed_index':si,'arm':arm,'sha_ok':ok_sha,'arm_match':saved and saved['arm']==arm,
                'new_unique':saved and saved['new_unique'],'version':saved and saved['version'],
                'optimizer_states':saved and len(saved['optimizer']['state']),
                'pending_empty':(saved and len(saved['pending'])==0) or None})
    atomic(ROOT/'reports'/'ENDPOINT_AUDIT.json',audit)
    # training volume + overflow honesty
    volume=[]
    for run in sorted((ROOT/'runs').iterdir()):
        cp=run/'config.json'
        if not cp.exists():continue
        cfg=read(cp)
        if cfg.get('mode')!='train' or cfg.get('engineering_only') or not (run/'updates.json').exists():continue
        for row in read(run/'updates.json'):
            volume.append({'run':run.name,'arm':cfg['arm'],'seed_index':cfg['replicate'],'version':row['version'],
                'decisions_in_update':row['decisions'],'unique':row['unique_PPO_trained_decisions'],
                'bo3_overrun':row['decisions']>2048,'steps':len(row['steps'])})
    atomic(ROOT/'reports'/'TRAINING_VOLUME_AUDIT.json',{'updates':volume,
        'bo3_overrun_count':sum(1 for v in volume if v['bo3_overrun'])})
    # endpoint residual probes (M1 only; B0 residual disabled by construction)
    labels=[f'nv-s{si}-M1' for si in range(1,7)]
    subprocess.run([VENV,'-B',str(ROOT/'residual_probe.py'),'endpoints',*labels],cwd=str(ROOT),capture_output=True,text=True,encoding='utf-8')
    # final analysis (evaluates are keyed by seed index 1..6)
    import analyze_nv as A
    seed_indices=list(range(1,len(protocol['seeds'])+1))
    result,failures,usage=A.analyze(seed_indices)
    result['seed_values']={str(i+1):s for i,s in enumerate(protocol['seeds'])}
    atomic(ROOT/'reports'/'NV01_RESULTS.json',result)
    (ROOT/'reports'/'NV01_REPORT.md').write_text(A.md_report(result,failures,usage),encoding='utf-8')
    log('analysis_done',verdict=result['verdict'],mean_diff=result.get('mean_diff'))
    return result


def classify_failure_mode(result):
    """Frozen Q4 classification when the positive gate is not met."""
    if result['verdict']=='positive_confirmed_recommend_integration':return 'not_applicable'
    if not result['complete']:return 'sample_precision_or_correctness_problem'
    diffs=[v['diff'] for v in result['per_seed'].values()]
    negative=sum(1 for d in diffs if d<0)
    spread=max(diffs)-min(diffs)
    boot=result['bootstrap'];t=result['t_interval']
    both_cross=(boot['ci95'][0]<=0<=boot['ci95'][1]) and (t['ci95'][0]<=0<=t['ci95'][1])
    if abs(result['mean_diff'])<0.01 and both_cross and negative<2:mode='effect_near_zero'
    elif negative>=2 or spread>0.15:mode='seed_instability'
    else:mode='effect_below_detection_power_of_this_sample'
    return mode


def summary(protocol,result):
    usage=read(ROOT/'reports'/'resource_usage.json') if (ROOT/'reports'/'resource_usage.json').exists() else {}
    state=read(ROOT/'state.json')
    old_diag=read(ROOT/'reports'/'RESIDUAL_DIAGNOSTIC_old.json') if (ROOT/'reports'/'RESIDUAL_DIAGNOSTIC_old.json').exists() else []
    end_diag=read(ROOT/'reports'/'RESIDUAL_DIAGNOSTIC_endpoints.json') if (ROOT/'reports'/'RESIDUAL_DIAGNOSTIC_endpoints.json').exists() else []
    s={'scope':'NV01-m1-overnight-20261031','completed_at':datetime.now().isoformat(timespec='seconds'),
        'question_answers':{
            '1_integrate_next_main_training':result['verdict']=='positive_confirmed_recommend_integration',
            '2_mean_gain_ci_per_seed':{'mean_diff':result.get('mean_diff'),'bootstrap_ci':result.get('bootstrap',{}).get('ci95'),
                't_ci':result.get('t_interval',{}).get('ci95'),'per_seed':result.get('per_seed')},
            '3_features_changed_action_distribution':{'pre_training':old_diag,'endpoints':end_diag},
            '4_if_not_passed_primary_mode':classify_failure_mode(result),
            '5_protocol_complete':{'complete':result['complete'],'problems':result.get('problems'),
                'deviations_log':'reports/DEVIATIONS.md'}},
        'verdict':result['verdict'],'total_BO3':result.get('total_BO3'),
        'cost':{'gpu_job_seconds':state['usage']['gpu_job_seconds'],'cpu_job_seconds':state['usage']['cpu_job_seconds'],
            'wall_seconds':sum(r.get('job_seconds',0) for r in state['runs'])},
        'runs':[r['run_id'] for r in state['runs']],
        'recovery_entry':{'training_endpoints':'control/nv-s<1..6>-{B0,M1}-endpoint.json','protocol':'PROTOCOL.json',
            'state':'state.json','evidence':'reports/'},
        'limitations':['M1 implementation as a whole; feature semantics vs trainable-branch contribution not separated',
            'B0 is residual-disabled, not a same-capacity no-semantic control',
            'development panel reused from prior experiments; not untouched holdout',
            'native environment exposes no seed interface; no paired per-game reproduction claim']}
    atomic(ROOT/'reports'/'NV01_SUMMARY.json',s)
    log('summary_written')
    return s


def main():
    cmd=sys.argv[1] if len(sys.argv)>1 else 'all'
    if cmd in ('prep','all'):
        prep()
        restore_proof()
        profile=prep_measure()
        subprocess.run([VENV,'-B',str(ROOT/'residual_probe.py'),'old'],cwd=str(ROOT))
        log('prep_done',profile={k:v for k,v in profile.items() if not isinstance(v,dict)})
    if cmd=='measure':
        profile=prep_measure()
        subprocess.run([VENV,'-B',str(ROOT/'residual_probe.py'),'old'],cwd=str(ROOT))
        log('prep_done',profile={k:v for k,v in profile.items() if not isinstance(v,dict)})
    if cmd in ('freeze','all'):
        protocol=freeze()
    if cmd in ('science','all'):
        protocol=read(ROOT/'PROTOCOL.json')
        science(protocol)
    if cmd in ('deliver','all'):
        protocol=read(ROOT/'PROTOCOL.json')
        result=deliver(protocol)
        summary(protocol,result)
    log('main_done',cmd=cmd)


if __name__=='__main__':main()
