"""Forward-only PF1 worker for bound multi-GPU PPO and server-durable recovery."""
from pathlib import Path
import os,random,signal,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import numpy as np
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pf1_policy import fresh_head,optimizer_for,cpu_replica
from ptcg_lab.pf1_features import PredictionFeatures
from ptcg_lab.pf1_checkpoint import capture_rng,restore_rng
from ptcg_lab.fixed_cuda import FixedCUDA,gpu_plan
from ptcg_lab.parallel_ppo import ParallelPPO
from ptcg_lab.pf1_background import BackgroundPublications,contract,invocation,durable_json,SERVER_SCHEMA
from ptcg_lab.pf1_cpu_quota import PER_GPU_QUOTA, check_cpu_headroom, worker_cpu_receipt
from ptcg_lab.server_workspace import inside,owned_root
from ptcg_lab.tr17_sampling import CPUActorRNG
from ptcg_lab.tr17_collector import Engine,collect_series
from ptcg_lab.tr17_rl_core import gae,audit_recurrent_rollout
from ptcg_lab.tr17_policy_extensions import sequence_order,sequence_batch_size
from ptcg_lab.tensor_io import atomic_torch_save
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.public_agent import create_agent
from ptcg_lab.pf1_rollouts import store as store_rollout,recover_tail

def load(path):
    return torch.load(path,map_location='cpu',weights_only=False)

def run(p):
    project=owned_root(p['project_root'],p['project_id'])
    job=inside(project,p['job'])
    if ROOT != job/'control' or job.parent != project/'jobs' or sys.prefix != str(project/'.venv'):
        raise RuntimeError('Parallel worker is outside the registered capsule')
    identity=invocation(job)
    contract(ROOT,p)
    cards=gpu_plan(p)
    quota_enabled = p.get('parallel_cpu_profile') == PER_GPU_QUOTA
    if quota_enabled:
        durable_json(job/'cpu-quota.json', worker_cpu_receipt(p, identity))
        check_cpu_headroom(p)
    output=inside(ROOT, ROOT/p['output_folder'])
    output.mkdir(parents=True,exist_ok=True)
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32=False
    torch.use_deterministic_algorithms(True)
    os.environ['PTCG_JOB_DEADLINE_UNIX']=str(p['deadline_unix'])
    os.environ['PTCG_PF1_PARAMETERS']=str(job/'parameters.json')
    os.environ['PTCG_PROJECT_ROOT']=str(project)
    os.environ['PTCG_PROJECT_ID']=p['project_id']
    durable_json(job/'parallel-worker-identity.json',identity)
    for ref in [p['protocol'],p['feature_schema'],*p['source_hashes']]:assert sha256(ROOT/ref['path'])==ref['sha256']
    protocol=read_json(ROOT/p['protocol']['path']);schema=read_json(ROOT/p['feature_schema']['path']);arm=p['arm'];engineering=p['engineering_only'];assert arm in ('S3','S4') and p['target_effective_unique']==163840
    if not engineering:
        reference=p['GPU_difference_acceptance']
        proof_path=inside(ROOT, ROOT/reference['path'])
        if sha256(proof_path)!=reference['sha256']:
            raise ValueError('Original GPU difference receipt SHA differs')
        proof=read_json(proof_path)
        assert proof['accepted'] and set(proof['arms'])=={'S3','S4'}
        if p.get('matched_startup_amendment'):
            amendment=p['matched_startup_amendment'];assert sha256(ROOT/amendment['path'])==amendment['sha256']
            accepted=read_json(ROOT/amendment['path']);assert accepted['accepted'] and accepted['direct_user_confirmation'] and accepted['original_protocol']==p['protocol']
            repair=p['execution_repair'];assert sha256(ROOT/repair['path'])==repair['sha256'] and read_json(ROOT/repair['path'])['accepted']
    arena_ref=p['parallel_arena_library']
    library=inside(ROOT, ROOT/arena_ref['path'])
    if sha256(library)!=arena_ref['sha256']:
        raise ValueError('Fixed CUDA arena library SHA differs')
    source=p.get('resume') or p['initial_origin']
    source_path=inside(ROOT,ROOT/source['path'])
    if sha256(source_path)!=source['sha256']:
        raise ValueError('Resume origin SHA differs')
    old=load(source_path)
    if old['RNG']['cuda'] and (len(old['RNG']['cuda'])!=len(cards) or old['binding'].get('parallel_gpu_plan')!=cards):
        raise ValueError('CUDA RNG topology differs from the original parallel recovery point')
    if engineering and len(old['state']['pending'])<8192:
        raise ValueError('Engineering replay requires at least 8192 frozen, complete pending decisions')
    if engineering and old['state']['partial_PPO'] is not None:
        raise ValueError('Engineering replay must start before the frozen update')
    fixed=FixedCUDA(cards,library)
    torch.cuda.manual_seed_all(2026111805)
    models=[]
    for rank in range(len(cards)):
        with fixed.scope(rank):
            models.append(fresh_head(arm,schema['prediction_width']).to(f'cuda:{rank}'))
    model=models[0]
    with fixed.scope(0):
        opt=optimizer_for(model)
        model.load_state_dict(old['model'])
        opt.load_state_dict(old['optimizer'])
    restore_rng(old['RNG'])
    stream=CPUActorRNG(old['CPU_sampler_RNG'])
    fixed.verify(force=True,phase='after_model_adam_load')
    if old['RNG']['cuda']:
        assert semantic_digest(model.state_dict())==semantic_digest(old['model']) and semantic_digest(opt.state_dict())==semantic_digest(old['optimizer']) and semantic_digest(capture_rng())==semantic_digest(old['RNG'])
    else:torch.cuda.manual_seed_all(2026111805)
    state=old['state'];state.setdefault('committed_rng',capture_rng());state.setdefault('committed_cpu_sampler_rng',stream.state());state.setdefault('sampled_decisions',len(state['pending']));state.setdefault('minibatch_budget',256);state.setdefault('rollouts_manifest',[])
    tail,adopted=(None,[]) if engineering else recover_tail(ROOT,output,state,arm)
    if tail:
        if len(tail['RNG_after']['cuda']) != len(cards):
            raise ValueError('Complete BO3 tail CUDA topology differs')
        restore_rng(tail['RNG_after']);stream=CPUActorRNG(tail['CPU_sampler_RNG_after']);state['committed_rng']=capture_rng();state['committed_cpu_sampler_rng']=stream.state()
    if adopted:atomic_json(output/'WHOLE_BO3_TAIL_ADOPTED.json',{'source':source,'objects':adopted,'no_optimizer_steps_repeated':True,'no_completed_BO3_resampled':True})
    features=PredictionFeatures(ROOT,protocol,arm);sampler=cpu_replica(model);D_before=semantic_digest(features.parent.state_dict());predictor_before=semantic_digest(features.predictor.model.state_dict())
    panel=read_json(ROOT/protocol['training']['frozen_opponents']['path'])['opponents'];deck=list(map(int,(ROOT/protocol['D_bundle']/'deck.csv').read_text(encoding='utf-8-sig').split()))
    binding={'protocol':p['protocol'],'feature_schema':p['feature_schema'],'source_hashes':p['source_hashes'],'arm':arm,'engineering_only':engineering,'parallel_gpu_plan':cards,'server_recovery_mode':SERVER_SCHEMA}
    if p.get('matched_startup_amendment'):binding['matched_startup_amendment']=p['matched_startup_amendment']
    pub=BackgroundPublications(job,output,binding,model,opt,stream,p,identity);pub.publish(state,force=True);pub.await_ack();pub.publish(state,force=True);pub.await_ack()
    atomic_json(output/'EXACT_ORIGIN_RESTORED.json',{'at':utcnow(),'source':source,'arm':arm,'model_Adam_CPU_RNG_and_sampler_exact':True,'restored_GPU_RNG_exact':bool(old['RNG']['cuda']),'fresh_GPU_RNG_initialized_from_frozen_seed_if_empty':not bool(old['RNG']['cuda']),'effective_unique':state['effective_unique'],'cursor':state['cursor'],'partial_PPO':None if state['partial_PPO'] is None else {k:state['partial_PPO'][k] for k in ('epoch','offset')},'disposable_origin_adopted':False})
    stop=[False]
    def request(*_):stop[0]=True
    signal.signal(signal.SIGINT,request);signal.signal(signal.SIGTERM,request)
    last_cpu_check=time.monotonic()
    def health():
        nonlocal last_cpu_check
        pub.check();pub.publish(state);fixed.verify()
        if quota_enabled and time.monotonic()-last_cpu_check>=10:
            check_cpu_headroom(p)
            worker_cpu_receipt(p,identity)
            last_cpu_check=time.monotonic()
    model._checkpoint_safe_point=health
    engine_manifest=read_json(ROOT/p['engine_manifest_binding']['path']);assert sha256(ROOT/p['engine_manifest_binding']['path'])==p['engine_manifest_binding']['sha256']
    os.environ['PTCG_JOB_DEADLINE_UNIX']=str(p['deadline_unix']);os.environ['PTCG_PF1_PARAMETERS']=str(job/'parameters.json')
    os.environ['PTCG_ENGINE_MANIFEST_PATH']=str(ROOT/p['engine_manifest_binding']['path']);os.environ['PTCG_PROJECT_ROOT']=p['project_root'];os.environ['PTCG_PROJECT_ID']=p['project_id']
    engine=Engine(Path(p['project_root']),ROOT,job/'engine.stderr.log',p['engine_manifest_binding']['sha256'])
    collection_started=time.monotonic()
    collected=0
    sample_wall_seconds=0.
    audit_wall_seconds=0.
    step_wall_seconds=0.
    update_completed=False
    positive_shards=0
    learner=ParallelPPO(models,opt,fixed.scope)
    try:
        while True:
            startup=not engineering and bool(p.get('matched_startup_amendment')) and state['version']==0
            rollout_minimum=1 if startup else 8192
            if state['partial_PPO'] is None and len(state['pending'])<rollout_minimum:
                if stop[0] or time.time()>p['work_deadline_unix']-180:break
                health();sid=state['cursor'];features.series_id=sid
                league_rng=random.Random(2026111805+sid*1000003);spec=league_rng.choices(panel,weights=[x['weight'] for x in panel])[0]
                for name,digest in spec['files'].items():assert sha256(ROOT/spec['path']/name)==digest
                init_rng=capture_rng()
                try:opponent=create_agent(spec,None,1-sid%2,2026111805+sid*2+1)
                finally:restore_rng(init_rng)
                state['committed_rng']=capture_rng();state['committed_cpu_sampler_rng']=stream.state();pub.phase='sampling'
                features.keep_public_trace=True;features.public_trace=[]
                sampling_started=time.monotonic()
                try:trajectories,summary=collect_series(engine,sampler,features,deck,opponent,sid%2,sid,state['version'],control=health,actor_chooser=stream.choose)
                finally:pub.phase='boundary'
                sample_wall_seconds+=time.monotonic()-sampling_started
                for trajectory in trajectories:
                    for i,d in enumerate(trajectory['decisions']):d['PF1_unique_identity']=f'PF1-{arm}:{sid}:{trajectory["round"]}:{i}'
                    state['pending'].extend(trajectory['decisions'])
                item=store_rollout(job,output,arm,sid,state['model_revision'],state['version'],trajectories,capture_rng(),stream.state(),features.public_trace);pub.keep_rollout(item);state['rollouts_manifest'].append(item);atomic_json(output/'ROLLOUT_MANIFEST.json',{'objects':state['rollouts_manifest']})
                n=sum(len(t['decisions']) for t in trajectories);state['sampled_decisions']+=n;state['cursor']+=1;collected+=n
                summary.pop('sample_observations',None);summary['PF1_arm']=arm;summary['only_new_head_trainable']=True
                atomic_json(output/f'series-{sid:06}.json',summary);state['committed_rng']=capture_rng();state['committed_cpu_sampler_rng']=stream.state();pub.progress(state);health()
                if len(state['pending'])<rollout_minimum:continue
            if not state['pending']:break
            if state['partial_PPO'] is None:
                audit_started=time.monotonic()
                with fixed.scope(0):
                    audit=audit_recurrent_rollout(model,state['pending'],63,1e-4)
                audit_wall_seconds+=time.monotonic()-audit_started
                atomic_json(output/f'parity-{state["version"]:04}.json',audit)
                advantages,returns=gae(state['pending'],gamma=1.,lam=1.)
                order=sequence_order(state['pending'],np.random);state['partial_PPO']={'epoch':0,'offset':0,'order':order,'first_epoch_order':list(order),'advantages':advantages,'returns':returns,'covered':[],'logs':[]}
            partial=state['partial_PPO'];order=partial['order'];offset=partial['offset'];count=sequence_batch_size(state['pending'],order[offset:],state['minibatch_budget']);ids=order[offset:offset+count];batch=[state['pending'][i] for i in ids]
            health()
            started=time.monotonic()
            metrics=learner.step(batch,partial['advantages'][ids],partial['returns'][ids],63,health,fixed.verify_allocations)
            step_wall_seconds+=time.monotonic()-started
            partial['logs'].append({'epoch':partial['epoch'],'offset':offset,'count':count,**metrics})
            if not metrics['skipped_for_kl']:
                positive_shards+=len(metrics['parallel_decisions_per_card'])>1
                if partial['epoch']==0:partial['covered'].extend(ids)
                state['optimizer_steps']+=1;state['model_revision']+=1;partial['offset']+=count
                first_flag='first_positive_engineering_published' if engineering else 'first_positive_science_published'
                if not state.get(first_flag):
                    state[first_flag]=True;pub.publish(state,force=True);pub.await_ack()
            if metrics['skipped_for_kl'] or partial['offset']==len(order):
                if not metrics['skipped_for_kl'] and partial['epoch']==0:
                    partial['epoch']=1;partial['offset']=0;partial['order']=sequence_order(state['pending'],np.random)
                else:
                    covered=partial['covered'];assert len(covered)==len(set(covered));unique=[state['pending'][i]['PF1_unique_identity'] for i in covered];assert len(unique)==len(set(unique))
                    state['effective_unique']+=len(covered);state['version']+=1;state['updates'].append({'version':state['version'],'new_successful_first_epoch_unique':len(covered),'total_effective_unique':state['effective_unique'],'input_complete_decisions':len(state['pending']),'head_optimizer_steps':state['optimizer_steps'],'early_KL_stop':metrics['skipped_for_kl'],'first_epoch_successful_unique_identities':unique,'first_epoch_order':partial['first_epoch_order'],'logs':partial['logs']})
                    # Full original input is preserved in immutable accepted
                    # points; skipped decisions receive no scientific credit.
                    state['pending']=[];state['partial_PPO']=None;sampler.load_state_dict({k:v.detach().cpu() for k,v in model.state_dict().items()});state['committed_rng']=capture_rng();state['committed_cpu_sampler_rng']=stream.state();pub.publish(state,force=True);pub.await_ack()
                    update_completed=True
                    if engineering or state['effective_unique']>=163840:break
            if stop[0] or time.time()>p['work_deadline_unix']-180:break
    finally:
        try:learner.close()
        finally:engine.close()
    assert D_before==semantic_digest(features.parent.state_dict()) and predictor_before==semantic_digest(features.predictor.model.state_dict())
    pub.final_ack(state)
    fixed.verify(force=True)
    result={'at':utcnow(),'case':'PF1_parallel_replay' if engineering else 'PF1_parallel_train',
            'complete':(update_completed and positive_shards>0) if engineering else state['effective_unique']>=163840,
            'engineering_only':engineering,'arm':arm,'scientific_credit':0 if engineering else state['effective_unique'],
            'effective_unique':0 if engineering else state['effective_unique'],'sampled_decisions':state['sampled_decisions'],
            'optimizer_steps':state['optimizer_steps'],'BO3_cursor':state['cursor'],'version':state['version'],
            'D_all_tensors_unchanged':True,'predictor_all_tensors_unchanged':True,
            'two_complete_server_recovery_points':pub.last_acked>=2,'local_archive_pending':True,
            'rollout_objects':state['rollouts_manifest'],'parallel_gpu_plan':cards,'new_complete_decisions_this_raw':collected,
            'parallel_positive_optimizer_steps':positive_shards,'parallel_PPO_wall_seconds':step_wall_seconds,
            'native_sampling_wall_seconds':sample_wall_seconds,'parity_audit_wall_seconds':audit_wall_seconds,
            'collection_and_PPO_seconds':time.monotonic()-collection_started,
            'checkpoint_bundle':pub.latest,'service_identity':identity,'recovery_mode':SERVER_SCHEMA}
    durable_json(output/'metrics.json',result)
    if not engineering:
        atomic_torch_save(output/'model.pt',{'schema':'PF1_no_search_prediction_residual_v1','arm':arm,'model':model.state_dict(),'protocol':p['protocol'],'feature_schema':p['feature_schema'],'effective_unique':state['effective_unique']})
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for path in output.rglob('*'):
            if path.is_file() and 'rollouts' not in path.relative_to(output).parts:z.write(path,path.relative_to(ROOT).as_posix())
    from ptcg_lab.pf1_background import sync_path
    sync_path(job/'artifacts.zip')
    durable_json(job/'metrics.json',result)

if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Expected one frozen capsule parameter file')
    run(read_json(sys.argv[1]))
