"""Fixed five-epoch GPU prediction experiment with full latest-only recovery."""
from pathlib import Path
from collections import Counter
import copy,gc,gzip,hashlib,json,math,os,random,signal,subprocess,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.learned_hand import HandOutcomeModel,SCHEMA as SMALL_SCHEMA
from ptcg_lab.hs2_model import OrderedHandOutcomeModel
from ptcg_lab.hs2_features import PublicEncoder
from ptcg_lab.hs2_supervision import examples,train_bo3,evaluate_bo3,batches,forward
from ptcg_lab.hs1_prediction import seed_for,mean_metric
from ptcg_lab.hs2_checkpoint import Publications,capture_rng,restore_rng,cpu_copy,save_torch
from ptcg_lab.hs2_gpu_control import GPUControl,CapacityStop
from ptcg_lab.hs2_predictor import Predictor
from ptcg_lab.learned_hand import PublicHistory
from ptcg_lab.hand_belief import sample_proposal_hands

TRAIN_SEED=2026111701
VALIDATION_SEED=2026111702
MODEL_SEED=2026111704


def configure():
    assert torch.cuda.is_available();torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False;torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True


def model_for(kind,ids,device='cuda'):
    torch.manual_seed(MODEL_SEED);torch.cuda.manual_seed_all(MODEL_SEED)
    model=HandOutcomeModel() if kind=='small' else OrderedHandOutcomeModel(len(ids)+2)
    return model.to(device)


def optimizer(model):return torch.optim.AdamW(model.parameters(),lr=3e-4,betas=(.9,.999),eps=1e-8,weight_decay=.01)


def inputs(p):
    for name in ('protocol','data_index','training_deck_prior','model_protocol'):
        assert sha256(ROOT/p[name]['path'])==p[name]['sha256']
    index=read_json(ROOT/p['data_index']['path']);assert index['schema']=='HS1_public_input_private_target_v2'
    root=Path(p['project_root']);assert index['resident_root']==str(root)
    rows=[v for v in index['sources'] if v['status']=='aligned' and v['summary']['training_frames']>0]
    assert all(v['partition'] in ('train','validation') for v in rows)
    assert len([v for v in rows if v['partition']=='train'])>=10000
    prior=read_json(ROOT/p['training_deck_prior']['path']);assert prior['training_only'] and not prior['uses_specific_hidden_opponent_deck'];decks=[v['cards'] for v in prior['decks']]
    protocol=read_json(ROOT/p['model_protocol']['path']);assert protocol['epochs_fixed']==5 and protocol['seeds']=={'training':TRAIN_SEED,'validation':VALIDATION_SEED,'model':MODEL_SEED}
    assert protocol['optimizer']=={'name':'AdamW','lr':3e-4,'betas':[.9,.999],'eps':1e-8,'weight_decay':.01}
    ids=protocol['card_ids'];encoder=PublicEncoder(ids)
    return root,rows,decks,encoder,ids


def data_for(p,root,row,decks,encoder):
    return examples(root,row,decks,encoder,root/'datasets/HS2-scale-20261116/tensor-cache',p['cache_binding'])


def full(model,opt):return {'model':cpu_copy(model.state_dict()),'optimizer':cpu_copy(opt.state_dict()),'RNG':capture_rng()}


def delta(a,b):
    if isinstance(a,torch.Tensor):
        assert a.shape==b.shape and a.dtype==b.dtype
        return float((a.cpu().double()-b.cpu().double()).abs().max()) if a.numel() else 0.
    if isinstance(a,np.ndarray):assert np.array_equal(a,b);return 0.
    if isinstance(a,dict):assert a.keys()==b.keys();return max([delta(a[k],b[k]) for k in a] or [0.])
    if isinstance(a,(tuple,list)):assert len(a)==len(b);return max([delta(x,y) for x,y in zip(a,b)] or [0.])
    assert a==b;return 0.


def parity(cpu,gpu,data,kind,encoder):
    maxima={'probability':0.,'selected_logp':0.,'value':0.};cpu.eval();gpu.eval()
    with torch.inference_mode():
        for a,b in zip(batches(data,encoder,TRAIN_SEED,0,'cpu'),batches(data,encoder,TRAIN_SEED,0,'cuda')):
            va,ha=forward(cpu,kind,a,encoder);vb,hb=forward(gpu,kind,b,encoder)
            maxima['value']=max(maxima['value'],float((va.softmax(-1)-vb.cpu().softmax(-1)).abs().max()))
            if ha is not None:
                maxima['probability']=max(maxima['probability'],float((ha.softmax(-1)-hb.cpu().softmax(-1)).abs().max()))
                maxima['selected_logp']=max(maxima['selected_logp'],float((ha.log_softmax(-1)[:,0]-hb.cpu().log_softmax(-1)[:,0]).abs().max()))
    assert all(v<=1e-4 for v in maxima.values());return maxima


def inference_timing(cpu,data,row,kind,root,encoder,ids):
    byid={identity:i for i,identity in enumerate(data['ids'])}
    chosen=sorted((i for i,q in enumerate(data['proposals']) if q is not None and data['unknown_counts'][i]>0),key=lambda i:seed_for('HS2-inference',data['ids'][i]))[:32]
    wanted={data['ids'][i] for i in chosen};histories=[PublicHistory(),PublicHistory()];samples=[]
    with gzip.open(root/row['public']['path'],'rt',encoding='utf-8') as stream:
        for line in stream:
            actor=json.loads(line);obs=actor['observation'];history=histories[actor['seat']];history.update(obs)
            if actor['id'] not in wanted:continue
            i=byid[actor['id']];hands=sample_proposal_hands(data['proposals'][i],random.Random(seed_for('HS2-inference',actor['id'])),8)
            samples.append((obs,list(history.events),[(None,None,None,None,hand,None) for hand in hands]))
    predictor=cpu if kind=='small' else Predictor(cpu,ids);times=[]
    for obs,history,worlds in samples:
        began=time.monotonic();probabilities=predictor.posterior(obs,history,worlds);values=predictor.leaf([obs],obs['current']['yourIndex']);elapsed=time.monotonic()-began
        assert len(probabilities)==8 and abs(sum(probabilities)-1)<1e-5 and len(values)==1;times.append(elapsed)
    assert len(times)>=16 and max(times)<=.25
    return {'actual_public_training_positions':len(times),'public_prior_worlds_each':8,'CPU_end_to_end_predictor_root_plus_leaf_p99_seconds':max(times),'mean_seconds':sum(times)/len(times),'fixed_admission_p99_seconds':.25,'test_sources_used':0}


def profile(p,job,out,root,rows,decks,encoder,ids,control):
    byid={v['episode_id']:v for v in rows if v['partition']=='train'};results={}
    for kind in ('large','small'):
        control.wait();row=byid[p['profile_episode_ids'][0]];began=time.monotonic();data=data_for(p,root,row,decks,encoder);prepare=time.monotonic()-began
        model=model_for(kind,ids);opt=optimizer(model);cpu=model_for(kind,ids,'cpu');cpu.load_state_dict(cpu_copy(model.state_dict()));numerical=parity(cpu,model,data,kind,encoder);inference=inference_timing(cpu,data,row,kind,root,encoder,ids);checks=[];timings=[]
        for point in range(2):
            control.wait();torch.cuda.synchronize();began=time.monotonic();train_bo3(model,opt,data,kind,encoder,TRAIN_SEED,point);torch.cuda.synchronize();timings.append(time.monotonic()-began)
            before=full(model,opt);path=out/f'{kind}-cold-{point}.pt';save_torch(path,before)
            train_bo3(model,opt,data,kind,encoder,TRAIN_SEED,point+10);warm=full(model,opt);nextpath=out/f'{kind}-next-{point}.pt'
            subprocess.run([sys.executable,'-B',__file__,'--cold-next',str(job/'parameters.json'),kind,str(path),str(nextpath),str(point+10)],check=True,capture_output=True,text=True,timeout=300)
            cold=torch.load(nextpath,map_location='cpu',weights_only=False);assert delta(warm['RNG'],cold['RNG'])==0
            maximum=max(delta(warm['model'],cold['model']),delta(warm['optimizer'],cold['optimizer']));assert maximum<=5e-6
            changed=sum(not torch.equal(before['model'][k],warm['model'][k]) for k in before['model']);assert changed>0
            checks.append({'point':point+1,'separate_process_cold_restore':True,'all_RNG_exact':True,'warm_cold_next_step_max_delta':maximum,'changed_parameter_tensors':changed})
        torch.cuda.synchronize();began=time.monotonic();evaluate_bo3(model,data,kind,encoder,VALIDATION_SEED);torch.cuda.synchronize();evaluation=time.monotonic()-began
        cache=root/'datasets/HS2-scale-20261116/tensor-cache';cache_bytes=max(f.stat().st_size for f in cache.glob(row['episode_id']+'-*.pt.gz'));extra=[]
        for eid in p['profile_episode_ids'][1:]:
            sample=byid[eid];began=time.monotonic();other=data_for(p,root,sample,decks,encoder);preparation=time.monotonic()-began
            torch.cuda.synchronize();began=time.monotonic();evaluate_bo3(model,other,kind,encoder,VALIDATION_SEED);torch.cuda.synchronize();seconds=time.monotonic()-began
            extra.append({'episode_id':eid,'frames':len(other['ids']),'prepare_seconds':preparation,'evaluation_seconds':seconds,'compressed_cache_bytes':max(f.stat().st_size for f in cache.glob(eid+'-*.pt.gz')),'additional_optimizer_steps':0})
        results[kind]={'parameters':sum(t.numel() for t in model.parameters()),'actual_frames':len(data['ids']),'actual_history_sequence_max':int(data['large_history'][-1].max()),'prepare_seconds':prepare,'train_BO3_seconds':timings,'evaluation_BO3_seconds':evaluation,'compressed_cache_bytes':cache_bytes,'extra_throughput_sources':extra,'CPU_GPU_full_candidate_parity':numerical,'CPU_deployment_timing':inference,'two_cold_points':checks,'engineering_updates_not_scientific_credit':True}
        del model,opt,cpu;gc.collect();torch.cuda.empty_cache()
    waits=[]
    if (job/'HS2-verified-shared-wait.jsonl').exists():
        for line in (job/'HS2-verified-shared-wait.jsonl').read_text().splitlines():
            value=json.loads(line);assert value['invocation_id']==control.invocation;waits.append((value['start_monotonic'],value['start_monotonic']+value['seconds']))
    total_wait=0.;last_end=-float('inf')
    for begin,end in sorted(waits):total_wait+=max(0,end-max(begin,last_end));last_end=max(last_end,end)
    result={'at':utcnow(),'case':'HS2_gpu_profile','complete':True,'accepted':True,'models':results,'actual_source':p['profile_episode_ids'][0],'GPU_uuid':p['gpu_uuid'],'new_scientific_training_BO3':0,'PPO_credit':0,'verified_shared_wait_seconds_this_raw':total_wait}
    atomic_json(out/'metrics.json',result);return result


def train(p,job,out,root,rows,decks,encoder,ids,control):
    kind=p['variant'];train_rows=[v for v in rows if v['partition']=='train'];validation=sorted((v for v in rows if v['partition']=='validation'),key=lambda v:v['episode_id']);byid={v['episode_id']:v for v in train_rows}
    model=model_for(kind,ids);opt=optimizer(model);random.seed(TRAIN_SEED);np.random.seed(TRAIN_SEED)
    binding={key:p[key] for key in ('protocol','data_index','training_deck_prior','model_protocol','training_source_hashes','cache_binding')};binding['variant']=kind
    state={'variant':kind,'epoch':0,'cursor':0,'optimizer_steps':0,'training_BO3':len(train_rows),'validation_cursor':0,'validation_rows':[],
        'epochs':[],'best_composite':float('inf'),'best_epoch':None,'best':None,'training_class_fractions':[],'hand_gradient_BO3':0,'value_gradient_BO3':0,'engineering_only':False}
    if p.get('resume'):
        ref=p['resume'];assert sha256(ROOT/ref['path'])==ref['sha256'];source=torch.load(ROOT/ref['path'],map_location='cpu',weights_only=False)
        assert source['schema']=='HS2_prediction_complete_state_v1' and source['binding']==binding and not source['state']['engineering_only']
        state=source['state'];assert state['training_BO3']==len(train_rows)
        assert 0<=state['epoch']<=5 and 0<=state['cursor']<=len(train_rows) and state['optimizer_steps']==state['epoch']*len(train_rows)+state['cursor']
        assert len(state['training_class_fractions'])==min(len(train_rows),state['optimizer_steps'])
        model.load_state_dict(source['model']);opt.load_state_dict(source['optimizer']);restore_rng(source['RNG'])
    publication=Publications(job,out,binding);publication.model=model;publication.opt=opt;state['verified_shared_wait_seconds_this_raw']=control.wait_seconds
    publication.publish(state,model,opt,force=True);publication.await_current_ack(state)
    stop=[False]
    def stopped(*_):stop[0]=True
    signal.signal(signal.SIGTERM,stopped);signal.signal(signal.SIGINT,stopped)
    def health():
        state['verified_shared_wait_seconds_this_raw']=control.wait_seconds;publication.publish(state,model,opt);publication.progress(state)
    try:
        while state['epoch']<5:
            order=sorted(byid);random.Random(seed_for(TRAIN_SEED,state['epoch'])).shuffle(order)
            while state['cursor']<len(order):
                if stop[0] or time.time()>p['work_deadline_unix']-300:raise CapacityStop('Cooperative stop or original training segment reserve')
                control.wait(health);publication.check();row=byid[order[state['cursor']]];data=data_for(p,root,row,decks,encoder)
                torch.cuda.synchronize();began=time.monotonic();totals=train_bo3(model,opt,data,kind,encoder,TRAIN_SEED,state['epoch']);torch.cuda.synchronize();compute=time.monotonic()-began
                if state['epoch']==0:
                    values=data['value_targets'];state['training_class_fractions'].append([int((values==i).sum())/len(values) for i in range(3)])
                    state['hand_gradient_BO3']+=int(totals['hand_gradient_nonzero']);state['value_gradient_BO3']+=int(totals['value_gradient_nonzero'])
                state['cursor']+=1;state['optimizer_steps']+=1
                if state['optimizer_steps']==1:
                    publication.publish(state,model,opt,force=True);publication.await_current_ack(state)
                health();control.yield_after(compute,health)
            while state['validation_cursor']<len(validation):
                if stop[0] or time.time()>p['work_deadline_unix']-300:raise CapacityStop('Validation segment reserve')
                control.wait(health);publication.check();row=validation[state['validation_cursor']];data=data_for(p,root,row,decks,encoder)
                torch.cuda.synchronize();began=time.monotonic();metrics=evaluate_bo3(model,data,kind,encoder,VALIDATION_SEED);torch.cuda.synchronize();compute=time.monotonic()-began
                metrics.update(episode_id=row['episode_id'],deck_hashes={k:hashlib.sha256(json.dumps(sorted(v)).encode()).hexdigest() for k,v in row['public_own_decks'].items()});state['validation_rows'].append(metrics);state['validation_cursor']+=1;health();control.yield_after(compute,health)
            metrics={'epoch':state['epoch']+1,'hand_nll':mean_metric(state['validation_rows'],'hand_nll'),'value_nll':mean_metric(state['validation_rows'],'value_nll'),'value_brier':mean_metric(state['validation_rows'],'value_brier')};assert metrics['hand_nll'] is not None
            metrics['selection_composite']=metrics['hand_nll']/math.log(16)+metrics['value_nll']/math.log(3);state['epochs'].append(metrics)
            atomic_json(out/f"validation-epoch-{state['epoch']+1}.json",{'aggregate':metrics,'BO3':state['validation_rows']})
            if metrics['selection_composite']<state['best_composite']:
                state.update(best_composite=metrics['selection_composite'],best_epoch=state['epoch']+1)
                state['best']={**full(model,opt),'state':cpu_copy({k:v for k,v in state.items() if k!='best'})}
            state['epoch']+=1;state['cursor']=0;state['validation_cursor']=0;state['validation_rows']=[];publication.publish(state,model,opt,force=True)
    except CapacityStop:
        pass
    state['verified_shared_wait_seconds_this_raw']=control.wait_seconds;publication.final_ack(state)
    if state['best']:
        selected={'schema':SMALL_SCHEMA if kind=='small' else 'HS2_ordered_hand_outcome_v1','model':state['best']['model'],'feature_mode':'history','card_ids':ids,'selected_epoch':state['best_epoch'],'binding':binding}
        save_torch(out/'selected-model.pt',selected);save_torch(out/'selected-complete-state.pt',{'schema':'HS2_prediction_selected_complete_state_v1','binding':binding,**state['best']})
    prior=None
    if state['training_class_fractions']:
        prior=np.mean(state['training_class_fractions'],axis=0)+1e-4;prior/=prior.sum()
    result={'at':utcnow(),'case':'HS2_prediction_train','variant':kind,'complete':state['epoch']==5,'epochs_completed':state['epoch'],'optimizer_steps':state['optimizer_steps'],
        'distinct_successfully_optimized_training_BO3':min(state['optimizer_steps'],len(train_rows)),'training_BO3':len(train_rows),'validation_BO3':len(validation),'test_private_labels_opened':False,'PPO_credit':0,
        'distinct_hand_gradient_training_BO3':state['hand_gradient_BO3'],'distinct_value_gradient_training_BO3':state['value_gradient_BO3'],
        'selected_epoch':state['best_epoch'],'selected_validation_composite':state['best_composite'] if state['best'] else None,'validation_epochs':state['epochs'],'BO3_balanced_training_class_prior':prior.tolist() if prior is not None else None,
        'verified_shared_wait_seconds_this_raw':control.wait_seconds,'latest_checkpoint_bundle':publication.latest,'two_complete_recovery_points_preserved':publication.last_acked==publication.generation and publication.generation>=2,'parameters':sum(t.numel() for t in model.parameters())}
    atomic_json(out/'metrics.json',result);return result


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);out=ROOT/p['output_folder'];out.mkdir(parents=True,exist_ok=True);configure();root,rows,decks,encoder,ids=inputs(p)
    control=GPUControl(job,p['gpu_uuid'],p['work_deadline_unix']);control.wait()
    result=profile(p,job,out,root,rows,decks,encoder,ids,control) if p['case']=='HS2_gpu_profile' else train(p,job,out,root,rows,decks,encoder,ids,control)
    atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for file in out.rglob('*'):
            if file.is_file():archive.write(file,file.relative_to(ROOT).as_posix())


if __name__=='__main__':
    if sys.argv[1]=='--cold-next':
        p=read_json(sys.argv[2]);configure();root,rows,decks,encoder,ids=inputs(p);kind=sys.argv[3];source=torch.load(sys.argv[4],map_location='cpu',weights_only=False)
        control=GPUControl(Path(p['job']),p['gpu_uuid'],p['work_deadline_unix']);control.wait()
        model=model_for(kind,ids);opt=optimizer(model);model.load_state_dict(source['model']);opt.load_state_dict(source['optimizer']);restore_rng(source['RNG']);row=next(v for v in rows if v['episode_id']==p['profile_episode_ids'][0]);data=data_for(p,root,row,decks,encoder)
        train_bo3(model,opt,data,kind,encoder,TRAIN_SEED,int(sys.argv[6]));save_torch(Path(sys.argv[5]),full(model,opt))
    else:main()
