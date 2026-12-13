"""Root-public typed-energy and replacement conditions for the attack study."""
from collections import Counter
from functools import lru_cache
import re

from .hs4_attack import attack_candidate
from .hs4_attack_follow import public_attack_conditions
from .hs4_loss_choices import active_card


GUARDS=('survive_ready','replacement_ready','continuity_race')


def legal_root(obs,attacks,action):
    candidate=attack_candidate(obs,attacks,action)
    if not candidate or obs['select']['option'][action[0]]['type']!=14:
        return None
    return candidate


def matches(cost,energy):
    return cost==0 or cost==energy or energy==10 or (energy==11 and cost in (5,7))


@lru_cache(maxsize=8192)
def energy_shortfall(cost,energy):
    """Minimum missing units, allowing colorless and public special-energy restrictions."""
    # Cover the most restrictive costs first. The small matching handles overlapping special colors.
    unit_match={}
    ranked=sorted(range(len(cost)),key=lambda i:sum(matches(cost[i],unit) for unit in energy))
    def augment(i,seen):
        for j,unit in enumerate(energy):
            if j in seen or not matches(cost[i],unit):
                continue
            seen.add(j)
            if j not in unit_match or augment(unit_match[j],seen):
                unit_match[j]=i
                return True
        return False
    for i in ranked:
        augment(i,set())
    return len(cost)-len(unit_match)


def energy(card):
    return tuple(sorted(card.get('energies') or ()))


def moves(card,cards,attacks):
    for attack_id in cards[card['id']].get('attacks',()):
        m=attacks.get(attack_id)
        if m and (m.get('damage') or 0)>0:
            yield attack_id,m


def visible_damage(attacker,target,move,cards):
    """Nominal attack damage using type weakness and resistance; effects stay unresolved."""
    typ=cards[attacker['id']].get('pokemonType'); target_spec=cards[target['id']]
    damage=move['damage']
    if typ and target_spec.get('weakness')==typ:
        damage*=2
    if typ and target_spec.get('resistance')==typ:
        damage=max(0,damage-30)
    return damage


def ready_moves(pokemon,cards,attacks,units=None):
    supplied=energy(pokemon) if units is None else units
    return [attack_id for attack_id,move in moves(pokemon,cards,attacks)
            if not energy_shortfall(tuple(sorted(move['energies'] or ())),supplied)]


def nominal_prizes(card,cards):
    spec=cards[card['id']]
    return 3 if spec.get('megaEx') else 2 if spec.get('ex') else 1


def public_continuity(obs,cards,attacks,candidate):
    cur=obs['current']; seat=cur['yourIndex']; ours,theirs=cur['players'][seat],cur['players'][1-seat]
    active,target=active_card(ours),active_card(theirs)
    move=attacks[candidate['alternative_attack']]; text=move.get('text','').casefold()
    discards_own_energy=('discard' in text and 'energy' in text and
                         ('from this pok' in text or 'attached to this pok' in text))
    recoil=[int(n) for n in re.findall(r'\b(\d+) damage to itself\b',text)]
    remaining=active['hp']-max(recoil,default=0)
    after_units=() if discards_own_energy else energy(active)
    threatens=[]
    for pokemon in (card for card in theirs['bench'] if card and card['hp']>0):
        for aid,attack in moves(pokemon,cards,attacks):
            short=energy_shortfall(tuple(sorted(attack['energies'] or ())),energy(pokemon))
            damage=visible_damage(pokemon,active,attack,cards)
            if short<=1 and damage>=remaining and remaining>0:
                threatens.append({'card_id':pokemon['id'],'serial':pokemon['serial'],'attack':aid,'shortfall':short,'damage':damage})
    staying=ready_moves(active,cards,attacks,after_units)
    replacements=[{'card_id':pokemon['id'],'serial':pokemon['serial'],'ready_attacks':ready_moves(pokemon,cards,attacks)}
                  for pokemon in ours['bench'] if pokemon and pokemon['hp']>0]
    replacements=[r for r in replacements if r['ready_attacks']]
    retreat=cards[active['id']].get('retreatCost'); physical_count=len(active.get('energyCards') or ())
    can_pay=(isinstance(retreat,int) and not discards_own_energy and physical_count>=retreat)
    prizes=(len(ours['prize']),len(theirs['prize'])); prize_target=nominal_prizes(target,cards); prize_active=nominal_prizes(active,cards)
    finishes=0<prizes[0]<=prize_target or not any(c and c['hp']>0 for c in theirs['bench'])
    survival=remaining>0 and bool(staying) and not threatens
    replace=survival or bool(replacements and (remaining<=0 or threatens or can_pay))
    risk=bool((threatens or remaining<=0) and prizes[1]<=prize_active)
    old=public_attack_conditions(obs,cards,attacks)['attack_if']['avoid_ready_promotion']
    return {'A_hp':active['hp'],'target_hp':target['hp'],'A_energy':list(energy(active)),
        'active_energy_after_penalty':list(after_units),'active_retreat_cost':retreat,'retreat_public_payment':can_pay,
        'active_ready_attacks':staying,'replacement_ready':replacements,'opposing_promotion_threat':threatens,
        'our_prizes_left':prizes[0],'their_prizes_left':prizes[1],'front_prize_value':prize_active,
        'target_prize_value':prize_target,'root_nominal_game_finish':finishes,'root_discard_penalty':discards_own_energy,
        'root_recoil_damage':max(recoil,default=0),'old_guard':bool(old),'attack_if':{
            GUARDS[0]:finishes or survival,GUARDS[1]:finishes or replace,GUARDS[2]:finishes or (replace and not risk)}}
