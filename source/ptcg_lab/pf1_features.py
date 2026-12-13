"""Actor-visible frozen predictions and compressed frozen-D readouts; no search."""
from collections import Counter
from pathlib import Path
import hashlib,json,math,random
import numpy as np
import torch
from .replay_data import actor_observation
from .hs2_examples import IndexedHandBelief
from .hs2_predictor import load as load_predictor
from .hs2_features import stacked
from .learned_hand import PublicHistory
from .hand_belief import sample_proposal_hands
from .io import read_json,sha256
from .pf1_policy import frozen_D,projections

EXTRAS=('lose','draw','win','WDL_entropy','value_available','hand_available','ESS_fraction','posterior_entropy','max_weight','public_known_hand_count','public_unknown_hand_count','public_compatible_prior_fraction')

class PredictionFeatures:
    def __init__(self,root,protocol,arm,seed=2026111805):
        self.root=Path(root);self.protocol=protocol;self.arm=arm;self.seed=seed
        for key in ('D_model','predictor','training_prior','predictor_card_protocol'):
            ref=protocol[key];assert sha256(self.root/ref['path'])==ref['sha256']
        with torch.random.fork_rng(devices=[]):self.parent,self.original,self.inheritance=frozen_D(self.root/protocol['D_bundle'])
        self.b=self.original.b
        self.predictor=load_predictor(self.root/protocol['predictor']['path'])
        for p in self.predictor.model.parameters():p.requires_grad_(False)
        self.cards=self.predictor.encoder.card_ids;self.lookup={card:i for i,card in enumerate(self.cards)};self.prediction_width=len(self.cards)+len(EXTRAS)
        self.decks=[x['cards'] for x in read_json(self.root/protocol['training_prior']['path'])['decks']]
        fixed=self.root/'research/autonomy/activations/PF1-prediction-input-20261118/FIXED_PROJECTIONS.pt'
        if fixed.exists():
            p=torch.load(fixed,map_location='cpu',weights_only=True);self.state_projection=p['state'];self.action_projection=p['candidate']
        else:self.state_projection,self.action_projection=projections(self.parent.base.d)
        self.captured=None;self.hook=self.parent.policy_residual.register_forward_pre_hook(self._capture)
        self.stats={'frozen_prediction_calls':0,'compatible_prediction_calls':0,'zero_masked_calls':0}
    def _capture(self,module,args):self.captured=args[0].detach()
    def Tracker(self,deck):
        tracker=self.original.Tracker(deck);tracker._pf1_deck=list(deck);tracker._pf1_belief=IndexedHandBelief(self.decks);tracker._pf1_history=PublicHistory();tracker._pf1_seen=0;tracker._pf1_series_id=getattr(self,'series_id',0)
        old_update=tracker.update
        def update(observation):
            public=actor_observation(observation);old_update(public)
            if getattr(self,'keep_public_trace',False):self.public_trace.append(public)
            if public.get('select') is not None:tracker._pf1_belief.update(public);tracker._pf1_history.update(public);tracker._pf1_seen+=1
        tracker.update=update;return tracker
    @torch.no_grad()
    def forecast(self,public,tracker):
        result=np.zeros(self.prediction_width,np.float32);extras=result[len(self.cards):];cur=public['current'];seat=cur['yourIndex'];self.stats['frozen_prediction_calls']+=1
        if cur['turn']<=0:return result
        state=self.predictor.model.encode_state(*stacked([self.predictor.encoder.state(public)]))
        value=self.predictor.model.outcome(state).softmax(-1)[0].numpy().astype(np.float64);assert np.isfinite(value).all() and abs(value.sum()-1)<1e-5
        extras[:3]=value;extras[3]=float(-(value*np.log(np.maximum(value,1e-30))).sum()/math.log(3));extras[4]=1
        belief=tracker._pf1_belief;proposal=belief.proposal(public,tracker._pf1_deck);extras[9]=len(belief.hand)/60;extras[10]=max(0,cur['players'][1-seat]['handCount']-len(belief.hand))/60
        extras[11]=len(proposal['compatible'])/len(belief._all) if proposal is not None else 0.
        if proposal is not None:
            serial=f"PF1|{self.seed}|{getattr(tracker,'_pf1_series_id',0)}|{cur['round']}|{tracker._pf1_seen}"
            rng=random.Random(int.from_bytes(hashlib.sha256(serial.encode()).digest()[:8],'big'))
            hands=sample_proposal_hands(proposal,rng,32)
            if hands:
                events=self.predictor.encoder.events(tracker._pf1_history.events,cur['turn']);history=self.predictor.model.encode_events(*stacked([events]))
                cards,mask,counts=self.predictor.encoder.hands(hands);logits=self.predictor.model.hand_scores(state,history,cards.unsqueeze(0),mask.unsqueeze(0),counts.unsqueeze(0))[0]
                weights=logits.softmax(-1).numpy().astype(np.float64);weights/=weights.sum();assert np.isfinite(weights).all()
                for hand,weight in zip(hands,weights):
                    for card in set(hand):
                        if card in self.lookup:result[self.lookup[card]]+=weight
                extras[5]=1;extras[6]=1/float((weights**2).sum())/len(weights);extras[7]=float(-(weights*np.log(np.maximum(weights,1e-30))).sum()/math.log(len(weights)));extras[8]=weights.max();self.stats['compatible_prediction_calls']+=1
        assert np.isfinite(result).all() and result.min()>=-1e-7 and result.max()<=1+1e-5
        return result
    def make(self,obs,tracker,forced_run,picked):
        public=actor_observation(obs);raw,mapping=self.original.make(public,tracker,forced_run,picked)
        if not picked:
            tracker._pf1_prediction=self.forecast(public,tracker)
            if self.arm=='S3':tracker._pf1_prediction[:]=0;self.stats['zero_masked_calls']+=1
        old_memory=getattr(tracker,'_pf1_D_memory',None)
        with torch.no_grad():
            logits,values,memory=self.parent.forward_step(torch.from_numpy(raw),old_memory,advance=not picked)
            if not picked:tracker._pf1_D_memory=memory.detach()
            combined=self.captured;assert combined is not None
            context=combined[:,0,:self.parent.base.d]@self.state_projection
            candidates=combined@self.action_projection
            masks=raw[:,slice(*self.b.OFFSETS['opt_mask'])]!=0
            candidates=candidates.masked_fill(~torch.from_numpy(masks)[:,:,None],0)
            pred=np.broadcast_to(tracker._pf1_prediction,(len(raw),self.prediction_width))
            compact=np.concatenate([values.numpy(),logits.numpy(),context.numpy(),candidates.numpy().reshape(len(raw),-1),pred,masks.astype(np.float32)],axis=1).astype(np.float32)
        assert np.isfinite(compact).all()
        return compact,mapping
