"""Aggregate prize timing and exact early tactical routes by full BO3 source."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.split_ko_trace_binding import STUDY


def zipped(reference):
    with gzip.open(verify(reference),'rt',encoding='utf-8') as f:
        return json.load(f)


def relevant_effect(before,root):
    return before['turn']==root['turn'] and before['context']==14 and before['effect_source']==root['effect_source']


def active_change(before,after,seat):
    a=before['board'][seat]['active']
    b=after['board'][seat]['active']
    return {'before':a,'after':b} if [t['serial'] for t in a]!=[t['serial'] for t in b] else None


def route(trace):
    root=trace['root']
    seat=root['seat']; turn=root['turn']; opp=1-seat
    events=trace['events']
    prev=root
    resolved=None
    effect_damage=set(); knocked_out={}
    turns={turn:root}
    tactical=[]
    actions_by_turn={t:{'legal':set(),'used':[]} for t in (turn+1,turn+2)}
    for i,step in enumerate(events):
        after=step['after']
        place=relevant_effect(prev,root)
        take=prev['turn']==turn and prev['seat']==seat and prev['prize_selection']
        if resolved is None and not (place or take):
            resolved=prev
        if resolved is None:
            for e in step['logs']:
                if e['event']=='hp_change' and e.get('putDamageCounter') and e.get('playerIndex')==opp:
                    effect_damage.add(e['serial'])
                if (e['event']=='move_card' and e.get('playerIndex')==opp and e.get('fromArea') in (4,5)
                        and e.get('toArea')==3 and e.get('serial') in effect_damage):
                    knocked_out[e['serial']]={'id':e.get('cardId'),'serial':e['serial']}
        if after['turn']>prev['turn']:
            turns.setdefault(after['turn'],after)
        actor=opp if prev['turn']==turn+1 else seat if prev['turn']==turn+2 else None
        if actor is not None and prev['seat']==actor:
            actions_by_turn[prev['turn']]['legal'].update(prev['legal_attacks'])
            actions_by_turn[prev['turn']]['used'].extend(
                move['attackId'] for move in step['selected'] if move['type'] in (13,'Attack'))
        visible_events=[e for e in step['logs'] if e['event'] in (
            'switch','attach','evolve','devolve','attack','result','play','coin') or (
                e['event']=='hp_change' and e.get('putDamageCounter'))]
        fronts={str(s):change for s in (0,1) if (change:=active_change(prev,after,s))}
        prize_change=any(a['prizes']!=b['prizes'] for a,b in zip(prev['board'],after['board'],strict=True))
        if prev['turn']<=turn+2 and (place or visible_events or fronts or prize_change):
            tactical.append({'step_in_branch':i+1,'turn_offset':prev['turn']-turn,'action_seat':prev['seat'],
                'context':prev['context'],'counters_before':prev['counters'] if place else None,
                'action':step['selected'],'events':visible_events,'active_changes':fronts,
                'prizes_after':[b['prizes'] for b in after['board']]})
        prev=after
    if resolved is None:
        resolved=prev
    action_window={str(k-turn):{'legal':sorted(a['legal']),'used':a['used']} for k,a in actions_by_turn.items()}
    return {'root':root,'after_allocation':resolved,
            'turn_start':{str(t-turn):st for t,st in turns.items()},
            'resolved_KO':list(knocked_out.values()),'terminal_state':prev,
            'early_or_terminal_reason':next((e.get('reason') for step in reversed(events) for e in step['logs']
                                              if e['event']=='result'),None),
            'actions_by_turn':action_window,'tactical':tactical}


def prize_delta(base,split,seat):
    a,b=(v['board'] for v in (base,split))
    our=a[seat]['prizes']-b[seat]['prizes']
    theirs=a[1-seat]['prizes']-b[1-seat]['prizes']
    return our,theirs,our-theirs


def timing(a,b,seat):
    phases={'after_allocation':prize_delta(a['after_allocation'],b['after_allocation'],seat)}
    for k,name in [('1','opponent_turn_start'),('2','opponent_turn_end'),('3','our_next_turn_end')]:
        if k in a['turn_start'] and k in b['turn_start']:
            phases[name]=prize_delta(a['turn_start'][k],b['turn_start'][k],seat)
    lost=None
    if phases['after_allocation'][2]>0:
        shared=sorted(set(a['turn_start'])&set(b['turn_start']),key=int)
        lost=next((int(k) for k in shared if k!='0' and
                   prize_delta(a['turn_start'][k],b['turn_start'][k],seat)[2]<=0),None)
    return phases,lost


def outcome(pair):
    a,b=(x['terminal'] for x in pair['replayed'])
    if a is None or b is None:
        return 'censored'
    if a==b:
        return {0:'both_losses',.5:'both_draws',1:'both_wins'}[a]
    return 'split_improves' if b>a else 'split_worsens'


def ko_key(selection):
    return ','.join(str(x['id']) for x in sorted(selection,key=lambda p:(p['id'],p['serial'])))


def small_example(pair,routes,moments,loss,bank):
    return {'seed':pair['seed'],'trace_bank':bank,
            'score':pair['replayed'],'prize_deltas_own_opp_net':moments,'first_caught_turn_offset':loss,
            'routes':[{'knockouts':x['resolved_KO'],'turn_start':{k:v for k,v in x['turn_start'].items() if int(k)<=3},
                       'actions_by_turn':x['actions_by_turn'],'final_board':x['terminal_state']['board'],
                       'final_turn':x['terminal_state']['turn'],'terminal_reason':x['early_or_terminal_reason'],
                       'tactical':x['tactical']} for x in routes]}


def hand_analysis(banks,seat):
    n=Counter()
    phases=defaultdict(Counter)
    lost=Counter()
    risks=defaultdict(Counter)
    examples={}
    targets=Counter()
    attacks=defaultdict(Counter)
    public_root=None
    certificate={'both_own_next_turns_complete':0,'one_or_both_early_terminal':0,'both_chains_verified':0}
    for bank in banks:
        blob=zipped(bank['file'])
        for p in blob['pairs']:
            if not p['exact_summary_match'] or len(p['traces'])!=2 or not all(x['root'] for x in p['traces']):
                n['not_examined_exactly']+=1
                continue
            a,b=(route(t) for t in p['traces'])
            if a['root']['board']!=b['root']['board']:
                raise ValueError('The two arms have different public roots')
            if public_root is None:
                public_root=a['root']
            good=outcome(p)
            n[good]+=1
            certificate['both_chains_verified']+=1
            targets[ko_key(a['resolved_KO'])+' -> '+ko_key(b['resolved_KO'])]+=1
            risk=tuple(row['opponent_prize'] for row in p['replayed'])
            risks[good][f'{risk[0]}->{risk[1]}']+=1
            moments,loss=timing(a,b,seat)
            for phase,values in moments.items():
                phases[phase][f'{values[0]},{values[1]},{values[2]}']+=1
            if 'our_next_turn_end' in moments:
                certificate['both_own_next_turns_complete']+=1
            elif any(r['terminal_state']['result']>=0 and r['terminal_state']['turn']<r['root']['turn']+3 for r in (a,b)):
                certificate['one_or_both_early_terminal']+=1
            if moments['after_allocation'][2]>0:
                if loss is not None:
                    lost[f'turn_offset_{loss}']+=1
                elif 'opponent_turn_end' not in moments:
                    lost['not_jointly_observed_through_opponent_turn']+=1
                else:
                    lost['not_caught_in_common_played_turns']+=1
            for phase in ('1','2'):
                for arm,obj in (('base',a),('split',b)):
                    window=obj['actions_by_turn'][phase]
                    attacks[good][f'{phase}:{arm}:offer:{tuple(window["legal"])}']+=1
                    attacks[good][f'{phase}:{arm}:used:{tuple(window["used"])}']+=1
            if good not in examples:
                examples[good]=small_example(p,(a,b),moments,loss,bank['file'])
    return {'outcome_pairs':n,'milestone_deltas_own_opp_net':phases,'first_prize_catch_up':lost,'next_opponent_prize_transitions':risks,
            'native_KO_pairs':targets,'next_attacks_by_outcome':attacks,'coverage':certificate,'initial_public_state':public_root,
            'representative_paths':examples}


def source_bootstrap(rows):
    rng=np.random.default_rng(202612051801)
    a=np.asarray(rows,dtype=float)
    draws=rng.choice(len(a),size=(20000,len(a)),replace=True)
    sims=a[draws].mean(axis=1)
    return {'sources':len(a),'point':float(a[:,0].mean()),
            'censoring_inclusive_95':[float(np.quantile(sims[:,1],.025)),float(np.quantile(sims[:,2],.975))]}


def analyze():
    state=read_json(AUTONOMY/'state.json');p=state['forward_phases']['DH6_REPLAY']
    trace=read_json(verify(p['trace_receipt']))
    results=[]
    for proof in trace['case_proofs']:
        doc=read_json(verify(proof))
        seat=doc['case']['task']['seat']
        actual=zipped(doc['actual'])
        one={}
        for h in ('factual','compatible'):
            one[h]=hand_analysis([b for b in doc['trace_banks'] if b['hand']==h],seat)
        results.append({'case':doc['case'],'archived_score':doc['old_metrics'],'trace_proof':proof,
                        'actual_replay':doc['actual'],'actual_physical_winner':actual['factual_physical_winner'],
                        'reconstructed_hands':one})
    score={h:source_bootstrap([r['archived_score'][h]['paired_point'] for r in results]) for h in ('factual','compatible')}
    origin=STUDY/'ROUTE_ANALYSIS.json'
    if origin.exists():
        raise FileExistsError(origin)
    atomic_json(origin,{'at':utcnow(),'trace':p['trace_receipt'],'source_scope':'Chosen original additional-prize sources only. Replay futures are not additional source BO3. No estimand generalizes to all games.',
        'source_cluster_estimates':score,'cases':results,
        'prize_readout':'Each triple is extra prizes taken by us, extra prizes taken by opponent, and their difference, relative to baseline. Landmark denominators include only pairs with both arms at the turn boundary; separately count shorter terminal lines. First catch-up uses common starts of played turns.',
        'timing_claim_limit':'Actions, prize changes and attacks are directly traced. No nested randomized intervention yet, so their timing does not by itself establish that a decision caused the final payoff gap. No use of actual hidden resources for a prospective rule.'})
    print(ref(origin),score,flush=True)


if __name__=='__main__':
    analyze()
