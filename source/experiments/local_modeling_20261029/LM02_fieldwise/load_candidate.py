"""Read-only CPU inference/recovery payload audit, never an optimizer step."""
from pathlib import Path
import argparse,sys,json
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'source'))
import torch
from lm.model import build
from lm.control import read,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--checkpoint',type=Path,required=True);a=p.parse_args()
    torch.set_num_threads(2)
    state=torch.load(a.checkpoint,map_location='cpu',weights_only=False)
    if state.get('schema')!='LM02-full-v1':raise ValueError('Unsupported full-state schema')
    parent=torch.load(ROOT/'checkpoints/TR11_parent.pt',map_location='cpu',weights_only=False)
    actor,features,optimizer=build(parent,ROOT/'source/agents/frozen/ppo-zero-anchor',state['arm'],'cpu')
    actor.load_state_dict(state['model'],strict=True);optimizer.load_state_dict(state['optimizer'])
    print(json.dumps({'arm':state['arm'],'schema':state['feature_schema'],'checkpoint_sha256':sha(a.checkpoint),
        'new_unique':state['new_unique'],'version':state['version'],'optimizer_states':len(optimizer.state),
        'pending':len(state['pending']),'all_RNG_payloads_present':set(state['rng'])=={'python','numpy','torch','cuda'},'new_optimizer_steps':0},indent=2))


if __name__=='__main__':main()
