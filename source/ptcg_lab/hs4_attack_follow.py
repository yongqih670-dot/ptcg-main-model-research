"""Public prize-race features for conditional attacks."""
from .hs4_loss_choices import active_card


GUARDS=('finish_prizes','avoid_ready_promotion','guard_prize_race')


def prize_value(card,cards):
    if not card:
        return 0
    return 2 if cards.get(card['id'],{}).get('ex') else 1


def potential_hits(bench,hp,attacks,cards):
    """Screen public bench threats by energy count and printed damage."""
    output=[]
    for pokemon in bench:
        if not pokemon or pokemon['hp']<=0:
            continue
        count=len(pokemon.get('energies') or ())
        for attack_id in cards.get(pokemon['id'],{}).get('attacks',()):
            move=attacks.get(attack_id,{})
            if (move.get('damage') or 0)>=hp:
                missing=max(0,len(move.get('energies') or ())-count)
                output.append({'pokemon':pokemon['id'],'serial':pokemon['serial'],
                    'attack':attack_id,'energy_count_shortfall':missing})
    return output


def public_attack_conditions(obs,cards,attacks):
    cur=obs['current']; seat=cur['yourIndex']; own,opp=cur['players'][seat],cur['players'][1-seat]
    us,them=active_card(own),active_card(opp)
    if not us or not them:
        return None
    our_prizes,their_prizes=len(own['prize']),len(opp['prize'])
    own_front_prizes,target_prizes=prize_value(us,cards),prize_value(them,cards)
    threats=potential_hits(opp['bench'],us['hp'],attacks,cards)
    ready=any(t['energy_count_shortfall']<=1 for t in threats)
    own_replacement=any(t['energy_count_shortfall']<=1 for t in potential_hits(own['bench'],them['hp'],attacks,cards))
    finish=0<our_prizes<=target_prizes
    return {'own_prizes':our_prizes,'opponent_prizes':their_prizes,'own_active_HP':us['hp'],
        'own_active_prize_value':own_front_prizes,'target_prize_value':target_prizes,
        'bench_threats':threats,'nominal_game_finishing_KO':finish,'ready_promotion_proxy':ready,
        'own_visible_replacement_proxy':own_replacement,
        'attack_if':{'finish_prizes':finish,'avoid_ready_promotion':finish or not ready,
            'guard_prize_race':finish or (their_prizes>own_front_prizes and (not ready or
                (our_prizes<=target_prizes+1 and own_replacement)))}}
