"""Audit paired comeback windows, including opportunities missing after early terminal."""
from collections import Counter,defaultdict
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_register import ref,verify
from scripts.split_ko_trace_analysis import outcome,route,timing,zipped
from scripts.split_ko_trace_binding import STUDY


def signatures(trace,seat):
    first=trace['root']
    turn=first['turn']
    enemy=1-seat
    anchor=[p['serial'] for p in first['board'][enemy]['active']]
    prev=first
    casts=[]
    evolves=[]
    new_front=[]
    for item in trace['events']:
        post=item['after']
        if prev['turn']>turn+1:
            break
        if prev['turn']==turn+1:
            before,after=([q['serial'] for q in a['board'][enemy]['active']] for a in (prev,post))
            if before!=after:
                new_front.append({'before':before,'after':after})
            if prev['seat']==enemy:
                if any(s['type']==9 for s in item['selected']):
                    for e in item['logs']:
                        if e['event']=='evolve' and e.get('playerIndex')==enemy:
                            evolves.append({'source':e.get('serialTarget'),'into':e.get('cardId'),
                                            'attack_154_already_legal':154 in prev['legal_attacks'],
                                            'original_front_still_active':bool(set(before)&set(anchor))})
                for s in item['selected']:
                    if s['type']==13:
                        casts.append({'attack':s['attackId'],'active_serials':before,
                                      'original_front':bool(set(before)&set(anchor))})
        prev=post
    return {'evolutions':evolves,'executed_attacks':casts,'active_changes':new_front}


def run():
    offset=STUDY/'ROUTE_ANALYSIS.json'
    doc=read_json(offset)
    scopes=[]
    for case in doc['cases']:
        proven=read_json(verify(case['trace_proof']))
        id_=case['case']['task']['id']; seat=case['case']['task']['seat']
        hands={}
        for hand in ('factual','compatible'):
            categories=defaultdict(Counter)
            after=defaultdict(lambda:defaultdict(Counter))
            retained_evo=defaultdict(Counter)
            for bank in proven['trace_banks']:
                if bank['hand']!=hand:
                    continue
                for w in zipped(bank['file'])['pairs']:
                    if not w['exact_summary_match'] or len(w['traces'])!=2:
                        categories['not_exact']['pairs']+=1
                        continue
                    flavor=outcome(w)
                    a,b=(route(t) for t in w['traces'])
                    windows,catch=timing(a,b,seat)
                    group=categories[flavor]
                    group['pairs']+=1
                    group['positive_after_allocation']+=windows['after_allocation'][2]>0
                    group['caught_by_opponent_turn_end']+=catch is not None and catch<=2
                    group['caught_during_own_next_turn']+=catch==3
                    group['caught_later_in_common_history']+=catch is not None and catch>3
                    group['opponent_turn_end_missing_in_one_arm']+='opponent_turn_end' not in windows
                    group['own_next_turn_end_missing_in_one_arm']+='our_next_turn_end' not in windows
                    losses=[r['opponent_prize'] for r in w['replayed']]
                    group['extra_opponent_prize_binary']+=losses==[0,1]
                    if 'opponent_turn_end' in windows:
                        group['extra_opponent_prize_count']+=windows['opponent_turn_end'][1]>0
                    for tag,n in windows.items():
                        after[flavor][tag][str(n[2])]+=1
                    info=signatures(w['traces'][1],seat)
                    if id_==245:
                        triggered=any(v['source']==21 and v['into']==121 and v['attack_154_already_legal']
                                      and v['original_front_still_active'] for v in info['evolutions'])
                        retained_evo[flavor]['first_node_possible']+=triggered
                        retained_evo[flavor]['original_front_attacked']+=any(w['original_front'] for w in info['executed_attacks'])
                        retained_evo[flavor]['other_front_attacked']+=any(not w['original_front'] for w in info['executed_attacks'])
                        retained_evo[flavor]['all_nodes']+=1
            hands[hand]={'counts':categories,'signed_net_prize_by_paired_outcome':after,
                         'retained_drakloak_probe_eligibility':retained_evo}
        scopes.append({'source':id_,'trace':case['trace_proof'],'hands':hands})
    dest=STUDY/'WINDOW_DETAIL.json'
    if dest.exists():
        raise FileExistsError(dest)
    atomic_json(dest,{'at':utcnow(),'route_analysis':ref(offset),'sources':scopes,
        'method':'Group by exact paired terminal direction. Count prize changes only if both arms reach the named phase, and report shorter traces independently. A node association does not identify a causal difference.'})
    print(ref(dest),flush=True)


if __name__=='__main__':
    run()
