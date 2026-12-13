"""Reuse the accepted800s full-recovery ACK protocol for larger predictors."""
import copy,os,random,time,zipfile,json
import numpy as np
import torch
from scripts.hs1_prediction_worker import Publications as AcceptedPublications,save_torch
from .io import atomic_json,sha256,utcnow


def capture_rng():
    return {'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state(),
            'CUDA':torch.cuda.get_rng_state_all() if torch.cuda.is_initialized() else []}


def restore_rng(value):
    random.setstate(value['python']);np.random.set_state(value['numpy']);torch.set_rng_state(value['torch'])
    if value['CUDA']:torch.cuda.set_rng_state_all(value['CUDA'])


def cpu_copy(value):
    if isinstance(value,torch.Tensor):return value.detach().cpu().clone()
    if isinstance(value,dict):return {k:cpu_copy(v) for k,v in value.items()}
    if isinstance(value,list):return [cpu_copy(v) for v in value]
    if isinstance(value,tuple):return tuple(cpu_copy(v) for v in value)
    return copy.deepcopy(value)


class Publications(AcceptedPublications):
    def __init__(self,*args):
        super().__init__(*args);self.durable_optimizer_steps=0;self.durable_hand_BO3=0;self.durable_value_BO3=0

    def check(self):
        old=self.last_acked;super().check()
        if self.last_acked!=old:
            self.durable_optimizer_steps=self.latest['descriptor']['optimizer_steps'];self.durable_hand_BO3=self.latest['descriptor']['hand_gradient_BO3'];self.durable_value_BO3=self.latest['descriptor']['value_gradient_BO3']

    def publish(self,state,model,opt,force=False):
        self.check()
        # The40MiB current+selected state needs more transfer margin than the
        # historical117k model. The reliable800s bound is unchanged.
        if not force and self.last_publication is not None and time.monotonic()-self.last_publication<400:return
        self.generation+=1;folder=self.job/'prediction-checkpoints';path=folder/f'{self.generation:06}.pt'
        payload={'schema':'HS2_prediction_complete_state_v1','binding':self.binding,'state':cpu_copy(state),
                 'model':cpu_copy(model.state_dict()),'optimizer':cpu_copy(opt.state_dict()),'RNG':capture_rng(),'generation':self.generation}
        save_torch(path,payload);package=folder/f'{self.generation:06}.zip'
        descriptor={'generation':self.generation,'checkpoint_sha256':sha256(path),'checkpoint_bytes':path.stat().st_size,
                    'binding':self.binding,'optimizer_steps':state['optimizer_steps'],'epoch':state['epoch'],'cursor':state['cursor'],'hand_gradient_BO3':state['hand_gradient_BO3'],'value_gradient_BO3':state['value_gradient_BO3']}
        with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
            archive.write(path,'state.pt');archive.writestr('descriptor.json',json.dumps(descriptor,sort_keys=True))
        self.latest={'generation':self.generation,'relative_path':package.relative_to(self.job).as_posix(),
                     'bytes':package.stat().st_size,'sha256':sha256(package),'descriptor':descriptor}
        self.last_publication=time.monotonic();self.progress(state)

    def progress(self,state,extra=None):
        atomic_json(self.job/'progress.json',{'at':utcnow(),'case':'HS2_prediction_train','complete':False,
          'variant':state['variant'],'epoch':state['epoch'],'BO3_cursor':state['cursor'],
          'optimizer_steps_live':state['optimizer_steps'],'optimizer_steps_durable':self.durable_optimizer_steps,
          'distinct_training_BO3_live':min(state['optimizer_steps'],state['training_BO3']),
          'distinct_training_BO3_durable':min(self.durable_optimizer_steps,state['training_BO3']),
          'hand_gradient_BO3_live':state['hand_gradient_BO3'],'value_gradient_BO3_live':state['value_gradient_BO3'],
          'hand_gradient_BO3_durable':self.durable_hand_BO3,'value_gradient_BO3_durable':self.durable_value_BO3,
          'verified_shared_wait_seconds_this_raw':state.get('verified_shared_wait_seconds_this_raw',0.),
          'scientific_PPO_credit':0,'checkpoint_bundle':self.latest,**(extra or {})})

    def await_current_ack(self,state):
        while self.last_acked!=self.generation:self.check();time.sleep(.25)
        self.progress(state)
