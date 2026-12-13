"""NV02 optimizer verification v2 (item 3) + arm-initial checks.

Names are mapped from REAL Parameter objects: a fresh optimizer is built,
the saved state_dict is loaded into it, and each param object in
opt.param_groups is mapped to its model name via identity. State comparison is
per-tensor (step / exp_avg / exp_avg_sq), not string comparison.

Counterexample self-tests (on perturbed clones) MUST fail:
  (a) value group and residual group swapped;
  (b) a momentum tensor modified at one hidden position.
"""
import gzip,json,sys
from pathlib import Path
import numpy as np
import torch
NV02=Path(__file__).resolve().parent
NV01=NV02.parent/'nv01_m1_overnight_20261031'
sys.path.insert(0,str(NV01/'source'))
from lm.control import read
from lm.model import build

PARENT=torch.load(NV01/'checkpoints'/'TR11_parent.pt',map_location='cpu',weights_only=False)
BUNDLE=NV01/'source'/'agents'/'frozen'/'ppo-zero-anchor'


def map_optimizer_names(model,optimizer):
    """Map each optimizer param object to its model parameter name via identity.
    Returns (names_in_group_order, group_lrs) or raises if any param is unknown
    or duplicated."""
    id2name={id(p):n for n,p in model.named_parameters()}
    names=[];lrs=[]
    for g in optimizer.param_groups:
        for p in g['params']:
            n=id2name.get(id(p))
            if n is None:raise ValueError('optimizer param not found in model (foreign object)')
            if n in names:raise ValueError('duplicate optimizer param mapping')
            names.append(n);lrs.append(g['lr'])
    return names,lrs


def per_tensor_state_compare(optimizer,saved_state):
    """Per-tensor comparison of the live optimizer state vs the saved
    state_dict (indices aligned by group construction order)."""
    rep=optimizer.state_dict()
    per=[]
    for idx,h in saved_state['state'].items():
        r=rep['state'].get(idx)
        entry={'index':int(idx)}
        if r is None:entry['missing']=True;per.append(entry);continue
        entry['step_equal']=int(h.get('step',0))==int(r.get('step',0))
        for k in ('exp_avg','exp_avg_sq'):
            if k in h and k in r:
                entry[k+'_equal']=bool(torch.equal(r[k].cpu(),h[k]))
                entry[k+'_max_abs_diff']=float((r[k].cpu().double()-h[k].double().cpu().abs().max())) if False else float((r[k].double().cpu()-h[k].double()).abs().max())
        per.append(entry)
    return per


def load_endpoint(arm,si=1):
    ref=read(NV01/'control'/f'nv-s{si}-{arm}-endpoint.json')
    path=NV01/ref['path']
    saved=torch.load(path,map_location='cpu',weights_only=False)
    return saved


def check_arm(arm,si=1,residual_lr=None,expect_res_lr=None):
    saved=load_endpoint(arm,si)
    actor,features,opt=build(PARENT,BUNDLE,saved['arm'],'cpu')
    opt.load_state_dict(saved['optimizer'])
    names,lrs=map_optimizer_names(actor,opt)
    res_names=[n for n in names if n.startswith('residual.')]
    val_names=[n for n in names if n.startswith('base.value_mlp.')]
    res_lrs=[lrs[i] for i,n in enumerate(names) if n.startswith('residual.')]
    val_lrs=[lrs[i] for i,n in enumerate(names) if n.startswith('base.value_mlp.')]
    per=per_tensor_state_compare(opt,saved['optimizer'])
    result={'arm':arm,'seed_index':si,
        'mapped_names':len(names),'no_foreign_or_duplicate':True,
        'residual_group':res_names,'residual_lrs':res_lrs,
        'value_tensor_count':len(val_names),
        'per_tensor_all_equal':all(e.get('step_equal',True) and e.get('exp_avg_equal',True) and e.get('exp_avg_sq_equal',True) for e in per),
        'per_tensor':per[:4]}
    if expect_res_lr is not None:
        result['residual_lr_as_expected']=all(abs(x-expect_res_lr)<1e-12 for x in res_lrs)
    return result


def structure_of(state_dict):
    return {'group_sizes':[len(g['params']) for g in state_dict['param_groups']],
        'group_lrs':[g['lr'] for g in state_dict['param_groups']]}

def structure_check(saved_state,live_opt):
    s=structure_of(saved_state);l={'group_sizes':[len(g['params']) for g in live_opt.param_groups],
        'group_lrs':[g['lr'] for g in live_opt.param_groups]}
    return {'match':s==l,'saved':s,'live':l}

def self_test():
    """Normal three-arm pass; counterexamples must fail against an independent
    canonical reference load."""
    results={}
    n1=check_arm('B0',1)
    n2=check_arm('M1',1,expect_res_lr=1e-5)
    results['normal_B0_pass']=n1['per_tensor_all_equal'] and n1['no_foreign_or_duplicate']
    results['normal_M1_pass']=n2['per_tensor_all_equal'] and n2.get('residual_lr_as_expected')
    results['normal_M1_residual_group']=n2['residual_group']==['residual.0.weight','residual.0.bias','residual.2.weight','residual.2.bias']
    saved=load_endpoint('M1',1)
    # canonical reference load
    ref_actor,_,ref_opt=build(PARENT,BUNDLE,'M1','cpu')
    ref_opt.load_state_dict(saved['optimizer'])
    # counterexample (a): value group and residual group SWAPPED before load
    import copy
    saved_sw=copy.deepcopy(saved)
    g=saved_sw['optimizer']['param_groups']
    saved_sw['optimizer']['param_groups']=[g[2],g[1],g[0]]
    sw_actor,_,sw_opt=build(PARENT,BUNDLE,'M1','cpu')
    detected=False;detail=None
    try:
        sw_opt.load_state_dict(saved_sw['optimizer'])
        struct=structure_check(saved['optimizer'],sw_opt)
        per_swap=per_tensor_state_compare(sw_opt,saved['optimizer'])
        detected=(not struct['match']) or any(
            not (e.get('exp_avg_equal',True) and e.get('exp_avg_sq_equal',True) and e.get('step_equal',True)) for e in per_swap)
        detail='post-load comparison'
    except ValueError as exc:
        detected=True;detail='torch group-size validation rejected the load: '+str(exc)[:120]
    results['counterexample_swap_detected']=detected
    results['counterexample_swap_detail']=detail
    # counterexample (b): hidden momentum modification before load
    saved2=copy.deepcopy(saved)
    idx=sorted(saved2['optimizer']['state'].keys())[40]
    saved2['optimizer']['state'][idx]['exp_avg'][0,0]+=1e-3
    a2,_,o2=build(PARENT,BUNDLE,'M1','cpu')
    o2.load_state_dict(saved2['optimizer'])
    per2=per_tensor_state_compare(o2,saved['optimizer'])
    results['counterexample_hidden_momentum_detected']=any(
        not (e.get('exp_avg_equal',True) and e.get('exp_avg_sq_equal',True)) for e in per2)
    results['ALL_OK']=(results['normal_B0_pass'] and results['normal_M1_pass'] and results['normal_M1_residual_group']
        and results['counterexample_swap_detected'] and results['counterexample_hidden_momentum_detected'])
    return results


@torch.no_grad()
def initial_policy_checks(rows):
    b0,_,_=build(PARENT,BUNDLE,'B0','cpu')
    m1o,_,_=build(PARENT,BUNDLE,'M1','cpu')
    m1lr,_,o_lr=build(PARENT,BUNDLE,'M1','cpu')
    o_lr.param_groups[-1]['lr']=1e-3
    ob=b0.forward_eval(torch.from_numpy(rows))
    om=m1o.forward_eval(torch.from_numpy(rows))
    ol=m1lr.forward_eval(torch.from_numpy(rows))
    return {'M1o_initial_output_bitwise_equals_B0':all(torch.equal(a,b) for a,b in zip(ob,om)),
        'M1LR_initial_output_bitwise_equals_B0':all(torch.equal(a,b) for a,b in zip(ob,ol)),
        'M1LR_model_equals_M1o':all(torch.equal(a,b) for a,b in zip(m1o.state_dict().values(),m1lr.state_dict().values()))}


def main():
    # probe rows from an NV01 series
    rows=None
    for f in sorted((NV01/'runs').glob('*/series-*.pt.gz'),reverse=True):
        try:
            with gzip.open(f,'rb') as s:d=torch.load(s,map_location='cpu',weights_only=False)
            rows=np.concatenate([s['rows'] for d2 in [d] for dd in d2['decisions'][:64] for s in dd['steps']])[:256]
            break
        except Exception:continue
    out={'self_test':self_test(),'initial_policy':initial_policy_checks(rows)}
    out['ALL_OK']=out['self_test']['ALL_OK'] and all(out['initial_policy'].values())
    (NV02/'ARM_CHECK_V2.json').write_text(json.dumps(out,indent=1,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(out,indent=1))


if __name__=='__main__':main()
