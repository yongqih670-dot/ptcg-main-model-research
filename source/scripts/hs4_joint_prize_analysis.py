"""Summarize native rescue witnesses and joint development evidence."""
from collections import Counter,defaultdict
import argparse
import json
from math import ceil
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_joint_prize_audit import STUDY,load,publish,read_rows
from scripts.hs4_prize_validation_report import evaluate
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_residual_prize_report import report as summarize_native
from scripts.hs4_value_control import LOCK

CLASS={'surviving_double_miss':'unanimous_miss','other_positive':'other_factual_positive','negative':'factual_negative'}


def rescue_examples(rows,metadata):
    cards={r['cardId']:r['name'] for r in metadata['cards']}
    attacks={r['attackId']:r['name'] for r in metadata['attacks']}
    examples=[]
    for row in rows:
        by_route={}
        for world in row['teacher']:
            for family,judges in world['one_step_tests'].items():
                for judge,e in judges.items():
                    before,after=e['compared_action_only']
                    if before!=0 or not after:
                        continue
                    i=e['forced_factual_prefix_length']; f=e['factual']; k=e['response']
                    def names(action):
                        return [{key:(cards.get(v,v) if key in ('resource','target','played') else attacks.get(v,v)
                             if key=='attack' else v) for key,v in item.items()} for item in action['action']]
                    later=next((f for f in row['factual'][i+1:] if f['attack_ids'] and f['side']!=row['candidate_seat']),None)
                    by_route.setdefault((i,family,judge),{'prefix':i,'family':family,'judge':judge,
                         'factual':names(f),'retreat_response_at_same_state':names(k),
                         'acting_active':cards.get(f['active_card']),'opposing_active':cards.get(f['opposing_active']),
                         'opposing_active_hp':f['opposing_active_hp'],
                         'following_recorded_attack':[attacks.get(a,a) for a in later['attack_ids']] if later else [],
                         'observed_prize_gain':after})
        if by_route:
            examples.append({k:row[k] for k in ('source_SHA256','opponent_id','candidate_seat','class')}|
                            {'witnesses':list(by_route.values())})
    return examples


def diagnostics():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='audit_archived':
            raise ValueError('Native audit has not reached its exact endpoint')
        cfg=read_json(verify(p['protocol'])); prev=read_json(verify(cfg['prior_independent_protocol']))
        cont=read_json(verify(cfg['continuity_protocol'])); roster=read_json(verify(cont['source_roster']))
        idx=read_json(verify(cfg['development_inventory'])); audit=read_json(verify(p['audit']))
        rows=read_rows(audit['journal']); census=[r for block in idx['blocks'] for r in read_rows(block['census'])]
        if len(rows)!=162 or [r['source_SHA256'] for r in rows]!=[r['source_SHA256'] for r in idx['subjects']]:
            raise ValueError('Native diagnostic differs from the development manifest')
        original=[{**r,'class':CLASS[r['class']]} for r in rows]
        summary=summarize_native(original,census,roster,prev['bootstrap'])
        if summary['public_reproduction']!={'equal':2592}:
            raise ValueError(f'Frozen retreat calibration drift: {summary["public_reproduction"]}')
        meta=read_json(verify(cont['card_metadata']))
        exact=rescue_examples(rows,meta)
        old=read_json(verify(idx['older_legal_native_audit']))
        ids=set(idx['older_double_miss_source_ids']); corroboration=[r for r in read_rows(old['journal']) if r['source_SHA256'] in ids]
        if len(corroboration)!=22:
            raise ValueError('Historical severe-case control differs')
        threshold=cfg['fixed_retreat_search']['minimum_leaf_edge']
        target=STUDY/'LEGAL_AND_THRESHOLD_EVIDENCE.json'
        hard=[r for r in rows if r['class']=='surviving_double_miss']
        atomic_json(target,{'at':utcnow(),'audit':p['audit'],'protocol':p['protocol'],**summary,
            'stepwise_rescue_sources':exact,'historical_22_rescue_sources':rescue_examples(corroboration,meta),
            'retreat_choice_in_remaining_double_misses':[{'source':r['source_SHA256'],'attack':r['retreat_base']['index'],
                'edge':r['retreat_base']['edge'],'distance_from_threshold':abs(r['retreat_base']['edge']-threshold)
                if r['retreat_base']['edge'] is not None else None} for r in hard],
            'interpretation':'Matched factual prefixes identify legal response mechanisms only. A separate same-public-world rollout is required '
                'to establish a change to the frozen retreat selection. Prior opened source comparisons remain development only.'})
        p.update(status='legal_evidence_ready',legal_evidence=ref(target))
        publish(s,p['status'],'Freeze the strongest repeated legal mechanism for a matched joint screen',began,(target,))
        print(json.dumps({'evidence':p['legal_evidence'],'exact':summary['fully_replayed_BO3'],
                          'ranked':summary['verified_prefix_families_ranked'][:8]}),flush=True)


def register_screen():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='legal_evidence_ready':
            raise ValueError('The complete stepwise native witness analysis must precede the screen')
        cfg=read_json(verify(p['protocol'])); d=read_json(verify(p['legal_evidence']))
        witnesses={row['source_SHA256']:row for key in ('stepwise_rescue_sources','historical_22_rescue_sources')
            for row in d[key] if any(w['family']=='evolve' and any(
                a.get('resource')=='Dragapult ex' and a.get('target')=='Drakloak' for a in w['factual'])
                for w in row['witnesses'])}
        if (len(witnesses)!=3 or len({r['opponent_id'] for r in witnesses.values()})<2
                or {r['candidate_seat'] for r in witnesses.values()}!={0,1}):
            raise ValueError('The named evolution mechanism lacks its cross-source legal evidence')
        cont=read_json(verify(cfg['continuity_protocol'])); meta=read_json(verify(cont['card_metadata']))
        cards={v['cardId']:v['name'] for v in meta['cards']}; attacks={v['attackId']:v for v in meta['attacks']}
        if (cards[120],cards[121],attacks[153]['name'],attacks[154]['name'])!=('Drakloak','Dragapult ex','Jet Headbutt','Phantom Dive'):
            raise ValueError('The frozen native evolution identifiers differ')
        path=STUDY/'JOINT_SCREEN_PROTOCOL.json'; seconds=2700
        worker=ref(ROOT/'scripts/hs4_joint_prize_screen.py')
        policy_path=AUTONOMY/'policy.json'; policy=read_json(policy_path); cap=policy['budget']; used=s['budget_used']
        cap['executed_research_experiments_max']=max(cap['executed_research_experiments_max'],
            used['executed_research_experiments']+1+policy['stopping']['new_raw_research_runs_reserved_final'])
        cap['cpu_job_wall_hours_max']=max(cap['cpu_job_wall_hours_max'],
            ceil((used['cpu_job_wall_hours']+cap['cpu_job_wall_hours_reserved_final']+seconds/3600+.2)*100)/100)
        atomic_json(path,{'at':utcnow(),'audit_protocol':p['protocol'],'legal_evidence':p['legal_evidence'],'worker':worker,
            'response_factory':'ptcg_lab.hs4_dragapult_evolution_response:DragapultEvolutionResponse',
            'scope':'Only the native option evolving an existing Drakloak into Dragapult ex. Require a visible potential prize through a supported '
                    'attack, the typed energy or one legal available basic attachment, and a current native retreat option for a benched target. '
                    'The already trained response and the retreat policy continue all subsequent decisions. Bench Phantom Dive check uses only '
                    'visible HP and the printed damage-counter rule. Do not change any prize, selector threshold or leaf evaluation.',
            'witnesses':sorted(witnesses),'controls':'All 162 previously opened triggered roots, with the original public world seed banks. '
                       'All retreat action choices and calibration draws must reproduce. Existing same-root terminal bank is independent of selection. '
                       'Require a net increase and at least one factual positive source with both additional predicted prizes and a different selected action.',
            'search':cfg['fixed_retreat_search'],'seconds':seconds,'runtime':[worker,*cfg['runtime'],
                ref(ROOT/'ptcg_lab/hs4_dragapult_evolution_response.py'),ref(Path(__file__))]})
        atomic_json(policy_path,policy)
        p.update(status='screen_admitted',screen_protocol=ref(path))
        publish(s,p['status'],'Run the one priority change on fixed public selection worlds',began,(path,))
        print(json.dumps({'screen':p['screen_protocol'],'distinct_evolution_witness_sources':len(witnesses)}),flush=True)


def screen_result():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='screen_archived':
            raise ValueError('A complete matched screen is required')
        cfg=read_json(verify(p['protocol'])); prev=read_json(verify(cfg['prior_independent_protocol']))
        cont=read_json(verify(cfg['continuity_protocol'])); roster=read_json(verify(cont['source_roster']))
        inventory=read_json(verify(cfg['development_inventory'])); raw=read_json(verify(p['screen']))
        rows=read_rows(raw['journal']); census=[r for b in inventory['blocks'] for r in read_rows(b['census'])]
        if [r['source_SHA256'] for r in rows]!=[r['source_SHA256'] for r in inventory['subjects']]:
            raise ValueError('A matched development source was omitted or replaced')
        metrics=evaluate(rows,census,roster,prev)
        strata=defaultdict(Counter); flips=[]; joint=[]
        for r in rows:
            n=r['native']; counts=strata[r['class']]
            old,new=(n['probability'][k] for k in ('prior','corrected'))
            gain=sum(v or 0 for x in new.values() for v in x)-sum(v or 0 for x in old.values() for v in x)
            a,b=(n['choice'][k] for k in ('prior','corrected')); change=a['index']!=b['index']
            counts['sources']+=1; counts['prize_hit_gain']+=gain; counts['prize_gain_sources']+=gain>0
            counts['prize_loss_sources']+=gain<0; counts['selection_disagreements']+=change
            is_joint=gain>0 and change and r['factual_prizes']>0; counts['joint_positive']+=is_joint
            if change:
                flips.append({k:r[k] for k in ('source_SHA256','opponent_id','candidate_seat','class','factual_prizes')}|
                             {'net_prize_hits':gain,'retreat':a,'candidate':b})
            if is_joint:
                joint.append(r['source_SHA256'])
        estimates=metrics['calibration']; increase=estimates['prediction_increase']['point']
        admitted=bool(joint and increase>0)
        target=STUDY/'JOINT_DEVELOPMENT_RESULT.json'
        atomic_json(target,{'at':utcnow(),'protocol':p['screen_protocol'],'screen':p['screen'],'source_BO3':len(rows),
            'candidate_admitted':admitted,'strata':dict(strata),'joint_source_ids':joint,'paired_selection_disagreements':flips,
            'calibration_and_selection':metrics,'fresh_BO3':0})
        p.update(status='independent_admitted' if admitted else 'no_joint_candidate',development_result=ref(target))
        publish(s,p['status'],'Follow the prespecified same-source joint criterion',began,(target,))
        print(json.dumps({'result':p['development_result'],'admitted':admitted,'strata':dict(strata),
                          'prediction_increase':estimates['prediction_increase'],'selected_disagreements':len(flips)}),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__); cli.add_argument('mode',choices=('legal','register-screen','screen'))
    mode=cli.parse_args().mode
    if mode=='legal':
        diagnostics()
    elif mode=='register-screen':
        register_screen()
    else:
        screen_result()
