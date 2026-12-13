"""Independent examples, real BO3 transport, zero-head and inherited-state gates."""
import copy,json,random
import numpy as np
import torch
from .control import ROOT,atomic,read,sha
from .features import Consequences,deficit,DIM,Features
from .model import build
from .worker import Engine,atomic_torch
from ptcg_lab.rl_core import RLFeatures,choose_decision,evaluate_decisions,optimizer_for,UNUSED,rng_state,restore_rng
from ptcg_lab.rl_collector import collect_series
from ptcg_lab.rl_sampling import CPUActorRNG
from ptcg_lab.public_agent import PublicRuleAgent
from .exact_state import exact_state


def verify(run,parent,actor,features,optimizer,guard):
    # Exact expected examples are written independently of feature extraction.
    assert deficit([1,1,0],[1])==2
    assert deficit([1,1,0],[1,1])==1
    assert deficit([1,1,0],[1,1,3])==0
    assert deficit([0,0],[2,3])==0
    assert deficit([1,1],[3,3])==2
    for name,p in actor.base.state_dict().items():assert torch.equal(p.cpu(),parent['model'][name]),name
    old=optimizer.state_dict()
    assert len(old['param_groups'])==3 and len(old['state'])==len(parent['optimizer']['state'])==97
    for key,value in parent['optimizer']['state'].items():
        for field,v in value.items():
            actual=old['state'][key][field]
            if torch.is_tensor(v):assert torch.equal(actual.cpu(),v)
            else:assert actual==v
    for i in (0,1):assert old['param_groups'][i]==parent['optimizer']['param_groups'][i]
    # Feature examples: printed attack cost of Ogerpon is GGG; one basic G
    # turns 2-unit gap into 1-unit gap; no complete legality claim is populated.
    def pokemon(cid,serial,units=()):
        return {'id':cid,'serial':serial,'energies':list(units),'energyCards':[{'id':1,'serial':100+i} for i in range(len(units))],
                'tools':[]}
    me={'hand':[{'id':1,'serial':900},{'id':1,'serial':901}],
        'active':[pokemon(96,20,[1])],'bench':[pokemon(150,21,[])]}
    obs={'current':{'yourIndex':0,'players':[me,{'active':[pokemon(92,22)],'bench':[]}],
                    'energyAttached':False,'stadium':[]},'select':{'option':[{'type':8,'area':2,'index':0,'inPlayArea':4,'inPlayIndex':0}]},'logs':[]}
    v,k,r=features.extra.one(obs,obs['select']['option'][0],[])
    assert r=='supported' and np.array_equal(v[2:6],np.array([2/8,1/8,1/8,0],np.float32))
    assert np.array_equal(v[18:21],np.array([0,0,0],np.float32))
    assert not k[29] and not k[30]
    special=copy.deepcopy(obs);special['current']['players'][0]['active'][0]['energyCards']=[{'id':1080,'serial':9}]
    assert features.extra.one(special,special['select']['option'][0],[])[2]!='supported'
    # Known Wild Growth doubles G. Independently expected effective quantities.
    wild=copy.deepcopy(obs);wild['current']['players'][0]['bench'].append(pokemon(710,23))
    wild['current']['players'][0]['active'][0]['energies']=[1,1]
    v,k,r=features.extra.one(wild,wild['select']['option'][0],[])
    assert r=='supported' and np.array_equal(v[2:6],np.array([1/8,0,1/8,1],np.float32))
    deck=list(map(int,(ROOT/'source/agents/frozen/ppo-zero-anchor/deck.csv').read_text().split()))
    cpu=copy.deepcopy(actor).cpu().eval();cpu.requires_grad_(False);base=cpu.base
    rawfeatures=RLFeatures(ROOT/'source/agents/frozen/ppo-zero-anchor')
    spec=next(s for s in read(ROOT/'configs/opponents.json') if s['id']=='ppo')
    stream=CPUActorRNG(parent['cpu_sampler_rng']);observations=[];witness=[];pending_witness=None
    def chooser(model,feat,observation,tracker,forced,greedy=False):
        nonlocal pending_witness
        guard()
        if pending_witness:
            old_pk,expected=pending_witness;cur=observation['current'];seat=cur['yourIndex']
            target=next((pk for pk in cur['players'][seat]['active']+cur['players'][seat]['bench'] if pk and pk['serial']==old_pk),None)
            if target is not None:
                witness.append({'serial':old_pk,'expected_effective_energy_count':expected,'observed':len(target['energies']),
                                'passed':len(target['energies'])==expected})
            pending_witness=None
        if observation['select']['minCount']!=observation['select']['maxCount'] or len(observation['select']['option'])>1:
            if len(observations)<120:observations.append(copy.deepcopy(observation))
        # Force a supported manual attachment only in this engineering witness
        # trajectory. Its recorded probability is never used as PPO training.
        for i,o in enumerate(observation['select']['option']):
            v,k,reason=feat.extra.one(observation,o,[])
            if reason=='supported' and len(witness)<3:
                me=observation['current']['players'][observation['current']['yourIndex']]
                pk=me['active' if o['inPlayArea']==4 else 'bench'][o['inPlayIndex']]
                pending_witness=(pk['serial'],len(pk['energies'])+int(v[28]*2))
                return [i],None
        return stream.choose(model,feat,observation,tracker,forced,greedy)
    engine=Engine(run);fixture=[]
    try:
        for sid in range(2):
            opponent=PublicRuleAgent(spec,1-sid%2,4000+sid)
            trajectories,summary=collect_series(engine,cpu,features,deck,opponent,sid%2,sid,'8',control=guard,actor_chooser=chooser)
            fixture.extend(d for t in trajectories for d in t['decisions'])
            atomic(run/f'engineering-BO3-{sid}.json',summary)
    finally:engine.close()
    if not witness or not all(w['passed'] for w in witness):raise ValueError('Official visible attachment witness failed/missing')
    # Test the complete conditional feature replay, not just final network rows.
    logp_error=value_error=0.;hidden_tests=0
    for ob in observations[:48]:
        tracker=features.Tracker(deck);tracker.update(ob)
        if ob['select']['maxCount']==0:continue
        rows,mapping=features.make(ob,tracker,0,[])
        base_rows,_=rawfeatures.make(ob,tracker,0,[])
        torch.testing.assert_close(torch.from_numpy(rows[:,:features.b.OBS_SIZE]),torch.from_numpy(base_rows),atol=0,rtol=0)
        with torch.no_grad():
            a=base.forward_eval(torch.from_numpy(base_rows));b=cpu.forward_eval(torch.from_numpy(rows))
        for x,y in zip(a,b):torch.testing.assert_close(x,y,atol=0,rtol=0)
        dirty=copy.deepcopy(ob);dirty['oracle']={'hand':[999]*10,'prizes':[2,3],'deck_order':[1,2]};dirty['future_rewards']=[-1,1]
        # Opponent hidden hand is absent in the legal view; injecting its truth
        # must not affect this actor's public representation.
        seat=dirty['current']['yourIndex'];dirty['current']['players'][1-seat]['hand']=[{'id':1,'serial':800000+i} for i in range(dirty['current']['players'][1-seat]['handCount'])]
        dirty_rows,_=features.make(dirty,tracker,0,[])
        if not np.array_equal(rows,dirty_rows):raise ValueError('Invisible truth changed feature encoding')
        hidden_tests+=1
    fixture=fixture[:48]
    if len(fixture)<48:raise ValueError('Insufficient real conditional decisions')
    with torch.no_grad():a=evaluate_decisions(cpu,fixture,features.b.STOP);b=evaluate_decisions(actor,fixture,features.b.STOP)
    logp_error=float((a[0]-b[0].cpu()).abs().max());value_error=float((a[1]-b[1].cpu()).abs().max())
    if logp_error>1e-4 or value_error>2e-4:raise ValueError('Zero residual CPU/CUDA parity failed')
    # Use a real visible attachment state. The first rollout decisions may all
    # follow the engineering forced witness, leaving no attachment support.
    probe=None
    for observation in observations:
        if observation['select']['minCount']!=1 or observation['select']['maxCount']!=1:continue
        tracker=features.Tracker(deck);tracker.update(observation)
        rows,mapping=features.make(observation,tracker,0,[])
        extra=rows[:,features.b.OBS_SIZE:].reshape(len(rows),64,64)
        mask=features.field(rows[0,:features.b.OBS_SIZE],'opt_mask')
        targets=[int(mapping[0,j]) for j in range(63) if mask[j] and extra[0,j,0]]
        if targets:
            probe=[{'steps':[dict(rows=rows,mapping=mapping,n=len(observation['select']['option']),target=targets[0])]}];break
    if probe is None:raise ValueError('No actual visible supported attachment state for gradient gate')
    original_forward=actor.base.forward_eval
    def balanced(rows):
        scores,values=original_forward(rows)
        legal=rows[:,features.b.OFFSETS['opt_mask'][0]:features.b.OFFSETS['opt_mask'][1]]!=0
        return (scores*0).masked_fill(~legal,-1e9),values
    # Balanced-logit derivative probe avoids numerical saturation and tests the
    # actual actor-head wiring. It changes no weights or PPO configuration.
    actor.base.forward_eval=balanced
    logps,values,_=evaluate_decisions(actor,probe,features.b.STOP)
    head=list(actor.residual.parameters())
    value_gradients=torch.autograd.grad(values.sum(),head,allow_unused=True,retain_graph=True)
    assert all(g is None for g in value_gradients),'Residual leaked into blind critic'
    policy_gradients=torch.autograd.grad(logps.mean(),head,allow_unused=True)
    actor.base.forward_eval=original_forward
    policy_head_norm=float(sum(g.detach().double().square().sum() for g in policy_gradients if g is not None).sqrt()) if any(g is not None for g in policy_gradients) else 0.
    if actor.arm=='B0':assert all(g is None for g in policy_gradients)
    elif policy_gradients[-2] is None or not policy_gradients[-2].abs().sum()>0:
        raise ValueError('Actual conditional probability does not train residual head')
    # Residual last layer gets a finite nonzero gradient immediately; first
    # layer receives it after a last-layer change. Critic never uses the head.
    x=torch.zeros((1,actor.base_width+64*64),device='cuda');extra=x[:,actor.base_width:].view(1,64,64)
    extra[0,0,0]=1;extra[0,0,2]=.5;extra[0,0,34]=1
    actor.zero_grad(set_to_none=True)
    actor.residual(extra).sum().backward()
    if not torch.isfinite(actor.residual[-1].weight.grad).all() or not actor.residual[-1].weight.grad.abs().sum()>0:raise ValueError('Head gradient missing')
    actor.zero_grad(set_to_none=True)
    for name,p in actor.base.named_parameters():
        if name.startswith(UNUSED):assert p.grad is None
    ref=atomic_torch(run/'correctness-fixture.pt',{'fixture':fixture,'observations':observations[:48]})
    result={'passed':True,'full_inherited_tensor_count':len(parent['model']),'full_old_optimizer_states':97,
        'old_optimizer_groups_exact':True,'initial_zero_residual_CPU_logits_value_exact':True,
        'CPU_CUDA_logp_max_error':logp_error,'CPU_CUDA_value_max_error':value_error,
        'hidden_truth_perturbation_cases':hidden_tests,'official_attachment_witnesses':witness,
        'manual_energy_cost_cases_passed':True,'special_modifier_unknown_passed':True,
        'balanced_control_policy_head_gradient_l2':policy_head_norm,'B0_residual_disabled':actor.arm=='B0','head_function_gradient_nonzero':True,'fixture':ref,'coverage':dict(features.coverage),
        'engineering_B03':2,'scientific_optimizer_steps':0,'scientific_volume_credit':0}
    atomic(run/'metrics.json',result);atomic(ROOT/'reports/correctness.json',result)
