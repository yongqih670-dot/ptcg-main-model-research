"""Full PF1 model/Adam/RNG/pending/partial state using the accepted ACK codec."""
from pathlib import Path
import copy,json,os,random,signal,sys,time,zipfile
import numpy as np
import torch
from .io import atomic_json,read_json,sha256,utcnow
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from hs1_prediction_worker import Publications as AcceptedPublications,save_torch

def capture_rng():return {'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state(),'cuda':torch.cuda.get_rng_state_all() if torch.cuda.is_initialized() else []}
def restore_rng(rng):
    random.setstate(rng['python']);np.random.set_state(rng['numpy']);torch.set_rng_state(rng['torch'])
    if rng['cuda']:torch.cuda.set_rng_state_all(rng['cuda'])

class Publications(AcceptedPublications):
    def __init__(self,job,output,binding,model,opt,stream):
        super().__init__(job,output,binding);self.model=model;self.opt=opt;self.stream=stream;self.phase='boundary';self.state=None
    def publish(self,state,model=None,opt=None,force=False):
        self.check()
        if not force and self.last_publication is not None and time.monotonic()-self.last_publication<240:return
        self.generation+=1;folder=self.job/'prediction-checkpoints';path=folder/f'{self.generation:06}.pt'
        rng=state['committed_rng'] if self.phase=='sampling' else capture_rng()
        stream=state['committed_cpu_sampler_rng'] if self.phase=='sampling' else self.stream.state()
        payload={'schema':'PF1_complete_recovery_v1','binding':self.binding,'state':copy.deepcopy(state),'model':self.model.state_dict(),'optimizer':self.opt.state_dict(),'RNG':rng,'CPU_sampler_RNG':stream,'generation':self.generation,'sampling_active_partial_BO3_not_adopted':self.phase=='sampling'}
        save_torch(path,payload);package=path.with_suffix('.zip')
        descriptor={'generation':self.generation,'checkpoint_sha256':sha256(path),'checkpoint_bytes':path.stat().st_size,'binding':self.binding,'optimizer_steps':state['optimizer_steps'],'epoch':state['version'],'cursor':state['cursor'],'effective_unique':state['effective_unique'],'partial_PPO':None if state['partial_PPO'] is None else {k:state['partial_PPO'][k] for k in ('epoch','offset')},'all_RNG_streams_and_complete_pending_inputs':True}
        with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:z.write(path,'state.pt');z.writestr('descriptor.json',json.dumps(descriptor,sort_keys=True))
        self.latest={'generation':self.generation,'relative_path':package.relative_to(self.job).as_posix(),'bytes':package.stat().st_size,'sha256':sha256(package),'descriptor':descriptor};self.last_publication=time.monotonic();self.progress(state)
    def progress(self,state,extra=None):
        partial=state['partial_PPO'];atomic_json(self.job/'progress.json',{'at':utcnow(),'case':'PF1_train','complete':False,'arm':self.binding['arm'],'engineering_only':self.binding['engineering_only'],'effective_unique':state['effective_unique'],'target_effective_unique':163840,'pending_complete_decisions':len(state['pending']),'optimizer_steps':state['optimizer_steps'],'BO3_cursor':state['cursor'],'version':state['version'],'partial_PPO':None if partial is None else {'epoch':partial['epoch'],'offset':partial['offset'],'first_epoch_covered':len(partial['covered'])},'checkpoint_bundle':self.latest,'rollout_objects':state.get('rollouts_manifest',[]),**(extra or {})})
    def await_ack(self):
        while self.last_acked!=self.generation:self.check();time.sleep(.25)
    def final_ack(self,state):self.publish(state,force=True);self.await_ack();assert self.generation>=2
