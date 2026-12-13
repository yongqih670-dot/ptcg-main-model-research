"""Finite CPU supervised predictor with complete BO3 optimizer checkpoints."""
from pathlib import Path
from collections import Counter
import copy,json,math,os,random,signal,subprocess,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.learned_hand import HandOutcomeModel,SCHEMA as MODEL_SCHEMA
from ptcg_lab.hs1_prediction import (read_bo3,train_bo3,evaluate_bo3,mean_metric,
    frozen_diagnostics,seed_for,hand_calibration_bo3,paired_bo3_interval)


def save_torch(path,value):
    temporary=path.with_name(path.name+'.partial')
    with temporary.open('xb') as stream:torch.save(value,stream);stream.flush();os.fsync(stream.fileno())
    os.replace(temporary,path)
    if os.name=='posix':
        fd=os.open(str(path.parent),os.O_DIRECTORY);os.fsync(fd);os.close(fd)


def capture_rng():
    return {'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state()}


def restore_rng(value):
    random.setstate(value['python']);np.random.set_state(value['numpy']);torch.set_rng_state(value['torch'])


def optimizer(model):
    return torch.optim.AdamW(model.parameters(),lr=3e-4,betas=(.9,.999),eps=1e-8,weight_decay=.01)


def assert_equal(left,right):
    if isinstance(left,torch.Tensor):assert torch.equal(left,right)
    elif isinstance(left,np.ndarray):assert np.array_equal(left,right)
    elif isinstance(left,dict):
        assert left.keys()==right.keys()
        for key in left:assert_equal(left[key],right[key])
    elif isinstance(left,(tuple,list)):
        assert len(left)==len(right)
        for a,b in zip(left,right):assert_equal(a,b)
    else:assert left==right


class Publications:
    def __init__(self,job,output,binding):
        self.job,self.output,self.binding=job,output,binding;self.generation=0
        self.last_publication=None;self.last_ack=time.monotonic();self.latest=None;self.last_acked=0
        self.timeline=[]
        signal.signal(signal.SIGALRM,signal.SIG_DFL);signal.setitimer(signal.ITIMER_REAL,800)
        (job/'prediction-checkpoints').mkdir(exist_ok=True);(job/'prediction-acks').mkdir(exist_ok=True)

    def check(self):
        if self.latest:
            path=self.job/'prediction-acks'/f'{self.generation:06}.json'
            if path.exists():
                ack=read_json(path);assert ack['checkpoint_bundle']==self.latest
                if self.last_acked!=self.generation:
                    self.last_ack=ack['server_committed_monotonic'];self.last_acked=self.generation
                    assert self.last_ack<=time.monotonic()
                    signal.setitimer(signal.ITIMER_REAL,max(.001,800-(time.monotonic()-self.last_ack)))
                    self.timeline.append({'generation':self.generation,'ACK_monotonic':self.last_ack})
                    atomic_json(self.output/'recovery-timeline.json',{'records':self.timeline,'hard_gap_seconds':800})
        if time.monotonic()-self.last_ack>740:
            raise TimeoutError('No verified complete local/server recovery point within740s; stop before800s')

    def publish(self,state,model,opt,force=False):
        self.check()
        if not force and self.last_publication is not None and time.monotonic()-self.last_publication<540:return
        self.generation+=1;folder=self.job/'prediction-checkpoints';path=folder/f'{self.generation:06}.pt'
        payload={'schema':'HS1_prediction_complete_state_v1','binding':self.binding,'state':copy.deepcopy(state),
            'model':model.state_dict(),'optimizer':opt.state_dict(),'RNG':capture_rng(),'generation':self.generation}
        save_torch(path,payload)
        package=folder/f'{self.generation:06}.zip'
        descriptor={'generation':self.generation,'checkpoint_sha256':sha256(path),'checkpoint_bytes':path.stat().st_size,
                    'binding':self.binding,'optimizer_steps':state['optimizer_steps'],'epoch':state['epoch'],'cursor':state['cursor']}
        with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
            archive.write(path,'state.pt');archive.writestr('descriptor.json',json.dumps(descriptor,sort_keys=True))
        self.latest={'generation':self.generation,'relative_path':package.relative_to(self.job).as_posix(),
            'bytes':package.stat().st_size,'sha256':sha256(package),'descriptor':descriptor}
        self.last_publication=time.monotonic();self.progress(state)

    def progress(self,state,extra=None):
        atomic_json(self.job/'progress.json',{'at':utcnow(),'case':'HS1_prediction_train','complete':False,
            'variant':state['variant'],'epoch':state['epoch'],'BO3_cursor':state['cursor'],
            'optimizer_steps':state['optimizer_steps'],'scientific_PPO_credit':0,'checkpoint_bundle':self.latest,**(extra or {})})

    def final_ack(self,state):
        self.publish(state,self.model,self.opt,force=True)
        while self.last_acked!=self.generation:
            self.check();time.sleep(1)
        assert self.generation>=2


def load_inputs(p):
    for ref in [p['protocol'],p['data_index'],p['training_deck_prior']]:assert sha256(ROOT/ref['path'])==ref['sha256']
    index=read_json(ROOT/p['data_index']['path']);assert index['schema']=='HS1_public_input_private_target_v2'
    rows=[row for row in index['sources'] if row['status']=='aligned']
    assert set(r['partition'] for r in rows)<={'train','validation'}
    decks=[row['cards'] for row in read_json(ROOT/p['training_deck_prior']['path'])['decks']]
    return rows,decks


def profile(p,job,output,rows,decks):
    byid={r['episode_id']:r for r in rows};row=byid[p['profile_episode_ids'][0]];began=time.monotonic()
    frames=read_bo3(ROOT,row,decks);prepare_seconds=time.monotonic()-began
    torch.manual_seed(2026111504);model=HandOutcomeModel();opt=optimizer(model);checks=[];seconds=[]
    for point in range(2):
        began=time.monotonic();train_bo3(model,opt,frames,'history',2026111501,point);seconds.append(time.monotonic()-began)
        before={'model':copy.deepcopy(model.state_dict()),'optimizer':copy.deepcopy(opt.state_dict()),'RNG':capture_rng()}
        path=output/f'cold-{point}.pt';save_torch(path,before)
        train_bo3(model,opt,frames,'history',2026111501,point+10)
        warm={'model':copy.deepcopy(model.state_dict()),'optimizer':copy.deepcopy(opt.state_dict()),'RNG':capture_rng()}
        nextpath=output/f'cold-next-{point}.pt'
        child=subprocess.run([sys.executable,'-B',__file__,'--cold-next',str(job/'parameters.json'),str(path),str(nextpath),str(point+10)],
            capture_output=True,text=True,check=True,timeout=180)
        cold_next=torch.load(nextpath,map_location='cpu',weights_only=False)
        assert_equal(warm,cold_next)
        changed=sum(not torch.equal(before['model'][k],warm['model'][k]) for k in before['model'])
        assert changed>0;checks.append({'point':point+1,'separate_process_cold_restore':True,'model_Adam_all_RNG_and_nextstep_exact':True,'changed_parameter_tensors':changed})
    timings=[]
    for eid in p['profile_episode_ids']:
        began=time.monotonic();sample=read_bo3(ROOT,byid[eid],decks);preparation=time.monotonic()-began
        began=time.monotonic();train_bo3(model,opt,sample,'history',2026111501,99);update=time.monotonic()-began
        began=time.monotonic();evaluate_bo3(model,sample,'history',2026111502);evaluation=time.monotonic()-began
        timings.append({'episode_id':eid,'frames':len(sample),'prepare_seconds':preparation,'train_seconds':update,'evaluation_seconds':evaluation})
    result={'at':utcnow(),'case':'HS1_prediction_profile','complete':True,'accepted':True,
        'fixture_episode':row['episode_id'],'frames':len(frames),'parameters':sum(t.numel() for t in model.parameters()),
        'prepare_BO3_seconds':prepare_seconds,'train_BO3_seconds':seconds,'two_cold_points':checks,
        'engineering_only':True,'supervised_training_credit':0,'PPO_credit':0,'throughput_BO3':timings,
        'training_source_hashes':p['training_source_hashes']}
    assert result['parameters']==117412
    atomic_json(output/'metrics.json',result);return result


def train(p,job,output,rows,decks):
    variant=p['variant'];assert variant in ('state','history')
    train_rows=[r for r in rows if r['partition']=='train'];validation=[r for r in rows if r['partition']=='validation']
    byid={r['episode_id']:r for r in train_rows}
    torch.manual_seed(2026111504);random.seed(2026111501);np.random.seed(2026111501)
    model=HandOutcomeModel();opt=optimizer(model)
    binding={key:p[key] for key in ('protocol','data_index','training_deck_prior','training_source_hashes')}
    binding['variant']=variant
    state={'variant':variant,'epoch':0,'cursor':0,'optimizer_steps':0,'validation_cursor':0,'validation_rows':[],
           'epochs':[],'best_composite':float('inf'),'best_epoch':None,'training_class_fractions':[]}
    if p.get('resume'):
        ref=p['resume'];assert sha256(ROOT/ref['path'])==ref['sha256']
        full=torch.load(ROOT/ref['path'],map_location='cpu',weights_only=False);assert full['binding']==binding
        state=full['state'];model.load_state_dict(full['model']);opt.load_state_dict(full['optimizer']);restore_rng(full['RNG'])
    publication=Publications(job,output,binding);publication.model=model;publication.opt=opt
    publication.publish(state,model,opt,force=True)
    while state['epoch']<5:
        order=sorted(byid);random.Random(seed_for(2026111501,state['epoch'])).shuffle(order)
        while state['cursor']<len(order):
            if time.time()>p['work_deadline_unix']-180:break
            publication.check();row=byid[order[state['cursor']]];frames=read_bo3(ROOT,row,decks)
            train_bo3(model,opt,frames,variant,2026111501,state['epoch'])
            if state['epoch']==0:
                counts=Counter(f['value_target'] for f in frames)
                state['training_class_fractions'].append([counts[i]/len(frames) for i in range(3)])
            state['cursor']+=1;state['optimizer_steps']+=1
            publication.publish(state,model,opt);publication.progress(state)
        if state['cursor']!=len(order):break
        while state['validation_cursor']<len(validation):
            if time.time()>p['work_deadline_unix']-180:break
            publication.check();row=validation[state['validation_cursor']];frames=read_bo3(ROOT,row,decks)
            metrics=evaluate_bo3(model,frames,variant,2026111502);metrics.update(episode_id=row['episode_id'],deck_hashes=row['source']['deck_hashes'])
            state['validation_rows'].append(metrics);state['validation_cursor']+=1
            publication.publish(state,model,opt);publication.progress(state)
        if state['validation_cursor']!=len(validation):break
        metrics={'epoch':state['epoch']+1,'hand_nll':mean_metric(state['validation_rows'],'hand_nll'),
            'value_nll':mean_metric(state['validation_rows'],'value_nll'),'value_brier':mean_metric(state['validation_rows'],'value_brier')}
        if metrics['hand_nll'] is None:raise ValueError('No validation hand targets covered by the public proposal')
        metrics['selection_composite']=metrics['hand_nll']/math.log(16)+metrics['value_nll']/math.log(3)
        state['epochs'].append(metrics)
        atomic_json(output/f"validation-epoch-{state['epoch']+1}.json",{'aggregate':metrics,'BO3':state['validation_rows']})
        save_torch(output/f"epoch-{state['epoch']+1}-model.pt",{'schema':MODEL_SCHEMA,'model':model.state_dict(),
            'feature_mode':variant,'epoch':state['epoch']+1,'binding':binding})
        save_torch(output/f"epoch-{state['epoch']+1}-complete-state.pt",{'schema':'HS1_prediction_complete_state_v1','binding':binding,
            'state':copy.deepcopy(state),'model':model.state_dict(),'optimizer':opt.state_dict(),'RNG':capture_rng()})
        if metrics['selection_composite']<state['best_composite']:
            state.update(best_composite=metrics['selection_composite'],best_epoch=state['epoch']+1)
            save_torch(output/'selected-model.pt',{'schema':MODEL_SCHEMA,'model':model.state_dict(),'feature_mode':variant,
                'selected_epoch':state['best_epoch'],'binding':binding})
            save_torch(output/'selected-complete-state.pt',{'schema':'HS1_prediction_complete_state_v1','binding':binding,
                'state':copy.deepcopy(state),'model':model.state_dict(),'optimizer':opt.state_dict(),'RNG':capture_rng()})
        state['epoch']+=1;state['cursor']=0;state['validation_cursor']=0;state['validation_rows']=[]
        publication.publish(state,model,opt,force=True)
    publication.final_ack(state)
    prior=np.mean(state['training_class_fractions'],axis=0)+1e-4;prior/=prior.sum()
    result={'at':utcnow(),'case':'HS1_prediction_train','complete':state['epoch']==5,'variant':variant,
        'optimizer_steps':state['optimizer_steps'],'epochs_completed':state['epoch'],'selected_epoch':state['best_epoch'],
        'validation_epochs':state['epochs'],'BO3_balanced_training_class_prior':prior.tolist(),
        'training_BO3':len(train_rows),'validation_BO3':len(validation),'test_BO3_opened':0,'PPO_credit':0,
        'latest_checkpoint_bundle':publication.latest,'two_complete_recovery_points_preserved':publication.generation>=2}
    atomic_json(output/'metrics.json',result);return result


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);output=ROOT/p['output_folder'];output.mkdir(parents=True,exist_ok=True)
    assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv'
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    rows,decks=load_inputs(p)
    result=profile(p,job,output,rows,decks) if p['case']=='HS1_prediction_profile' else train(p,job,output,rows,decks)
    atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for path in output.rglob('*'):
            if path.is_file():archive.write(path,path.relative_to(ROOT).as_posix())


if __name__=='__main__':
    if sys.argv[1]=='--cold-next':
        torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
        p=read_json(sys.argv[2]);rows,decks=load_inputs(p)
        row=next(r for r in rows if r['episode_id']==p['profile_episode_ids'][0])
        frames=read_bo3(ROOT,row,decks);full=torch.load(sys.argv[3],map_location='cpu',weights_only=False)
        model=HandOutcomeModel();model.load_state_dict(full['model']);opt=optimizer(model);opt.load_state_dict(full['optimizer']);restore_rng(full['RNG'])
        train_bo3(model,opt,frames,'history',2026111501,int(sys.argv[5]))
        save_torch(Path(sys.argv[4]),{'model':model.state_dict(),'optimizer':opt.state_dict(),'RNG':capture_rng()})
    else:main()
