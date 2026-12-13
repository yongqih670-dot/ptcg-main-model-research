"""Finite official-BO3 LM02 train/evaluate/restore worker, checkpoint safe points."""
import argparse,copy,gzip,json,os,random,time
from pathlib import Path
import numpy as np
import torch
from .control import ROOT,PROJECT,SCOPE,read,sha,inside,atomic,authority
from .model import build
from ptcg_lab.rl_core import rng_state,restore_rng,gae,ppo_step,evaluate_decisions,UNUSED
from ptcg_lab.rl_sampling import CPUActorRNG
from ptcg_lab.rl_collector import collect_series
from ptcg_lab.public_agent import PublicRuleAgent
from ptcg_lab.ppo_accounting import update_decisions
from .exact_state import exact_state
from .recovery import recover_tail
from .retention import retire
from ptcg_lab.token_features import forced_selection


class Stop(RuntimeError):pass


def atomic_torch(path,value):
    path=inside(path);path.parent.mkdir(parents=True,exist_ok=True);temporary=path.with_suffix('.partial')
    with temporary.open('wb') as stream:torch.save(value,stream);stream.flush();os.fsync(stream.fileno())
    os.replace(temporary,path)
    return {'path':str(path.relative_to(ROOT)),'sha256':sha(path),'bytes':path.stat().st_size}


class Engine:
    def __init__(self,run):
        import subprocess,sys
        for name,digest in read(ROOT/'control/official_runtime.json')['files'].items():
            if sha(Path(name))!=digest:raise ValueError('Read-only official runtime changed')
        self.log=(run/'engine.log').open('a',encoding='utf-8')
        self.process=subprocess.Popen([str(PROJECT/'.venv/Scripts/python.exe'),'-B','-m','ptcg_lab.rl_engine_worker'],
            cwd=ROOT/'source',env=dict(os.environ,CUDA_VISIBLE_DEVICES=''),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,text=True,encoding='utf-8',creationflags=0x08000000)
        if self.read()!={'event':'ready'}:raise RuntimeError('Frozen official engine startup failed')
    def send(self,obj):self.process.stdin.write(json.dumps(obj)+'\n');self.process.stdin.flush()
    def read(self):
        line=self.process.stdout.readline()
        if not line:raise RuntimeError('Official engine exited; inspect engine.log')
        return json.loads(line)
    def close(self):
        import subprocess
        if self.process.poll() is None:
            self.send({'command':'close'})
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=5)
        self.log.close()


def run_worker(run):
    run=inside(run);config=read(run/'config.json');ticket=read(run/'ticket.json')
    if os.environ.get('NV01_RUN_ID')!=run.name or os.environ.get('NV01_JOB_TOKEN')!=ticket['job_token']:raise ValueError('Controlled NV01 identity missing')
    deadline=min(float(os.environ['NV01_DEADLINE']),ticket['deadline_unix']);began=time.monotonic();last_guard=0
    torch.set_num_threads(int(os.environ.get('NV01_THREADS','2')));torch.set_num_interop_threads(1);torch.backends.cuda.matmul.allow_tf32=False
    atomic(run/'import-origin.json',{'lm_source':str(Path(__file__).resolve()),'ptcg_source':__import__('ptcg_lab').__file__,
        'python':__import__('sys').executable,'torch':torch.__file__,'torch_version':torch.__version__})
    def guard():
        nonlocal last_guard
        now=time.monotonic()
        if now-last_guard<.5:return
        last_guard=now;authority()
        if (run/'stop-request.json').exists():raise Stop(read(run/'stop-request.json')['reason'])
        if time.time()>=deadline-25:raise Stop('soft_deadline_checkpoint_reserve')
    def progress(stage,**kw):
        atomic(run/'progress.json',dict(stage=stage,at=time.time(),elapsed_seconds=time.monotonic()-began,
            own_vram_allocated_bytes=torch.cuda.memory_allocated() if torch.cuda.is_initialized() else 0,
            own_vram_peak_bytes=torch.cuda.max_memory_allocated() if torch.cuda.is_initialized() else 0,**kw))
    if config['mode']=='protection_probe':
        import psutil,subprocess,sys
        extra={}
        if config.get('grandchild'):
            descendant=subprocess.Popen([sys.executable,'-B','-c','import time;time.sleep(120)'],creationflags=0x08000000)
            extra={'grandchild_pid':descendant.pid,'grandchild_created':psutil.Process(descendant.pid).create_time()}
        progress('protected_probe',cpu_affinity=psutil.Process().cpu_affinity(),**extra)
        time.sleep(config.get('seconds',2));atomic(run/'metrics.json',{'passed':True,'mode':'protection_probe'});return
    if config['mode']=='feature_audit':
        from .feature_audit import audit
        audit(run,guard);return
    parent_path=ROOT/'checkpoints/TR11_parent.pt'
    if sha(parent_path)!=read(ROOT/'authorization.json')['parent_checkpoint_sha256']:raise ValueError('Closed TR11 parent changed')
    parent=torch.load(parent_path,map_location='cpu',weights_only=False)
    if (parent['version'],parent['unique_PPO_trained_decisions'])!=(8,49173) or parent['archive_state']['live_expected']:
        raise ValueError('Unexpected parent or pending state')
    # Evaluate jobs never touch CUDA: only the CPU sampler acts. This avoids a
    # CUDA context per concurrent evaluation process and keeps GPU free for
    # the single training job's optimization phases.
    arm=config['arm'];device='cuda' if (torch.cuda.is_available() and config['mode']!='evaluate') else 'cpu';bundle=ROOT/'source/agents/frozen/ppo-zero-anchor'
    actor,features,optimizer=build(parent,bundle,arm,device)
    restore_rng(parent['rng']);stream=CPUActorRNG(parent['cpu_sampler_rng'])
    if config.get('replication_seed'):
        seed=config['replication_seed'];random.seed(seed);np.random.seed(seed);torch.manual_seed(seed);torch.cuda.manual_seed_all(seed)
        stream=CPUActorRNG(torch.Generator().manual_seed(seed).get_state())
    version=8;unique=0;series_id=parent['next_series_id'];updates=[];decisions=[];excluded=[];completed=[];generation=0;last_cp=time.monotonic();checkpoint_refs=[]
    input_ref=config.get('resume_checkpoint')
    if input_ref:
        cp=inside(input_ref['path'])
        if sha(cp)!=input_ref['sha256']:raise ValueError('Resume bytes changed')
        index=read(cp.parent/'checkpoints.json')
        if index['points'][-1]['sha256']!=input_ref['sha256']:raise ValueError('Positive updates require the latest full committed state')
        saved=torch.load(cp,map_location='cpu',weights_only=False)
        if saved['arm']!=arm or saved['schema']!='LM02-full-v1':raise ValueError('Resume arm/schema differs')
        if ticket['role']=='scientific' and (saved.get('experimental_role')!='scientific' or saved.get('replicate')!=config.get('replicate')):
            raise ValueError('Scientific resume cannot import calibration or another replicate')
        actor.load_state_dict(saved['model']);optimizer.load_state_dict(saved['optimizer']);restore_rng(saved['rng']);stream=CPUActorRNG(saved['sampler_rng'])
        version=saved['version'];unique=saved['new_unique'];series_id=saved['next_series_id'];updates=saved['updates'];decisions=saved['pending'];excluded=saved['excluded'];completed=saved['completed']
        tail=recover_tail(cp.parent,saved);decisions=tail['pending'];completed=tail['completed'];excluded=tail['excluded'];series_id=tail['next_series_id']
        restore_rng(tail['rng']);stream=CPUActorRNG(tail['sampler_rng'])
        atomic(run/'tail-recovery.json',{'complete_BO3_replayed':tail['replayed'],'pending_decisions':len(decisions),'next_series_id':series_id,'excluded':excluded})
    if config['mode']=='correctness':
        from .verification import verify
        verify(run,parent,actor,features,optimizer,guard);return
    if config['mode']=='restore':
        if not input_ref:raise ValueError('Actual restart needs a complete checkpoint')
        with torch.no_grad():outputs=evaluate_decisions(actor,saved['numeric_fixture'],features.b.STOP)
        for observed,expected,tol in zip(outputs,saved['numeric_outputs'],[1e-4,2e-4,1e-4]):
            torch.testing.assert_close(observed.cpu(),expected,atol=tol,rtol=0)
        exact_state({k:v.detach().cpu() for k,v in actor.state_dict().items()},dict(saved['model']))
        # Compare optimizer values, retaining the source's exact CPU tensors.
        now=optimizer.state_dict()
        for state in now['state'].values():
            for k,v in state.items():
                if torch.is_tensor(v):state[k]=v.cpu()
        exact_state(now,saved['optimizer'])
        def draws():return random.random(),np.random.rand(8),torch.rand(8),torch.rand(8,device='cuda').cpu()
        restore_rng(saved['rng']);a=draws();restore_rng(saved['rng']);b=draws();restore_rng(saved['rng'])
        if a[0]!=b[0] or not np.array_equal(a[1],b[1]) or any(not torch.equal(x,y) for x,y in zip(a[2:],b[2:])):raise ValueError('Restart RNG differs')
        atomic(run/'metrics.json',{'passed':True,'actual_CUDA_fresh_process_restore':True,'optimizer_states':len(now['state']),
            'pending_decisions':len(decisions),'new_unique':unique,'version':version,'all_RNG_roundtrip':True,'parent_decisions_not_recounted':True});return
    deck=list(map(int,(bundle/'deck.csv').read_text(encoding='utf-8-sig').split()))
    specs=read(ROOT/'configs/opponents.json');train_spec=next(s for s in specs if s['id']=='ppo')
    sampler=copy.deepcopy(actor).cpu().eval();sampler.requires_grad_(False)
    def save():
        nonlocal generation,last_cp,checkpoint_refs
        # Full snapshot is synchronous at a writer safe point. Native in-flight
        # series is excluded, never embedded as a partial training trajectory.
        sample=decisions[:48]
        if not sample and completed:
            last=read(ROOT/completed[-1]['summary_path'])
            with gzip.open(ROOT/last['trajectory_path'],'rb') as stream_:sample=torch.load(stream_,map_location='cpu',weights_only=False)['decisions'][:48]
        with torch.no_grad():out=evaluate_decisions(actor,sample,features.b.STOP) if sample else []
        state={'schema':'LM02-full-v1','feature_schema':'lm02-fieldwise-attach-v1','arm':arm,'model':actor.state_dict(),
            'optimizer':optimizer.state_dict(),'rng':rng_state(),'sampler_rng':stream.state(),'version':version,'new_unique':unique,
            'inherited_unique':49173,'next_series_id':series_id,'updates':updates,'pending':decisions,'excluded':excluded,'completed':completed,
            'parent_checkpoint_sha256':sha(parent_path),'inherited_consumed_decisions':parent['trained_decisions'],
            'experimental_role':ticket['role'],'replicate':config.get('replicate'),
            'league':{'fixed_opponent':train_spec,'parent_catalog_sha256':config['parent_league_sha256']},
            'numeric_fixture':sample,'numeric_outputs':[x.detach().cpu() for x in out],'source_manifest_sha256':ticket['source_manifest_sha256']}
        ref=atomic_torch(run/f'checkpoint-{generation:04d}.pt',state);generation+=1;checkpoint_refs.append(ref)
        atomic(run/'checkpoints.json',{'points':checkpoint_refs[-2:],'complete_local_SHA_commits':True});retire(run,checkpoint_refs);last_cp=time.monotonic()
        progress('checkpointed',new_unique=unique,version=version,pending=len(decisions),checkpoint=ref)
        return ref
    engine=Engine(run);new_series=0;sampled=0;last_fixture=None;inflight=None
    try:
        progress('initialized',new_unique=unique,version=version)
        if config['mode']!='evaluate':save()
        if config['mode']=='evaluate':
            outcomes=[]
            for assignment in config['assignments']:
                guard();seat=assignment['seat'];spec=next(s for s in specs if s['id']==assignment['opponent'])
                before_coverage=copy.copy(features.coverage)
                opponent=PublicRuleAgent(spec,1-seat,assignment['seed'])
                stream=CPUActorRNG(torch.Generator().manual_seed(assignment['seed']).get_state());public_trace=[]
                def choose_logged(*args,**kwargs):
                    action,decision=stream.choose(*args,**kwargs)
                    public_trace.append({'observation':copy.deepcopy(args[2]),'action':list(action)})
                    return action,decision
                trajectories,summary=collect_series(engine,sampler,features,deck,opponent,seat,series_id,str(version),control=guard,actor_chooser=choose_logged)
                summary['score']=1. if summary['rewards'][seat]>0 else 0. if summary['rewards'][seat]<0 else .5
                trace=run/f'public-{series_id:06d}.json.gz'
                with gzip.open(trace,'wt',encoding='utf-8',compresslevel=1) as dst:json.dump(public_trace,dst,separators=(',',':'))
                summary['public_trace_path']=str(trace.relative_to(ROOT));summary['public_trace_sha256']=sha(trace)
                summary['feature_coverage']=dict(features.coverage-before_coverage)
                summary['assignment']=assignment;outcomes.append(summary);series_id+=1
                atomic(run/'outcomes.json',outcomes);progress('evaluating',complete_BO3=len(outcomes),new_unique=unique)
            atomic(run/'metrics.json',{'complete':True,'arm':arm,'BO3':len(outcomes),'score':float(np.mean([s['score'] for s in outcomes])),'new_unique':unique});return
        while unique<config['target_new_unique']:
            target=min(2048,config['target_new_unique']-unique)
            while len(decisions)<target:
                guard();seat=series_id%2;opponent=PublicRuleAgent(train_spec,1-seat,230101+series_id)
                inflight=series_id;atomic(run/'inflight.json',{'series_id':series_id,'version':version})
                trajectories,summary=collect_series(engine,sampler,features,deck,opponent,seat,series_id,str(version),control=guard,
                    actor_chooser=stream.choose,progress=lambda counts:progress('collecting',new_unique=unique,version=version,**counts))
                batch=[d for t in trajectories for d in t['decisions']]
                trajectory=run/f'series-{series_id:06d}.pt.gz'
                with gzip.open(trajectory,'wb',compresslevel=1) as dst:torch.save({'decisions':batch,'summary':summary,'rng_after':rng_state(),'sampler_rng_after':stream.state()},dst)
                summary.update(trajectory_path=str(trajectory.relative_to(ROOT)),trajectory_sha256=sha(trajectory))
                summary_path=run/f'series-{series_id:06d}.json';atomic(summary_path,summary)
                completed.append({'series_id':series_id,'summary_path':str(summary_path.relative_to(ROOT)),'summary_sha256':sha(summary_path)})
                decisions.extend(batch);series_id+=1;new_series+=1;sampled+=len(batch);inflight=None;(run/'inflight.json').unlink()
                if time.monotonic()-last_cp>=300:save()
            save();guard()
            fixture=decisions[:48]
            with torch.no_grad():lp,val,_=evaluate_decisions(actor,fixture,features.b.STOP)
            if len(fixture)==48 and (max(abs(float(x)-d['old_logp']) for x,d in zip(lp,fixture))>1e-4 or max(abs(float(x)-d['old_value']) for x,d in zip(val,fixture))>2e-4):raise ValueError('CPU/GPU current policy parity failed')
            adv,ret=gae(decisions,1.,1.);adv=(adv-adv.mean())/(adv.std()+1e-8);logs=[];early=False
            progress('optimizing',new_unique=unique,version=version)
            # Partial optimizer work is never committed. On deadline/error the
            # latest pre-update full checkpoint is the only valid recovery.
            for epoch in range(2):
                indices=np.random.permutation(len(decisions));offset=0
                while offset<len(indices):
                    guard();chosen=indices[offset:offset+config['minibatch']]
                    m=ppo_step(actor,optimizer,[decisions[i] for i in chosen],adv[chosen],ret[chosen],features.b.STOP,
                        clip=.2,entropy_coef=.01,value_coef=.5,max_grad_norm=.5,target_kl=.02,normalize_advantages=False)
                    logs.append(dict(epoch=epoch,offset=offset,batch=len(chosen),**m))
                    if m['skipped_for_kl']:early=True;break
                    offset+=len(chosen)
                if early:break
            row={'version':version+1,'decisions':len(decisions),'steps':logs,'series_ids':list(dict.fromkeys(d['series_id'] for d in decisions))}
            row['unique_PPO_trained_decisions']=update_decisions(row);unique+=row['unique_PPO_trained_decisions'];updates.append(row);version+=1;decisions=[]
            sampler=copy.deepcopy(actor).cpu().eval();sampler.requires_grad_(False);save()
            atomic(run/'updates.json',updates)
            if len(updates)>=2 and all(x['unique_PPO_trained_decisions']==0 for x in updates[-2:]):raise Stop('two_zero_coverage_updates')
        atomic(run/'metrics.json',{'complete':True,'arm':arm,'new_unique':unique,'new_updates':len(updates),'sampled_decisions_this_process':sampled,
            'complete_BO3_this_process':new_series,'seconds':time.monotonic()-began,'coverage':dict(features.coverage),'opportunity_samples':features.opportunity[:1000],
            'latest_checkpoint':checkpoint_refs[-1]})
    except (Stop,RuntimeError) as exc:
        # Never publish partially updated tensors; compare last progress stage.
        stage=read(run/'progress.json').get('stage') if (run/'progress.json').exists() else ''
        if inflight is not None:excluded.append({'series_id':inflight,'reason':'unfinished_BO3'});series_id=max(series_id,inflight+1)
        if stage!='optimizing' and config['mode']!='evaluate':save()
        if stage=='optimizing' and checkpoint_refs:
            committed=torch.load(ROOT/checkpoint_refs[-1]['path'],map_location='cpu',weights_only=False)
            unique=committed['new_unique']
        atomic(run/'metrics.json',{'complete':False,'stopped':str(exc),'stage':stage,'arm':arm,'new_unique':unique,
            'complete_BO3_this_process':new_series,'sampled_decisions_this_process':sampled,'seconds':time.monotonic()-began,
            'coverage':dict(features.coverage),'opportunity_samples':features.opportunity[:1000],'latest_checkpoint':checkpoint_refs[-1] if checkpoint_refs else None})
        if not isinstance(exc,Stop):raise
    finally:engine.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);run_worker(Path(parser.parse_args().run))
