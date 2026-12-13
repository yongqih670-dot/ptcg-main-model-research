"""Real six-series CPU acceptance of the shared hand-channel wiring."""
from collections import Counter
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for n in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):
    os.environ[n]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''

import numpy as np
import torch

from ptcg_lab.direct_hand_features import DirectHandFeatures, encode_hand
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.isolated_policy import IsolatedPolicy
from ptcg_lab.pf1_policy import fresh_head, optimizer_for
from ptcg_lab.tr17_collector import Engine,collect_series
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from ptcg_lab.tr17_rl_core import audit_recurrent_rollout,choose_decision,gae,ppo_step
from ptcg_lab.tr17_policy_extensions import sequence_batch_size
from scripts.hs4_register import ref,verify


def main(path):
    torch.set_num_threads(1)
    params=read_json(path); run=path.parent
    protocol=read_json(verify(params['protocol']))
    fixtures=read_json(verify(params['fixture_schedule']))
    for runtime in fixtures['runtime']:
        verify(runtime)
    os.environ['PTCG_ENGINE_MANIFEST_PATH']=str(verify(fixtures['local_engine_manifest']))
    features=DirectHandFeatures(ROOT,protocol)
    head=fresh_head('S4',features.prediction_width,2026112905)
    a_digest=semantic_digest(features.parent.state_dict()); prediction_digest=semantic_digest(features.predictor.model.state_dict())
    deck=list(map(int,(ROOT/protocol['D_bundle']/'deck.csv').read_text(encoding='utf-8-sig').split()))
    engine=Engine(ROOT,ROOT,run/'engine.stderr.log',fixtures['local_engine_manifest']['sha256'])
    tested=[]; all_trajectories=[]; example=None; real_truth_rows=None

    def check():
        if time.time()>params['deadline_unix']-45:
            raise TimeoutError('Direct hand fixture reached its finishing reserve')

    try:
        for task in fixtures['tasks']:
            sid=task['series_id']; seat=task['seat']; mode=task['mode']; opponent=task['opponent']
            features.begin_series(sid,mode)
            echo=ZoneMemoryAgent(protocol['A'],seat,task['seed']); parity=Counter()
            other=IsolatedPolicy(opponent,None,1-seat,task['seed']+1)

            def choose(model,new_features,obs,tracker,forced,greedy):
                nonlocal example,real_truth_rows
                got,decision=choose_decision(model,new_features,obs,tracker,forced,greedy=greedy)
                if got!=echo.choose(obs):
                    raise ValueError('Zero initialization did not reproduce the original A action')
                parity['actions']+=1
                parity['nonforced']+=decision is not None
                if decision is not None and len(obs['select']['option'])>1:
                    if example is None:
                        example=decision['steps'][0]['rows'].copy()
                    if mode=='truth' and real_truth_rows is None and obs['current']['turn']>0:
                        real_truth_rows=decision['steps'][0]['rows'].copy()
                return got,decision

            try:
                trajectories,result=collect_series(engine,head,features,deck,other,seat,sid,0,
                    greedy=True,control=check,actor_chooser=choose,reveal_hand=mode=='truth',prepare_actor=features.prepare_actor)
            finally:
                echo.close()
                other.close()
            stats=features.hand_stats
            if parity['actions']!=stats['actor_prompts'] or stats['true_reads']!=(stats['actor_prompts'] if mode=='truth' else 0):
                raise ValueError('Information mode did not match each actual learner decision')
            if any(key.startswith('prediction_') and value for key,value in stats.items()) and mode!='prediction':
                raise ValueError('Unexpected predictor use in another information mode')
            tested.append({'task':{k:task[k] for k in ('series_id','seat','mode')},'parity':dict(parity),
                'mode_stats':dict(stats),'rounds':result['rounds'],'statuses':result['statuses'],'seconds':result['seconds']})
            all_trajectories.extend(trajectories)
            atomic_json(run/'progress.json',{'at':utcnow(),'complete_BO3':len(tested),'target_BO3':len(fixtures['tasks'])})
    finally:
        engine.close()
    if not (example is not None and real_truth_rows is not None):
        raise ValueError('Real actor did not exercise the shared action input')
    n=head.max_options; offset=1+n+64+n*32; width=head.prediction_width
    card1,card2=features.hand_cards[:2]
    original_obs1=encode_hand(features.hand_lookup,3,Counter([card1,card1,card2]),enabled=True)
    original_obs2=encode_hand(features.hand_lookup,3,Counter([card1,card2,card2]),enabled=True)
    if np.allclose(original_obs1,original_obs2) or abs(float(original_obs1[features.hand_lookup[card1]])*60-2.)>1e-6:
        raise ValueError('A duplicate card did not change the count representation')
    empty=encode_hand(features.hand_lookup,0,{},enabled=True)
    missing=encode_hand(features.hand_lookup,0,None,enabled=True)
    off=encode_hand(features.hand_lookup,0,None,enabled=False)
    unknown=encode_hand(features.hand_lookup,1,{2**31-1:1},enabled=True)
    if len({row.tobytes() for row in (empty,missing,off)})!=3 or unknown[len(features.hand_cards)]!=np.float32(1/60):
        raise ValueError('Disabled, unavailable, known empty and unknown fallbacks are not distinct')
    rows1=real_truth_rows.copy(); rows2=real_truth_rows.copy()
    rows1[:,offset:offset+width]=original_obs1; rows2[:,offset:offset+width]=original_obs2
    probe=fresh_head('S4',width,2026112905)
    # Exercise a deterministic non-zero response with the same public readout.
    with torch.no_grad():
        first,last=probe.policy_head[0],probe.policy_head[-1]
        first.weight.zero_();first.bias.zero_();last.weight.zero_()
        first.weight[0,64+32+features.hand_lookup[card1]]=60.
        last.weight[0,0]=1.
        scores1,v1,_=probe.forward_step(torch.from_numpy(rows1));scores2,v2,_=probe.forward_step(torch.from_numpy(rows2))
        effect=float((scores1-scores2).abs().max()); critic_diff=float((v1-v2).abs().max())
    if effect<=1e-4 or critic_diff!=0.0:
        raise ValueError('Count differences failed to reach candidate scores or reached public critic')
    decisions=[decision for game in all_trajectories for decision in game['decisions']]
    audit=audit_recurrent_rollout(head,decisions,63,1e-4)
    advantage,returns=gae(decisions,gamma=1.,lam=1.)
    take=sequence_batch_size(decisions,list(range(len(decisions))),128)
    before=semantic_digest(head.state_dict())
    result=ppo_step(head,optimizer_for(head),decisions[:take],advantage[:take],returns[:take],63,target_kl=.02)
    if result['skipped_for_kl'] or before==semantic_digest(head.state_dict()):
        raise ValueError('The actual native sample did not update the shared training parameters')
    if a_digest!=semantic_digest(features.parent.state_dict()) or prediction_digest!=semantic_digest(features.predictor.model.state_dict()):
        raise ValueError('A frozen source was modified in the engineering cut')
    report=run/'ACCEPTANCE.json'
    atomic_json(report,{'at':utcnow(),'accepted':True,'scope':'real native CPU; disposable zero-origin and one CPU update',
        'fixture_schedule':params['fixture_schedule'],'model_width':width,'native_BO3':tested,'search_calls':0,
        'zero_matches_A_actions':sum(x['parity']['actions'] for x in tested),'same_public_input_policy_score_change':effect,
        'same_public_input_critic_difference':critic_diff,'positive_disposable_CPU_updates':1,'scientific_training_BO3':0,
        'frozen_A_and_HS2_semantics_equal':True,'PPO_fixture_parity':audit,
        'literal_labels_not_archived':True,'all_modes_shared_head':True})
    print(ref(report),flush=True)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
