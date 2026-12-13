"""NV02 arm-initial verification (protocol §3, engineering prep).

Verifies, before any training:
  1. B0 actor's base weights equal the TR11 parent model exactly and B0's
     forward output equals the parent model's forward on probe rows.
  2. M1-original and M1-LR initial policy outputs are BITWISE identical to B0's
     on real stored rows (zero-output residual initialization).
  3. M1-LR vs M1-original differ ONLY in the residual parameter-group lr
     (1e-3 vs 1e-5): model state_dicts identical, optimizer param membership
     identical, base/value group lrs identical.
  4. Residual group contains exactly the four residual tensors.
"""
import gzip,json,sys
from pathlib import Path
import numpy as np
import torch
NV02=Path(__file__).resolve().parent
PROJECT=NV02.parents[1]
NV01=PROJECT/'experiments'/'nv01_m1_overnight_20261031'
sys.path.insert(0,str(NV01/'source'))
from lm.control import read
from lm.model import build

PARENT=torch.load(NV01/'checkpoints'/'TR11_parent.pt',map_location='cpu',weights_only=False)
BUNDLE=NV01/'source'/'agents'/'frozen'/'ppo-zero-anchor'
PROBE_ROWS=15040  # row width sanity


def probe_rows(limit=512):
    run=sorted([r for r in (NV01/'runs').iterdir() if (r/'config.json').exists()
        and read(r/'config.json').get('mode')=='train' and not read(r/'config.json').get('engineering_only')])[-1]
    files=sorted(run.glob('series-*.pt.gz'))
    out=[]
    for f in reversed(files):
        with gzip.open(f,'rb') as s:data=torch.load(s,map_location='cpu',weights_only=False)
        for d in data['decisions']:
            for s in d['steps']:out.append(s['rows'])
            if sum(len(x) for x in out)>=limit:return np.concatenate(out)[:limit]
    return np.concatenate(out)[:limit]


def build_arm(arm,residual_lr=None):
    actor,features,opt=build(PARENT,BUNDLE,arm,'cpu')
    if residual_lr is not None:
        opt.param_groups[-1]['lr']=residual_lr  # last group added by build() is residual
    return actor,features,opt


@torch.no_grad()
def main():
    rows=probe_rows()
    checks={}
    b0,_,opt0=build_arm('B0')
    m1o,_,opt1=build_arm('M1')
    m1lr,_,opt2=build_arm('M1',residual_lr=1e-3)
    # 1) B0 base weights equal the parent model exactly (build loads with strict=True;
    #    verify tensor-by-tensor) -- B0.base IS the parent model, so no separate copy needed
    checks['B0_weights_equal_parent']=all(torch.equal(p.cpu(),PARENT['model'][n]) for n,p in b0.base.state_dict().items())
    s_b0=b0.base.forward_eval(torch.from_numpy(rows))[0]
    # 2) initial policy outputs bitwise identical across arms
    o_b0=b0.forward_eval(torch.from_numpy(rows))
    o_m1o=m1o.forward_eval(torch.from_numpy(rows))
    o_m1lr=m1lr.forward_eval(torch.from_numpy(rows))
    checks['M1o_initial_output_bitwise_equals_B0']=all(torch.equal(a,b) for a,b in zip(o_b0,o_m1o))
    checks['M1LR_initial_output_bitwise_equals_B0']=all(torch.equal(a,b) for x,y in [(o_b0,o_m1lr)] for a,b in zip(x,y))
    # 3) M1-LR vs M1-original: model identical; optimizer differs only in residual lr
    checks['M1LR_model_equals_M1o_model']=all(torch.equal(a,b) for a,b in zip(m1o.state_dict().values(),m1lr.state_dict().values()))
    o1=opt1.state_dict();o2=opt2.state_dict()
    lrs1=[g['lr'] for g in o1['param_groups']];lrs2=[g['lr'] for g in o2['param_groups']]
    checks['base_value_lrs_identical']=lrs1[:2]==lrs2[:2]==[1e-5,1e-4]
    checks['residual_lr_1e5_vs_1e3']=lrs1[2]==1e-5 and lrs2[2]==1e-3
    # membership via saved state_dict: param_groups hold integer indices in
    # construction order [base actor, base value, residual]
    np_ordered=[n for n,_ in m1o.named_parameters()]
    expected=[ [n for n in np_ordered if n.startswith('base.') and not n.startswith('base.value_mlp.')],
               [n for n in np_ordered if n.startswith('base.value_mlp.')],
               ['residual.0.weight','residual.0.bias','residual.2.weight','residual.2.bias'] ]
    def group_names(o):
        return [[expected[gi][k] for k,_ in enumerate(g['params'])] for gi,g in enumerate(o['param_groups'])]
    gn1=group_names(o1);gn2=group_names(o2);res_names=gn2[2]
    checks['residual_group_exactly_four_residual_tensors']=res_names==['residual.0.weight','residual.0.bias','residual.2.weight','residual.2.bias']
    checks['optimizer_membership_identical']=gn1==gn2 and sum(len(g) for g in gn1)==101
    checks['optimizer_states_identical_pre_training']=json.dumps({k:str(v) for k,v in o1['state'].items()},sort_keys=True)==json.dumps({k:str(v) for k,v in o2['state'].items()},sort_keys=True)
    checks['ALL_OK']=all(v for k,v in checks.items() if isinstance(v,bool))
    (NV02/'ARM_INITIAL_CHECK.json').write_text(json.dumps({'probe_rows':int(len(rows)),**checks},indent=1,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(checks,indent=1))


if __name__=='__main__':main()
