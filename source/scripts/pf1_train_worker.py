"""Frozen-D public predictor residual: bounded real BO3 PPO and cold deltas."""
from pathlib import Path
import copy,gzip,json,os,random,signal,subprocess,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import numpy as np
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pf1_policy import fresh_head,optimizer_for,cpu_replica
from ptcg_lab.pf1_features import PredictionFeatures
from ptcg_lab.pf1_checkpoint import Publications,capture_rng,restore_rng
from ptcg_lab.hs2_gpu_control import GPUControl,CapacityStop
from ptcg_lab.tr17_sampling import CPUActorRNG
from ptcg_lab.tr17_collector import Engine,collect_series
from ptcg_lab.tr17_rl_core import gae,ppo_step,audit_recurrent_rollout
from ptcg_lab.tr17_policy_extensions import sequence_order,sequence_batch_size
from ptcg_lab.tensor_io import atomic_torch_save
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.public_agent import create_agent
from ptcg_lab.pf1_rollouts import store as store_rollout,acknowledged as rollout_acknowledged,recover_tail

def save(path,value):atomic_torch_save(path,value,replace=False)
def load(path):return torch.load(path,map_location='cpu',weights_only=False)
def max_difference(a,b):
    values=[]
    def visit(x,y):
        if torch.is_tensor(x):
            assert x.shape==y.shape;values.append(float((x.detach().cpu().double()-y.detach().cpu().double()).abs().max()) if x.numel() else 0.)
        elif isinstance(x,dict):
            assert x.keys()==y.keys()
            for k in x:visit(x[k],y[k])
        elif isinstance(x,(tuple,list)):
            assert len(x)==len(y)
            for xx,yy in zip(x,y):visit(xx,yy)
        else:assert x==y
    visit(a,b);return max(values,default=0.)

def snapshot(model,opt,state,stream,binding):return {'schema':'PF1_complete_recovery_v1','binding':binding,'model':copy.deepcopy(model.state_dict()),'optimizer':copy.deepcopy(opt.state_dict()),'RNG':capture_rng(),'CPU_sampler_RNG':stream.state(),'state':copy.deepcopy(state)}

def cold_next(parameters,point,destination):
    torch.set_num_threads(1);torch.backends.cuda.matmul.allow_tf32=False;torch.use_deterministic_algorithms(True)
    p=read_json(parameters);x=load(point);schema=read_json(ROOT/p['feature_schema']['path']);model=fresh_head(p['arm'],schema['prediction_width']).cuda();opt=optimizer_for(model);model.load_state_dict(x['model']);opt.load_state_dict(x['optimizer']);restore_rng(x['RNG']);state=x['state'];partial=state['partial_PPO'];ids=partial['order']
    batch=[state['pending'][i] for i in ids];metrics=ppo_step(model,opt,batch,partial['advantages'][ids],partial['returns'][ids],63,target_kl=.02)
    assert not metrics['skipped_for_kl'];save(Path(destination),{'model':model.state_dict(),'optimizer':opt.state_dict(),'RNG':capture_rng()})

def run(p):
    job=Path(p['job']);output=ROOT/p['output_folder'];output.mkdir(parents=True,exist_ok=True);torch.set_num_threads(1);torch.backends.cuda.matmul.allow_tf32=False;torch.use_deterministic_algorithms(True)
    assert sys.prefix==p['project_root']+'/.venv' and os.environ['CUDA_VISIBLE_DEVICES']==p['gpu_uuid']
    for ref in [p['protocol'],p['feature_schema'],*p['source_hashes']]:assert sha256(ROOT/ref['path'])==ref['sha256']
    protocol=read_json(ROOT/p['protocol']['path']);schema=read_json(ROOT/p['feature_schema']['path']);arm=p['arm'];engineering=p['engineering_only'];assert arm in ('S3','S4') and p['target_effective_unique']==163840
    if not engineering:
        proof=read_json(ROOT/p['GPU_difference_acceptance']['path']);assert proof['accepted'] and set(proof['arms'])=={'S3','S4'}
        if p.get('matched_startup_amendment'):
            amendment=p['matched_startup_amendment'];assert sha256(ROOT/amendment['path'])==amendment['sha256']
            accepted=read_json(ROOT/amendment['path']);assert accepted['accepted'] and accepted['direct_user_confirmation'] and accepted['original_protocol']==p['protocol']
            repair=p['execution_repair'];assert sha256(ROOT/repair['path'])==repair['sha256'] and read_json(ROOT/repair['path'])['accepted']
    control=GPUControl(job,p['gpu_uuid'],p['deadline_unix']);control.wait();torch.cuda.manual_seed_all(2026111805)
    model=fresh_head(arm,schema['prediction_width']).cuda();opt=optimizer_for(model)
    source=p.get('resume') or p['initial_origin'];assert sha256(ROOT/source['path'])==source['sha256'];old=load(ROOT/source['path'])
    model.load_state_dict(old['model']);opt.load_state_dict(old['optimizer']);restore_rng(old['RNG']);stream=CPUActorRNG(old['CPU_sampler_RNG'])
    if old['RNG']['cuda']:
        assert semantic_digest(model.state_dict())==semantic_digest(old['model']) and semantic_digest(opt.state_dict())==semantic_digest(old['optimizer']) and semantic_digest(capture_rng())==semantic_digest(old['RNG'])
    else:torch.cuda.manual_seed_all(2026111805)
    state=old['state'];state.setdefault('committed_rng',capture_rng());state.setdefault('committed_cpu_sampler_rng',stream.state());state.setdefault('sampled_decisions',len(state['pending']));state.setdefault('minibatch_budget',256);state.setdefault('rollouts_manifest',[])
    tail,adopted=recover_tail(ROOT,output,state,arm)
    if tail:
        restore_rng(tail['RNG_after']);stream=CPUActorRNG(tail['CPU_sampler_RNG_after']);state['committed_rng']=capture_rng();state['committed_cpu_sampler_rng']=stream.state()
    if adopted:atomic_json(output/'WHOLE_BO3_TAIL_ADOPTED.json',{'source':source,'objects':adopted,'no_optimizer_steps_repeated':True,'no_completed_BO3_resampled':True})
    features=PredictionFeatures(ROOT,protocol,arm);sampler=cpu_replica(model);D_before=semantic_digest(features.parent.state_dict());predictor_before=semantic_digest(features.predictor.model.state_dict())
    panel=read_json(ROOT/protocol['training']['frozen_opponents']['path'])['opponents'];deck=list(map(int,(ROOT/protocol['D_bundle']/'deck.csv').read_text(encoding='utf-8-sig').split()))
    binding={'protocol':p['protocol'],'feature_schema':p['feature_schema'],'source_hashes':p['source_hashes'],'arm':arm,'engineering_only':engineering}
    if p.get('matched_startup_amendment'):binding['matched_startup_amendment']=p['matched_startup_amendment']
    pub=Publications(job,output,binding,model,opt,stream);pub.publish(state,force=True);pub.await_ack();pub.publish(state,force=True);pub.await_ack()
    atomic_json(output/'EXACT_ORIGIN_RESTORED.json',{'at':utcnow(),'source':source,'arm':arm,'model_Adam_CPU_RNG_and_sampler_exact':True,'restored_GPU_RNG_exact':bool(old['RNG']['cuda']),'fresh_GPU_RNG_initialized_from_frozen_seed_if_empty':not bool(old['RNG']['cuda']),'effective_unique':state['effective_unique'],'cursor':state['cursor'],'partial_PPO':None if state['partial_PPO'] is None else {k:state['partial_PPO'][k] for k in ('epoch','offset')},'disposable_origin_adopted':False})
    stop=[False]
    def request(*_):stop[0]=True
    signal.signal(signal.SIGINT,request);signal.signal(signal.SIGTERM,request)
    def health():
        pub.check();pub.publish(state);control.wait(lambda:pub.publish(state))
    model._checkpoint_safe_point=health
    engine_manifest=read_json(ROOT/p['engine_manifest_binding']['path']);assert sha256(ROOT/p['engine_manifest_binding']['path'])==p['engine_manifest_binding']['sha256']
    os.environ['PTCG_JOB_DEADLINE_UNIX']=str(p['deadline_unix']);os.environ['PTCG_PF1_PARAMETERS']=str(job/'parameters.json')
    os.environ['PTCG_ENGINE_MANIFEST_PATH']=str(ROOT/p['engine_manifest_binding']['path']);os.environ['PTCG_PROJECT_ROOT']=p['project_root'];os.environ['PTCG_PROJECT_ID']=p['project_id']
    engine=Engine(Path(p['project_root']),ROOT,job/'engine.stderr.log',p['engine_manifest_binding']['sha256']);collection_started=time.monotonic();collected=0;cold_checks=[]
    try:
        while True:
            startup=not engineering and bool(p.get('matched_startup_amendment')) and state['version']==0
            rollout_minimum=128 if engineering else 1 if startup else 8192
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
                try:trajectories,summary=collect_series(engine,sampler,features,deck,opponent,sid%2,sid,state['version'],control=health,actor_chooser=stream.choose)
                finally:pub.phase='boundary'
                for trajectory in trajectories:
                    for i,d in enumerate(trajectory['decisions']):d['PF1_unique_identity']=f'PF1-{arm}:{sid}:{trajectory["round"]}:{i}'
                    state['pending'].extend(trajectory['decisions'])
                item=store_rollout(job,output,arm,sid,state['model_revision'],state['version'],trajectories,capture_rng(),stream.state(),features.public_trace);state['rollouts_manifest'].append(item);atomic_json(output/'ROLLOUT_MANIFEST.json',{'objects':state['rollouts_manifest']})
                n=sum(len(t['decisions']) for t in trajectories);state['sampled_decisions']+=n;state['cursor']+=1;collected+=n
                summary.pop('sample_observations',None);summary['PF1_arm']=arm;summary['only_new_head_trainable']=True
                atomic_json(output/f'series-{sid:06}.json',summary);state['committed_rng']=capture_rng();state['committed_cpu_sampler_rng']=stream.state();pub.progress(state,{'verified_shared_wait_seconds_this_raw':control.wait_seconds});health()
                if len(state['pending'])<rollout_minimum:continue
            if not state['pending']:break
            if state['partial_PPO'] is None:
                audit=audit_recurrent_rollout(model,state['pending'],63,1e-4);atomic_json(output/f'parity-{state["version"]:04}.json',audit)
                advantages,returns=gae(state['pending'],gamma=1.,lam=1.)
                order=sequence_order(state['pending'],np.random);state['partial_PPO']={'epoch':0,'offset':0,'order':order,'first_epoch_order':list(order),'advantages':advantages,'returns':returns,'covered':[],'logs':[]}
                if engineering:
                    # Two independent cold starts from real complete-game PPO
                    # input, same GPU parameters/Adam/RNG, no scientific credit.
                    part=state['partial_PPO'];order=part['order'];count=sequence_batch_size(state['pending'],order,64);ids=order[:count];part['order']=ids;part['advantages']=advantages;part['returns']=returns
                    for k in range(2):
                        cold=output/f'cold-point-{k}.pt';save(cold,snapshot(model,opt,state,stream,binding))
                        batch=[state['pending'][i] for i in ids];before=copy.deepcopy(model.state_dict());metrics=ppo_step(model,opt,batch,advantages[ids],returns[ids],63,target_kl=.02);assert not metrics['skipped_for_kl']
                        warm={'model':copy.deepcopy(model.state_dict()),'optimizer':copy.deepcopy(opt.state_dict()),'RNG':capture_rng()};destination=output/f'cold-next-{k}.pt'
                        child=subprocess.run([sys.executable,'-B',__file__,'--cold-next',str(job/'parameters.json'),str(cold),str(destination)],capture_output=True,text=True,timeout=180,check=True)
                        restored=load(destination);difference=max_difference(warm['model'],restored['model']);adam_difference=max_difference(warm['optimizer'],restored['optimizer']);assert max(difference,adam_difference)<=5e-6 and semantic_digest(warm['RNG'])==semantic_digest(restored['RNG'])
                        changed=sum(not torch.equal(before[n],model.state_dict()[n]) for n in before);assert changed>0;state['optimizer_steps']+=1;state['model_revision']+=1;cold_checks.append({'point':k+1,'complete_game_decisions':len(ids),'separate_process_cold':True,'changed_head_tensors':changed,'max_model_difference':difference,'max_Adam_difference':adam_difference,'all_RNG_exact':True});pub.publish(state,force=True);pub.await_ack()
                    break
            partial=state['partial_PPO'];order=partial['order'];offset=partial['offset'];count=sequence_batch_size(state['pending'],order[offset:],state['minibatch_budget']);ids=order[offset:offset+count];batch=[state['pending'][i] for i in ids]
            health();started=time.monotonic()
            try:metrics=ppo_step(model,opt,batch,partial['advantages'][ids],partial['returns'][ids],63,target_kl=.02)
            except torch.OutOfMemoryError:
                if state['minibatch_budget'] not in (256,128):raise
                state['minibatch_budget']//=2;torch.cuda.empty_cache();continue
            control.yield_after(time.monotonic()-started,lambda:pub.publish(state))
            partial['logs'].append({'epoch':partial['epoch'],'offset':offset,'count':count,**metrics})
            if not metrics['skipped_for_kl']:
                if partial['epoch']==0:partial['covered'].extend(ids)
                state['optimizer_steps']+=1;state['model_revision']+=1;partial['offset']+=count
                if not state.get('first_positive_science_published'):
                    state['first_positive_science_published']=True;pub.publish(state,force=True);pub.await_ack()
            if metrics['skipped_for_kl'] or partial['offset']==len(order):
                if not metrics['skipped_for_kl'] and partial['epoch']==0:
                    partial['epoch']=1;partial['offset']=0;partial['order']=sequence_order(state['pending'],np.random)
                else:
                    covered=partial['covered'];assert len(covered)==len(set(covered));unique=[state['pending'][i]['PF1_unique_identity'] for i in covered];assert len(unique)==len(set(unique))
                    state['effective_unique']+=len(covered);state['version']+=1;state['updates'].append({'version':state['version'],'new_successful_first_epoch_unique':len(covered),'total_effective_unique':state['effective_unique'],'input_complete_decisions':len(state['pending']),'head_optimizer_steps':state['optimizer_steps'],'early_KL_stop':metrics['skipped_for_kl'],'first_epoch_successful_unique_identities':unique,'first_epoch_order':partial['first_epoch_order'],'logs':partial['logs']})
                    # Full original input is preserved in immutable accepted
                    # points; skipped decisions receive no scientific credit.
                    state['pending']=[];state['partial_PPO']=None;sampler.load_state_dict({k:v.detach().cpu() for k,v in model.state_dict().items()});state['committed_rng']=capture_rng();state['committed_cpu_sampler_rng']=stream.state();pub.publish(state,force=True);pub.await_ack()
                    if state['effective_unique']>=163840:break
            if stop[0] or time.time()>p['work_deadline_unix']-180:break
    finally:engine.close()
    assert D_before==semantic_digest(features.parent.state_dict()) and predictor_before==semantic_digest(features.predictor.model.state_dict())
    pub.final_ack(state)
    while not all(rollout_acknowledged(job,row) for row in state['rollouts_manifest']):
        health();pub.progress(state);time.sleep(.25)
    control.flush_wait(force=True)
    result={'at':utcnow(),'case':'PF1_GPU_difference' if engineering else 'PF1_train','complete':True if engineering else state['effective_unique']>=163840,'accepted':bool(len(cold_checks)==2) if engineering else None,'arm':arm,'engineering_only':engineering,'scientific_credit':0 if engineering else state['effective_unique'],'effective_unique':0 if engineering else state['effective_unique'],'sampled_decisions':state['sampled_decisions'],'optimizer_steps':state['optimizer_steps'],'BO3_cursor':state['cursor'],'version':state['version'],'partial_PPO':None if state['partial_PPO'] is None else {k:state['partial_PPO'][k] for k in ('epoch','offset')},'full_actual_pending_CPU_GPU_parity':True,'D_all_tensors_unchanged':True,'predictor_all_tensors_unchanged':True,'two_cold_points':cold_checks,'two_complete_local_server_recovery_points':pub.generation>=2,'all_complete_BO3_original_bytes_archived_online':True,'rollout_objects':state['rollouts_manifest'],'head_parameters':sum(x.numel() for x in model.parameters()),'GPU_uuid':p['gpu_uuid'],'new_complete_decisions_this_raw':collected,'collection_and_PPO_seconds':time.monotonic()-collection_started,'verified_shared_wait_seconds_this_raw':control.wait_seconds,'checkpoint_bundle':pub.latest,'frozen_prediction_statistics':features.stats}
    atomic_json(output/'metrics.json',result);atomic_json(job/'metrics.json',result)
    if not engineering:
        atomic_torch_save(output/'model.pt',{'schema':'PF1_no_search_prediction_residual_v1','arm':arm,'model':model.state_dict(),'protocol':p['protocol'],'feature_schema':p['feature_schema'],'effective_unique':state['effective_unique']})
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for path in output.rglob('*'):
            if path.is_file() and 'rollouts' not in path.relative_to(output).parts:z.write(path,path.relative_to(ROOT).as_posix())

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--cold-next':cold_next(*sys.argv[2:])
    else:run(read_json(sys.argv[1]))
