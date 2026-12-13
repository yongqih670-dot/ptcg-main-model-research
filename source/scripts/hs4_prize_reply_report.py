"""Use paired full-BO3 statistics to locate the response calibration gap."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_continuity_report import conditional_weights
from scripts.hs4_attack_follow_report import paired_boot,read_rows
from scripts.hs4_prize_reply_control import STUDY,load,publish
from scripts.hs4_register import ref,verify
from scripts.hs4_value_control import LOCK

JUDGES=('old','rule')
ORDER=('public','actual_hand','exact_cards_shuffled','exact_draw_prefix','exact')


def prize(bank,judge):
    path=bank.get('responders',{}).get(judge,{})
    return int(path['prizes']>0) if path.get('status')=='complete' else None


def end_matches(t,row):
    boundary=t['boundary']
    return (t['matched']==row['factual_steps'] and boundary and
            (boundary['prizes'],boundary['turn'],boundary['result'])==
            (row['factual_prizes'],row['boundary_turn'],row['boundary_result']))


def reach_path(factual_attack,path):
    if not factual_attack:
        return 'factual_no_attack'
    if not path or path['status']!='complete':
        return 'censored'
    if path['prizes']>0:
        return 'prize'
    attacker,ids=factual_attack
    witness=[(legal,done) for front,legal,done in path['witnesses'] if front==attacker]
    if any(set(done)&ids for _,done in witness):
        return 'factual_attack_chosen_without_prize'
    if any(set(legal)&ids for legal,_ in witness):
        return 'factual_attack_legal_but_unchosen'
    return 'factual_attack_menu_never_reached'


def diagnostics(rows,census,roster,cfg):
    scopes={'complete':[],'positive':[],'negative':[],'verified_positive_exact':[]}
    hit=Counter(); resources=Counter(); by_seat=Counter(); by_opponent=Counter()
    comparisons=Counter(); first=defaultdict(Counter); step_reach=defaultdict(Counter); exact_missing=Counter()
    first_sources=defaultdict(set); rescue_sources=defaultdict(set)
    phase_incidents=defaultdict(Counter)
    for row in rows:
        z=defaultdict(list)
        factual=bool(row['factual_prizes']); z['fact']=[int(factual)]
        scope='positive' if factual else 'negative'; resources[scope+'/roots']+=1
        r=row['resource_diagnostic']
        n=r['needed_root_hand_cards']; n_pop=r['worlds_containing_all_used_root_hand_cards']
        resources[scope+'/supported_hand']+=r['current_hand_condition_supported']
        resources[scope+'/routes_with_proven_root_hand_requirements']+=bool(n)
        resources[scope+'/routes_with_public_bank_support']+=n>0 and n_pop>0
        if n:
            z['observed_used_hand_cards_supported_in_public_bank']=[n_pop/r['public_worlds']]
        z['opponent_predraw_count']=[r['used_pre_shuffle_draws']]
        for family in ('Draw','Shuffle','Coin','Switch','Attach','Evolve','Play'):
            z[f'factual_had_{family.lower()}']=[float(bool(row['factual_events'].get(family,0)))]
        opp=1-row['candidate_seat']
        factual_steps=[t for t in row['factual_timeline'] if t['side']==opp]
        attacks=[(t['active_card'],set(t['attack_ids'])) for t in factual_steps if t['attack_ids']]
        observed_families={t['family'] for t in factual_steps}
        dependencies={
            'retreat':bool({'retreat','switch_target'}&observed_families),
            'attach':bool({'attach','attachment_target','energy_effect'}&observed_families),
            'gust':'gust' in observed_families,
            'search':bool({'search','deck_search_target'}&observed_families),
            'evolve':'evolve' in observed_families,
            'promotion':'promotion' in observed_families}
        for key,observed in dependencies.items():
            z['factual_route/'+key]=[int(observed)]
        for arm,data in row['arms'].items():
            for judge in JUDGES:
                z[f'{arm}/{judge}']=[prize(v,judge) for v in data]
                hit[f'{arm}/{judge}/complete']+=sum(k is not None for k in z[f'{arm}/{judge}'])
                if arm=='public':
                    for world in data:
                        prev=world.get(judge+'_prior_prizes')
                        now=world.get('responders',{}).get(judge,{}).get('prizes')
                        comparisons['equal' if now is not None and now==prev else 'different']+=1
        for j in JUDGES:
            for a,b in zip(ORDER,ORDER[1:]):
                z[f'{b}_minus_{a}/{j}']=[None if a is None or b is None else b-a for a,b in
                    zip(z[f'{a}/{j}'],z[f'{b}/{j}'])]
            for arm in ORDER:
                valid=[v for v in z[f'{arm}/{j}'] if v is not None]
                if valid:
                    p=sum(valid)/len(valid)
                    z[f'{arm}/{j}/bias']=[p-factual]
                    z[f'{arm}/{j}/Brier']=[(p-factual)**2]
        saw=False
        for t in row['teacher']:
            name=t['arm']; matched=end_matches(t,row)
            hit[f'{name}/teacher/attempts']+=1
            hit[f'{name}/teacher/first_endturn_matched']+=t['matched']>1
            hit[f'{name}/teacher/exact_end']+=bool(matched)
            if t['failure']:
                incident=t['failure']; categories=incident['stochastic']
                phase_incidents[name][('coin' if 'Coin' in categories else 'shuffle' if 'Shuffle' in categories
                    else 'draw_only' if 'Draw' in categories else 'before_any_rng',incident['reason'],incident['index'])]+=1
            if not (factual and matched and name=='exact'):
                continue
            saw=True
            for j in JUDGES:
                bank=row['arms']['exact'][t['index']]
                path=bank['responders'][j]
                path_missed=prize(bank,j)==0
                z[f'exact_witness/{j}/hit'].append(prize(bank,j))
                if not path_missed:
                    continue
                reason=reach_path(attacks[-1] if attacks else None,path)
                step_reach[j][reason]+=1
                z[f'exact_witness/{j}/factual_attack_menu_never_reached'].append(int(reason=='factual_attack_menu_never_reached'))
                for key,observed in dependencies.items():
                    z[f'exact_witness/{j}/factual_path_had_{key}'].append(int(observed))
                selected=t['first_opponent_divergence'].get(j)
                if selected:
                    a,b=selected['factual']['family'],selected['chosen']['family']
                    first[j][(a,b)]+=1
                    first_sources[(j,a,b)].add(row['source_SHA256'])
                    rescue=t['first_step_rescue'][j]
                    if rescue['status']=='complete':
                        rescued=int(rescue['prizes']>0)
                        z[f'exact_witness/{j}/miss_rescue'].append(rescued)
                        if selected['index']==1:
                            z[f'exact_witness/{j}/miss_rescue_only_first_opponent_action'].append(rescued)
                        if rescued:
                            exact_missing[(j,a,b)]+=1
                            rescue_sources[(j,a,b)].add(row['source_SHA256'])
        if saw:
            by_seat[row['candidate_seat']]+=1; by_opponent[row['opponent_id']]+=1
            scopes['verified_positive_exact'].append((row,z))
        scopes['complete'].append((row,z)); scopes[scope].append((row,z))
    reports={}
    for group,values in scopes.items():
        members=[r for r,_ in values]; metrics=sorted({key for _,d in values for key in d if d[key]})
        reports[group]={'source_BO3':len(values),
            'metrics':paired_boot(values,conditional_weights(census,members,roster),metrics,cfg['bootstrap'])}
    return {'calibration':reports,'sampled_resource_counts':dict(resources),'world_resolution':dict(hit),
        'public_reference_prediction_parity':dict(comparisons),
        'factual_positive_native_end_witnesses':{'unique_source_BO3':sum(by_seat.values()),
                                               'by_seat':dict(by_seat),'by_opponent':dict(by_opponent)},
        'exact_witnessed_miss_attack_reach':{j:dict(val) for j,val in step_reach.items()},
        'exact_witnessed_first_different_action':{j:[
            {'factual':a,'simulated':b,'worlds':n,'source_BO3':len(first_sources[(j,a,b)]),
             'rescued_by_legal_prefix_in_worlds':exact_missing[(j,a,b)],'rescued_source_BO3':len(rescue_sources[(j,a,b)])}
            for (a,b),n in val.most_common()] for j,val in first.items()},
        'earliest_teacher_mismatch':{key:[{'rng_seen':rng,'reason':reason,'index':idx,'worlds':n}
            for (rng,reason,idx),n in val.most_common()] for key,val in phase_incidents.items()}}


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='audit_archived':
            raise ValueError('Whole original source audit must close before interpretation')
        cfg=read_json(verify(p['protocol'])); org=read_json(verify(cfg['continuity_protocol']))
        roster=read_json(verify(org['source_roster'])); census=read_rows(cfg['previous_census'])
        receipt=read_json(verify(p['audit_metrics'])); rows=read_rows(receipt['journal'])
        if len(rows)!=cfg['slots'] or [r['source_SHA256'] for r in rows]!=[r['source_SHA256'] for r in census if r['selected']]:
            raise ValueError('Full source audit coverage differs from the prior frozen panel')
        result=diagnostics(rows,census,roster,cfg)
        output=STUDY/'REPLAY_CAUSAL_DIAGNOSTICS.json'
        atomic_json(output,{'at':utcnow(),'protocol':p['protocol'],'audit':p['audit_metrics'],
            'report_runtime':ref(Path(__file__)),**result,'fresh_independent_BO3_opened':0,
            'interpretation':'Points and intervals use source-level clusters within opponent and seat. Interventions on exact hand or draw are offline '
                'diagnostics. The sampled count having all cards used from the factual root hand gives necessary coverage for the literal factual route. '
                'It does not establish feasibility in those worlds or rule out alternative legal prize routes.'})
        p.update(status='mechanism_evidence_ready',diagnostics=ref(output))
        publish(s,'mechanism_evidence_ready','Assess reproducible causes under the material-effect and coverage gates',began,(output,))
        print(json.dumps({'diagnostics':p['diagnostics'],'coverage':result['factual_positive_native_end_witnesses'],
                          'prediction_parity':result['public_reference_prediction_parity']}),flush=True)


if __name__=='__main__':
    main()
