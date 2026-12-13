"""Deployment API for the larger model; original D and branch state stay separate."""
import torch
from .hs2_model import OrderedHandOutcomeModel
from .hs2_features import PublicEncoder,stacked


class Predictor:
    def __init__(self,model,card_ids):
        self.model=model.eval();self.encoder=PublicEncoder(card_ids);self.device=next(model.parameters()).device;self.history_enabled=True

    @torch.inference_mode()
    def posterior(self,observation,history,worlds):
        state=self.model.encode_state(*stacked([self.encoder.state(observation)],self.device))
        events=self.encoder.events(history,observation['current']['turn']);hidden=self.model.encode_events(*stacked([events],self.device))
        cards,mask,counts=self.encoder.hands([w[4] for w in worlds])
        return self.model.hand_scores(state,hidden,cards.unsqueeze(0).to(self.device),mask.unsqueeze(0).to(self.device),counts.unsqueeze(0).to(self.device))[0].softmax(-1).cpu().tolist()

    @torch.inference_mode()
    def leaf(self,observations,seat):
        if not observations:return []
        state=self.model.encode_state(*stacked([self.encoder.state(o) for o in observations],self.device));values=self.model.outcome(state).softmax(-1).cpu().tolist()
        return [v if o['current']['yourIndex']==seat else v[::-1] for o,v in zip(observations,values)]


def load(path):
    checkpoint=torch.load(path,map_location='cpu',weights_only=True);assert checkpoint['schema']=='HS2_ordered_hand_outcome_v1'
    ids=checkpoint['card_ids']
    with torch.random.fork_rng(devices=[]):model=OrderedHandOutcomeModel(len(ids)+2)
    model.load_state_dict(checkpoint['model'],strict=True)
    return Predictor(model,ids)
