"""Only actor-visible cards/counts and chronological public opponent events."""
from pathlib import Path
import torch
from .io import read_json

STATE_TOKENS=128
HISTORY_EVENTS=64


class PublicEncoder:
    def __init__(self, card_ids):
        self.card_ids=list(card_ids)
        self.indices={card:i+2 for i,card in enumerate(self.card_ids)}

    def card_index(self, card):return self.indices.get(int(card),1)

    def state(self, observation):
        current=observation['current'];seat=current['yourIndex'];tokens=[]
        def add(card, zone):
            if not isinstance(card,dict) or not card.get('id'):return
            tokens.append((self.card_index(card['id']),zone,[float(card.get('hp',0))/400,
                len(card.get('energies') or ())/10,len(card.get('tools') or ())/4,
                len(card.get('preEvolution') or ())/4,float(card.get('ex',False)),0.,0.,0.]))
            for field in ('energyCards','tools','preEvolution'):
                for child in card.get(field) or ():add(child,zone)
        # Active/bench/own hand have deterministic priority at the token cap.
        for relative,physical in enumerate((seat,1-seat)):
            p=current['players'][physical]
            for zone_id,name in [(relative*6,'active'),(relative*6+1,'bench')]:
                for card in p.get(name) or ():add(card,zone_id)
        for card in current['players'][seat].get('hand') or ():add(card,2)
        for relative,physical in enumerate((seat,1-seat)):
            p=current['players'][physical]
            for zone_id,name in [(relative*6+3,'discard'),(relative*6+4,'lostZone'),(relative*6+5,'prize')]:
                for card in reversed(p.get(name) or ()):add(card,zone_id)
        for card in current.get('stadium') or ():add(card,12)
        # Selectable own deck cards are a currently public query result.
        for card in (observation.get('select') or {}).get('deck') or ():add(card,13)
        count=min(len(tokens),STATE_TOKENS);cards=torch.zeros(STATE_TOKENS,dtype=torch.long);zones=cards.clone();values=torch.zeros(STATE_TOKENS,8);mask=torch.zeros(STATE_TOKENS,dtype=torch.bool)
        for i,(card,zone,fields) in enumerate(tokens[:STATE_TOKENS]):cards[i]=card;zones[i]=zone;values[i]=torch.tensor(fields);mask[i]=True
        features=[min(current['turn'],60)/60,float(current.get('firstPlayer')==seat),min(current.get('turnActionCount',0),100)/100,
                  min(current.get('round',1),3)/3,float(current.get('energyAttached',False)),float(current.get('retreated',False)),
                  float(current.get('supporterPlayed',False)),float(current.get('stadiumPlayed',False))]
        for physical in (seat,1-seat):
            p=current['players'][physical];features.extend([p['handCount']/60,p['deckCount']/60,len(p['prize'])/6,
                len(p.get('bench') or ())/8,len(p.get('discard') or ())/60,p.get('win',0)/2,
                float(p.get('asleep',False)),float(p.get('burned',False)),float(p.get('confused',False)),
                float(p.get('paralyzed',False)),float(p.get('poisoned',False))])
        features.extend([min((observation.get('select') or {}).get('context',0),64)/64,min(len(tokens),256)/256]);assert len(features)==32
        return cards,zones,values,mask,torch.tensor(features,dtype=torch.float32)

    def events(self, events, turn):
        events=list(events)[-HISTORY_EVENTS:];length=len(events);columns=[torch.zeros(HISTORY_EVENTS,dtype=torch.long) for _ in range(4)];values=torch.zeros(HISTORY_EVENTS,4)
        for i,(kind,card,origin,destination,seen_turn) in enumerate(events):
            assert 0<=kind<64 and 0<=origin<32 and 0<=destination<32
            columns[0][i]=self.card_index(card) if card else 0;columns[1][i]=kind;columns[2][i]=origin;columns[3][i]=destination
            values[i]=torch.tensor([min(max(0,turn-seen_turn),60)/60,min(turn,60)/60,min(seen_turn,60)/60,1.])
        return (*columns,values,torch.tensor(length,dtype=torch.long))

    def hands(self, hands):
        cards=torch.zeros(len(hands),60,dtype=torch.long);mask=torch.zeros_like(cards,dtype=torch.bool);counts=torch.tensor([len(hand) for hand in hands],dtype=torch.long)
        for i,hand in enumerate(hands):
            assert len(hand)<=60
            if hand:cards[i,:len(hand)]=torch.tensor([self.card_index(card) for card in hand]);mask[i,:len(hand)]=True
        return cards,mask,counts


def stacked(values,device='cpu'):
    return tuple(torch.stack([v[i] for v in values]).to(device) for i in range(len(values[0])))
