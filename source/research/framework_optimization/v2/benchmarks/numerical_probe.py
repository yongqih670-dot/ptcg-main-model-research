"""Diagnose strict cross-process FP32 parity on two complete recorded BO3s.

This is a disposable numerical fixture, not a training-volume experiment or
throughput benchmark. Hyperparameters and minibatch256 remain unchanged.
"""
import argparse,json,os,sys,time,subprocess
from pathlib import Path
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2]

def child(mode,replica):
    if mode=='deterministic':os.environ['MKL_CBWR']='COMPATIBLE'
    sys.path[:0]=[str(ROOT),str(V2/'source'),str(V2.parent/'benchmarks')]
    import torch,numpy as np,psutil
    import pipeline
    from common import real_fixture
    from ptcg_lab.rl_core import UNUSED,optimizer_for,gae,ppo_step
    torch.set_num_threads(2);torch.set_num_interop_threads(1);psutil.Process().cpu_affinity(psutil.Process().cpu_affinity()[-3:])
    if mode=='deterministic':
        torch.use_deterministic_algorithms(True);torch.backends.mkldnn.deterministic=True
        torch.autograd.set_multithreading_enabled(False)
    spec=json.loads((V2/'reports/FIXTURE.json').read_text(encoding='utf-8'));parent=pipeline.load_original(spec['parent'])
    actor,features,_,_=real_fixture()
    for name,p in actor.named_parameters():
        if name.startswith(UNUSED):p.requires_grad_(False)
    actor.load_state_dict(parent['model'],strict=True);settings=spec['ppo']
    optimizer=optimizer_for(actor,settings['actor_learning_rate'],settings['value_head_learning_rate']);optimizer.load_state_dict(parent['optimizer'])
    decisions=[]
    for row in spec['trajectories'][:2]:
        tape=pipeline.load_original(row);decisions.extend(tape['decisions'])
    pipeline.restore_local_rng(tape['rng_after']);before=pipeline.tensor_digest({'model':actor.state_dict(),'optimizer':optimizer.state_dict()})
    before_rng=pipeline.tensor_digest(pipeline.rng_state())
    adv,ret=gae(decisions,settings['gamma'],settings['gae_lambda']);adv=(adv-adv.mean())/(adv.std()+1e-8);logs=[]
    began=time.monotonic()
    for epoch in range(settings['epochs']):
        indices=np.random.permutation(len(decisions))
        for offset in range(0,len(indices),settings['minibatch_initial']):
            pipeline.guard();chosen=indices[offset:offset+settings['minibatch_initial']]
            metric=ppo_step(actor,optimizer,[decisions[i] for i in chosen],adv[chosen],ret[chosen],features.b.STOP,
                clip=settings['clip'],entropy_coef=settings['entropy_coefficient'],value_coef=settings['value_loss_coefficient'],
                max_grad_norm=settings['max_grad_norm'],target_kl=settings['target_kl'],normalize_advantages=False)
            logs.append(metric)
            if metric['skipped_for_kl']:raise ValueError('Probe KL skipped; investigate before interpretation')
    folder=V2/'reports/numerical-probe';folder.mkdir(exist_ok=True)
    value={'model':actor.state_dict(),'optimizer':optimizer.state_dict()};torch.save(value,folder/f'{mode}-{replica}.pt')
    report=dict(mode=mode,replica=replica,complete_BO3=2,decisions=len(decisions),optimizer_steps=len(logs),scientific_decision_credit=0,
        before_digest=before,before_RNG_digest=before_rng,final_digest=pipeline.tensor_digest(value),
        deterministic_algorithms=torch.are_deterministic_algorithms_enabled(),autograd_multithreading=torch.autograd.is_multithreading_enabled(),seconds=time.monotonic()-began,steps=logs)
    (folder/f'{mode}-{replica}.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in report.items() if k!='steps'}),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--child',choices=['default','deterministic']);p.add_argument('--replica',type=int,default=0);a=p.parse_args()
    if a.child:return child(a.child,a.replica)
    for mode in ('default','deterministic'):
        for replica in (0,1):
            c=subprocess.run([sys.executable,'-B',str(Path(__file__)),'--child',mode,'--replica',str(replica)])
            if c.returncode:raise RuntimeError('Numerical probe failed')
    folder=V2/'reports/numerical-probe';out={}
    for mode in ('default','deterministic'):
        x,y=[json.loads((folder/f'{mode}-{n}.json').read_text(encoding='utf-8')) for n in (0,1)]
        out[mode]=dict(initial_exact=x['before_digest']==y['before_digest'],RNG_exact=x['before_RNG_digest']==y['before_RNG_digest'],final_exact=x['final_digest']==y['final_digest'])
    (folder/'RESULT.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print(json.dumps(out))
if __name__=='__main__':main()
