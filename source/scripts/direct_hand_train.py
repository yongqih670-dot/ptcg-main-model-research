"""One complete-BO3 PF1-style PPO stream with a shared hand-conditioned actor."""
from collections import Counter
import copy
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parents[1]; sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]

import numpy as np
import torch

from ptcg_lab.direct_hand_features import DirectHandFeatures
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.hs2_gpu_control import GPUControl
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.isolated_policy import IsolatedPolicy
from ptcg_lab.pf1_checkpoint import Publications,capture_rng,restore_rng
from ptcg_lab.pf1_policy import cpu_replica,fresh_head,optimizer_for
from ptcg_lab.pf1_rollouts import acknowledged,recover_tail,store
from ptcg_lab.tensor_io import atomic_torch_save
from ptcg_lab.tr17_collector import Engine,collect_series
from ptcg_lab.tr17_policy_extensions import sequence_batch_size,sequence_order
from ptcg_lab.tr17_rl_core import audit_recurrent_rollout,gae,ppo_step
from ptcg_lab.tr17_sampling import CPUActorRNG
from pf1_train_worker import max_difference

ARM='DH1'
MODEL_SEED=2026112905
UPDATE_SEED=2026112906


def checked(binding):
    path=ROOT/binding['path']
    if sha256(path)!=binding['sha256']:
        raise ValueError('Changed frozen input: '+binding['path'])
    return path


class DirectPublications(Publications):
    def check(self):
        previous=self.last_acked
        super().check()
        old=self.last_acked-2
        if self.last_acked!=previous and old>0:
            folder=self.job/'prediction-checkpoints'
            raw=folder/f'{old:06}.pt'; archive=raw.with_suffix('.zip')
            ack=self.job/'prediction-acks'/f'{old:06}.json'
            if raw.is_file() and archive.is_file() and ack.is_file():
                # The archive contains the original state bytes. Retain every
                # ACK/ZIP and the latest two unpacked recovery points.
                authenticated=read_json(ack)['checkpoint_bundle']
                if sha256(archive)!=authenticated['sha256']:
                    raise ValueError('Refuse to retire a decoded checkpoint without its intact archive')
                raw.unlink()

    def progress(self,state,extra=None):
        part=state['partial_PPO']
        atomic_json(self.job/'progress.json',{'at':utcnow(),'case':'DH1_train','complete':False,'arm':ARM,
            'engineering_only':self.binding['engineering_only'],'BO3_cursor':state['cursor'],'BO3_target':state['BO3_target'],
            'mode_counts':state['mode_counts'],'version':state['version'],'optimizer_steps':state['optimizer_steps'],
            'pending_complete_decisions':len(state['pending']),'sampled_decisions':state['sampled_decisions'],
            'effective_unique':state['effective_unique'],'partial_PPO':None if part is None else {'epoch':part['epoch'],'offset':part['offset']},
            'checkpoint_bundle':self.latest,'rollout_objects':state['rollouts_manifest'],**(extra or {})})


def empty_state(target):
    return {'cursor':0,'version':0,'model_revision':0,'optimizer_steps':0,'effective_unique':0,'sampled_decisions':0,
            'pending':[],'partial_PPO':None,'updates':[],'rollouts_manifest':[],'BO3_target':target,
            'mode_counts':{},'sampled_by_mode':{},'effective_by_mode':{},'minibatch_budget':256}


def engine_settings(p, job):
    os.environ['PTCG_ENGINE_MANIFEST_PATH']=str(checked(p['engine_manifest']))
    os.environ['PTCG_JOB_DEADLINE_UNIX']=str(p['deadline_unix'])
    os.environ['PTCG_PROJECT_ROOT']=p['project_root']; os.environ['PTCG_PROJECT_ID']=p['project_id']
    os.environ['PTCG_PF1_PARAMETERS']=str(job/'parameters.json')


def cuda_setup():
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32=False
    torch.use_deterministic_algorithms(True)


def cold_step(path,dest):
    cuda_setup()
    x=torch.load(path,map_location='cpu',weights_only=False)
    model=fresh_head('S4',x['width'],MODEL_SEED).cuda();model.load_state_dict(x['model'])
    opt=optimizer_for(model);opt.load_state_dict(x['optimizer']);restore_rng(x['rng'])
    result=ppo_step(model,opt,x['inputs'],x['advantages'],x['returns'],63,target_kl=.02)
    if result['skipped_for_kl']:
        raise ValueError('Disposable cold continuation did not take a positive optimizer step')
    atomic_torch_save(dest,{'model':model.state_dict(),'optimizer':opt.state_dict(),'rng':capture_rng()},replace=False)


def availability(tasks, end):
    return dict(Counter(task['mode'] for task in tasks[:end]))


def verify_pending(state,tasks):
    if state['cursor']>len(tasks) or state['BO3_target']!=len(tasks):
        raise ValueError('Training cursor outside the sealed schedule')
    if [row['series_id'] for row in state['rollouts_manifest']]!=list(range(state['cursor'])):
        raise ValueError('Whole BO3 sample identities are incomplete or repeated')
    for d in state['pending']:
        t=tasks[d['series_id']]
        if (t['mode'],t['seat'])!=(d['DH1_mode'],d['learner_seat']):
            raise ValueError('Pending complete sample has the wrong fixed mode or seat')


def commit_minibatch(state,ids,metrics):
    """Advance the entire published cursor before allowing any checkpoint."""
    part=state['partial_PPO']; skipped=metrics['skipped_for_kl']
    part['logs'].append({'epoch':part['epoch'],'offset':part['offset'],'count':len(ids),**metrics})
    first_positive=not skipped and not state.get('first_positive')
    if not skipped:
        if part['epoch']==0:
            part['covered'].extend(ids)
        part['offset']+=len(ids)
        state['optimizer_steps']+=1
        state['model_revision']+=1
        state['first_positive']=True
    if not skipped and part['offset']<len(part['order']):
        return first_positive,False
    if not skipped and part['epoch']==0:
        part.update(epoch=1,offset=0,order=sequence_order(state['pending'],np.random))
        return first_positive,False
    covered=part['covered']
    unique=[state['pending'][i]['DH1_unique'] for i in covered]
    if not unique or len(set(unique))!=len(unique):
        raise ValueError('A closed behavior batch must have positive, unique first-epoch optimizer coverage')
    state['version']+=1
    state['effective_unique']+=len(unique)
    for i in covered:
        mode=state['pending'][i]['DH1_mode']
        state['effective_by_mode'][mode]=state['effective_by_mode'].get(mode,0)+1
    state['updates'].append({'version':state['version'],'through_series':state['cursor'],'input_decisions':len(state['pending']),
        'optimized_first_epoch_ids':unique,'KL_early_stop':skipped,'logs':part['logs']})
    state['pending']=[]
    state['partial_PPO']=None
    return first_positive,True


def cold_proof(model,opt,state,out,features,ad,ret):
    minimum=sequence_batch_size(state['pending'],range(len(state['pending'])),64)
    cpu=cpu_replica(model); chosen=state['pending'][:minimum]
    receipts=[]
    for i in range(2):
        point=out/f'cold-{i}.pt'; result=out/f'cold-next-{i}.pt'
        original={'width':features.prediction_width,'rng':capture_rng(),'model':copy.deepcopy(model.state_dict()),
            'optimizer':copy.deepcopy(opt.state_dict()),'inputs':chosen,'advantages':ad[:minimum],'returns':ret[:minimum]}
        atomic_torch_save(point,original,replace=False)
        report=ppo_step(model,opt,chosen,ad[:minimum],ret[:minimum],63,target_kl=.02)
        if report['skipped_for_kl'] or semantic_digest(model.state_dict())==semantic_digest(original['model']):
            raise ValueError('No genuine GPU head update in the disposable job')
        warm={'model':copy.deepcopy(model.state_dict()),'optimizer':copy.deepcopy(opt.state_dict()),'rng':capture_rng()}
        subprocess.run([sys.executable,'-B',__file__,'--cold',str(point),str(result)],check=True,timeout=150)
        recovered=torch.load(result,map_location='cpu',weights_only=False)
        model_diff=max_difference(warm['model'],recovered['model']); optim_diff=max_difference(warm['optimizer'],recovered['optimizer'])
        if max(model_diff,optim_diff)>5e-6 or semantic_digest(warm['rng'])!=semantic_digest(recovered['rng']):
            raise ValueError('Real cold GPU replay did not reconstruct the optimizer')
        receipts.append({'cold_point':i,'positive':True,'model_diff':model_diff,'optimizer_diff':optim_diff,'RNG_equal':True})
        state['optimizer_steps']+=1;state['model_revision']+=1
    return receipts, cpu


def run(p):
    cuda_setup()
    job=Path(p['job']); out=ROOT/p['output_folder']; out.mkdir(parents=True,exist_ok=True)
    engine_settings(p,job)
    for source in p['runtime']:
        checked(source)
    protocol=read_json(checked(p['protocol'])); schema=read_json(checked(p['feature_schema']))
    full=read_json(checked(protocol['training_schedule']))
    engineering=p['engineering_only']
    if not engineering:
        accept=read_json(checked(p['gpu_acceptance']))
        if not accept['accepted'] or accept['scientific_credit'] or len(accept['cold_GPU_points'])!=2:
            raise ValueError('Scientific sampling requires the real disposable GPU recovery cut')
    tasks=read_json(checked(p['engineering_schedule']))['tasks'] if engineering else full['tasks']
    if len(tasks)!=(6 if engineering else 3072):
        raise ValueError('Wrong frozen BO3 budget')
    supplied_counters=full['fixed_mode_totals']; assert availability(full['tasks'],3072)==supplied_counters
    panel={o['id']:o for o in read_json(checked(full['original_PF1_opponents']))['opponents']}
    features=DirectHandFeatures(ROOT,protocol)
    if tuple(schema['card_ids'])!=features.hand_cards or schema['width']!=features.prediction_width:
        raise ValueError('Count schema and frozen catalog differ')
    control=GPUControl(job,p['gpu_uuid'],p['deadline_unix']);control.wait()
    random.seed(UPDATE_SEED);np.random.seed(UPDATE_SEED);torch.manual_seed(UPDATE_SEED);torch.cuda.manual_seed_all(UPDATE_SEED)
    model=fresh_head('S4',schema['width'],MODEL_SEED).cuda(); opt=optimizer_for(model)
    stream=CPUActorRNG(torch.Generator(device='cpu').manual_seed(2026112907).get_state())
    binding=p['checkpoint_binding']
    state=empty_state(len(tasks))
    if p.get('resume'):
        source=torch.load(checked(p['resume']),map_location='cpu',weights_only=False)
        if source['binding']!=binding:
            raise ValueError('Cannot recover from another study, runtime or disposable origin')
        model.load_state_dict(source['model']); opt.load_state_dict(source['optimizer']);restore_rng(source['RNG'])
        stream=CPUActorRNG(source['CPU_sampler_RNG']);state=source['state']
        if not all(semantic_digest(a)==semantic_digest(b) for a,b in [(model.state_dict(),source['model']),
              (opt.state_dict(),source['optimizer']),(capture_rng(),source['RNG']),(stream.state(),source['CPU_sampler_RNG'])]):
            raise ValueError('Latest full GPU/Adam/RNG state is not exact')
        tail,adopted=recover_tail(ROOT,out,state,ARM)
        if tail:
            restore_rng(tail['RNG_after']);stream=CPUActorRNG(tail['CPU_sampler_RNG_after'])
        if adopted:
            for d in state['pending']:
                if d['series_id']>=adopted[0]['series_id']:
                    mode=d['DH1_mode'];state['sampled_by_mode'][mode]=state['sampled_by_mode'].get(mode,0)+1
            atomic_json(out/f'RECOVERED_TAIL_{job.name}.json',{'at':utcnow(),'count':len(adopted),'first':adopted[0]['series_id']})
    state['mode_counts']=availability(tasks,state['cursor']);verify_pending(state,tasks)
    state['committed_rng']=capture_rng();state['committed_cpu_sampler_rng']=stream.state()
    sampler=cpu_replica(model)
    old_a=semantic_digest(features.parent.state_dict()); old_predictor=semantic_digest(features.predictor.model.state_dict())
    pub=DirectPublications(job,out,binding,model,opt,stream)
    pub.publish(state,force=True);pub.await_ack();pub.publish(state,force=True);pub.await_ack()
    atomic_json(out/f'RESTORE_{job.name}.json',{'at':utcnow(),'resume':p.get('resume'),'exact_source':True,
        'cursor':state['cursor'],'optimizer_steps':state['optimizer_steps'],'mode_counts':state['mode_counts']})
    stop=[False]
    def request(*_):stop[0]=True
    signal.signal(signal.SIGTERM,request);signal.signal(signal.SIGINT,request)
    def health():
        pub.check();pub.publish(state);control.wait(lambda:pub.publish(state))
    model._checkpoint_safe_point=health
    deck=list(map(int,(ROOT/protocol['D_bundle']/'deck.csv').read_text(encoding='utf-8-sig').split()))
    engine=Engine(Path(p['project_root']),ROOT,job/'engine.stderr.log',p['engine_manifest']['sha256'])
    cold=[]; started=time.monotonic(); first_cursor=state['cursor']; previous_steps=state['optimizer_steps']
    try:
        while True:
            # No new series is started at the collection limit or near the original deadline.
            if stop[0] or time.time()>p['work_deadline_unix']-240:
                break
            if state['partial_PPO'] is None and state['cursor']<len(tasks) and (engineering or len(state['pending'])<8192):
                health(); sid=state['cursor'];task=tasks[sid];mode=task['mode'];seat=task['seat']
                features.begin_series(sid,mode);features.keep_public_trace=True;features.public_trace=[]
                spec=panel[task['opponent']]
                for relative,digest in spec['files'].items():
                    checked({'path':f'{spec["path"]}/{relative}','sha256':digest})
                opponent=IsolatedPolicy(spec,None,1-seat,task['policy_seed']+1)
                pub.phase='sampling'
                try:
                    trajectories,summary=collect_series(engine,sampler,features,deck,opponent,seat,sid,state['version'],
                        control=health,actor_chooser=stream.choose,reveal_hand=mode=='truth',prepare_actor=features.prepare_actor)
                finally:
                    pub.phase='boundary';opponent.close()
                stats=features.hand_stats
                if stats['actor_prompts']!=summary['learner_decisions']+summary['forced'] or stats['true_reads']!=(stats['actor_prompts'] if mode=='truth' else 0):
                    raise ValueError('Learner received unexpected mode or current-hand timing')
                n=0
                for trajectory in trajectories:
                    for i,d in enumerate(trajectory['decisions']):
                        d.update(DH1_mode=mode,DH1_unique=f'{sid}:{trajectory["round"]}:{i}')
                        n+=1
                item=store(job,out,ARM,sid,state['model_revision'],state['version'],trajectories,
                    capture_rng(),stream.state(),features.public_trace)
                state['rollouts_manifest'].append(item)
                state['cursor']+=1;state['sampled_decisions']+=n
                state['sampled_by_mode'][mode]=state['sampled_by_mode'].get(mode,0)+n
                state['mode_counts']=availability(tasks,state['cursor'])
                state['pending'].extend(d for game in trajectories for d in game['decisions'])
                summary.pop('sample_observations',None)
                atomic_json(out/f'series-{sid:06}.json',{**summary,'DH1_task':task,'hand_channel':dict(stats),'search_calls':0})
                atomic_json(out/'ROLLOUT_MANIFEST.json',{'objects':state['rollouts_manifest']})
                state['committed_rng']=capture_rng();state['committed_cpu_sampler_rng']=stream.state()
                pub.progress(state,{'verified_shared_wait_seconds_this_raw':control.wait_seconds});health()
                continue
            if not state['pending']:
                break
            if state['partial_PPO'] is None:
                verify_pending(state,tasks)
                audit=audit_recurrent_rollout(model,state['pending'],63,1e-4)
                atomic_json(out/f'parity-{state["version"]:04}.json',audit)
                ad,ret=gae(state['pending'],gamma=1.,lam=1.)
                if engineering:
                    cold,_=cold_proof(model,opt,state,out,features,ad,ret)
                    pub.publish(state,force=True);pub.await_ack()
                    break
                order=sequence_order(state['pending'],np.random)
                state['partial_PPO']={'epoch':0,'offset':0,'order':order,'first_epoch_order':list(order),
                    'advantages':ad,'returns':ret,'covered':[],'logs':[]}
            part=state['partial_PPO']; offset=part['offset']; order=part['order']
            count=sequence_batch_size(state['pending'],order[offset:],state['minibatch_budget']); ids=order[offset:offset+count]
            health(); t=time.monotonic()
            try:
                metrics=ppo_step(model,opt,[state['pending'][i] for i in ids],part['advantages'][ids],part['returns'][ids],63,target_kl=.02)
            except torch.OutOfMemoryError:
                if state['minibatch_budget'] not in (256,128):raise
                state['minibatch_budget']//=2;torch.cuda.empty_cache();continue
            step_seconds=time.monotonic()-t
            first_positive,batch_finished=commit_minibatch(state,ids,metrics)
            if batch_finished:
                sampler.load_state_dict({k:v.detach().cpu() for k,v in model.state_dict().items()})
                state['committed_rng']=capture_rng();state['committed_cpu_sampler_rng']=stream.state()
            if first_positive or batch_finished:
                pub.publish(state,force=True);pub.await_ack()
            control.yield_after(step_seconds,lambda:pub.publish(state))
    finally:
        engine.close()
    if old_a!=semantic_digest(features.parent.state_dict()) or old_predictor!=semantic_digest(features.predictor.model.state_dict()):
        raise ValueError('The original frozen A or HS2 changed')
    pub.final_ack(state)
    while not all(acknowledged(job,r) for r in state['rollouts_manifest']):
        health();pub.progress(state);time.sleep(.25)
    verified=not engineering and state['cursor']==3072 and not state['pending'] and state['partial_PPO'] is None
    if verified:
        ids=[value for update in state['updates'] for value in update['optimized_first_epoch_ids']]
        if len(set(ids))!=len(ids) or len(ids)!=state['effective_unique'] or state['mode_counts']!=supplied_counters:
            raise ValueError('Endpoint has duplicate science, a lost tail or incorrect information mode quotas')
        atomic_torch_save(out/'model.pt',{'schema':'DH1_shared_current_hand_v1','protocol':p['protocol'],
            'feature_schema':p['feature_schema'],'model':{k:v.detach().cpu() for k,v in model.state_dict().items()},
            'BO3_cursor':3072,'effective_unique':state['effective_unique']},replace=False)
    control.flush_wait(force=True)
    result={'at':utcnow(),'case':p['case'],'engineering_only':engineering,'arm':ARM,'accepted':bool(len(cold)==2) if engineering else None,
        'complete':bool(len(cold)==2) if engineering else verified,'scientific_credit':0 if engineering else state['effective_unique'],
        'BO3_cursor':state['cursor'],'mode_counts':state['mode_counts'],'sampled_by_mode':state['sampled_by_mode'],
        'optimized_first_epoch_by_mode':state['effective_by_mode'],'source_start_cursor':first_cursor,'optimizer_steps':state['optimizer_steps'],
        'new_steps':state['optimizer_steps']-previous_steps,'cold_GPU_points':cold,'pending_decisions':len(state['pending']),
        'partial_PPO':None if state['partial_PPO'] is None else {k:state['partial_PPO'][k] for k in ('epoch','offset')},
        'elapsed_training_seconds':time.monotonic()-started,'verified_shared_wait_seconds_this_raw':control.wait_seconds,
        'checkpoint_bundle':pub.latest,'rollout_objects':state['rollouts_manifest'],'search_calls':0,'unchanged_frozen_A_and_HS2':True}
    atomic_json(out/'metrics.json',result);atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for f in sorted(out.iterdir()):
            if f.is_file():z.write(f,f.relative_to(ROOT).as_posix())


if __name__=='__main__':
    if sys.argv[1]=='--cold':
        cold_step(*sys.argv[2:])
    else:
        run(read_json(sys.argv[1]))
