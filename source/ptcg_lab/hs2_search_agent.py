"""Reuse accepted D/native branch semantics with the expanded common model."""
from .hs1_search_agent import HS1SearchAgent
from .hs2_examples import IndexedHandBelief


class HS2SearchAgent(HS1SearchAgent):
    def __init__(self,base,spec,seat,seed):
        super().__init__(base,spec,seat,seed)
        self.belief=IndexedHandBelief(spec['opponent_deck_priors'])
        self.identity['kind']='hs2_hand_search'
