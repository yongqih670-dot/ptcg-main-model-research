"""Original prediction gates, matched public worlds and whole-BO3 statistics."""
from collections import Counter
import math,random
import numpy as np
import torch
from .hs1_prediction import seed_for,hand_tensor,paired_bo3_interval
from .hand_belief import sample_proposal_hands


@torch.inference_mode()
def calibration(model,data,kind,encoder,seed,diagnostics):
    chosen=sorted((i for i in range(len(data['ids'])) if data['unknown_counts'][i]>0),
                  key=lambda i:seed_for('HS1-calibration',data['ids'][i]))[:32]
    cards=diagnostics['vocabulary'];pairs=diagnostics['combinations'];lookup={c:i for i,c in enumerate(cards)}
    pair_indices=np.array([[lookup[a],lookup[b]] for a,b in pairs],dtype=np.int64)
    totals={m:{'card_squared_sum':0.,'combination_squared_sum':0.,'card_trials':0,'combination_trials':0,
        'calibration_count':[0]*10,'calibration_prediction_sum':[0.]*10,'calibration_target_sum':[0.]*10,
        'combination_calibration_count':[0]*10,'combination_calibration_prediction_sum':[0.]*10,
        'combination_calibration_target_sum':[0.]*10} for m in ('rule','model')}
    covered=unsupported=0
    for i in chosen:
        q=data['proposals'][i]
        if q is None:continue
        worlds=sample_proposal_hands(q,random.Random(seed_for(seed,'calibration',data['ids'][i])),128)
        known=Counter(q['known_hand']);sets=[set((Counter(w)-known).elements()) for w in worlds]
        actual=set((Counter(data['hand_targets'][i])-known).elements());covered+=1;unsupported+=not bool(data['supported'][i])
        presence=np.zeros((128,len(cards)),dtype=np.float64)
        for j,values in enumerate(sets):
            for card in values:
                if card in lookup:presence[j,lookup[card]]=1.
        target=np.zeros(len(cards),dtype=np.float64)
        for card in actual:
            if card in lookup:target[lookup[card]]=1.
        combination=presence[:,pair_indices[:,0]]*presence[:,pair_indices[:,1]]
        combination_target=target[pair_indices[:,0]]*target[pair_indices[:,1]]
        if kind=='small':logits=model.hand_scores(data['small_history'][i:i+1],hand_tensor(worlds).unsqueeze(0))[0]
        else:
            state=model.encode_state(*(t[i:i+1] for t in data['large_state']))
            history=model.encode_events(*(t[i:i+1] for t in data['large_history']))
            ids,mask,counts=encoder.hands(worlds)
            logits=model.hand_scores(state,history,ids.unsqueeze(0),mask.unsqueeze(0),counts.unsqueeze(0))[0]
        weights=logits.softmax(0).numpy().astype(np.float64);weights/=weights.sum()
        for name,w in (('rule',np.full(128,1/128)),('model',weights)):
            pred=w@presence;pair_pred=w@combination;t=totals[name]
            t['card_squared_sum']+=float(((pred-target)**2).sum());t['card_trials']+=len(cards)
            t['combination_squared_sum']+=float(((pair_pred-combination_target)**2).sum());t['combination_trials']+=len(pairs)
            for prediction,truth,prefix in ((pred,target,''),(pair_pred,combination_target,'combination_')):
                buckets=np.minimum(9,(prediction*10).astype(np.int64))
                for key,values in [('count',np.bincount(buckets,minlength=10)),
                    ('prediction_sum',np.bincount(buckets,weights=prediction,minlength=10)),
                    ('target_sum',np.bincount(buckets,weights=truth,minlength=10))]:
                    field=prefix+'calibration_'+key;t[field]=[a+float(b) for a,b in zip(t[field],values)]
    for t in totals.values():
        t['card_brier']=t['card_squared_sum']/t['card_trials'] if t['card_trials'] else None
        t['combination_brier']=t['combination_squared_sum']/t['combination_trials'] if t['combination_trials'] else None
    return {'selected_public_frames':len(chosen),'covered_frames':covered,'unsupported_actual_frames':unsupported,'metrics':totals}


def summarize(rows,selected,minimum):
    results={}
    for offset,variant in enumerate(('historical','small','large')):
        scores=[r['scores'][variant] for r in rows]
        def interval(values,seed):return paired_bo3_interval(values,2026111705+offset*10+seed)
        hand=interval([s['hand_nll']-math.log(16) for s in scores if s['hand_nll'] is not None],0)
        value=interval([s['value_nll']-s['prior_value_nll'] for s in scores],1)
        brier=interval([s['value_brier']-s['prior_value_brier'] for s in scores],2)
        card=interval([s['hand_calibration']['metrics']['model']['card_brier']-s['hand_calibration']['metrics']['rule']['card_brier']
            for s in scores if s['hand_calibration']['metrics']['model']['card_brier'] is not None],3)
        combo=interval([s['hand_calibration']['metrics']['model']['combination_brier']-s['hand_calibration']['metrics']['rule']['combination_brier']
            for s in scores if s['hand_calibration']['metrics']['model']['combination_brier'] is not None],4)
        compatible=float(np.mean([s['compatible']/s['frames'] for s in scores])) if scores else 0.
        support=float(np.mean([s['supported']/s['frames'] for s in scores])) if scores else 0.
        passed=bool(hand and value and card and hand['BO3']>=minimum and card['BO3']>=minimum and len(scores)>=minimum
            and hand['mean']<=-.01 and hand['CI95'][1]<0 and value['CI95'][1]<0 and card['mean']<=0 and min(compatible,support)>=.8)
        results[variant]={'hand_candidate_classification_NLL_minus_rule_log16':hand,
            'value_NLL_minus_training_only_class_prior':value,'value_Brier_minus_training_only_class_prior':brier,
            'unknown_card_Brier_minus_rule':card,'combination_Brier_minus_rule':combo,
            'BO3_balanced_public_proposal_compatible_fraction':compatible,'BO3_balanced_actual_hand_supported_fraction':support,
            'admission_passed':passed,'selected_by_validation_before_test':variant==selected}
    differences={}
    for offset,(left,right) in enumerate((('large','small'),('small','historical'),('large','historical'))):
        for metric in ('hand_nll','value_nll','value_brier'):
            differences[left+'_minus_'+right+'__'+metric]=paired_bo3_interval(
                [r['scores'][left][metric]-r['scores'][right][metric] for r in rows
                 if r['scores'][left][metric] is not None and r['scores'][right][metric] is not None],2026111750+10*offset+len(differences))
    return results,differences
