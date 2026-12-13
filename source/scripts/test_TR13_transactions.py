"""Numerical proof: interruption after positive Adam steps equals uninterrupted work."""
import copy
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import numpy as np
import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab import ppo_transaction as tx
from ptcg_lab.rl_core import rng_state, restore_rng
from ptcg_lab.framework_v2_training import NativeCheckpoints,ensure_two_points


def exact(a,b):
    if torch.is_tensor(a):return torch.equal(a,b)
    if isinstance(a,np.ndarray):return np.array_equal(a,b)
    if isinstance(a,dict):return a.keys()==b.keys() and all(exact(a[k],b[k]) for k in a)
    if isinstance(a,(list,tuple)):return type(a)==type(b) and len(a)==len(b) and all(exact(x,y) for x,y in zip(a,b))
    return a==b


def setup():
    torch.manual_seed(19);np.random.seed(23);random.seed(29)
    model=torch.nn.Sequential(torch.nn.Linear(3,5),torch.nn.Dropout(.2),torch.nn.Linear(5,1))
    opt=torch.optim.Adam(model.parameters(),lr=.001)
    return model,opt,tx.begin(list(range(11)),np.arange(11,dtype=np.float32),np.arange(11,dtype=np.float32)/7,4)


def step(model,opt,state):
    chosen=tx.next_batch(state,2)
    x=torch.tensor([[i/11,random.random(),float(np.random.random())] for i in chosen],dtype=torch.float32)
    loss=(model(x).flatten()-torch.as_tensor(state['returns'][chosen])).square().mean()
    opt.zero_grad(set_to_none=True);loss.backward();opt.step()
    tx.acknowledge(state,chosen,{'skipped_for_kl':False,'loss':float(loss.detach())},2,5)


def finish(path):
    saved=torch.load(path,map_location='cpu',weights_only=False)
    model,opt,_=setup();model.load_state_dict(saved['model']);opt.load_state_dict(saved['optimizer']);restore_rng(saved['rng'])
    state=saved['partial'];tx.validate(state,11,2)
    while not state['finished']:step(model,opt,state)
    torch.save({'model':model.state_dict(),'optimizer':opt.state_dict(),'rng':rng_state(),'partial':state},str(path)+'.finished')


def main():
    if len(sys.argv)>1:
        finish(Path(sys.argv[1]));return
    m,o,t=setup()
    while not t['finished']:step(m,o,t)
    expected={'model':copy.deepcopy(m.state_dict()),'optimizer':copy.deepcopy(o.state_dict()),'rng':rng_state(),'partial':copy.deepcopy(t)}
    results=[]
    (ROOT/'tmp').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='tr13-cursor-',dir=ROOT/'tmp') as directory:
        folder=Path(directory)
        assert folder.resolve().is_relative_to((ROOT/'tmp').resolve())
        for cut in (1,2,3,4,5):
            m,o,t=setup()
            for _ in range(cut):step(m,o,t)
            path=folder/f'cut-{cut}.pt'
            torch.save({'model':m.state_dict(),'optimizer':o.state_dict(),'rng':rng_state(),'partial':t},path)
            subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(path)],check=True,capture_output=True)
            got=torch.load(str(path)+'.finished',weights_only=False)
            assert exact(expected,got),cut
            results.append({'positive_optimizer_steps_before_interruption':cut,'fresh_process_exact':True})
        profile=json.loads((ROOT/'research/autonomy/framework-v2-checkpoint-cadence.json').read_text(encoding='utf-8'))
        out=folder/'native-test-run';out.mkdir();prefix=out/'archive-prefix.json';prefix.write_text('{}',encoding='utf-8')
        import hashlib
        spec={'prefix_path':'archive-prefix.json','prefix_sha256':hashlib.sha256(prefix.read_bytes()).hexdigest()}
        backend=NativeCheckpoints(out,1,profile,capacity_root=folder,hard_bytes=2**30,rate=64*2**20)
        m,o,t=setup()
        for revision in (0,1):
            if revision:step(m,o,t)
            value={'model':m.state_dict(),'optimizer':o.state_dict(),'rng':rng_state(),'partial_ppo':copy.deepcopy(t),
                   'version':15,'trained_decisions':112729,'next_series_id':700,
                   'unique_PPO_trained_decisions':106935,'archive_state':{'live_expected':[]},
                   'archive_origin_prefix_sha256':spec['prefix_sha256']}
            backend.save(value,spec,{'snapshots':[]},model_revision=revision)
            if revision==0:
                assert len(backend.bridge.checkpoints.points)==1
                ensure_two_points(backend,lambda:backend.save(value,spec,{'snapshots':[]},model_revision=revision))
                assert len(backend.bridge.checkpoints.points)==2
            saved,_=backend.restore()
            assert exact(saved['model'],value['model']) and exact(saved['optimizer'],value['optimizer'])
            assert exact(saved['rng'],value['rng']) and exact(saved['partial_ppo'],value['partial_ppo'])
        index=json.loads((out/'recovery-v2.json').read_text(encoding='utf-8'))
        assert len(index['points'])==2
        assert index['points'][0]['model']['object']['sha256']!=index['points'][1]['model']['object']['sha256']
        assert all(p['cursor']['version']==15 for p in index['points'])
        from ptcg_lab.tr13_source import read_full
        from ptcg_lab.io import sha256
        source_value,source_point,source_map=read_full(out,out.name,1,sha256(out/'recovery-v2.json'))
        assert source_point==index['points'][-1]
        assert exact(source_value['model'],m.state_dict()) and source_map
        prefix.unlink();backend.restore()
        assert prefix.read_bytes()==b'{}'
        backend.close()
        results.append({'same_scientific_version_different_model_revision':True,'two_reliable_points':True,'scientific_decision_credit_unchanged':True})
    dest=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030/transaction-tests.json'
    dest.write_text(json.dumps({'scope':'CPU synthetic Adam/dropout transaction and v2 storage; real v15 CUDA acceptance still required','passed':len(results),'results':results},indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':len(results),'report':str(dest)}))


if __name__=='__main__':main()
