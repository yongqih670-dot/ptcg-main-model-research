"""Whole-source audit of resources, legal execution, and selection thresholds."""
from collections import Counter,defaultdict
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_route_chain import STUDY,load,publish,rows
from scripts.hs4_register import ref,verify
from scripts.hs4_residual_prize_report import report as native_report
from scripts.hs4_joint_prize_analysis import rescue_examples
from scripts.hs4_attack_continuity_report import conditional_weights
from scripts.hs4_attack_follow_report import paired_boot


def analyze():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='audit_archived':
            raise ValueError('Full historical audit must finish')
        cfg=read_json(verify(p['protocol'])); cont=read_json(verify(cfg['continuity_protocol']))
        roster=read_json(verify(cont['source_roster'])); inv=read_json(verify(cfg['development_inventory']))
        m=read_json(verify(p['audit'])); data=rows(m['journal']); census=[r for b in inv['blocks'] for r in rows(b['census'])]
        if m['evolution_parity']!={'equal':7168} or len(data)!=448:
            raise ValueError('Frozen evolution predictions fail parity')
        mapping={'hard':'unanimous_miss','positive':'other_factual_positive','negative':'factual_negative'}
        stats=read_json(verify(cfg['prior_independent_protocol']))['bootstrap']
        summary=native_report([{**r,'class':mapping[r['class']]} for r in data],census,roster,stats)
        if summary['public_reproduction']!={'equal':7168}:
            raise ValueError('Retreat control does not reproduce')
        interventions=defaultdict(list); categories=Counter(); detail=[]
        for row in data:
            measures={}
            for mode,judges in row['evolution_interventions'].items():
                for judge,hits in judges.items():
                    measures[mode+'/'+judge]=hits
            support=row['route_resources']; measures['all_factual_hand_used_cards_in_public_bank']=[support['supported_public_worlds']/8]
            interventions[row['class']].append((row,measures))
            if row['class']!='hard':
                continue
            all_cards=support['supported_public_worlds']>0
            hand=row['evolution_interventions']['actual_hand']
            exact=row['evolution_interventions']['exact']
            current_hits=sum(v or 0 for a in hand.values() for v in a)
            exact_hits=sum(v or 0 for a in exact.values() for v in a)
            witness=any(t['complete_replay'] for t in row['teacher'])
            # These are overlapping observations, each with its own intervention.
            categories['missing_literal_factual_hand_resource_in_all_public_worlds']+=not all_cards
            categories['actual_hand_intervention_found_prize']+=current_hits>0
            categories['exact_worlds_found_prize']+=exact_hits>0
            categories['full_factual_route_verified']+=witness
            categories['full_route_verified_but_free_exact_response_never_scores']+=witness and exact_hits==0
            categories['retreat_search_already_attack']+=row['baseline_search']['prior']['index']==1
            categories['previous_evolution_still_same_retreat_choice']+=row['baseline_search']['prior']['index']==row['baseline_search']['corrected']['index']
            detail.append({'source':row['source_SHA256'],'opponent':row['opponent_id'],'seat':row['candidate_seat'],
                'literal_resource_support':support,'conditioned_hand_hits':current_hits,'exact_hits':exact_hits,
                'verified_factual_route':witness,'baseline_search':row['baseline_search']})
        cal={}
        for k,rs in interventions.items():
            metrics=sorted({name for _,obs in rs for name in obs})
            cal[k]=paired_boot(rs,conditional_weights(census,[r for r,_ in rs],roster),metrics,stats)
        out=STUDY/'CAUSAL_CHAIN_EVIDENCE.json'
        atomic_json(out,{'at':utcnow(),'protocol':p['protocol'],'audit':p['audit'],'calibration':cal,
            'hard_source_count':25,'hard_intervention_observations':dict(categories),'hard_details':detail,
            'native_replay':summary,'single_step_rescue_sources':rescue_examples(data,read_json(verify(cont['card_metadata']))),
            'interpretation':'Factual resource support, actual-hand intervention and exact-world execution are distinct observations and may overlap. '
               'Missing a card used on the recorded route does not prove no alternative prize route exists. Exact-world and teacher-prefix '
               'results are offline witnesses only. Selection edges are actual recorded values under distinct public simulation banks.'})
        p.update(status='evidence_ready',chain_evidence=ref(out))
        publish(s,p['status'],'Pick one public-only route supported by replay and threshold evidence',began,(out,))
        print(json.dumps({'evidence':p['chain_evidence'],'hard':dict(categories),'native':summary['fully_replayed_BO3'],
            'ranked':summary['verified_prefix_families_ranked'][:5]}),flush=True)


from scripts.hs4_value_control import LOCK
if __name__=='__main__':
    analyze()
